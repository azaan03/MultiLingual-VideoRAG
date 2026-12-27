"""Persistent ChromaDB vector store and multilingual Hugging Face embeddings."""

from pathlib import Path

import chromadb
import torch
from langchain_chroma import Chroma
from langchain_core.documents import Document
from langchain_huggingface import HuggingFaceEmbeddings
from langchain_text_splitters import RecursiveCharacterTextSplitter

# Persistent ChromaDB directory and embedding configuration
BASE_DIR = Path(__file__).resolve().parent.parent
VECTOR_DB_DIR = BASE_DIR / "chroma_db"
VECTOR_DB_DIR.mkdir(parents=True, exist_ok=True)

COLLECTION_NAME = "video_transcripts"
EMBEDDING_MODEL = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
DEVICE = "cuda" if torch.cuda.is_available() else "cpu"


_embeddings = None


# Load and cache the free multilingual Hugging Face embedding model on GPU or CPU
def get_embeddings():
    """Initialize and cache normalized multilingual Hugging Face embeddings on GPU or CPU."""
    global _embeddings
    if _embeddings is None:
        _embeddings = HuggingFaceEmbeddings(
            model_name=EMBEDDING_MODEL,
            model_kwargs={"device": DEVICE},
            encode_kwargs={"normalize_embeddings": True},
        )
    return _embeddings


# Split the transcript into chunks and save their embeddings in persistent ChromaDB
def build_vector_store(transcript: str, collection_name: str = COLLECTION_NAME):
    """Split a transcript into chunks and persist embeddings into ChromaDB."""
    if not transcript or not transcript.strip():
        raise ValueError("Transcript cannot be empty.")

    splitter = RecursiveCharacterTextSplitter(
        chunk_size=800,
        chunk_overlap=150,
    )
    chunks = splitter.split_text(transcript)

    docs = [
        Document(page_content=chunk, metadata={"chunk_index": i})
        for i, chunk in enumerate(chunks)
    ]

    vector_store = Chroma.from_documents(
        documents=docs,
        embedding=get_embeddings(),
        collection_name=collection_name,
        persist_directory=str(VECTOR_DB_DIR),
    )

    return vector_store


# Load the existing ChromaDB vector store from disk
def load_vector_store(collection_name: str = COLLECTION_NAME):
    """Load the existing persistent ChromaDB collection from disk."""
    return Chroma(
        collection_name=collection_name,
        embedding_function=get_embeddings(),
        persist_directory=str(VECTOR_DB_DIR),
    )


# Create a similarity-search retriever to fetch the top k relevant transcript chunks
def get_retriever(k: int = 6, collection_name: str = COLLECTION_NAME):
    """Return a similarity-search retriever over the stored transcript chunks."""
    vector_store = load_vector_store(collection_name=collection_name)
    return vector_store.as_retriever(
        search_type="similarity",
        search_kwargs={"k": k},
    )


# Delete a specific ChromaDB collection when a user removes a video
def delete_vector_store(collection_name: str) -> None:
    """Remove a ChromaDB collection by name if it exists."""
    client = chromadb.PersistentClient(path=str(VECTOR_DB_DIR))
    try:
        client.delete_collection(name=collection_name)
    except Exception:
        pass
