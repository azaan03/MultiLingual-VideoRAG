"""End-to-end interactive test runner for the Multilingual Video RAG pipeline."""

import os
import sys
from dotenv import load_dotenv

load_dotenv()

from utils.audio_processor import process_input
from core.transcribe import transcribe_all_chunks
from core.summerize import SUPPORTED_LANGUAGES, generate_title, summarize
from core.extrect import (
    extract_action_items,
    extract_key_decisions,
    extract_questions,
)
from core.rag_engine import ask_question, build_rag_chain, load_rag_chain

DEFAULT_LANGUAGE = "English"
CHUNK_LENGTH_MIN = 10
TRANSLATE_TO_ENGLISH = False


# Configure UTF-8 console output so multilingual text displays cleanly on Windows
def configure_console() -> None:
    """Ensure UTF-8 output on Windows consoles for multilingual text."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")


# Ask the user for a YouTube URL, local media file path, or 'load' for existing ChromaDB
def prompt_source() -> str:
    """Prompt the user for a YouTube URL, local media file path, or 'load'."""
    print("Enter a YouTube URL or local audio/video file path.")
    print("Or type 'load' to query the existing ChromaDB vector store directly.")
    while True:
        source = input("\nVideo source (or 'load'): ").strip().strip('"').strip("'")
        if not source:
            print("Input cannot be empty. Please try again.")
            continue
        if source.lower() == "load":
            return "load"
        if source.startswith(("http://", "https://")):
            return source
        if os.path.isfile(source):
            return source
        print(f"File not found: {source}. Please enter a valid URL or file path.")


# Ask the user which language to generate the title and summary in
def prompt_language() -> str:
    """Prompt the user for a summary language, defaulting to English."""
    print(f"\nSupported languages: {', '.join(SUPPORTED_LANGUAGES)}")
    choice = input(f"Summary language [{DEFAULT_LANGUAGE}]: ").strip()
    return choice or DEFAULT_LANGUAGE


# Run an interactive Q&A loop so the user can ask multiple questions about the video
def run_qa_loop(rag_chain) -> None:
    """Interactively ask multiple questions against the built/loaded RAG chain."""
    print("\n=== 6. Interactive RAG Q&A ===")
    print("Ask questions about the video (type 'exit' or 'quit' to stop).\n")

    while True:
        try:
            question = input("Question: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nExiting Q&A.")
            break

        if not question:
            print("Please enter a question, or type 'exit' to quit.")
            continue

        if question.lower() in {"exit", "quit", "q"}:
            print("Ending Q&A session.")
            break

        try:
            answer = ask_question(rag_chain, question)
            print(f"\nAnswer:\n{answer}\n")
        except Exception as exc:
            print(f"\nError answering question: {exc}\n")


# Execute the full pipeline: audio -> transcription -> summary -> extraction -> RAG Q&A
def run_end_to_end(source: str, language: str = DEFAULT_LANGUAGE) -> None:
    """Run the full video processing, transcription, summarization, extraction, and RAG workflow."""
    print(f"\n=== 1. Processing Media: {source} ===")
    chunks = process_input(source, chunk_length_min=CHUNK_LENGTH_MIN)

    print("\n=== 2. Transcribing Audio ===")
    transcript = transcribe_all_chunks(chunks, translate=TRANSLATE_TO_ENGLISH)
    if not transcript or not transcript.strip():
        raise ValueError("Transcription returned empty text. Cannot continue pipeline.")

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

    print("\n=== 5. Storing Embeddings in ChromaDB & Building RAG Chain ===")
    rag_chain = build_rag_chain(transcript)
    print("Vector store populated and RAG chain ready.")

    run_qa_loop(rag_chain)


# Main CLI/interactive entry point with graceful error handling
def main() -> None:
    configure_console()

    if not os.getenv("GROQ_API_KEY"):
        print("Warning: GROQ_API_KEY is not set in .env or environment variables.")

    try:
        if len(sys.argv) > 1:
            source = sys.argv[1].strip()
            language = sys.argv[2].strip() if len(sys.argv) > 2 else DEFAULT_LANGUAGE
        else:
            source = prompt_source()
            language = DEFAULT_LANGUAGE if source.lower() == "load" else prompt_language()

        if source.lower() == "load":
            print("\n=== Loading Existing ChromaDB RAG Chain ===")
            rag_chain = load_rag_chain()
            print("RAG chain loaded from ChromaDB.")
            run_qa_loop(rag_chain)
        else:
            if not source.startswith(("http://", "https://")) and not os.path.isfile(source):
                raise FileNotFoundError(f"Local file not found: {source}")
            run_end_to_end(source, language=language)

        print("\nEnd-to-end test completed.")
    except KeyboardInterrupt:
        print("\nInterrupted by user.")
    except (FileNotFoundError, ValueError) as exc:
        print(f"\nInput error: {exc}")
        sys.exit(1)
    except Exception as exc:
        print(f"\nPipeline error: {exc}")
        sys.exit(1)


if __name__ == "__main__":
    main()
