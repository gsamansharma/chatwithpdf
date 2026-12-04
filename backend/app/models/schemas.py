"""Pydantic request and response schemas."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ModelOption(BaseModel):
    id: str
    label: str
    badge: str
    description: str


class HealthResponse(BaseModel):
    status: str
    database: str
    redis: str
    embeddings_ready: bool
    groq_model: str
    available_models: list[ModelOption] = []


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    content_type: str
    file_size: int
    page_count: int
    chunk_count: int
    created_at: datetime


class SourceCitation(BaseModel):
    document_id: str
    filename: str
    page_number: int
    chunk_index: int
    snippet: str
    score: float


class ConversationCreate(BaseModel):
    title: str = Field(default="New Chat", max_length=255)


class ConversationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    created_at: datetime
    updated_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    sources: list[SourceCitation] | None = None
    created_at: datetime


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    conversation_id: uuid.UUID | None = None
    document_ids: list[uuid.UUID] | None = None
    model: str | None = Field(default=None, max_length=100)
