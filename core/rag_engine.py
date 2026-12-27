"""Retrieval-Augmented Generation (RAG) engine for multilingual video transcript Q&A."""

import os
import re
import time

from dotenv import load_dotenv
from langchain_core.documents import Document
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnableLambda, RunnablePassthrough
from langchain_groq import ChatGroq

from core.vector_store import (
    COLLECTION_NAME,
    build_vector_store,
    get_retriever,
    load_vector_store,
)

load_dotenv()

OVERVIEW_KEYWORDS = (
    "purpose", "main", "about", "summary", "summarize", "overview",
    "topic", "goal", "message", "takeaway", "key point", "core",
    "maqsad", "khulasa", "baare", "bare", "مقصد", "خلاصہ", "موضوع", "بارے",
)


def _require_non_empty_msg(msg):
    """Force fallback to the next Groq model if a reasoning model emits empty content."""
    if not getattr(msg, "content", "").strip():
        raise ValueError("LLM returned empty content")
    return msg


# Initialize the Groq LLM with instant fallback (max_retries=0 avoids 15-30s SDK sleeps on 429)
def get_llm():
    """Create a fast Groq LLM with automatic instant fallbacks across free-tier models."""
    models = dict.fromkeys([
        "qwen/qwen3.8-27b",
        os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
        "openai/gpt-oss-120b",
    ])
    guard = RunnableLambda(_require_non_empty_msg)
    llms = [
        ChatGroq(model=m, api_key=os.getenv("GROQ_API_KEY"), temperature=0.3, max_retries=0) | guard
        for m in models
    ]
    return llms[0].with_fallbacks(llms[1:])


# Join retrieved Document objects into one plain-text context string
def format_docs(docs):
    """Combine retrieved LangChain Document objects into a single context string."""
    return "\n\n".join([doc.page_content for doc in docs])


# Build a retrieval function that uses ChromaDB similarity search and includes intro context for overview queries
def _make_context_retriever(collection_name: str, k: int = 6):
    retriever = get_retriever(k=k, collection_name=collection_name)
    store = load_vector_store(collection_name=collection_name)

    def retrieve(question: str) -> list[Document]:
        docs = retriever.invoke(question)
        q_lower = question.lower()
        is_overview = len(question.split()) <= 6 or any(kw in q_lower for kw in OVERVIEW_KEYWORDS)

        if is_overview:
            # Ensure opening context chunk (chunk_index=0) is included for high-level purpose/overview queries
            has_intro = any(d.metadata.get("chunk_index") == 0 for d in docs)
            if not has_intro:
                intro = store.get(where={"chunk_index": 0}, limit=1)
                if intro and intro.get("documents"):
                    intro_doc = Document(
                        page_content=intro["documents"][0],
                        metadata=(intro.get("metadatas") or [{}])[0] or {"chunk_index": 0},
                    )
                    docs = [intro_doc] + docs

        # Deduplicate while preserving order
        seen = set()
        unique_docs: list[Document] = []
        for doc in docs:
            key = doc.metadata.get("chunk_index", doc.page_content[:80])
            if key not in seen:
                seen.add(key)
                unique_docs.append(doc)
        return unique_docs

    return RunnableLambda(retrieve)


# Build the shared multilingual grounded RAG prompt
def _build_rag_prompt(language: str) -> ChatPromptTemplate:
    target_language = (language or "English").strip() or "English"
    script_note = (
        " Use Urdu (Arabic/Nastaliq) script ONLY — never Devanagari/Hindi script and never Roman Urdu/Latin script, even if the user's question is in Roman Urdu."
        if target_language.lower() == "urdu"
        else ""
    )
    return ChatPromptTemplate.from_messages([
        (
            "system",
            f"""You are an expert multilingual video assistant. Answer the user's question
using ONLY the video transcript excerpts provided below.

Important instructions:
- The transcript excerpts may be in English, Urdu, Hindi, Roman Urdu, or mixed languages,
  and the user's question may be in a different language (English, Urdu, Roman Urdu, etc.).
- Understand cross-lingual meaning and synthesize the answer whenever relevant evidence exists
  in the transcript excerpts.
- Never say information is missing if relevant evidence exists anywhere in the provided context.
- Only if the information genuinely does not appear in the transcript excerpts, clearly say
  that it was not mentioned in the video transcript.
- Be concise, accurate, and grounded in the transcript.
- Write your entire answer strictly in {target_language}.{script_note}

Context from video transcript:
{{context}}""",
        ),
        ("human", "{question}"),
    ])


