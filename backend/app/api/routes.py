"""REST and SSE streaming endpoints for documents, conversations, chat, and health."""

import json
import uuid

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.database import get_db
from app.core.redis import check_redis_health, is_rate_limited
from app.models.entities import Conversation, Document, DocumentChunk, Message
from app.models.schemas import (
    ChatRequest,
    ConversationCreate,
    ConversationOut,
    DocumentOut,
    HealthResponse,
    MessageOut,
)
from app.services.embeddings import get_embedding_service
from app.services.extractor import chunk_pages, extract_pages
from app.services.rag import (
    AVAILABLE_MODEL_IDS,
    AVAILABLE_MODELS,
    retrieve_relevant_chunks,
    stream_groq_answer,
)

router = APIRouter(prefix="/api")


def _sse_event(event: str, payload: dict) -> str:
    return f"event: {event}\ndata: {json.dumps(payload)}\n\n"


@router.get("/health", response_model=HealthResponse, tags=["health"])
async def health_check(db: AsyncSession = Depends(get_db)) -> HealthResponse:
    """Report database, Redis, and embedding model readiness."""
    settings = get_settings()
    db_status = "ok"
    try:
        await db.execute(text("SELECT 1"))
    except Exception:
        db_status = "error"

    redis_ok = await check_redis_health()
    embeddings_ready = get_embedding_service().is_ready

    overall = "ok" if db_status == "ok" and embeddings_ready else "degraded"
    return HealthResponse(
        status=overall,
        database=db_status,
        redis="ok" if redis_ok else "unavailable",
        embeddings_ready=embeddings_ready,
        groq_model=settings.groq_model,
        available_models=AVAILABLE_MODELS,
    )


@router.get("/documents", response_model=list[DocumentOut], tags=["documents"])
async def list_documents(db: AsyncSession = Depends(get_db)) -> list[Document]:
    """List all uploaded documents ordered newest first."""
    result = await db.execute(select(Document).order_by(Document.created_at.desc()))
    return list(result.scalars().all())


@router.post(
    "/documents/upload",
    response_model=list[DocumentOut],
    status_code=status.HTTP_201_CREATED,
    tags=["documents"],
)
async def upload_documents(
    files: list[UploadFile] = File(...),
    db: AsyncSession = Depends(get_db),
) -> list[Document]:
    """Extract text, chunk, embed, and persist uploaded PDFs or images."""
    if not files:
        raise HTTPException(status_code=400, detail="No files provided.")

    settings = get_settings()
    max_bytes = settings.max_upload_mb * 1024 * 1024
    embedder = get_embedding_service()
    created_docs: list[Document] = []

    for upload in files:
        filename = upload.filename or "untitled"
        data = await upload.read()
        if not data:
            raise HTTPException(status_code=400, detail=f"File '{filename}' is empty.")
        if len(data) > max_bytes:
            raise HTTPException(
                status_code=413,
                detail=f"File '{filename}' exceeds {settings.max_upload_mb} MB limit.",
            )

        try:
            pages, page_count = extract_pages(filename, data)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

        chunks = chunk_pages(
            pages,
            chunk_size=settings.chunk_size,
            chunk_overlap=settings.chunk_overlap,
        )
        if not chunks:
            raise HTTPException(
                status_code=422,
                detail=f"No readable text found in '{filename}'.",
            )

        vectors = await embedder.embed_texts([c.content for c in chunks])

        doc = Document(
            filename=filename,
            content_type=upload.content_type or "application/octet-stream",
            file_size=len(data),
            page_count=page_count,
            chunk_count=len(chunks),
        )
        db.add(doc)
        await db.flush()

        db.add_all(
            [
                DocumentChunk(
                    document_id=doc.id,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    content=chunk.content,
                    embedding=vec,
                )
                for chunk, vec in zip(chunks, vectors, strict=True)
            ]
        )
        created_docs.append(doc)

    await db.commit()
    for doc in created_docs:
        await db.refresh(doc)
    return created_docs


