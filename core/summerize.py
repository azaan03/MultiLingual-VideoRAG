"""Multilingual transcript summarization and title generation using Groq LLMs."""

import os

from dotenv import load_dotenv
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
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


# Initialize the Groq LLM with automatic fallbacks if a model hits rate limits
def get_llm():
    """Create a Groq LLM with automatic fallbacks across free-tier models."""
    models = dict.fromkeys([
        os.getenv("GROQ_MODEL", "openai/gpt-oss-20b"),
        "qwen/qwen3.8-27b",
        "openai/gpt-oss-120b",
    ])
    llms = [
        ChatGroq(model=m, api_key=os.getenv("GROQ_API_KEY"), temperature=0.3, max_retries=1)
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
        map_chain.invoke({"text": chunk})
        for chunk in chunks
    ]

    combined = "\n\n".join(chunk_summaries)

    # Guard against very long videos whose combined partial summaries exceed Groq TPM limits
    for _ in range(3):
        if len(combined) <= 6000:
            break
        reduced_chunks = split_transcript(combined)
        next_combined = "\n\n".join(
            map_chain.invoke({"text": part})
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

    return combined_chain.invoke({"text": combined[:6000], "language": target_language})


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

    return title_chain.invoke({"text": transcript[:2000], "language": target_language})