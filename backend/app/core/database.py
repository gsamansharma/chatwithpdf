"""Async SQLAlchemy engine, session factory, and pgvector initialization."""

from collections.abc import AsyncGenerator
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from app.core.config import get_settings


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


def _normalize_asyncpg_url(url: str) -> str:
    """Ensure DATABASE_URL uses postgresql+asyncpg and asyncpg-compatible query params."""
    if url.startswith("postgresql://"):
        url = url.replace("postgresql://", "postgresql+asyncpg://", 1)
    elif url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql+asyncpg://", 1)

    parsed = urlparse(url)
    params = parse_qs(parsed.query, keep_blank_values=True)
    changed = False
    if "sslmode" in params:
        sslmode = params.pop("sslmode")[0]
        if "ssl" not in params and sslmode:
            params["ssl"] = [sslmode]
        changed = True
    if "channel_binding" in params:
        params.pop("channel_binding")
        changed = True

    if not changed:
        return url
    new_query = urlencode(params, doseq=True)
    return urlunparse(parsed._replace(query=new_query))


settings = get_settings()
engine = create_async_engine(
    _normalize_asyncpg_url(settings.database_url),
    pool_size=10,
    max_overflow=20,
    pool_pre_ping=True,
)
async_session_factory = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncGenerator[AsyncSession]:
    """Yield an async database session."""
    async with async_session_factory() as session:
        yield session


async def init_db() -> None:
    """Enable pgvector extension and create tables/indexes if missing."""
    # Import models so metadata is populated before create_all
    from app.models import entities  # noqa: F401

    async with engine.begin() as conn:
        await conn.execute(text("CREATE EXTENSION IF NOT EXISTS vector"))
        await conn.run_sync(Base.metadata.create_all)
        await conn.execute(
            text(
                "CREATE INDEX IF NOT EXISTS ix_document_chunks_embedding_hnsw "
                "ON document_chunks USING hnsw (embedding vector_cosine_ops)"
            )
        )
