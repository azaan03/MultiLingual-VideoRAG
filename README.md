# Multilingual Video Intelligence & RAG Chatbot

A full-stack multilingual AI web application that converts YouTube videos and uploaded audio/video files into structured insights (Title, Summary, Action Items, Key Decisions, Open Questions) and provides a per-user, per-video **Multilingual RAG Chatbot** powered by Whisper, Groq LLMs, Hugging Face embeddings (`paraphrase-multilingual-MiniLM-L12-v2`), and persistent ChromaDB.

**No Node.js or build step required** — the frontend uses plain HTML, CSS, JavaScript, and React 18 served directly by FastAPI!

---

## Project Structure

```text
multilingual-video-rag/
├── core/                  # Existing AI pipeline (Whisper, Groq, ChromaDB, LCEL RAG)
├── utils/                 # Audio download, conversion, and chunking
├── main.py                # Pipeline orchestrator (run_pipeline, query_video)
├── test.py                # CLI end-to-end test runner
├── backend/
│   ├── alembic.ini
│   ├── alembic/           # PostgreSQL SQLAlchemy migrations
│   ├── requirements.txt
│   ├── tests/test_api.py  # Mocked end-to-end FastAPI test suite
│   └── app/
│       ├── config.py      # Environment configuration
│       ├── database.py    # SQLAlchemy connection & ORM models
│       ├── security.py    # bcrypt hashing & JWT auth + revocation
│       ├── schemas.py     # Pydantic request/response schemas
│       ├── services.py    # Auth, background run_pipeline() worker & RAG chat
│       └── main.py        # FastAPI app, routes, CORS, rate limit & frontend serving
├── frontend/              # Plain HTML + CSS + JS + React 18 (zero Node/npm)
│   ├── index.html
│   ├── css/
│   │   └── styles.css     # Light/dark SaaS design system & RTL support
│   └── js/
│       ├── api.js         # API client + real XHR upload progress
│       ├── auth.js        # Login & Registration page
│       ├── dashboard.js   # Dashboard, Analyze, My Videos, Chat History, Settings
│       ├── video.js       # Video Results + Multilingual RAG Chatbot
│       └── app.js         # Root React app, sidebar layout & hash routing
├── uploads/               # User-isolated uploaded media & transcript text files
├── chroma_db/             # Persistent ChromaDB vector collections (isolated per user & video)
└── .env.example           # Deployment environment variable template
```

---

## Prerequisites

- **Python 3.12+** (`.venv` recommended)
- **PostgreSQL 15+** running locally or remotely
- **FFmpeg** (on `PATH` or configured via `FFMPEG_PATH`)
- **Deno** (on `PATH` for `yt-dlp` YouTube extraction)
- **Groq API Key** (`GROQ_API_KEY`)

---

## Quick Start

### 1. Configure Environment Variables

Copy `.env.example` to `.env` and fill in your real values:

```powershell
Copy-Item .env.example .env
```

Required values:
- `GROQ_API_KEY` — your Groq API key
- `DATABASE_URL` — PostgreSQL URL in production (or `sqlite:///./local_dev.db` for local dev)
- `JWT_SECRET_KEY` — strong random 32+ character string
- `CORS_ORIGINS` — your frontend/server domain in production

### 2. Create PostgreSQL Database & Run Alembic Migrations

Create the database in PostgreSQL:

```sql
CREATE DATABASE multilingual_video_rag;
```

Install backend dependencies and run migrations:

```powershell
uv pip install --python .\.venv\Scripts\python.exe -r backend\requirements.txt
Set-Location backend
..\.venv\Scripts\python.exe -m alembic upgrade head
Set-Location ..
```

### 3. Start the App (Backend + Frontend in One Command)

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

- **Web App:** `http://127.0.0.1:8000`
- **API Docs (Swagger):** `http://127.0.0.1:8000/docs`

*(You can also serve `frontend/` separately with `python -m http.server 5173 -d frontend` if desired.)*

---

## Running Tests

```powershell
.\.venv\Scripts\python.exe -m pytest backend\tests\test_api.py -v
```

---

## Docker Deployment

### Option 1: Docker Compose (App + PostgreSQL)

Ensure `.env` has `GROQ_API_KEY` and `JWT_SECRET_KEY`, then run:

```bash
docker compose up --build -d
```

This starts PostgreSQL 16, runs `alembic upgrade head` automatically, mounts persistent volumes for Postgres, ChromaDB, uploads, and Hugging Face model cache, and serves the app at `http://localhost:8000`.

### Option 2: Single Container (Render / Railway / Fly.io / VPS)

```bash
docker build -t multilingual-video-rag .
docker run -p 8000:8000 \
  -e GROQ_API_KEY="your-key" \
  -e DATABASE_URL="postgresql+psycopg2://user:pass@host:5432/dbname" \
  -e JWT_SECRET_KEY="your-strong-32-char-secret" \
  -e CORS_ORIGINS="https://your-domain.com" \
  -v chroma_data:/app/chroma_db \
  -v uploads_data:/app/uploads \
  multilingual-video-rag
```
