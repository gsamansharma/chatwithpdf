"""API tests for health, documents, conversations, and SSE chat streaming."""

import uuid
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.routes import router
from app.core.database import get_db
from app.models.schemas import SourceCitation


def _make_test_app(mock_db: AsyncMock) -> FastAPI:
    test_app = FastAPI()
    test_app.include_router(router)

    async def _override_db():
        yield mock_db

    test_app.dependency_overrides[get_db] = _override_db
    return test_app


def test_health_endpoint(monkeypatch):
    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(return_value=MagicMock())
    monkeypatch.setattr("app.api.routes.check_redis_health", AsyncMock(return_value=True))
    fake_embedder = MagicMock(is_ready=True)
    monkeypatch.setattr("app.api.routes.get_embedding_service", lambda: fake_embedder)

    client = TestClient(_make_test_app(mock_db))
    resp = client.get("/api/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
    assert body["redis"] == "ok"
    assert body["embeddings_ready"] is True
    assert len(body["available_models"]) == 3


def test_chat_stream_rejects_unsupported_model(monkeypatch):
    mock_db = AsyncMock()
    monkeypatch.setattr("app.api.routes.is_rate_limited", AsyncMock(return_value=False))

    client = TestClient(_make_test_app(mock_db))
    resp = client.post(
        "/api/chat/stream",
        json={"question": "Hello?", "model": "nonexistent/model"},
    )
    assert resp.status_code == 400
    assert "Unsupported model" in resp.json()["detail"]


def test_list_documents_empty():
    mock_result = MagicMock()
    mock_result.scalars.return_value.all.return_value = []
    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(return_value=mock_result)

    client = TestClient(_make_test_app(mock_db))
    resp = client.get("/api/documents")
    assert resp.status_code == 200
    assert resp.json() == []


def test_delete_document_not_found():
    mock_db = AsyncMock()
    mock_db.get = AsyncMock(return_value=None)

    client = TestClient(_make_test_app(mock_db))
    resp = client.delete(f"/api/documents/{uuid.uuid4()}")
    assert resp.status_code == 404


def test_chat_stream_sse_events(monkeypatch):
    convo_id = uuid.uuid4()
    msg_id = uuid.uuid4()

    mock_hist_result = MagicMock()
    mock_hist_result.scalars.return_value.all.return_value = []

    mock_db = AsyncMock()
    mock_db.execute = AsyncMock(return_value=mock_hist_result)

    def _add(obj):
        if getattr(obj, "id", None) is None:
            obj.id = convo_id if obj.__class__.__name__ == "Conversation" else msg_id
        if hasattr(obj, "created_at") and obj.created_at is None:
            obj.created_at = datetime.now(UTC)

    mock_db.add = _add
    mock_db.flush = AsyncMock()
    mock_db.commit = AsyncMock()
    mock_db.refresh = AsyncMock()

    monkeypatch.setattr("app.api.routes.is_rate_limited", AsyncMock(return_value=False))
    monkeypatch.setattr(
        "app.api.routes.retrieve_relevant_chunks",
        AsyncMock(
            return_value=[
                SourceCitation(
                    document_id=str(uuid.uuid4()),
                    filename="sample.pdf",
                    page_number=1,
                    chunk_index=0,
                    snippet="Groq LPU inference.",
                    score=0.92,
                )
            ]
        ),
    )

    async def _fake_stream(**_kwargs):
        yield "Hello "
        yield "world!"

    monkeypatch.setattr("app.api.routes.stream_groq_answer", _fake_stream)

    client = TestClient(_make_test_app(mock_db))
    with client.stream("POST", "/api/chat/stream", json={"question": "What is Groq?"}) as resp:
        assert resp.status_code == 200
        text = "".join(resp.iter_text())

    assert "event: meta" in text
    assert "sample.pdf" in text
    assert 'event: token\ndata: {"token": "Hello "}' in text
    assert 'event: token\ndata: {"token": "world!"}' in text
    assert "event: done" in text