@router.delete(
    "/documents/{document_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["documents"],
)
async def delete_document(
    document_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a document and cascade-delete its vector chunks."""
    doc = await db.get(Document, document_id)
    if doc is None:
        raise HTTPException(status_code=404, detail="Document not found.")
    await db.delete(doc)
    await db.commit()


@router.get("/conversations", response_model=list[ConversationOut], tags=["conversations"])
async def list_conversations(db: AsyncSession = Depends(get_db)) -> list[Conversation]:
    """List conversations ordered by most recently updated."""
    result = await db.execute(select(Conversation).order_by(Conversation.updated_at.desc()))
    return list(result.scalars().all())


@router.post(
    "/conversations",
    response_model=ConversationOut,
    status_code=status.HTTP_201_CREATED,
    tags=["conversations"],
)
async def create_conversation(
    payload: ConversationCreate,
    db: AsyncSession = Depends(get_db),
) -> Conversation:
    """Create a new chat conversation."""
    convo = Conversation(title=payload.title.strip() or "New Chat")
    db.add(convo)
    await db.commit()
    await db.refresh(convo)
    return convo


@router.get(
    "/conversations/{conversation_id}/messages",
    response_model=list[MessageOut],
    tags=["conversations"],
)
async def get_conversation_messages(
    conversation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> list[Message]:
    """Fetch all messages in a conversation."""
    convo = await db.get(Conversation, conversation_id)
    if convo is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    result = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.created_at.asc())
    )
    return list(result.scalars().all())


@router.delete(
    "/conversations/{conversation_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["conversations"],
)
async def delete_conversation(
    conversation_id: uuid.UUID,
    db: AsyncSession = Depends(get_db),
) -> None:
    """Delete a conversation and its messages."""
    convo = await db.get(Conversation, conversation_id)
    if convo is None:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    await db.delete(convo)
    await db.commit()


@router.post("/chat/stream", tags=["chat"])
async def chat_stream(
    payload: ChatRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """Retrieve matching chunks from pgvector and stream Groq's response via SSE."""
    client_ip = request.client.host if request.client else "unknown"
    if await is_rate_limited(client_ip):
        raise HTTPException(
            status_code=429,
            detail="Rate limit exceeded. Please wait a moment and try again.",
        )

    if payload.model is not None and payload.model not in AVAILABLE_MODEL_IDS:
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported model '{payload.model}'.",
        )

    question = payload.question.strip()
    if payload.conversation_id is not None:
        convo = await db.get(Conversation, payload.conversation_id)
        if convo is None:
            raise HTTPException(status_code=404, detail="Conversation not found.")
    else:
        title = question[:60] + ("..." if len(question) > 60 else "")
        convo = Conversation(title=title)
        db.add(convo)
        await db.flush()

    # Load recent conversation history before adding the new user turn
    hist_result = await db.execute(
        select(Message)
        .where(Message.conversation_id == convo.id)
        .order_by(Message.created_at.asc())
    )
    history = [{"role": m.role, "content": m.content} for m in hist_result.scalars().all()]

    user_msg = Message(conversation_id=convo.id, role="user", content=question)
    db.add(user_msg)
    await db.commit()

    citations = await retrieve_relevant_chunks(
        db=db,
        question=question,
        document_ids=payload.document_ids,
    )

    async def event_generator():
        yield _sse_event(
            "meta",
            {
                "conversation_id": str(convo.id),
                "sources": [c.model_dump() for c in citations],
            },
        )

        collected: list[str] = []
        try:
            async for token in stream_groq_answer(
                question=question,
                citations=citations,
                history=history,
                model=payload.model,
            ):
                collected.append(token)
                yield _sse_event("token", {"token": token})
        except Exception as exc:
            yield _sse_event("error", {"detail": str(exc)})
            return

        full_answer = "".join(collected)
        assistant_msg = Message(
            conversation_id=convo.id,
            role="assistant",
            content=full_answer,
            sources=[c.model_dump() for c in citations],
        )
        db.add(assistant_msg)
        await db.commit()
        await db.refresh(assistant_msg)

        yield _sse_event("done", {"message_id": str(assistant_msg.id)})

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
