from dotenv import load_dotenv
from langchain_groq import ChatGroq
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.output_parsers import StrOutputParser
from langchain_text_splitters import RecursiveCharacterTextSplitter

import os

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


def get_llm():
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


def split_transcript(transcript: str) -> list:
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=3000,
        chunk_overlap=200
    )

    return splitter.split_text(transcript)


def summarize(transcript: str, language: str = "English") -> str:
    if not transcript or not transcript.strip():
        raise ValueError("Transcript cannot be empty.")

    target_language = (language or "English").strip() or "English"
    llm = get_llm()

    # Map Prompt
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

    # Combined Prompt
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

    return combined_chain.invoke({"text": combined, "language": target_language})


def generate_title(transcript: str, language: str = "English") -> str:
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