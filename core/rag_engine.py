"""Retrieval-Augmented Generation (RAG) engine for video transcript Q&A."""

import os

from dotenv import load_dotenv
from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate
from langchain_core.runnables import RunnablePassthrough
from langchain_groq import ChatGroq

from core.vector_store import build_vector_store, get_retriever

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
        ChatGroq(model=m, api_key=os.getenv("GROQ_API_KEY"), temperature=0.3, max_retries=1)
        for m in models
    ]
    return llms[0].with_fallbacks(llms[1:])


# Join retrieved Document objects into one plain-text context string
def format_docs(docs):
    """Combine retrieved LangChain Document objects into a single context string."""
    return "\n\n".join([doc.page_content for doc in docs])


# Index the transcript into ChromaDB and build the full LCEL RAG chain
def build_rag_chain(transcript: str):
    """Store transcript embeddings in ChromaDB and build the LCEL RAG chain."""
    build_vector_store(transcript)
    retriever = get_retriever(k=4)
    llm = get_llm()

    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            """You are an expert meeting assistant. Answer the user's question 
based ONLY on the meeting transcript context provided below.

If the answer is not found in the context, say: 
"I could not find this information in the meeting transcript."

Always be concise and precise. If quoting someone, mention it clearly.

Context from meeting transcript:
{context}""",
        ),
        ("human", "{question}"),
    ])

    # Full LCEL RAG pipeline
    rag_chain = (
        {
            "context": retriever | format_docs,
            "question": RunnablePassthrough(),
        }
        | prompt
        | llm
        | StrOutputParser()
    )

    return rag_chain


# Load the existing ChromaDB store and build the LCEL RAG chain for querying
def load_rag_chain():
    """Build the LCEL RAG chain using the existing persisted ChromaDB vector store."""
    retriever = get_retriever(k=4)
    llm = get_llm()

    prompt = ChatPromptTemplate.from_messages([
        (
            "system",
            """You are an expert meeting assistant. Answer the user's question 
based ONLY on the meeting transcript context provided below.

If the answer is not found in the context, say: 
"I could not find this information in the meeting transcript."

Always be concise and precise. If quoting someone, mention it clearly.

Context from meeting transcript:
{context}""",
        ),
        ("human", "{question}"),
    ])

    rag_chain = (
        {
            "context": retriever | format_docs,
            "question": RunnablePassthrough(),
        }
        | prompt
        | llm
        | StrOutputParser()
    )

    return rag_chain


# Ask a question against the RAG chain and return the grounded answer
def ask_question(rag_chain, question: str) -> str:
    """Invoke the RAG chain with a user question and return the grounded answer."""
    return rag_chain.invoke(question)