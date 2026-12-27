"""Extract action items, key decisions, and open questions from transcripts using Groq LLMs."""

import os

from dotenv import load_dotenv
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_groq import ChatGroq

load_dotenv()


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


# Extract action items (task, owner, and deadline) from the transcript
def extract_action_items(transcript: str, language: str = "English") -> str:
    """Extract tasks, owners, and deadlines from the transcript."""
    target_language = (language or "English").strip() or "English"
    chain = build_chain(
        "You are an expert meeting analyst. From the meeting transcript, "
        "extract all action items. For each provide:\n"
        "- Task description\n"
        "- Owner (who is responsible)\n"
        "- Deadline (if mentioned, else write 'Not specified')\n\n"
        "Format as a numbered list. If none found say 'No action items found.'\n"
        f"Write the entire response strictly in {target_language}."
    )

    return chain.invoke({"text": transcript})


# Extract all key decisions made in the transcript
def extract_key_decisions(transcript: str, language: str = "English") -> str:
    """Extract key decisions made during the meeting or video."""
    target_language = (language or "English").strip() or "English"
    chain = build_chain(
        "You are an expert meeting analyst. From the meeting transcript, "
        "extract all key decisions made. Format as a numbered list. "
        "If none found say 'No key decisions found.'\n"
        f"Write the entire response strictly in {target_language}."
    )

    return chain.invoke({"text": transcript})


# Extract unresolved questions and follow-up topics from the transcript
def extract_questions(transcript: str, language: str = "English") -> str:
    """Extract unresolved questions and follow-up topics from the transcript."""
    target_language = (language or "English").strip() or "English"
    chain = build_chain(
        "From the meeting transcript, extract all unresolved questions "
        "or topics needing follow-up. Format as a numbered list. "
        "If none found say 'No open questions found.'\n"
        f"Write the entire response strictly in {target_language}."
    )

    return chain.invoke({"text": transcript})