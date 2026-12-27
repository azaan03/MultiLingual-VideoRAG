import sys
from dotenv import load_dotenv

load_dotenv()

from utils.audio_processor import process_input
from core.transcribe import transcribe_all_chunks
from core.summerize import generate_title, summarize
from core.extrect import (
    extract_action_items,
    extract_key_decisions,
    extract_questions,
)

# Default test settings (override via CLI: python test.py <url_or_file> [language])
DEFAULT_SOURCE = "https://www.youtube.com/watch?v=KuWj7_HO6i4"
DEFAULT_LANGUAGE = "English"
CHUNK_LENGTH_MIN = 10
TRANSLATE_TO_ENGLISH = False


def run_test(source: str, language: str = DEFAULT_LANGUAGE) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")

    print(f"=== 1. Processing Audio: {source} ===")
    chunks = process_input(source, chunk_length_min=CHUNK_LENGTH_MIN)

    print("\n=== 2. Transcribing Audio ===")
    transcript = transcribe_all_chunks(chunks, translate=TRANSLATE_TO_ENGLISH)
    print(f"\nTranscript ({len(transcript)} chars):\n{transcript[:500]}")
    if len(transcript) > 500:
        print("... [truncated]")

    print(f"\n=== 3. Generating Title & Summary ({language}) ===")
    title = generate_title(transcript, language=language)
    print(f"\nTitle:\n{title}")

    summary = summarize(transcript, language=language)
    print(f"\nSummary:\n{summary}")

    print("\n=== 4. Extracting Meeting Insights ===")
    print(f"\nAction Items:\n{extract_action_items(transcript)}")
    print(f"\nKey Decisions:\n{extract_key_decisions(transcript)}")
    print(f"\nOpen Questions:\n{extract_questions(transcript)}")

    print("\nAll pipeline steps completed successfully!")


if __name__ == "__main__":
    source = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SOURCE
    language = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_LANGUAGE
    run_test(source, language)
