# Architecture

## Overview

ChatWithPDF v0.2 replaces the monolithic Streamlit prototype with a decoupled, async-first RAG stack:

- **Frontend (`frontend/`):** Preact + TypeScript + Tailwind CSS served by Vite in dev or Nginx in production. Nginx proxies `/api/*` directly to the FastAPI backend with `proxy_buffering off` for real-time Server-Sent Events (SSE).
- **Backend (`backend/`):** FastAPI (Python 3.13) with `uv`.
  - **Embeddings:** `fastembed` (`BAAI/bge-small-en-v1.5`, 384-dim ONNX) loaded once at startup as a singleton and executed in a thread pool via `asyncio.to_thread`.
  - **Extraction:** `pypdf` for page-aware PDF text extraction and `pytesseract` + `Pillow` for image OCR.
  - **Vector Search:** PostgreSQL 16 + `pgvector` with an HNSW cosine index (`vector_cosine_ops`).
  - **LLM Streaming:** Official `AsyncGroq` client streaming tokens over SSE (`meta`, `token`, `done`, `error` events).
  - **Rate Limiting:** Redis sliding-window rate limiter per client IP (fails open if Redis is unavailable).

## Data Model

- `documents`: Uploaded file metadata (`id`, `filename`, `content_type`, `file_size`, `page_count`, `chunk_count`, `created_at`).
- `document_chunks`: Text chunks with `page_number`, `chunk_index`, and `embedding Vector(384)`.
- `conversations`: Chat sessions (`id`, `title`, `created_at`, `updated_at`).
- `messages`: Persisted user & assistant turns with JSONB `sources` citations.
