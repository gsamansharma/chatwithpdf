# ChatWithPDF

> **Fast, decoupled Document RAG Studio built with Preact, FastAPI, PostgreSQL (`pgvector`), Redis, and Groq.**

---

## Architecture

```
Browser (Preact + Tailwind)
        │
        ▼
Nginx / Vite Proxy (:3000 / :5173)
        │  /api/* (REST + SSE)
        ▼
FastAPI Backend (:8000, Python 3.13 + uv)
   ├── FastEmbed (BAAI/bge-small-en-v1.5, ONNX singleton)
   ├── pypdf + pytesseract (PDF & Image OCR)
   └── AsyncGroq (Token-by-token SSE streaming)
        │
        ├──► PostgreSQL 16 + pgvector (HNSW vector index + chat history)
        └──► Redis 7 (Sliding-window rate limiting)
```

---

## Repository Structure

```
chatwithpdf/
├── backend/              # FastAPI + SQLAlchemy + pgvector + Groq RAG API
├── frontend/             # Preact + Vite + TypeScript + Tailwind CSS UI
├── docs/                 # Architecture documentation
├── plan/                 # Renewal plan & engineering notes
├── compose.yaml          # Full production stack (Postgres, Redis, Backend, Frontend)
├── compose.dev.yaml      # Local dev overrides (Postgres + Redis only)
└── .env.example          # Environment variable template
```

---

## Quickstart

### 1. Configure Environment

```bash
cp .env.example .env
# Set GROQ_API_KEY in .env (and optionally GROQ_MODEL, e.g. openai/gpt-oss-120b or openai/gpt-oss-20b)
```

### 2A. Run Full Stack with Docker Compose

```bash
docker compose up -d --build
```

- **Web App:** <http://localhost:3000>
- **Backend API / Docs:** <http://localhost:8000/docs>

### 2B. Run Locally for Development

```bash
# 1. Start Postgres (pgvector) & Redis
docker compose -f compose.yaml -f compose.dev.yaml up -d

# 2. Start FastAPI backend
cd backend
uv sync
uv run uvicorn app.main:app --reload --port 8000

# 3. Start Preact frontend (in another terminal)
cd frontend
pnpm install
pnpm dev
```

Open <http://localhost:5173>.

---

## Testing & Verification

```bash
# Backend tests & linter
cd backend
uv run pytest -v
uv run ruff check .

# Frontend typecheck & production build
cd frontend
pnpm run build
```

---

## Cloud Deployment

- **Backend ([FastAPI Cloud](https://fastapicloud.com/)):** `cd backend && uv run fastapi cloud deploy` (set `GROQ_API_KEY`, `DATABASE_URL`, and optional `REDIS_URL` / `OCR_SPACE_API_KEY`).
- **Frontend ([Cloudflare Workers](https://workers.cloudflare.com/)):** `cd frontend && pnpm run build && npx wrangler deploy` (set `BACKEND_URL` in Cloudflare Workers variables/secrets).
