"""Audio transcription utilities powered by OpenAI Whisper."""

import os

from dotenv import load_dotenv
from groq import Groq
import whisper

load_dotenv()

WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")
GROQ_WHISPER_MODEL = os.getenv("GROQ_WHISPER_MODEL", "whisper-large-v3-turbo")

# Cached Whisper model instance to avoid reloading on every chunk
_model = None


# Load and cache the Whisper model so it is only initialized once
def model_load():
    """Load and cache the configured Whisper model."""
    global _model

    if _model is None:
        _model = whisper.load_model(WHISPER_MODEL)

    return _model


# Transcribe a single audio chunk (or translate it into English)
def transcribe_chunk(chunk_path: str, translate: bool = False) -> str:
    """Transcribe (or translate to English) a single audio chunk using Groq Whisper with local fallback."""
    api_key = os.getenv("GROQ_API_KEY")
    if api_key and os.path.getsize(chunk_path) <= 24 * 1024 * 1024:
        try:
            client = Groq(api_key=api_key)
            with open(chunk_path, "rb") as audio_file:
                if translate:
                    resp = client.audio.translations.create(file=audio_file, model="whisper-large-v3")
                else:
                    resp = client.audio.transcriptions.create(file=audio_file, model=GROQ_WHISPER_MODEL)
            return resp.text
        except Exception as exc:
            print(f"Groq Whisper failed ({exc}); falling back to local Whisper...")

    model = model_load()

    task = "translate" if translate else "transcribe"

    result = model.transcribe(
        chunk_path,
        task=task,
        fp16=False
    )

    return result["text"]


# Transcribe every audio chunk in order and join the text into one full transcript
def transcribe_all_chunks(
    chunk_paths: list[str],
    translate: bool = False
) -> str:
    """Transcribe a list of audio chunks in order and combine them into one transcript."""
    transcriptions = ""

    for i, chunk in enumerate(chunk_paths):

        print(f"Transcribing chunk {i+1}/{len(chunk_paths)}: {chunk}")

        transcription = transcribe_chunk(chunk, translate)

        transcriptions += transcription + " "

    return transcriptions.strip()
