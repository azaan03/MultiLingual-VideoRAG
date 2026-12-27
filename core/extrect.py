"""Extract action items, key decisions, and open questions from transcripts using Groq LLMs."""

import os

from dotenv import load_dotenv
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq
from langchain_text_splitters import RecursiveCharacterTextSplitter

load_dotenv()

MAX_SINGLE_PASS_CHARS = 6000
EXTRACT_CHUNK_SIZE = 5000
EXTRACT_CHUNK_OVERLAP = 200


# Initialize the Groq LLM with automatic fallbacks if a model hits rate limits
def get_llm():
    """Create a Groq LLM with automatic fallbacks across free-tier models."""
    models = dict.fromkeys([
        os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-120b",
    ])
    llms = [
        ChatGroq(model=m, api_key=os.getenv("GROQ_API_KEY"), temperature=0.2, max_retries=1)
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
    """Invoke directly for short transcripts, or map-reduce in safe chunks for long ones."""
    text = (transcript or "").strip()
    if len(text) <= MAX_SINGLE_PASS_CHARS:
        return chain.invoke({"text": text})

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=EXTRACT_CHUNK_SIZE,
        chunk_overlap=EXTRACT_CHUNK_OVERLAP,
    )
    chunks = splitter.split_text(text)
    partials = [chain.invoke({"text": chunk}) for chunk in chunks]
    combined = "\n\n".join(partials)

    merge_chain = build_chain(merge_system_prompt)
    for _ in range(3):
        if len(combined) <= MAX_SINGLE_PASS_CHARS:
            break
        reduced = [
            merge_chain.invoke({"text": part})
            for part in splitter.split_text(combined)
        ]
        next_combined = "\n\n".join(reduced)
        if len(next_combined) >= len(combined):
            combined = next_combined[:MAX_SINGLE_PASS_CHARS]
            break
        combined = next_combined

    return merge_chain.invoke({"text": combined[:MAX_SINGLE_PASS_CHARS]})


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