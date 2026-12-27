"""Extract action items, key decisions, and open questions from transcripts using Groq LLMs."""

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

MAX_SINGLE_PASS_TOKENS = 3600
TARGET_CHUNK_TOKENS = 3200
EXTRACT_CHUNK_OVERLAP = 200


def _estimate_tokens(text: str) -> int:
    """Estimate token count conservatively (ASCII ~4 chars/tok, non-ASCII ~1.5 chars/tok)."""
    if not text:
        return 0
    ascii_chars = sum(1 for ch in text if ord(ch) < 128)
    non_ascii_chars = len(text) - ascii_chars
    return int(ascii_chars / 4.0 + non_ascii_chars / 1.5) + 1


def _safe_chunk_chars(text: str, target_tokens: int = TARGET_CHUNK_TOKENS) -> int:
    """Compute a character chunk size that stays safely below Groq's 8,000 TPM limit."""
    est = max(1, _estimate_tokens(text))
    chars_per_token = len(text) / est
    return max(3000, min(14000, int(target_tokens * chars_per_token)))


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
        ChatGroq(model=m, api_key=os.getenv("GROQ_API_KEY"), temperature=0.2, max_retries=0) | guard
        for m in models
    ]
    return llms[0].with_fallbacks(llms[1:])


# Build a reusable LangChain prompt -> LLM -> string output chain
def build_chain(system_prompt: str):
    """Build a prompt -> LLM -> string output chain for extraction tasks."""
    llm = get_llm()

    prompt = ChatPromptTemplate.from_messages([
        ("system", system_prompt),
        ("human", "{text}")
    ])

    chain = prompt | llm | StrOutputParser()

    return chain


# Safely run an extraction chain on arbitrarily long transcripts within Groq TPM limits
def _invoke_with_chunking(chain, transcript: str, merge_system_prompt: str) -> str:
    """Invoke directly when within token budget, or map-reduce in safe chunks for long transcripts."""
    text = (transcript or "").strip()
    if _estimate_tokens(text) <= MAX_SINGLE_PASS_TOKENS:
        return _invoke_with_retry(chain, {"text": text})

    chunk_chars = _safe_chunk_chars(text, TARGET_CHUNK_TOKENS)
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_chars,
        chunk_overlap=EXTRACT_CHUNK_OVERLAP,
    )
    chunks = splitter.split_text(text)
    partials = [_invoke_with_retry(chain, {"text": chunk}) for chunk in chunks]
    combined = "\n\n".join(partials)

    merge_chain = build_chain(merge_system_prompt)
    for _ in range(3):
        if _estimate_tokens(combined) <= MAX_SINGLE_PASS_TOKENS:
            break
        merge_splitter = RecursiveCharacterTextSplitter(
            chunk_size=_safe_chunk_chars(combined, TARGET_CHUNK_TOKENS),
            chunk_overlap=EXTRACT_CHUNK_OVERLAP,
        )
        reduced = [
            _invoke_with_retry(merge_chain, {"text": part})
            for part in merge_splitter.split_text(combined)
        ]
        next_combined = "\n\n".join(reduced)
        if len(next_combined) >= len(combined):
            combined = next_combined[:_safe_chunk_chars(next_combined, MAX_SINGLE_PASS_TOKENS)]
            break
        combined = next_combined

    if _estimate_tokens(combined) > MAX_SINGLE_PASS_TOKENS:
        combined = combined[:_safe_chunk_chars(combined, MAX_SINGLE_PASS_TOKENS)]
    return _invoke_with_retry(merge_chain, {"text": combined})


# Extract action items (task, owner, and deadline) from the transcript
def extract_action_items(transcript: str, language: str = "English") -> str:
    """Extract tasks, owners, and deadlines from the transcript."""
    target_language = (language or "English").strip() or "English"
    system_prompt = (
        "You are an expert meeting analyst. From the meeting transcript, "
        "extract all action items. For each provide:\n"
        "- Task description\n"
        "- Owner (who is responsible)\n"
        "- Deadline (if mentioned, else write 'Not specified')\n\n"
        "Format as a numbered list. If none found say 'No action items found.'\n"
        f"Write the entire response strictly in {target_language}."
    )
    chain = build_chain(system_prompt)
    merge_prompt = (
        "You are an expert meeting analyst. Combine and deduplicate these partial lists of "
        "action items into one clean numbered list (each with Task description, Owner, and Deadline). "
        "Ignore any chunk stating none were found if other chunks have items; if none exist at all, "
        "say 'No action items found.'\n"
        f"Write the entire response strictly in {target_language}."
    )
    return _invoke_with_chunking(chain, transcript, merge_prompt)


# Extract all key decisions made in the transcript
def extract_key_decisions(transcript: str, language: str = "English") -> str:
    """Extract key decisions made during the meeting or video."""
    target_language = (language or "English").strip() or "English"
    system_prompt = (
        "You are an expert meeting analyst. From the meeting transcript, "
        "extract all key decisions made. Format as a numbered list. "
        "If none found say 'No key decisions found.'\n"
        f"Write the entire response strictly in {target_language}."
    )
    chain = build_chain(system_prompt)
    merge_prompt = (
        "You are an expert meeting analyst. Combine and deduplicate these partial lists of "
        "key decisions into one clean numbered list. Ignore any chunk stating none were found "
        "if other chunks have decisions; if none exist at all, say 'No key decisions found.'\n"
        f"Write the entire response strictly in {target_language}."
    )
    return _invoke_with_chunking(chain, transcript, merge_prompt)


# Extract unresolved questions and follow-up topics from the transcript
def extract_questions(transcript: str, language: str = "English") -> str:
    """Extract unresolved questions and follow-up topics from the transcript."""
    target_language = (language or "English").strip() or "English"
    system_prompt = (
        "From the meeting transcript, extract all unresolved questions "
        "or topics needing follow-up. Format as a numbered list. "
        "If none found say 'No open questions found.'\n"
        f"Write the entire response strictly in {target_language}."
    )
    chain = build_chain(system_prompt)
    merge_prompt = (
        "Combine and deduplicate these partial lists of unresolved questions and follow-up topics "
        "into one clean numbered list. Ignore any chunk stating none were found if other chunks "
        "have questions; if none exist at all, say 'No open questions found.'\n"
        f"Write the entire response strictly in {target_language}."
    )
    return _invoke_with_chunking(chain, transcript, merge_prompt)