"""Multilingual transcript summarization and title generation using Groq LLMs."""

import os
import re
import time

from dotenv import load_dotenv
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda
from langchain_groq import ChatGroq
from langchain_text_splitters import RecursiveCharacterTextSplitter

load_dotenv()

SUPPORTED_LANGUAGES = [
    "English",
    "Urdu",
    "Hindi",
    "Roman Urdu",
    "Arabic",
    "Spanish",
    "French",
    "German",
]


def _require_non_empty_msg(msg):
    """Force fallback to the next Groq model if a reasoning model emits empty content."""
    if not getattr(msg, "content", "").strip():
        raise ValueError("LLM returned empty content")
    return msg


def _parse_retry_wait(err_msg: str, default_wait: float) -> float:
    """Extract Groq's suggested wait time from a 429 error message (e.g. 'try again in 14.2s')."""
    match = re.search(r"try again in\s+(?:(\d+)m)?(\d+(?:\.\d+)?)s", err_msg, re.IGNORECASE)
    if match:
        minutes = int(match.group(1) or 0)
        seconds = float(match.group(2))
        return min(65.0, max(2.0, minutes * 60.0 + seconds + 1.5))
    return min(65.0, default_wait)


def _invoke_with_retry(chain, payload, max_attempts: int = 4):
    """Retry cleanly when all fallback Groq models temporarily hit per-minute TPM limits."""
    for attempt in range(max_attempts):
        try:
            return chain.invoke(payload)
        except Exception as exc:
            msg = str(exc)
            is_rate_limit = "429" in msg or "rate limit" in msg.lower()
            if not is_rate_limit or attempt == max_attempts - 1:
                raise
            wait_sec = _parse_retry_wait(msg, default_wait=12.0 * (attempt + 1))
            print(f"[Groq TPM] Rate limit across models; waiting {wait_sec:.1f}s before retry {attempt + 1}/{max_attempts - 1}...")
            time.sleep(wait_sec)


# Initialize the Groq LLM with automatic fallbacks if a model hits rate limits
def get_llm():
    """Create a Groq LLM with automatic instant fallbacks across free-tier models."""
    models = dict.fromkeys([
        os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-120b",
    ])
    guard = RunnableLambda(_require_non_empty_msg)
    llms = [
        ChatGroq(model=m, api_key=os.getenv("GROQ_API_KEY"), temperature=0.3, max_retries=0) | guard
        for m in models
    ]
    return llms[0].with_fallbacks(llms[1:])


# Split a long transcript into smaller overlapping text chunks
def split_transcript(transcript: str) -> list:
    """Split a long transcript into overlapping chunks for map-reduce summarization."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=3000,
        chunk_overlap=200
    )

    return splitter.split_text(transcript)


# Summarize the full transcript into bullet points in the chosen language
def summarize(transcript: str, language: str = "English") -> str:
    """Summarize a transcript into bullet points in the requested target language."""
    if not transcript or not transcript.strip():
        raise ValueError("Transcript cannot be empty.")

    target_language = (language or "English").strip() or "English"
    llm = get_llm()

    # Map step: summarize each chunk individually
    map_prompt = ChatPromptTemplate.from_messages([
        ("system", "Summarize this portion of a meeting transcript concisely."),
        ("human", "{text}")
    ])

    map_chain = map_prompt | llm | StrOutputParser()

    chunks = split_transcript(transcript)

    chunk_summaries = [
        _invoke_with_retry(map_chain, {"text": chunk})
        for chunk in chunks
    ]

    combined = "\n\n".join(chunk_summaries)

    # Guard against very long videos whose combined partial summaries exceed Groq TPM limits
    for _ in range(3):
        if len(combined) <= 6000:
            break
        reduced_chunks = split_transcript(combined)
        next_combined = "\n\n".join(
            _invoke_with_retry(map_chain, {"text": part})
            for part in reduced_chunks
        )
        if len(next_combined) >= len(combined):
            combined = next_combined[:6000]
            break
        combined = next_combined

    # Reduce step: combine partial summaries in the target language
    combined_prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            "You are an expert multilingual meeting summarizer. Combine these partial summaries "
            "into one final professional meeting summary in bullet points. "
            "Write the entire summary strictly in {language}."
        ),
        ("human", "{text}")
    ])

    combined_chain = combined_prompt | llm | StrOutputParser()

    return _invoke_with_retry(combined_chain, {"text": combined[:6000], "language": target_language})


# Generate a short professional title (max 8 words) in the chosen language
def generate_title(transcript: str, language: str = "English") -> str:
    """Generate a concise title (max 8 words) in the requested target language."""
    if not transcript or not transcript.strip():
        raise ValueError("Transcript cannot be empty.")

    target_language = (language or "English").strip() or "English"
    llm = get_llm()

    title_prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            "Based on the meeting transcript, generate a short professional meeting title "
            "(max 8 words) in {language}. Only return the title, nothing else."
        ),
        ("human", "{text}")
    ])

    title_chain = title_prompt | llm | StrOutputParser()

    return _invoke_with_retry(title_chain, {"text": transcript[:2000], "language": target_language})