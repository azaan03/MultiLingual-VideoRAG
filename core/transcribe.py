
import whisper
import os

WHISPER_MODEL = os.getenv("WHISPER_MODEL", "base")

_model = None


def model_load():
    global _model

    if _model is None:
        _model = whisper.load_model(WHISPER_MODEL)

    return _model


def transcribe_chunk(chunk_path: str, translate: bool = False) -> str:

    model = model_load()

    task = "translate" if translate else "transcribe"

    result = model.transcribe(
        chunk_path,
        task=task,
        fp16=False
    )

    return result["text"]


def transcribe_all_chunks(
    chunk_paths: list[str],
    translate: bool = False
) -> str:

    transcriptions = ""

    for i, chunk in enumerate(chunk_paths):

        print(f"Transcribing chunk {i+1}/{len(chunk_paths)}: {chunk}")

        transcription = transcribe_chunk(chunk, translate)

        transcriptions += transcription + " "

    return transcriptions.strip()
