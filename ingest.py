"""CLI for wiki ingestion with index-routed incremental compilation.

Usage:
    python ingest.py --reset --use-case myworkout
        → Clear wiki, recompile all docs from scratch, build index

    python ingest.py errata.md --use-case myworkout
        → Route errata.md against index, targeted cross-reference,
          scoped lint, partial index update

    python ingest.py --use-case myworkout
        → Run full compilation (same as --reset but without clearing first)
"""

import argparse
import logging
import os
import shutil
import sys
from pathlib import Path

from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / ".env")

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(Path(__file__).parent / "logs" / "ingest.log", mode="a", encoding="utf-8"),
    ],
)
logger = logging.getLogger("ingest")

from llm_client import reset_token_stats, get_token_stats
from llm_wiki.compiler import (
    compile_wiki, clear_wiki, build_index,
    route_new_document, targeted_cross_reference, update_index_entries,
    _read_config_file, _hash_content, _load_hashes, _save_hashes,
)
from llm_wiki.linter import lint_and_heal, lint_affected
from rag.pipeline import build_index as build_rag_index
from use_case_manager import get_paths, get_use_case


def run_full_compilation(doc_dir: Path, wiki_dir: Path, collection_name: str, clear_first: bool = False):
    """Full compilation: clear → compile all → lint → build index."""
    if clear_first:
        logger.info("=" * 60)
        logger.info("FULL RESET: Clearing wiki and rebuilding from scratch")
        clear_wiki(wiki_dir)

    logger.info("=" * 60)
    logger.info("FULL COMPILATION")
    logger.info("=" * 60)

    # RAG index
    chunk_count = build_rag_index(doc_dir=doc_dir, reset=True, collection_name=collection_name)
    logger.info("RAG index built: %d chunks", chunk_count)

    # Wiki compilation
    wiki_files = compile_wiki(doc_dir=doc_dir, wiki_dir=wiki_dir)
    logger.info("Wiki compiled: %d articles", len(wiki_files))

    # Lint
    lint_result = lint_and_heal(wiki_dir=wiki_dir)
    logger.info("Lint complete: %d issues found", len(lint_result.get("issues_found", [])))

    # Build index
    build_index(wiki_dir=wiki_dir)
    logger.info("Index built")

    return wiki_files


def run_routed_ingest(doc_name: str, doc_dir: Path, wiki_dir: Path, collection_name: str):
    """Index-routed ingest: route → targeted cross-ref → scoped lint → partial index update."""
    doc_path = doc_dir / doc_name
    if not doc_path.exists():
        logger.error("Document not found: %s", doc_path)
        sys.exit(1)

    doc_content = doc_path.read_text(encoding="utf-8")
    compilation_rules = _read_config_file(doc_dir, "compilation_rules.md")

    logger.info("=" * 60)
    logger.info("INDEX-ROUTED INGEST: %s", doc_name)
    logger.info("=" * 60)

    # Step 1: Route
    affected = route_new_document(doc_content, wiki_dir)

    if not affected:
        logger.info("No affected articles found (no index or no connections) — running full compilation")
        run_full_compilation(doc_dir, wiki_dir, collection_name)
        return

    # Step 2: Targeted cross-reference
    updated_names, new_names = targeted_cross_reference(
        new_doc_name=doc_name,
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

    # Step 5: Update index for any lint-rewritten articles
    if lint_rewritten:
        update_index_entries(lint_rewritten, wiki_dir)

    # Step 6: Update doc hashes for the new document
    hashes = _load_hashes(doc_dir)
    hashes["documents"][doc_name] = {
        "content_hash": _hash_content(doc_content),
        "wiki_articles": new_names,
    }
    _save_hashes(doc_dir, hashes)

    # Step 7: Rebuild RAG index (full — ChromaDB doesn't support per-doc updates easily)
    chunk_count = build_rag_index(doc_dir=doc_dir, reset=True, collection_name=collection_name)
    logger.info("RAG index rebuilt: %d chunks", chunk_count)

    logger.info("=" * 60)
    logger.info("INGEST COMPLETE")
    logger.info("  Updated articles: %s", updated_names)
    logger.info("  New articles: %s", new_names)
    logger.info("  Lint rewritten: %s", lint_rewritten)


def main():
    parser = argparse.ArgumentParser(description="Wiki ingest with index-routed incremental compilation")
    parser.add_argument("document", nargs="?", help="Document filename to ingest (e.g., errata.md)")
    parser.add_argument("--reset", action="store_true", help="Clear wiki and recompile all documents from scratch")
    parser.add_argument("--use-case", default="myworkout", help="Use case ID (default: myworkout)")
    args = parser.parse_args()

    # Ensure logs directory exists
    (Path(__file__).parent / "logs").mkdir(exist_ok=True)

    # Resolve use case paths
    uc = get_use_case(args.use_case)
    if not uc:
        logger.error("Use case '%s' not found", args.use_case)
        sys.exit(1)

    doc_dir, wiki_dir, collection_name = get_paths(args.use_case)

    reset_token_stats()

    if args.reset:
        run_full_compilation(doc_dir, wiki_dir, collection_name, clear_first=True)
    elif args.document:
        run_routed_ingest(args.document, doc_dir, wiki_dir, collection_name)
    else:
        run_full_compilation(doc_dir, wiki_dir, collection_name, clear_first=False)

    # Print token summary
    stats = get_token_stats()
    logger.info("=" * 60)
    logger.info("TOKEN SUMMARY")
    logger.info("  Total API calls: %d", stats["total_calls"])
    logger.info("  Total input tokens: %d", stats["total_input_tokens"])
    logger.info("  Total output tokens: %d", stats["total_output_tokens"])
    logger.info("  Total tokens: %d", stats["total_tokens"])
    cost_input = stats["total_input_tokens"] * 3 / 1_000_000
    cost_output = stats["total_output_tokens"] * 15 / 1_000_000
    logger.info("  Estimated cost: $%.3f", cost_input + cost_output)
    logger.info("=" * 60)


if __name__ == "__main__":
    main()
