"""End-to-end RAG pipeline: chunk → embed → retrieve → generate."""

import os
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from rag.chunker import chunk_directory
from rag.embedder import embed_query
from rag.vector_store import index_chunks, retrieve, clear

load_dotenv(Path(__file__).parent.parent / ".env")

DOCUMENTS_DIR = Path(__file__).parent.parent / "documents"
MODEL = "claude-sonnet-4-20250514"

RAG_SYSTEM_PROMPT = """You are a research assistant answering questions about ISRO space missions.
You must answer ONLY using the retrieved context chunks provided below. Do NOT use any outside knowledge.
If the retrieved chunks contain contradictory information, you MUST explicitly state the contradiction and present both claims.
If the retrieved chunks do not contain enough information to answer the question, say so clearly.
Always cite which source document each fact comes from."""


def build_index(doc_dir: str | Path | None = None, reset: bool = False) -> int:
    """Chunk and index all documents. Returns chunk count."""
    doc_dir = Path(doc_dir) if doc_dir else DOCUMENTS_DIR
    chunks = chunk_directory(doc_dir)
    return index_chunks(chunks, reset=reset)


def query_rag(
    question: str,
    top_k: int = 5,
    doc_dir: str | Path | None = None,
) -> dict:
    """Run the full RAG pipeline: retrieve chunks, then generate an answer.

    Returns dict with 'answer', 'chunks', and 'sources' keys.
    """
    # Ensure index exists
    build_index(doc_dir)

    # Retrieve
    q_embedding = embed_query(question)
    chunks = retrieve(q_embedding, top_k=top_k)

    # Format context
    context_parts = []
    for i, chunk in enumerate(chunks, 1):
        context_parts.append(
            f"[Chunk {i} | Source: {chunk['source']} | Similarity: {chunk['score']:.3f}]\n{chunk['text']}"
        )
    context = "\n\n---\n\n".join(context_parts)

    # Generate
    client = anthropic.Anthropic()
    response = client.messages.create(
        model=MODEL,
        max_tokens=2048,
        system=RAG_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": f"Retrieved context:\n\n{context}\n\n---\n\nQuestion: {question}",
            }
        ],
    )

    answer = response.content[0].text
    sources = list({c["source"] for c in chunks})

    return {
        "answer": answer,
        "chunks": chunks,
        "sources": sources,
    }


def reset_index():
    """Clear the vector store."""
    clear()
