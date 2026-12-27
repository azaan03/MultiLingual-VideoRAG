"""Audio downloading, conversion to Whisper-ready WAV, and chunking utilities."""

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

# Download audio from a YouTube/video URL and extract it as a WAV file
def download_audio_from_url(url: str) -> str:
    """Download best available audio from a video URL as WAV using yt-dlp."""
    options = {
        "format": "bestaudio/best",
        "outtmpl": str(DOWNLOAD_DIR / "%(id)s.%(ext)s"),
        "noplaylist": True,
        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "wav",
            }
        ],
        "quiet": True,
    }

    if os.path.isdir(FFMPEG_PATH):
        options["ffmpeg_location"] = FFMPEG_PATH

    with yt_dlp.YoutubeDL(options) as ydl:
        info = ydl.extract_info(url, download=True)
        original_path = Path(ydl.prepare_filename(info))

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
