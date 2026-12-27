"""Pydantic request and response schemas for Auth, Videos, and Chat APIs."""

from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# --- Auth Schemas ---
class SendOTPRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    username: str = Field(..., min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: EmailStr


class RegisterRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    username: str = Field(..., min_length=3, max_length=50, pattern=r"^[a-zA-Z0-9_.-]+$")
    email: EmailStr
    password: str = Field(..., min_length=8, max_length=72)
    otp: str = Field(..., min_length=6, max_length=6, pattern=r"^\d{6}$")


class LoginRequest(BaseModel):
    username: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=1, max_length=72)
    remember_me: bool = False


class ForgotPasswordRequest(BaseModel):
    email: EmailStr


class ResetPasswordRequest(BaseModel):
    token: str = Field(..., min_length=16, max_length=256)
    new_password: str = Field(..., min_length=8, max_length=72)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    username: str
    email: str
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserResponse


class MessageResponse(BaseModel):
    message: str


# --- Video Schemas ---
class YouTubeVideoRequest(BaseModel):
    url: str = Field(..., min_length=10, max_length=1024)
    language: str = Field(default="English", max_length=50)


class VideoListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    source_type: str
    source_reference: str
    selected_language: str
    status: str
    processing_stage: str
    error_message: str | None = None
    created_at: datetime


class VideoStatusResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    status: str
    processing_stage: str
    error_message: str | None = None
    elapsed_seconds: int = 0
    estimated_total_seconds: int = 180


class VideoDetailResponse(VideoListItem):
    summary: str | None = None
    action_items: str | None = None
    key_decisions: str | None = None
    open_questions: str | None = None
    has_transcript: bool = False
    suggested_questions: list[str] = []


class VideoFieldResponse(BaseModel):
    video_id: int
    title: str
    language: str
    content: str


# --- Chat Schemas ---
class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    video_id: int
    question: str
    answer: str
    created_at: datetime


class ChatHistoryItem(ChatMessageResponse):
    video_title: str | None = None
    selected_language: str | None = None


class TranslationResponse(BaseModel):
    message_id: int
    original_text: str
    english_translation: str
    cached: bool = False
