"""Audio downloading, conversion to Whisper-ready WAV, and chunking utilities."""

import base64
import os
from pathlib import Path

import yt_dlp

# ---------------------------------------
# 1. Configuration
# ---------------------------------------

BASE_DIR = Path(__file__).resolve().parent.parent
DOWNLOAD_DIR = BASE_DIR / "downloads"
DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)

FFMPEG_PATH = os.environ.get(
    "FFMPEG_PATH",
    r"C:\Users\I T world\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin"
)

if os.path.isdir(FFMPEG_PATH):
    os.environ["PATH"] = (
        FFMPEG_PATH + os.pathsep + os.environ.get("PATH", "")
    )

from pydub import AudioSegment

if os.path.isfile(os.path.join(FFMPEG_PATH, "ffmpeg.exe")):
    AudioSegment.converter = os.path.join(
        FFMPEG_PATH, "ffmpeg.exe"
    )

if os.path.isfile(os.path.join(FFMPEG_PATH, "ffprobe.exe")):
    AudioSegment.ffprobe = os.path.join(
        FFMPEG_PATH, "ffprobe.exe"
    )


# ---------------------------------------
# 2. Function 1: Download from URL
# ---------------------------------------

# Resolve optional YouTube cookies file from env (path or raw/base64 content)
def _resolve_cookies_file() -> str | None:
    cookies_file = os.environ.get("YTDLP_COOKIES_FILE", "").strip()
    if cookies_file and os.path.isfile(cookies_file):
        return cookies_file

    cookies_content = os.environ.get("YTDLP_COOKIES_CONTENT", "").strip()
    if not cookies_content:
        return None

    # Allow either raw Netscape cookies.txt text or a base64-encoded string
    if "# Netscape" not in cookies_content and "\t" not in cookies_content:
        try:
            decoded = base64.b64decode(cookies_content).decode("utf-8")
            if "\t" in decoded or "# Netscape" in decoded:
                cookies_content = decoded
        except Exception:
            pass

    target = DOWNLOAD_DIR / ".ytdlp_cookies.txt"
    target.write_text(cookies_content, encoding="utf-8")
    try:
        os.chmod(target, 0o600)
    except OSError:
        pass
    return str(target)


# Download audio from a YouTube/video URL and extract it as a WAV file
def download_audio_from_url(url: str) -> str:
    """Download best available audio from a video URL as WAV using yt-dlp."""
    base_options = {
        "format": "bestaudio/best",
        "outtmpl": str(DOWNLOAD_DIR / "%(id)s.%(ext)s"),
        "noplaylist": True,
        "retries": 3,
        "fragment_retries": 3,
        "socket_timeout": 30,
        "geo_bypass": True,
        "source_address": "0.0.0.0",
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "wav",
            }
        ],
        "quiet": True,
    }

    if os.path.isdir(FFMPEG_PATH):
        base_options["ffmpeg_location"] = FFMPEG_PATH

    cookies_file = _resolve_cookies_file()
    if cookies_file:
        base_options["cookiefile"] = cookies_file

    proxy = os.environ.get("YTDLP_PROXY", "").strip()
    if proxy:
        base_options["proxy"] = proxy

    # Try default client first (uses yt-dlp-ejs + Deno), then fallback YouTube clients
    # when cloud/datacenter IPs trigger "Failed to extract any player response"
    client_strategies: list[list[str] | None] = [
        None,
        ["android_vr", "tv"],
        ["mweb", "ios"],
        ["web_safari", "web"],
    ]

    info = None
    original_path = None
    last_error: Exception | None = None

    for clients in client_strategies:
        options = dict(base_options)
        if clients is not None:
            options["extractor_args"] = {"youtube": {"player_client": clients}}

        try:
            with yt_dlp.YoutubeDL(options) as ydl:
                info = ydl.extract_info(url, download=True)
                original_path = Path(ydl.prepare_filename(info))
            last_error = None
            break
        except Exception as exc:
            last_error = exc
            msg = str(exc).lower()
            retryable = any(
                marker in msg
                for marker in (
                    "failed to extract any player response",
                    "sign in to confirm",
                    "requested format is not available",
                    "http error 403",
                    "unable to extract",
                    "player response",
                )
            )
            if not retryable:
                raise

    if last_error is not None or original_path is None:
        err_text = str(last_error) if last_error else "Unknown yt-dlp error"
        if "player response" in err_text.lower() or "sign in to confirm" in err_text.lower():
            raise RuntimeError(
                "YouTube blocked audio extraction from this server IP "
                "(Failed to extract player response). On cloud hosts like Render, set "
                "YTDLP_COOKIES_CONTENT (or YTDLP_COOKIES_FILE) in environment variables, "
                "or upload the video/audio file directly."
            ) from last_error
        raise last_error or RuntimeError("Failed to download audio from URL.")

    output_path = original_path.with_suffix(".wav")

    if not output_path.is_file():
        raise FileNotFoundError(
            f"Downloaded audio not found: {output_path}"
        )

    return str(output_path)


