"""FastAPI backend for RAG vs Wiki comparison demo — multi-use-case edition."""

import logging
from pathlib import Path

# --- Logging setup: console + file ---
LOG_DIR = Path(__file__).parent / "logs"
LOG_DIR.mkdir(exist_ok=True)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(LOG_DIR / "pipeline.log", mode="a", encoding="utf-8"),
    ],
)

from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from rag.pipeline import query_rag, build_index as build_rag_index, reset_index, RAG_SYSTEM_PROMPT
from llm_wiki.compiler import (
    compile_wiki, clear_wiki, read_all_documents, build_index,
    route_new_document, targeted_cross_reference, update_index_entries,
    _read_config_file, _hash_content, _load_hashes, _save_hashes,
)
from llm_wiki.linter import lint_and_heal, lint_full, lint_affected, verify_against_sources
from llm_wiki.query import query_wiki
from llm_client import generate, CLAUDE, reset_token_stats, get_token_stats
from use_case_manager import (
    list_use_cases, get_use_case, get_paths, create_use_case,
    delete_use_case, update_status, migrate_if_needed,
)

app = FastAPI(title="RAG vs Wiki Comparison Demo")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

FRONTEND_DIR = Path(__file__).parent / "frontend"


# --- Request Models ---

class QueryRequest(BaseModel):
    question: str
    top_k: int = 5


class UseCaseCreateRequest(BaseModel):
    name: str


# --- Startup: migrate legacy data ---

@app.on_event("startup")
async def startup():
    migrate_if_needed()


# --- Use Case CRUD ---

@app.get("/api/use-cases")
async def api_list_use_cases():
    """List all use cases."""
    return {"use_cases": list_use_cases()}


@app.post("/api/use-cases")
async def api_create_use_case(req: UseCaseCreateRequest):
    """Create a new use case."""
    try:
        uc = create_use_case(req.name)
        return uc
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.delete("/api/use-cases/{use_case_id}")
async def api_delete_use_case(use_case_id: str):
    """Delete a use case and all its data."""
    if not delete_use_case(use_case_id):
        raise HTTPException(status_code=404, detail="Use case not found")
    return {"status": "deleted"}


# --- Use-Case-Scoped Pipeline Endpoints ---

@app.post("/api/use-cases/{use_case_id}/setup")
async def api_setup_use_case(use_case_id: str):
    """Initialize both pipelines for a use case."""
    try:
        reset_token_stats()
        doc_dir, wiki_dir, collection_name = get_paths(use_case_id)
        update_status(use_case_id, "indexing")

        chunk_count = build_rag_index(doc_dir=doc_dir, reset=True, collection_name=collection_name)
        # Note: no clear_wiki() here — compile_wiki() handles incremental cleanup
        wiki_files = compile_wiki(doc_dir=doc_dir, wiki_dir=wiki_dir)
        lint_result = lint_and_heal(wiki_dir=wiki_dir)

        stats = get_token_stats()
        _logger = logging.getLogger("llm_client")
        _logger.info("=" * 80)
        _logger.info("PIPELINE COMPLETE — TOKEN SUMMARY")
        _logger.info("  Total API calls: %d", stats["total_calls"])
        _logger.info("  Total input tokens: %d", stats["total_input_tokens"])
        _logger.info("  Total output tokens: %d", stats["total_output_tokens"])
        _logger.info("  Total tokens: %d", stats["total_tokens"])
        _logger.info("=" * 80)

        update_status(use_case_id, "ready")
        return {
            "rag_chunks": chunk_count,
            "wiki_files": wiki_files,
            "lint_issues": lint_result.get("issues_found", []),
            "token_stats": {
                "total_calls": stats["total_calls"],
                "total_input_tokens": stats["total_input_tokens"],
                "total_output_tokens": stats["total_output_tokens"],
                "total_tokens": stats["total_tokens"],
            },
        }
    except Exception as e:
        try:
            update_status(use_case_id, "error")
        except Exception:
            pass
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/use-cases/{use_case_id}/reset")
async def api_reset_use_case(use_case_id: str):
    """Clear both pipelines for a use case."""
    try:
        doc_dir, wiki_dir, collection_name = get_paths(use_case_id)
        reset_index(collection_name=collection_name)
        clear_wiki(wiki_dir)
        update_status(use_case_id, "empty")
        return {"status": "cleared"}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/use-cases/{use_case_id}/verify")
