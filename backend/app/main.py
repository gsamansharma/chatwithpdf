"""FastAPI application entrypoint with lifespan management."""

import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import router
from app.core.config import get_settings
from app.core.database import init_db
from app.core.redis import close_redis, init_redis
from app.services.embeddings import get_embedding_service


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize database, Redis, and warm up embedding model in the background."""
    await init_db()
    await init_redis()
    warmup_task = asyncio.create_task(asyncio.to_thread(get_embedding_service().load))
    try:
        yield
    finally:
        warmup_task.cancel()
        await close_redis()


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(router)
    return app


app = create_app()