# ---------------------------------------
# 3. Function 2: Convert Audio
# ---------------------------------------

# Convert a local audio/video file to Mono 16kHz WAV format for Whisper
def convert_to_wav(input_path: str) -> str:
    """Convert any local audio/video file to Mono 16kHz WAV for Whisper."""
    input_path = Path(input_path)

    if not input_path.is_file():
        raise FileNotFoundError(
            f"Input file not found: {input_path}"
        )

    audio = AudioSegment.from_file(str(input_path))

    # Whisper format: Mono, 16000 Hz
    audio = audio.set_channels(1)
    audio = audio.set_frame_rate(16000)

    output_path = input_path.with_name(
        input_path.stem + "_converted.wav"
    )

    audio.export(str(output_path), format="wav")

    return str(output_path)


# ---------------------------------------
# 4. Function 3: Split Audio into Chunks
# ---------------------------------------

# Split a WAV audio file into fixed-length chunks (in minutes)
def chunk_audio(
    wav_path: str,
    chunk_length_min: int = 10
) -> list[str]:
    """Split a WAV file into fixed-length chunks (in minutes)."""
    wav_path = Path(wav_path)

    if not wav_path.is_file():
        raise FileNotFoundError(wav_path)

    if chunk_length_min <= 0:
        raise ValueError("Chunk length must be greater than 0")

    audio = AudioSegment.from_wav(str(wav_path))

    chunk_ms = chunk_length_min * 60 * 1000

    chunks = []

    for i, start in enumerate(range(0, len(audio), chunk_ms)):

        chunk = audio[start:start + chunk_ms]

        chunk_path = wav_path.with_name(
            f"{wav_path.stem}_chunk_{i}.wav"
        )

        chunk.export(str(chunk_path), format="wav")

        chunks.append(str(chunk_path))

    return chunks


# ---------------------------------------
# 5. Combined Function for Whisper
# ---------------------------------------

# Process a URL or local media file into Whisper-ready audio chunks
def process_input(
    source: str,
    chunk_length_min: int = 10
) -> list[str]:
    """Accept a URL or local file path, convert to 16kHz WAV, and split into chunks."""
    source = source.strip()

    if not source:
        raise ValueError("Please provide a URL or file path.")

    # Step 1: Detect input type
    if source.startswith(("http://", "https://")):

        print("URL detected. Downloading audio...")

        input_path = download_audio_from_url(source)

    else:

        print("Local file detected.")

        input_path = source

        if not os.path.isfile(input_path):
            raise FileNotFoundError(
                f"File not found: {input_path}"
            )

    # Step 2: Convert to Whisper format
    print("Converting audio to Mono 16kHz WAV...")

    converted_path = convert_to_wav(input_path)

    # Step 3: Split into chunks
    print("Splitting audio into chunks...")
    chunks = chunk_audio(converted_path, chunk_length_min=chunk_length_min)
    print(f"Audio ready: {len(chunks)} chunk(s) created.")

    # Final output for Whisper
    return chunks
