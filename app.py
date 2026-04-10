"""FastAPI backend for RAG vs Wiki comparison demo."""

import shutil
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from rag.pipeline import query_rag, build_index, reset_index
from rag.chunker import chunk_directory
from rag.vector_store import clear as clear_vector_store
from llm_wiki.compiler import compile_wiki, clear_wiki, DOCUMENTS_DIR
from llm_wiki.linter import lint_and_heal
from llm_wiki.query import query_wiki

app = FastAPI(title="RAG vs Wiki Comparison Demo")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = Path(__file__).parent / "frontend"
WIKI_DIR = Path(__file__).parent / "wiki"
CHROMA_DIR = Path(__file__).parent / "chroma_db"


# --- Request/Response Models ---

class QueryRequest(BaseModel):
    question: str
    top_k: int = 5


class StalenessRequest(BaseModel):
    question: str
    phase: str  # "A" or "B"
    top_k: int = 5


class CompileRequest(BaseModel):
    reset: bool = False


# --- RAG Endpoints ---

@app.post("/api/rag/query")
async def rag_query(req: QueryRequest):
    """Query the RAG pipeline."""
    try:
        result = query_rag(req.question, top_k=req.top_k)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/rag/index")
async def rag_index(req: CompileRequest):
    """Build or rebuild the RAG index."""
    try:
        count = build_index(reset=req.reset)
        return {"chunks_indexed": count}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/rag/reset")
async def rag_reset():
    """Clear the RAG vector store."""
    reset_index()
    return {"status": "cleared"}


# --- Wiki Endpoints ---

@app.post("/api/wiki/compile")
async def wiki_compile(req: CompileRequest):
    """Compile or recompile the wiki from source documents."""
    try:
        if req.reset:
            clear_wiki()
        files = compile_wiki()
        return {"files_written": files}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/wiki/lint")
async def wiki_lint():
    """Run the linter/healer on the wiki."""
    try:
        result = lint_and_heal()
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/wiki/query")
async def wiki_query(req: QueryRequest):
    """Query the wiki."""
    try:
        result = query_wiki(req.question)
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/wiki/reset")
async def wiki_reset():
    """Clear all wiki files."""
    clear_wiki()
    return {"status": "cleared"}


# --- Staleness Test Endpoints ---

@app.post("/api/staleness/phase_a")
async def staleness_phase_a(req: QueryRequest):
    """Run staleness test Phase A: only original Ch2 document."""
    try:
        # Create temp directory with only the original documents (no updated)
        import tempfile
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            for f in DOCUMENTS_DIR.glob("*.md"):
                if f.name != "chandrayaan2_updated.md":
                    shutil.copy(f, tmpdir / f.name)

            # RAG query with limited docs
            from rag.chunker import chunk_directory as cd
            from rag.embedder import embed_query
            from rag.vector_store import get_client, COLLECTION_NAME
            import chromadb

            chunks = cd(tmpdir)
            from rag.embedder import embed_texts
            texts = [c["text"] for c in chunks]
            sources = [c["source"] for c in chunks]
            embeddings = embed_texts(texts)

            # Use a temp collection
            client = get_client()
            try:
                client.delete_collection("staleness_phase_a")
            except Exception:
                pass
            coll = client.create_collection("staleness_phase_a", metadata={"hnsw:space": "cosine"})
            ids = [f"sa_{i}" for i in range(len(chunks))]
            batch_size = 100
            for i in range(0, len(chunks), batch_size):
                end = min(i + batch_size, len(chunks))
                coll.add(ids=ids[i:end], embeddings=embeddings[i:end],
                         documents=texts[i:end], metadatas=[{"source": s} for s in sources[i:end]])

            q_emb = embed_query(req.question)
            results = coll.query(query_embeddings=[q_emb], n_results=req.top_k,
                                 include=["documents", "metadatas", "distances"])
            rag_chunks = []
            for i in range(len(results["ids"][0])):
                rag_chunks.append({
                    "text": results["documents"][0][i],
                    "source": results["metadatas"][0][i]["source"],
                    "score": 1.0 - results["distances"][0][i],
                })

            # Generate RAG answer
            import anthropic
            from rag.pipeline import RAG_SYSTEM_PROMPT, MODEL
            context_parts = []
            for i, chunk in enumerate(rag_chunks, 1):
                context_parts.append(f"[Chunk {i} | Source: {chunk['source']} | Similarity: {chunk['score']:.3f}]\n{chunk['text']}")
            context = "\n\n---\n\n".join(context_parts)
            ac = anthropic.Anthropic()
            resp = ac.messages.create(model=MODEL, max_tokens=2048, system=RAG_SYSTEM_PROMPT,
                                      messages=[{"role": "user", "content": f"Retrieved context:\n\n{context}\n\n---\n\nQuestion: {req.question}"}])
            rag_answer = resp.content[0].text

            # Wiki: compile from limited docs, then query
            wiki_tmp = tmpdir / "wiki_a"
            wiki_tmp.mkdir()
            from llm_wiki.compiler import compile_wiki as cw
            from llm_wiki.query import query_wiki as qw
            cw(doc_dir=tmpdir, wiki_dir=wiki_tmp)
            wiki_result = qw(req.question, wiki_dir=wiki_tmp)

            # Cleanup temp collection
            try:
                client.delete_collection("staleness_phase_a")
            except Exception:
                pass

            return {
                "rag": {"answer": rag_answer, "chunks": rag_chunks, "sources": list({c["source"] for c in rag_chunks})},
                "wiki": wiki_result,
            }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/staleness/phase_b")
async def staleness_phase_b(req: QueryRequest):
    """Run staleness test Phase B: include updated Ch2 document."""
    try:
        # Use all documents including the updated one
        # RAG query with full docs
        rag_result = query_rag(req.question, top_k=req.top_k)

        # Wiki: recompile with all docs (includes linting)
        clear_wiki()
        compile_wiki()
        lint_result = lint_and_heal()
        wiki_result = query_wiki(req.question)
        wiki_result["lint_issues"] = lint_result.get("issues_found", [])

        return {
            "rag": rag_result,
            "wiki": wiki_result,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- Comparison Endpoint ---

@app.post("/api/compare")
async def compare(req: QueryRequest):
    """Run both RAG and Wiki pipelines and return side-by-side results."""
    try:
        rag_result = query_rag(req.question, top_k=req.top_k)
        wiki_result = query_wiki(req.question)
        return {
            "question": req.question,
            "rag": rag_result,
            "wiki": wiki_result,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- Setup Endpoint ---

@app.post("/api/setup")
async def setup():
    """Initialize both pipelines: build RAG index and compile wiki."""
    try:
        chunk_count = build_index(reset=True)
        wiki_files = compile_wiki()
        lint_result = lint_and_heal()
        return {
            "rag_chunks": chunk_count,
            "wiki_files": wiki_files,
            "lint_issues": lint_result.get("issues_found", []),
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/reset")
async def reset_all():
    """Clear both pipelines."""
    reset_index()
    clear_wiki()
    return {"status": "all cleared"}


# --- Serve Frontend ---

@app.get("/")
async def serve_frontend():
    return FileResponse(FRONTEND_DIR / "index.html")


app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
