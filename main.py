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
from core.rag_engine import ask_question, build_rag_chain, load_rag_chain
from core.vector_store import COLLECTION_NAME


# Run the full pipeline on a video URL or local file and return all results
def run_pipeline(
    source: str,
    language: str = "English",
    collection_name: str = COLLECTION_NAME,
) -> dict:
    chunks = process_input(source)
    transcript = transcribe_all_chunks(chunks)

    title = generate_title(transcript, language=language)
    summary = summarize(transcript, language=language)

    action_items = extract_action_items(transcript, language=language)
    key_decisions = extract_key_decisions(transcript, language=language)
    open_questions = extract_questions(transcript, language=language)

    rag_chain = build_rag_chain(
        transcript,
        collection_name=collection_name,
        language=language,
    )

    return {
        "title": title,
        "summary": summary,
        "action_items": action_items,
        "key_decisions": key_decisions,
        "open_questions": open_questions,
        "transcript": transcript,
        "rag_chain": rag_chain,
    }


# Ask a question about the processed video using the RAG chain
def query_video(
    question: str,
    rag_chain=None,
    collection_name: str = COLLECTION_NAME,
    language: str = "English",
) -> str:
    if rag_chain is None:
        rag_chain = load_rag_chain(collection_name=collection_name, language=language)
    return ask_question(rag_chain, question)


if __name__ == "__main__":
    source = input("Enter YouTube URL or local file path: ").strip()
    language = input("Summary language [English]: ").strip() or "English"

    result = run_pipeline(source, language=language)

    print("\nTitle:\n", result["title"])
    print("\nSummary:\n", result["summary"])
    print("\nAction Items:\n", result["action_items"])
    print("\nKey Decisions:\n", result["key_decisions"])
    print("\nOpen Questions:\n", result["open_questions"])

    while True:
        q = input("\nAsk a question (or 'exit'): ").strip()
        if q.lower() in {"exit", "quit", "q"}:
            break
        if q:
            print("\nAnswer:\n", query_video(q, rag_chain=result["rag_chain"]))
