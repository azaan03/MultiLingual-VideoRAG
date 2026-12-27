"""FastAPI application and API routes for Auth, Video Processing, and RAG Chat."""

from collections import defaultdict, deque
from contextlib import asynccontextmanager
import time

from fastapi import Depends, FastAPI, File, Form, HTTPException, Request, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session

from app.config import (
    AUTH_RATE_LIMIT_PER_MINUTE,
    CORS_ORIGINS,
    PROJECT_ROOT,
    RATE_LIMIT_ENABLED,
    RATE_LIMIT_PER_MINUTE,
)
from app.database import Base, ChatMessage, SessionLocal, User, Video, engine, get_db
from app.schemas import (
    AuthResponse,
    ChatHistoryItem,
    ChatMessageResponse,
    ChatRequest,
    ForgotPasswordRequest,
    LoginRequest,
    MessageResponse,
    RegisterRequest,
    ResetPasswordRequest,
    SendOTPRequest,
    TranslationResponse,
    UserResponse,
    VideoDetailResponse,
    VideoFieldResponse,
    VideoListItem,
    VideoStatusResponse,
    YouTubeVideoRequest,
)
from app.security import bearer_scheme, get_current_user
from app.services import (
    ask_video_question,
    authenticate_user,
    build_suggested_questions,
    create_video_job,
    delete_user_video,
    get_english_transcript,
    get_job_timing,
    get_user_video_or_404,
    read_transcript_file,
    register_user,
    request_password_reset,
    reset_user_password,
    revoke_token,
    save_uploaded_media,
    schedule_video_processing,
    send_registration_otp,
    translate_chat_message,
    validate_youtube_url,
)
from core.summerize import SUPPORTED_LANGUAGES


@asynccontextmanager
async def lifespan(_: FastAPI):
    Base.metadata.create_all(bind=engine)
    # Resume any pending/processing jobs that were interrupted by a server restart
    db = SessionLocal()
    try:
        interrupted = db.query(Video).filter(Video.status.in_(["pending", "processing"])).all()
        for video in interrupted:
            schedule_video_processing(video.id)
    finally:
        db.close()
    yield


app = FastAPI(title="Multilingual Video Intelligence & RAG API", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)

_request_log: dict[str, deque[float]] = defaultdict(deque)


@app.middleware("http")
async def rate_limit_middleware(request: Request, call_next):
    if RATE_LIMIT_ENABLED and request.method != "OPTIONS":
        client_ip = request.client.host if request.client else "unknown"
        is_auth = request.url.path.startswith("/api/auth/")
        limit = AUTH_RATE_LIMIT_PER_MINUTE if is_auth else RATE_LIMIT_PER_MINUTE
        bucket = f"{client_ip}:{'auth' if is_auth else 'api'}"
        now = time.monotonic()

        timestamps = _request_log[bucket]
        while timestamps and now - timestamps[0] > 60.0:
            timestamps.popleft()
        if len(timestamps) >= limit:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={"detail": "Too many requests. Please slow down and try again."},
            )
        timestamps.append(now)
    return await call_next(request)


@app.exception_handler(Exception)
async def unhandled_exception_handler(_: Request, __: Exception):
    return JSONResponse(
        status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
        content={"detail": "An unexpected server error occurred. Please try again."},
    )


@app.get("/api/health", tags=["Health"])
def health_check():
    return {"status": "ok"}


# ==================== AUTH ROUTES ====================
@app.post("/api/auth/send-otp", response_model=MessageResponse, tags=["Auth"])
def send_otp(payload: SendOTPRequest, db: Session = Depends(get_db)):
    send_registration_otp(db, payload.name, payload.username, payload.email)
    return MessageResponse(message="Verification OTP sent to your email.")


