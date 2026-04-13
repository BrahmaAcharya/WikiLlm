"""End-to-end RAG pipeline: chunk → embed → retrieve → generate."""

import os
from pathlib import Path

from rag.chunker import chunk_directory
from rag.embedder import embed_query
from rag.vector_store import index_chunks, retrieve, clear
from llm_client import generate

DOCUMENTS_DIR = Path(__file__).parent.parent / "documents"

RAG_SYSTEM_PROMPT = """You are a research assistant answering questions from a knowledge base.
You must answer ONLY using the retrieved context chunks provided below. Do NOT use any outside knowledge.
If the retrieved chunks contain contradictory information, you MUST explicitly state the contradiction and present both claims.
If the retrieved chunks do not contain enough information to answer the question, say so clearly.
Always cite which source document each fact comes from."""


def build_index(
    doc_dir: str | Path | None = None,
    reset: bool = False,
    collection_name: str | None = None,
) -> int:
    """Chunk and index all documents. Returns chunk count."""
    doc_dir = Path(doc_dir) if doc_dir else DOCUMENTS_DIR
    chunks = chunk_directory(doc_dir)
    kwargs = {"reset": reset}
    if collection_name:
        kwargs["collection_name"] = collection_name
    return index_chunks(chunks, **kwargs)


def query_rag(
    question: str,
    top_k: int = 5,
    doc_dir: str | Path | None = None,
    collection_name: str | None = None,
) -> dict:
    """Run the full RAG pipeline: retrieve chunks, then generate an answer.

    Returns dict with 'answer', 'chunks', and 'sources' keys.
    """
    # Ensure index exists
    build_index(doc_dir, collection_name=collection_name)

    # Retrieve
    q_embedding = embed_query(question)
    kwargs = {"top_k": top_k}
    if collection_name:
        kwargs["collection_name"] = collection_name
    chunks = retrieve(q_embedding, **kwargs)

    # Format context
    context_parts = []
    for i, chunk in enumerate(chunks, 1):
        context_parts.append(
            f"[Chunk {i} | Source: {chunk['source']} | Similarity: {chunk['score']:.3f}]\n{chunk['text']}"
        )
    context = "\n\n---\n\n".join(context_parts)

    # Generate
    answer = generate(
        system_prompt=RAG_SYSTEM_PROMPT,
        user_message=f"Retrieved context:\n\n{context}\n\n---\n\nQuestion: {question}",
        max_tokens=2048,
        phase="rag-query",
        label="rag-generate",
    )
    sources = list({c["source"] for c in chunks})

    return {
        "answer": answer,
        "chunks": chunks,
        "sources": sources,
    }


def reset_index(collection_name: str | None = None):
    """Clear the vector store."""
    if collection_name:
        clear(collection_name)
    else:
        clear()
