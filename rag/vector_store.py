"""ChromaDB vector store with disk persistence."""

import chromadb
from pathlib import Path

from rag.embedder import embed_texts

CHROMA_DIR = Path(__file__).parent.parent / "chroma_db"
COLLECTION_NAME = "isro_documents"


def get_client() -> chromadb.ClientAPI:
    """Get a persistent ChromaDB client."""
    return chromadb.PersistentClient(path=str(CHROMA_DIR))


def get_collection(
    client: chromadb.ClientAPI | None = None,
    collection_name: str = COLLECTION_NAME,
) -> chromadb.Collection:
    """Get or create a document collection."""
    if client is None:
        client = get_client()
    return client.get_or_create_collection(
        name=collection_name,
        metadata={"hnsw:space": "cosine"},
    )


def index_chunks(
    chunks: list[dict],
    reset: bool = False,
    collection_name: str = COLLECTION_NAME,
) -> int:
    """Index chunks into ChromaDB. Returns number of chunks indexed.

    Each chunk dict must have 'text' and 'source' keys.
    If reset=True, deletes the existing collection first.
    """
    client = get_client()

    if reset:
        try:
            client.delete_collection(collection_name)
        except Exception:
            pass

    collection = get_collection(client, collection_name)

    if collection.count() > 0 and not reset:
        return collection.count()

    texts = [c["text"] for c in chunks]
    sources = [c["source"] for c in chunks]
    ids = [f"chunk_{i}" for i in range(len(chunks))]
    embeddings = embed_texts(texts)

    # ChromaDB has a batch limit, so insert in batches
    batch_size = 100
    for i in range(0, len(chunks), batch_size):
        end = min(i + batch_size, len(chunks))
        collection.add(
            ids=ids[i:end],
            embeddings=embeddings[i:end],
            documents=texts[i:end],
            metadatas=[{"source": s} for s in sources[i:end]],
        )

    return len(chunks)


def retrieve(
    query_embedding: list[float],
    top_k: int = 5,
    collection_name: str = COLLECTION_NAME,
) -> list[dict]:
    """Retrieve top_k most similar chunks for a query embedding.

    Returns list of dicts with 'text', 'source', and 'score' keys.
    """
    collection = get_collection(collection_name=collection_name)
    results = collection.query(
        query_embeddings=[query_embedding],
        n_results=top_k,
        include=["documents", "metadatas", "distances"],
    )

    retrieved = []
    for i in range(len(results["ids"][0])):
        retrieved.append({
            "text": results["documents"][0][i],
            "source": results["metadatas"][0][i]["source"],
            "score": 1.0 - results["distances"][0][i],  # cosine distance -> similarity
        })
    return retrieved


def clear(collection_name: str = COLLECTION_NAME):
    """Delete the collection entirely."""
    client = get_client()
    try:
        client.delete_collection(collection_name)
    except Exception:
        pass
