import os

import yt_dlp

from pydub import AudioSegment

FFMPEG_PATH = r"C:\Users\I T world\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg.Essentials_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.0.1-essentials_build\bin"

AudioSegment.converter = os.path.join(FFMPEG_PATH, "ffmpeg.exe")

AudioSegment.ffprobe = os.path.join(FFMPEG_PATH, "ffprobe.exe")

DOWNLOAD_DIR = 'downloades'

os.makedirs(DOWNLOAD_DIR, exist_ok=True)


def download_youtube_audio(url: str) -> str:

    output_path = os.path.join(
        DOWNLOAD_DIR,
        "%(title)s.%(ext)s"
    )

    ydl_opts = {
        "format": "bestaudio/best",

        "outtmpl": output_path,

        "ffmpeg_location": FFMPEG_PATH,

        "postprocessors": [
            {
                "key": "FFmpegExtractAudio",
                "preferredcodec": "wav",
                "preferredquality": "192",
            }
        ],

        "quiet": True,
    }

    with yt_dlp.YoutubeDL(ydl_opts) as ydl:

        info = ydl.extract_info(
            url,
            download=True
        )

        filename = (
            ydl.prepare_filename(info)
            .replace(".webm", ".wav")
            .replace(".m4a", ".wav")
        )

    return filename


data = download_youtube_audio(
    "https://www.youtube.com/watch?v=bZxAKA69xqg"
)


def convert_to_wav(input_path: str) -> str:

    """Convert any audio/video file to WAV format using pydub."""

    output_path = (
        os.path.splitext(input_path)[0]
        + "_converted.wav"
    )

    audio = AudioSegment.from_file(input_path)

    audio = audio.set_channels(1).set_frame_rate(16000)  # 16kHz

    audio.export(
        output_path,
        format="wav"
    )

    return output_path


data_final = convert_to_wav(data)


def chunk_audio(
    wav_path: str,
    chunk_length_ms: int = 10
) -> list:

    """Chunk a WAV audio file into smaller segments."""

    audio = AudioSegment.from_wav(wav_path)

    chunk_ms = chunk_length_ms * 60 * 1000

    chunks = []

    for i, start in enumerate(
        range(0, len(audio), chunk_ms)
    ):

        chunk = audio[start:start + chunk_ms]

        chunk_path = f"{wav_path}_chunk_{i}.wav"

        chunk.export(
            chunk_path,
            format="wav"
        )

        chunks.append(chunk_path)

    return chunks


print(chunk_audio(data_final))