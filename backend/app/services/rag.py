"""Vector retrieval via pgvector and streaming RAG generation via Groq."""

import uuid
from collections.abc import AsyncGenerator

from groq import AsyncGroq
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.entities import Document, DocumentChunk
from app.models.schemas import ModelOption, SourceCitation
from app.services.embeddings import get_embedding_service

AVAILABLE_MODELS: list[ModelOption] = [
    ModelOption(
        id="openai/gpt-oss-120b",
        label="GPT-OSS 120B",
        badge="More Accurate",
        description="Flagship 120B reasoning model for dense or complex PDFs.",
    ),
    ModelOption(
        id="qwen/qwen3.8-27b",
        label="Qwen 3.8 27B",
        badge="Balanced",
        description="Strong 27B model balancing answer quality and speed.",
    ),
    ModelOption(
        id="openai/gpt-oss-20b",
        label="GPT-OSS 20B",
        badge="Faster",
        description="High-speed 20B MoE (~1,000 tps) with higher rate-limit headroom.",
    ),
]
AVAILABLE_MODEL_IDS = {m.id for m in AVAILABLE_MODELS}

SYSTEM_PROMPT = (
    "You are a precise, helpful document assistant. Answer the user's question using ONLY "
    "the provided document context. Cite relevant filenames and page numbers when helpful. "
    "If the answer is not present in the provided context, clearly state that you could not "
    "find it in the uploaded documents."
)


async def retrieve_relevant_chunks(
    db: AsyncSession,
    question: str,
    top_k: int | None = None,
    document_ids: list[uuid.UUID] | None = None,
) -> list[SourceCitation]:
    """Find the top-k most similar chunks using pgvector cosine distance."""
    settings = get_settings()
    k = top_k or settings.top_k
    query_vec = await get_embedding_service().embed_query(question)

    distance_expr = DocumentChunk.embedding.cosine_distance(query_vec).label("distance")
    stmt = (
        select(
            DocumentChunk.document_id,
            Document.filename,
            DocumentChunk.page_number,
            DocumentChunk.chunk_index,
            DocumentChunk.content,
            distance_expr,
        )
        .join(Document, Document.id == DocumentChunk.document_id)
        .order_by(distance_expr)
        .limit(k)
    )

    if document_ids:
        stmt = stmt.where(DocumentChunk.document_id.in_(document_ids))

    rows = (await db.execute(stmt)).all()
    citations: list[SourceCitation] = []
    for row in rows:
        similarity = max(0.0, round(1.0 - float(row.distance), 4))
        citations.append(
            SourceCitation(
                document_id=str(row.document_id),
                filename=row.filename,
                page_number=row.page_number,
                chunk_index=row.chunk_index,
                snippet=row.content,
                score=similarity,
            )
        )
    return citations


async def stream_groq_answer(
    question: str,
    citations: list[SourceCitation],
    history: list[dict[str, str]] | None = None,
    model: str | None = None,
) -> AsyncGenerator[str]:
    """Stream tokens from Groq's chat completion API."""
    settings = get_settings()
    if not settings.groq_api_key:
        raise RuntimeError("GROQ_API_KEY is not configured")
    selected_model = model or settings.groq_model

    if citations:
        context_blocks = [
            f"[{idx}] {c.filename} (Page {c.page_number}):\n{c.snippet}"
            for idx, c in enumerate(citations, start=1)
        ]
        context_text = "\n\n---\n\n".join(context_blocks)
    else:
        context_text = "No matching document context found."

    messages: list[dict[str, str]] = [{"role": "system", "content": SYSTEM_PROMPT}]
    if history:
        # Include up to last 6 turns for conversational continuity without blowing TPM
        messages.extend(history[-6:])

    messages.append(
        {
            "role": "user",
            "content": f"Context:\n{context_text}\n\nQuestion:\n{question}",
        }
    )

    client = AsyncGroq(api_key=settings.groq_api_key)
    stream = await client.chat.completions.create(
        model=selected_model,
        messages=messages,  # type: ignore[arg-type]
        temperature=settings.groq_temperature,
        max_tokens=settings.groq_max_tokens,
        stream=True,
    )

    async for chunk in stream:
        delta = chunk.choices[0].delta.content if chunk.choices else None
        if delta:
            yield delta