async def api_verify_use_case(use_case_id: str):
    """Run verification pass: cross-check wiki against source documents."""
    try:
        reset_token_stats()
        doc_dir, wiki_dir, _ = get_paths(use_case_id)
        verify_result = verify_against_sources(doc_dir=doc_dir, wiki_dir=wiki_dir)

        stats = get_token_stats()
        return {
            "verification": {
                "status": verify_result.get("verification_status", "UNKNOWN"),
                "items_checked": verify_result.get("items_checked", 0),
                "issues_found": verify_result.get("issues_found", []),
                "files_rewritten": verify_result.get("files_rewritten", []),
            },
            "token_stats": {
                "total_calls": stats["total_calls"],
                "total_input_tokens": stats["total_input_tokens"],
                "total_output_tokens": stats["total_output_tokens"],
                "total_tokens": stats["total_tokens"],
            },
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/use-cases/{use_case_id}/lint-full")
async def api_lint_full(use_case_id: str):
    """Run full lint on all wiki articles + rebuild index."""
    try:
        reset_token_stats()
        _, wiki_dir, _ = get_paths(use_case_id)
        result = lint_full(wiki_dir=wiki_dir)

        stats = get_token_stats()
        return {
            "issues_found": result.get("issues_found", []),
            "files_rewritten": result.get("files_rewritten", []),
            "files_created": result.get("files_created", []),
            "token_stats": {
                "total_calls": stats["total_calls"],
                "total_input_tokens": stats["total_input_tokens"],
                "total_output_tokens": stats["total_output_tokens"],
                "total_tokens": stats["total_tokens"],
            },
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/use-cases/{use_case_id}/query")
async def api_query_use_case(use_case_id: str, req: QueryRequest):
    """Run both RAG and Wiki pipelines and return side-by-side results."""
    try:
        doc_dir, wiki_dir, collection_name = get_paths(use_case_id)
        rag_result = query_rag(
            req.question, top_k=req.top_k,
            doc_dir=doc_dir, collection_name=collection_name,
        )
        wiki_result = query_wiki(req.question, wiki_dir=wiki_dir)
        return {
            "question": req.question,
            "rag": rag_result,
            "wiki": wiki_result,
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/use-cases/{use_case_id}/upload")
async def api_upload_document(use_case_id: str, file: UploadFile = File(...)):
    """Upload a document to a use case's documents folder."""
    try:
        doc_dir, _, _ = get_paths(use_case_id)
        dest = doc_dir / file.filename
        content = await file.read()
        dest.write_bytes(content)
        return {"filename": file.filename, "size": len(content)}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


VALID_CONFIG_FILES = {"extraction_prompt.md", "compilation_rules.md", "verification_rules.md"}

@app.post("/api/use-cases/{use_case_id}/upload-config")
async def api_upload_config(use_case_id: str, file: UploadFile = File(...)):
    """Upload a config file to a use case's directory."""
    try:
        if file.filename not in VALID_CONFIG_FILES:
            raise HTTPException(
                status_code=400,
                detail=f"Invalid config file name. Must be one of: {', '.join(sorted(VALID_CONFIG_FILES))}"
            )
        doc_dir, _, _ = get_paths(use_case_id)
        config_dir = doc_dir.parent
        dest = config_dir / file.filename
        content = await file.read()
        dest.write_bytes(content)
        return {"filename": file.filename, "size": len(content)}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


class IngestRequest(BaseModel):
    document: str  # filename of the document to ingest


@app.post("/api/use-cases/{use_case_id}/ingest")
async def api_ingest_document(use_case_id: str, req: IngestRequest):
    """Index-routed ingest of a single document."""
    try:
        reset_token_stats()
        doc_dir, wiki_dir, collection_name = get_paths(use_case_id)
        doc_path = doc_dir / req.document

        if not doc_path.exists():
            raise HTTPException(status_code=404, detail=f"Document '{req.document}' not found")

        doc_content = doc_path.read_text(encoding="utf-8")
        compilation_rules = _read_config_file(doc_dir, "compilation_rules.md")

        # Step 1: Route
        affected = route_new_document(doc_content, wiki_dir)

        if not affected:
            # No index or no connections — run full compilation
            clear_wiki(wiki_dir)
            wiki_files = compile_wiki(doc_dir=doc_dir, wiki_dir=wiki_dir)
            lint_result = lint_and_heal(wiki_dir=wiki_dir)
            build_index(wiki_dir=wiki_dir)

            stats = get_token_stats()
            update_status(use_case_id, "ready")
            return {
                "mode": "full",
                "wiki_files": wiki_files,
                "lint_issues": lint_result.get("issues_found", []),
                "token_stats": {
                    "total_calls": stats["total_calls"],
                    "total_input_tokens": stats["total_input_tokens"],
                    "total_output_tokens": stats["total_output_tokens"],
                    "total_tokens": stats["total_tokens"],
                },
            }

        # Step 2: Targeted cross-reference
        updated_names, new_names = targeted_cross_reference(
            new_doc_name=req.document,
            new_doc_content=doc_content,
            affected_articles=affected,
            wiki_dir=wiki_dir,
            compilation_rules=compilation_rules,
        )

        # Step 3: Update index entries
        all_changed = updated_names + new_names
        if all_changed:
            update_index_entries(all_changed, wiki_dir)

        # Step 4: Scoped lint
        lint_result = lint_affected(all_changed, wiki_dir)
        lint_rewritten = lint_result.get("files_rewritten", [])

        # Step 5: Update index for lint-rewritten articles
        if lint_rewritten:
            update_index_entries(lint_rewritten, wiki_dir)

        # Step 6: Update doc hashes
        hashes = _load_hashes(doc_dir)
        hashes["documents"][req.document] = {
            "content_hash": _hash_content(doc_content),
            "wiki_articles": new_names,
        }
        _save_hashes(doc_dir, hashes)

        # Step 7: Rebuild RAG index
        chunk_count = build_rag_index(doc_dir=doc_dir, reset=True, collection_name=collection_name)

        stats = get_token_stats()
        update_status(use_case_id, "ready")
        return {
            "mode": "routed",
            "document": req.document,
            "router": {
                "selected": affected,
                "saving_pct": round(stats.get("total_tokens", 0) / max(1, stats.get("total_tokens", 1)) * 100, 1) if affected else 0,
            },
            "updated_articles": updated_names,
            "new_articles": new_names,
            "lint_rewritten": lint_rewritten,
            "rag_chunks": chunk_count,
            "token_stats": {
                "total_calls": stats["total_calls"],
                "total_input_tokens": stats["total_input_tokens"],
                "total_output_tokens": stats["total_output_tokens"],
                "total_tokens": stats["total_tokens"],
            },
        }
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/use-cases/{use_case_id}/documents")
async def api_list_documents(use_case_id: str):
    """List documents and config files in a use case, with change detection."""
    try:
        doc_dir, _, _ = get_paths(use_case_id)

        # Load stored hashes
        stored_hashes = _load_hashes(doc_dir)
        stored_docs = stored_hashes.get("documents", {})

        files = []
        for f in sorted(doc_dir.glob("*.md")):
            current_hash = _hash_content(f.read_text(encoding="utf-8"))
            stored_entry = stored_docs.get(f.name)

            if stored_entry is None:
                status = "new"  # never ingested
            elif stored_entry.get("content_hash") != current_hash:
                status = "changed"  # modified since last ingest
            else:
                status = "current"  # unchanged since last ingest

            files.append({
                "name": f.name,
                "size": f.stat().st_size,
                "status": status,
            })

        # Check for config files in the use case directory (parent of documents/)
        config_dir = doc_dir.parent
        config_files = {}
        for cfg_name in ["compilation_rules.md", "verification_rules.md"]:
            cfg_path = config_dir / cfg_name
            config_files[cfg_name] = cfg_path.exists()

        return {"documents": files, "config_files": config_files}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@app.post("/api/use-cases/{use_case_id}/generate-tests")
async def api_generate_tests(use_case_id: str):
    """Generate 5 test questions for a use case's documents."""
    try:
        doc_dir, _, _ = get_paths(use_case_id)
        doc_text = read_all_documents(doc_dir)

        if not doc_text.strip():
            raise HTTPException(status_code=400, detail="No documents found in use case")

        prompt = """You are a test question generator. Given source documents, generate exactly 5 test questions
that probe these specific retrieval failure patterns:

1. CROSS-DOCUMENT SYNTHESIS: A question that requires combining information from multiple documents to answer fully.
2. CAUSAL CHAIN: A question about why something happened, where the cause-effect spans multiple documents.
3. SYNONYM TEST: A question that uses different terminology than the documents use for the same concept.
4. IMPLICIT INFERENCE: A question whose answer is not directly stated but can be inferred from combining evidence.
5. STALENESS: A question about status or current state that might have conflicting answers if documents were updated at different times.

Return ONLY a JSON array with exactly 5 objects:
[{"pattern": "cross-doc", "label": "Cross-Doc Synthesis", "question": "..."},
 {"pattern": "causal", "label": "Causal Chain", "question": "..."},
 {"pattern": "synonym", "label": "Synonym Test", "question": "..."},
 {"pattern": "inference", "label": "Inference", "question": "..."},
 {"pattern": "staleness", "label": "Staleness", "question": "..."}]"""

        import json
        raw = generate(
            system_prompt=prompt,
            user_message=f"Here are the source documents:\n\n{doc_text}",
            max_tokens=2000,
            model=CLAUDE,
            phase="test-gen",
            label="generate-tests",
        )

        # Parse JSON (handle markdown code blocks)
        json_str = raw
        if "```json" in json_str:
            json_str = json_str.split("```json")[1].split("```")[0]
        elif "```" in json_str:
            json_str = json_str.split("```")[1].split("```")[0]

        questions = json.loads(json_str)
        return {"test_questions": questions}
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# --- Serve Frontend ---

@app.get("/")
async def serve_frontend():
    return FileResponse(FRONTEND_DIR / "index.html")


app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")