@app.post("/api/auth/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED, tags=["Auth"])
def register(payload: RegisterRequest, db: Session = Depends(get_db)):
    user, token, expires_at = register_user(
        db,
        payload.name,
        payload.username,
        payload.email,
        payload.password,
        payload.otp,
    )
    return AuthResponse(access_token=token, expires_at=expires_at, user=UserResponse.model_validate(user))


@app.post("/api/auth/login", response_model=AuthResponse, tags=["Auth"])
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    user, token, expires_at = authenticate_user(db, payload.username, payload.password, payload.remember_me)
    return AuthResponse(access_token=token, expires_at=expires_at, user=UserResponse.model_validate(user))


@app.post("/api/auth/forgot-password", response_model=MessageResponse, tags=["Auth"])
def forgot_password(payload: ForgotPasswordRequest, db: Session = Depends(get_db)):
    request_password_reset(db, payload.email)
    return MessageResponse(message="If an account exists with this email, a password reset link has been sent.")


@app.post("/api/auth/reset-password", response_model=MessageResponse, tags=["Auth"])
def reset_password(payload: ResetPasswordRequest, db: Session = Depends(get_db)):
    reset_user_password(db, payload.token, payload.new_password)
    return MessageResponse(message="Password updated successfully. You can now sign in.")


@app.post("/api/auth/logout", response_model=MessageResponse, tags=["Auth"])
def logout(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if credentials and credentials.credentials:
        revoke_token(db, credentials.credentials)
    return MessageResponse(message="Logged out successfully.")


@app.get("/api/auth/me", response_model=UserResponse, tags=["Auth"])
def me(current_user: User = Depends(get_current_user)):
    return UserResponse.model_validate(current_user)


# ==================== VIDEO ROUTES ====================
@app.get("/api/videos/languages", response_model=list[str], tags=["Videos"])
def get_supported_languages():
    return SUPPORTED_LANGUAGES


def _status_payload(video: Video) -> VideoStatusResponse:
    elapsed, est = get_job_timing(video)
    return VideoStatusResponse(
        id=video.id,
        title=video.title,
        status=video.status,
        processing_stage=video.processing_stage,
        error_message=video.error_message,
        elapsed_seconds=elapsed,
        estimated_total_seconds=est,
    )


@app.post("/api/videos/youtube", response_model=VideoStatusResponse, status_code=status.HTTP_202_ACCEPTED, tags=["Videos"])
def submit_youtube_video(
    payload: YouTubeVideoRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    valid_url = validate_youtube_url(payload.url)
    video = create_video_job(db, current_user.id, "youtube", valid_url, payload.language)
    return _status_payload(video)


@app.post("/api/videos/upload", response_model=VideoStatusResponse, status_code=status.HTTP_202_ACCEPTED, tags=["Videos"])
async def upload_media_video(
    file: UploadFile = File(...),
    language: str = Form("English"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    original_name, stored_path = await save_uploaded_media(current_user.id, file)
    video = create_video_job(db, current_user.id, "upload", original_name, language, stored_path)
    return _status_payload(video)


@app.post("/api/videos/{video_id}/process", response_model=VideoStatusResponse, status_code=status.HTTP_202_ACCEPTED, tags=["Videos"])
def retry_processing(video_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    video = get_user_video_or_404(db, current_user.id, video_id)
    if video.status != "processing":
        video.status = "pending"
        video.processing_stage = "Queued for processing"
        video.error_message = None
        db.commit()
        schedule_video_processing(video.id)
    return _status_payload(video)


@app.get("/api/videos", response_model=list[VideoListItem], tags=["Videos"])
def list_user_videos(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    videos = db.query(Video).filter(Video.user_id == current_user.id).order_by(Video.created_at.desc()).all()
    return [VideoListItem.model_validate(v) for v in videos]


@app.get("/api/videos/{video_id}", response_model=VideoDetailResponse, tags=["Videos"])
def get_video_detail(video_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    video = get_user_video_or_404(db, current_user.id, video_id)
    base = VideoListItem.model_validate(video).model_dump()
    return VideoDetailResponse(
        **base,
        summary=video.summary,
        action_items=video.action_items,
        key_decisions=video.key_decisions,
        open_questions=video.open_questions,
        has_transcript=bool(video.transcript_path),
        suggested_questions=build_suggested_questions(video) if video.status == "completed" else [],
    )


@app.get("/api/videos/{video_id}/status", response_model=VideoStatusResponse, tags=["Videos"])
def get_video_status(video_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return _status_payload(get_user_video_or_404(db, current_user.id, video_id))


def _completed_field(video: Video, content: str | None, label: str) -> VideoFieldResponse:
    if video.status != "completed":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{label} is not ready yet.")
    return VideoFieldResponse(video_id=video.id, title=video.title, language=video.selected_language, content=content or "")


@app.get("/api/videos/{video_id}/summary", response_model=VideoFieldResponse, tags=["Videos"])
def get_video_summary(video_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    video = get_user_video_or_404(db, current_user.id, video_id)
    return _completed_field(video, video.summary, "Summary")


@app.get("/api/videos/{video_id}/transcript", response_model=VideoFieldResponse, tags=["Videos"])
def get_video_transcript(video_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    video = get_user_video_or_404(db, current_user.id, video_id)
    return _completed_field(video, read_transcript_file(video), "Transcript")


@app.get("/api/videos/{video_id}/transcript/english", response_model=VideoFieldResponse, tags=["Videos"])
def get_video_transcript_english(
    video_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    video = get_user_video_or_404(db, current_user.id, video_id)
    if video.status != "completed":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Transcript is not ready yet.")
    return VideoFieldResponse(
        video_id=video.id,
        title=video.title,
        language="English",
        content=get_english_transcript(video),
    )


@app.get("/api/videos/{video_id}/action-items", response_model=VideoFieldResponse, tags=["Videos"])
def get_video_action_items(video_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    video = get_user_video_or_404(db, current_user.id, video_id)
    return _completed_field(video, video.action_items, "Action items")


@app.get("/api/videos/{video_id}/key-decisions", response_model=VideoFieldResponse, tags=["Videos"])
def get_video_key_decisions(video_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    video = get_user_video_or_404(db, current_user.id, video_id)
    return _completed_field(video, video.key_decisions, "Key decisions")


@app.get("/api/videos/{video_id}/open-questions", response_model=VideoFieldResponse, tags=["Videos"])
def get_video_open_questions(video_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    video = get_user_video_or_404(db, current_user.id, video_id)
    return _completed_field(video, video.open_questions, "Open questions")


@app.delete("/api/videos/{video_id}", response_model=MessageResponse, tags=["Videos"])
def remove_video(video_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    delete_user_video(db, current_user.id, video_id)
    return MessageResponse(message="Video and associated data deleted successfully.")


# ==================== CHAT ROUTES ====================
@app.get("/api/chat/history", response_model=list[ChatHistoryItem], tags=["Chat"])
def list_all_chat_history(current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    rows = (
        db.query(ChatMessage, Video.title, Video.selected_language)
        .join(Video, ChatMessage.video_id == Video.id)
        .filter(ChatMessage.user_id == current_user.id)
        .order_by(ChatMessage.created_at.desc())
        .limit(100)
        .all()
    )
    return [
        ChatHistoryItem(
            id=msg.id,
            video_id=msg.video_id,
            question=msg.question,
            answer=msg.answer,
            created_at=msg.created_at,
            video_title=title,
            selected_language=language,
        )
        for msg, title, language in rows
    ]


@app.post("/api/chat/{video_id}", response_model=ChatMessageResponse, tags=["Chat"])
def chat_with_video(
    video_id: int,
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return ChatMessageResponse.model_validate(ask_video_question(db, current_user.id, video_id, payload.question))


@app.get("/api/chat/{video_id}/history", response_model=list[ChatMessageResponse], tags=["Chat"])
def get_video_chat_history(video_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_user_video_or_404(db, current_user.id, video_id)
    msgs = (
        db.query(ChatMessage)
        .filter(ChatMessage.video_id == video_id, ChatMessage.user_id == current_user.id)
        .order_by(ChatMessage.created_at.asc())
        .all()
    )
    return [ChatMessageResponse.model_validate(m) for m in msgs]


@app.delete("/api/chat/{video_id}/history", response_model=MessageResponse, tags=["Chat"])
def clear_video_chat_history(video_id: int, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    get_user_video_or_404(db, current_user.id, video_id)
    db.query(ChatMessage).filter(ChatMessage.video_id == video_id, ChatMessage.user_id == current_user.id).delete()
    db.commit()
    return MessageResponse(message="Conversation cleared.")


@app.post("/api/chat/messages/{message_id}/translate", response_model=TranslationResponse, tags=["Chat"])
def translate_message_to_english(
    message_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    msg, translated, cached = translate_chat_message(db, current_user.id, message_id)
    return TranslationResponse(
        message_id=msg.id,
        original_text=msg.answer,
        english_translation=translated,
        cached=cached,
    )


# ==================== FRONTEND STATIC FILES (NO NODE REQUIRED) ====================
FRONTEND_DIR = PROJECT_ROOT / "frontend"
if (FRONTEND_DIR / "css").is_dir():
    app.mount("/css", StaticFiles(directory=str(FRONTEND_DIR / "css")), name="css")
if (FRONTEND_DIR / "js").is_dir():
    app.mount("/js", StaticFiles(directory=str(FRONTEND_DIR / "js")), name="js")


@app.get("/", include_in_schema=False)
def serve_frontend():
    return FileResponse(str(FRONTEND_DIR / "index.html"))