# Index the transcript into ChromaDB and build the full LCEL RAG chain
def build_rag_chain(
    transcript: str,
    collection_name: str = COLLECTION_NAME,
    language: str = "English",
):
    """Store transcript embeddings in ChromaDB and build the LCEL RAG chain."""
    build_vector_store(transcript, collection_name=collection_name)
    context_retriever = _make_context_retriever(collection_name=collection_name, k=6)
    llm = get_llm()
    prompt = _build_rag_prompt(language)

    # Full LCEL RAG pipeline
    rag_chain = (
        {
            "context": context_retriever | format_docs,
            "question": RunnablePassthrough(),
        }
        | prompt
        | llm
        | StrOutputParser()
    )

    return rag_chain


# Load the existing ChromaDB store and build the LCEL RAG chain for querying
def load_rag_chain(
    collection_name: str = COLLECTION_NAME,
    language: str = "English",
):
    """Build the LCEL RAG chain using the existing persisted ChromaDB vector store."""
    context_retriever = _make_context_retriever(collection_name=collection_name, k=6)
    llm = get_llm()
    prompt = _build_rag_prompt(language)

    rag_chain = (
        {
            "context": context_retriever | format_docs,
            "question": RunnablePassthrough(),
        }
        | prompt
        | llm
        | StrOutputParser()
    )

    return rag_chain


def _invoke_with_retry(chain, payload, max_attempts: int = 3, max_wait: float = 25.0):
    """Retry briefly when all fallback Groq models hit a transient 429 TPM window."""
    for attempt in range(max_attempts):
        try:
            return chain.invoke(payload)
        except Exception as exc:
            msg = str(exc)
            is_rate_limit = "429" in msg or "rate limit" in msg.lower()
            if not is_rate_limit or attempt == max_attempts - 1:
                raise
            match = re.search(r"try again in\s+(?:(\d+)m)?(\d+(?:\.\d+)?)s", msg, re.IGNORECASE)
            if match:
                wait_sec = min(max_wait, max(2.0, int(match.group(1) or 0) * 60.0 + float(match.group(2)) + 1.0))
            else:
                wait_sec = min(max_wait, 8.0 * (attempt + 1))
            time.sleep(wait_sec)


# Ask a question against the RAG chain and return the grounded answer
def ask_question(rag_chain, question: str) -> str:
    """Invoke the RAG chain with a user question and return the grounded answer."""
    return _invoke_with_retry(rag_chain, question)


# Check if text is already plain English (skips unnecessary translation API calls)
def _is_already_english(text: str, source_language: str | None = None) -> bool:
    if source_language and source_language.strip().lower() == "english":
        # Verify it doesn't contain Urdu/Arabic/Devanagari characters
        if not re.search(r"[\u0600-\u06FF\u0900-\u097F]", text):
            return True
    return False


# Translate an AI response or long transcript faithfully into English without summarizing
def translate_to_english(text: str, source_language: str | None = None) -> str:
    """Translate text into English, chunking safely for long transcripts and skipping if already English."""
    cleaned = (text or "").strip()
    if not cleaned:
        raise ValueError("Text to translate cannot be empty.")

    if _is_already_english(cleaned, source_language=source_language):
        return cleaned

    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            "You are a precise translator. Translate the given text accurately into clear, natural English. "
            "Preserve the exact original meaning, facts, numbers, and tone. "
            "Do NOT summarize, do NOT add new information, and do NOT omit details. "
            "Return ONLY the English translation, nothing else.",
        ),
        ("human", "{text}"),
    ])
    chain = prompt | get_llm() | StrOutputParser()

    # Chunk long texts (like full transcripts) so each call stays within Groq token limits
    if len(cleaned) <= 6000:
        return _invoke_with_retry(chain, {"text": cleaned}).strip()

    from langchain_text_splitters import RecursiveCharacterTextSplitter

    splitter = RecursiveCharacterTextSplitter(chunk_size=5500, chunk_overlap=0)
    parts = [_invoke_with_retry(chain, {"text": part}).strip() for part in splitter.split_text(cleaned)]
    return "\n\n".join(parts)
