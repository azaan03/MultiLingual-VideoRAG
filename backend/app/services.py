"""Auth, video upload/processing, transcript storage, and isolated RAG chat services."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
import re
import time
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app import database
from app.config import (
    ALLOWED_MEDIA_EXTENSIONS,
    MAX_UPLOAD_SIZE_BYTES,
    MAX_UPLOAD_SIZE_MB,
    MEDIA_UPLOAD_DIR,
    TRANSCRIPT_DIR,
)
from app.database import ChatMessage, RevokedToken, User, Video
from app.security import (
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)
from core.rag_engine import load_rag_chain, translate_to_english
from core.summerize import SUPPORTED_LANGUAGES
from core.vector_store import delete_vector_store
from main import query_video, run_pipeline

YOUTUBE_HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "youtu.be"}

_executor = ThreadPoolExecutor(max_workers=2)
_rag_chain_cache: dict[int, object] = {}
_job_timing: dict[int, dict[str, float]] = {}
_translation_cache: dict[int, str] = {}


# Estimate processing duration in seconds (Groq Whisper + Groq LLM + ChromaDB)
def estimate_processing_seconds(video: Video) -> int:
    if video.source_type == "upload" and video.stored_file_path:
        path = Path(video.stored_file_path)
        if path.is_file():
            size_mb = path.stat().st_size / (1024 * 1024)
            return max(20, min(180, int(18 + size_mb * 1.5)))
    return 45


# Return elapsed & estimated total seconds for a video job
def get_job_timing(video: Video) -> tuple[int, int]:
    info = _job_timing.get(video.id)
    est = int(info["estimate"]) if info else estimate_processing_seconds(video)
    if video.status in {"completed", "failed"}:
        elapsed = int(info.get("duration", 0)) if info else 0
        return elapsed, est
    if info and "started_at" in info:
        elapsed = max(0, int(time.time() - info["started_at"]))
    else:
        created = video.created_at
        if created.tzinfo is None:
            created = created.replace(tzinfo=timezone.utc)
        elapsed = max(0, int((datetime.now(timezone.utc) - created).total_seconds()))
    return elapsed, est


# --- Auth Services ---
def register_user(db: Session, name: str, email: str, password: str) -> tuple[User, str, datetime]:
    normalized = email.strip().lower()
    if db.query(User).filter(User.email == normalized).first():
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="An account with this email already exists.")

    user = User(name=name.strip(), email=normalized, hashed_password=hash_password(password))
    db.add(user)
    db.commit()
    db.refresh(user)
    token, expires_at = create_access_token(user.id)
    return user, token, expires_at


def authenticate_user(db: Session, email: str, password: str, remember_me: bool = False) -> tuple[User, str, datetime]:
    user = db.query(User).filter(User.email == email.strip().lower()).first()
    if not user or not verify_password(password, user.hashed_password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password.")
    token, expires_at = create_access_token(user.id, remember_me=remember_me)
    return user, token, expires_at


def revoke_token(db: Session, token: str) -> None:
    payload = decode_access_token(token)
    jti, exp = payload.get("jti"), payload.get("exp")
    if jti and not db.query(RevokedToken).filter(RevokedToken.jti == jti).first():
        expires_at = (
            datetime.fromtimestamp(exp, tz=timezone.utc)
            if isinstance(exp, (int, float))
            else datetime.now(timezone.utc)
        )
        db.add(RevokedToken(jti=jti, expires_at=expires_at))
        db.commit()


# --- Validation & File Storage Helpers ---
def validate_language(language: str) -> str:
    cleaned = (language or "English").strip()
    for supported in SUPPORTED_LANGUAGES:
        if supported.lower() == cleaned.lower():
            return supported
    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail=f"Unsupported language '{language}'. Supported: {', '.join(SUPPORTED_LANGUAGES)}",
    )


def validate_youtube_url(url: str) -> str:
    cleaned = url.strip()
    parsed = urlparse(cleaned)
    host = (parsed.netloc or "").lower()
    if parsed.scheme not in {"http", "https"} or host not in YOUTUBE_HOSTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a valid YouTube URL (youtube.com or youtu.be).",
        )
    if host == "youtu.be" and not parsed.path.strip("/"):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid YouTube short URL.")
    return cleaned


async def save_uploaded_media(user_id: int, file: UploadFile) -> tuple[str, str]:
    original_name = Path(file.filename or "").name
    ext = Path(original_name).suffix.lower()
    if not original_name or ext not in ALLOWED_MEDIA_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file format '{ext or 'unknown'}'. Allowed: {', '.join(sorted(ALLOWED_MEDIA_EXTENSIONS))}",
        )

    user_dir = (MEDIA_UPLOAD_DIR / f"user_{user_id}").resolve()
    user_dir.mkdir(parents=True, exist_ok=True)
    dest_path = (user_dir / f"{uuid4().hex}{ext}").resolve()
    if not str(dest_path).startswith(str(user_dir)):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid filename.")

    total_bytes = 0
    try:
        with dest_path.open("wb") as out:
            while chunk := await file.read(1024 * 1024):
                total_bytes += len(chunk)
                if total_bytes > MAX_UPLOAD_SIZE_BYTES:
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"File exceeds maximum allowed size of {MAX_UPLOAD_SIZE_MB} MB.",
                    )
                out.write(chunk)
    except HTTPException:
        dest_path.unlink(missing_ok=True)
        raise
    except Exception:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to save uploaded file.")

    if total_bytes == 0:
        dest_path.unlink(missing_ok=True)
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty.")

    return original_name, str(dest_path)


def save_transcript_file(user_id: int, video_id: int, transcript: str) -> str:
    user_dir = (TRANSCRIPT_DIR / f"user_{user_id}").resolve()
    user_dir.mkdir(parents=True, exist_ok=True)
    file_path = (user_dir / f"video_{video_id}.txt").resolve()
    file_path.write_text(transcript, encoding="utf-8")
    return str(file_path)


def read_transcript_file(video: Video) -> str:
    if not video.transcript_path:
        return ""
    path = Path(video.transcript_path)
    return path.read_text(encoding="utf-8") if path.is_file() else ""


# Return English translation of a video's transcript (cached on disk alongside original without overwriting)
def get_english_transcript(video: Video) -> str:
    original = read_transcript_file(video)
    if not original:
        return ""

    # If transcript has no Urdu/Arabic/Devanagari script and looks English, return as-is (0 API calls)
    if not re.search(r"[\u0600-\u06FF\u0900-\u097F]", original):
        return original

    en_path = Path(video.transcript_path).with_name(f"video_{video.id}_en.txt")
    if en_path.is_file():
        return en_path.read_text(encoding="utf-8")

    try:
        translated = translate_to_english(original)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=_friendly_error(exc))

    en_path.write_text(translated, encoding="utf-8")
    return translated


# --- Video Pipeline & Chat Services ---
def create_video_job(
    db: Session,
    user_id: int,
    source_type: str,
    source_reference: str,
    language: str,
    stored_file_path: str | None = None,
) -> Video:
    video = Video(
        user_id=user_id,
        title="Processing video...",
        source_type=source_type,
        source_reference=source_reference,
        stored_file_path=stored_file_path,
        selected_language=validate_language(language),
        status="pending",
        processing_stage="Queued for processing",
        collection_name=f"u{user_id}_{uuid4().hex[:12]}",
    )
    db.add(video)
    db.commit()
    db.refresh(video)
    schedule_video_processing(video.id)
    return video


def schedule_video_processing(video_id: int) -> None:
    _executor.submit(process_video_job, video_id)


def _friendly_error(exc: Exception) -> str:
    msg = str(exc).strip()
    lower = msg.lower()
    if "403" in lower or "forbidden" in lower:
        return "Could not download the YouTube video (access blocked or unavailable)."
    if "not found" in lower:
        return "The provided video or audio file could not be found."
    if "rate limit" in lower or "429" in lower:
        return "AI service rate limit reached. Please try again in a minute."
    if "api_key" in lower or "authentication" in lower:
        return "AI service authentication failed. Please check server API configuration."
    return msg[:300] if msg else "Video processing failed unexpectedly."


def process_video_job(video_id: int) -> None:
    db = database.SessionLocal()
    try:
        video = db.query(Video).filter(Video.id == video_id).first()
        if not video:
            return

        video.status = "processing"
        video.processing_stage = "Transcribing audio, generating summary & building RAG index"
        video.error_message = None
        db.commit()

        started_at = time.time()
        _job_timing[video.id] = {
            "started_at": started_at,
            "estimate": float(estimate_processing_seconds(video)),
        }

        pipeline_source = video.stored_file_path if video.source_type == "upload" else video.source_reference
        result = run_pipeline(
            source=pipeline_source,
            language=video.selected_language,
            collection_name=video.collection_name,
        )

        video.title = (result.get("title") or "Untitled Video").strip()[:255]
        video.summary = result.get("summary")
        video.action_items = result.get("action_items")
        video.key_decisions = result.get("key_decisions")
        video.open_questions = result.get("open_questions")
        video.transcript_path = save_transcript_file(video.user_id, video.id, result.get("transcript", ""))
        video.status = "completed"
        video.processing_stage = "Completed"
        db.commit()

        _job_timing[video.id]["duration"] = time.time() - started_at

        if result.get("rag_chain") is not None:
            _rag_chain_cache[video.id] = result["rag_chain"]
    except Exception as exc:
        db.rollback()
        video = db.query(Video).filter(Video.id == video_id).first()
        if video:
            video.status = "failed"
            video.processing_stage = "Failed"
            video.error_message = _friendly_error(exc)
            db.commit()
    finally:
        db.close()


def get_user_video_or_404(db: Session, user_id: int, video_id: int) -> Video:
    video = db.query(Video).filter(Video.id == video_id, Video.user_id == user_id).first()
    if not video:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Video not found.")
    return video


def build_suggested_questions(video: Video) -> list[str]:
    suggestions: list[str] = []
    if video.open_questions and "no open questions" not in video.open_questions.lower():
        for line in video.open_questions.splitlines():
            cleaned = re.sub(r"^\s*[\d\-\*\.\)]+\s*", "", line).strip().strip("*")
            if len(cleaned) > 12:
                suggestions.append(cleaned[:140])
            if len(suggestions) >= 3:
                break
    return suggestions or [
        "What are the main takeaways from this video?",
        "What action items or next steps were mentioned?",
        "What key decisions were made?",
    ]


def ask_video_question(db: Session, user_id: int, video_id: int, question: str) -> ChatMessage:
    video = get_user_video_or_404(db, user_id, video_id)
    if video.status != "completed":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Video is not finished processing yet.")

    cleaned_question = question.strip()
    if not cleaned_question:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Question cannot be empty.")

    cached_chain = _rag_chain_cache.get(video.id)
    try:
        if cached_chain is None:
            cached_chain = load_rag_chain(
                collection_name=video.collection_name,
                language=video.selected_language,
            )
            _rag_chain_cache[video.id] = cached_chain
        answer = query_video(
            question=cleaned_question,
            rag_chain=cached_chain,
            collection_name=video.collection_name,
            language=video.selected_language,
        )
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=_friendly_error(exc))

    entry = ChatMessage(user_id=user_id, video_id=video.id, question=cleaned_question, answer=answer)
    db.add(entry)
    db.commit()
    db.refresh(entry)
    return entry


# Translate a saved AI chat answer into English with caching (never overwrites original answer)
def translate_chat_message(db: Session, user_id: int, message_id: int) -> tuple[ChatMessage, str, bool]:
    msg = (
        db.query(ChatMessage)
        .filter(ChatMessage.id == message_id, ChatMessage.user_id == user_id)
        .first()
    )
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat message not found.")

    if msg.id in _translation_cache:
        return msg, _translation_cache[msg.id], True

    video = db.query(Video).filter(Video.id == msg.video_id).first()
    source_lang = video.selected_language if video else None

    try:
        translated = translate_to_english(msg.answer, source_language=source_lang)
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=_friendly_error(exc))

    _translation_cache[msg.id] = translated
    return msg, translated, False


def delete_user_video(db: Session, user_id: int, video_id: int) -> None:
    video = get_user_video_or_404(db, user_id, video_id)
    collection_name, media_path, transcript_path = (
        video.collection_name,
        video.stored_file_path,
        video.transcript_path,
    )
    _rag_chain_cache.pop(video.id, None)
    db.delete(video)
    db.commit()

    delete_vector_store(collection_name)
    for path_str in (media_path, transcript_path):
        if path_str:
            Path(path_str).unlink(missing_ok=True)
    if transcript_path:
        Path(transcript_path).with_name(f"video_{video.id}_en.txt").unlink(missing_ok=True)
