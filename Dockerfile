FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000 \
    HF_HOME=/tmp/hf_cache

WORKDIR /app

# Install system dependencies: FFmpeg (audio/video processing), Deno (yt-dlp YouTube JS runtime), libpq
RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    curl \
    unzip \
    ca-certificates \
    libpq5 \
    && curl -fsSL https://deno.land/install.sh | DENO_INSTALL=/usr/local sh \
    && apt-get purge -y --auto-remove unzip \
    && rm -rf /var/lib/apt/lists/*

# Install CPU-only PyTorch first (keeps image ~2 GB smaller than CUDA wheels)
RUN pip install --no-cache-dir \
    torch --index-url https://download.pytorch.org/whl/cpu

# Install AI pipeline + FastAPI backend dependencies
COPY backend/requirements.txt ./backend/requirements.txt
RUN pip install --no-cache-dir \
    -r backend/requirements.txt \
    groq \
    langchain-core \
    langchain-groq \
    langchain-chroma \
    langchain-huggingface \
    langchain-text-splitters \
    chromadb \
    sentence-transformers \
    openai-whisper \
    pydub \
    && pip install --no-cache-dir -U "yt-dlp[default,curl-cffi]"

# Copy application source code
COPY core/ ./core/
COPY utils/ ./utils/
COPY main.py ./main.py
COPY backend/ ./backend/
COPY frontend/ ./frontend/

# Create runtime directories (ephemeral on Render Free; mount persistent volumes where available)
RUN mkdir -p /app/chroma_db /app/uploads /app/downloads /tmp/hf_cache

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=45s --retries=3 \
    CMD curl -fsS http://127.0.0.1:${PORT}/api/health || exit 1

# Apply Alembic DB migrations on startup, then launch FastAPI (serves API + React UI)
CMD ["sh", "-c", "cd /app/backend && alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
