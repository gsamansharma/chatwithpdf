"""Singleton FastEmbed embedding service."""

import asyncio

from fastembed import TextEmbedding

from app.core.config import get_settings


class EmbeddingService:
    """Loads the ONNX embedding model once and runs inference off the event loop."""

    def __init__(self, model_name: str) -> None:
        self.model_name = model_name
        self._model: TextEmbedding | None = None

    def load(self) -> None:
        """Synchronously load the embedding model into memory."""
        if self._model is None:
            self._model = TextEmbedding(model_name=self.model_name, threads=1)

    @property
    def is_ready(self) -> bool:
        """Return True when the model is loaded."""
        return self._model is not None

    def _embed_sync(self, texts: list[str]) -> list[list[float]]:
        if self._model is None:
            self.load()
        assert self._model is not None
        return [vec.tolist() for vec in self._model.embed(texts, batch_size=4)]

    async def embed_texts(self, texts: list[str]) -> list[list[float]]:
        """Embed a batch of texts in a worker thread."""
        if not texts:
            return []
        return await asyncio.to_thread(self._embed_sync, texts)

    async def embed_query(self, query: str) -> list[float]:
        """Embed a single query string."""
        vectors = await self.embed_texts([query])
        return vectors[0]


_embedding_service: EmbeddingService | None = None


def get_embedding_service() -> EmbeddingService:
    """Return the global EmbeddingService singleton."""
    global _embedding_service
    if _embedding_service is None:
        _embedding_service = EmbeddingService(get_settings().embedding_model)
    return _embedding_service
