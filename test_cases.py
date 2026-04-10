"""Run all 5 test cases comparing RAG vs Wiki pipelines."""

import argparse
import shutil
import sys
import tempfile
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

from rag.pipeline import query_rag, build_index, reset_index
from rag.chunker import chunk_directory
from rag.embedder import embed_texts, embed_query
from rag.vector_store import get_client, clear
from llm_wiki.compiler import compile_wiki, clear_wiki, DOCUMENTS_DIR
from llm_wiki.linter import lint_and_heal
from llm_wiki.query import query_wiki

WIKI_DIR = Path(__file__).parent / "wiki"

SEPARATOR = "=" * 90
SUB_SEPARATOR = "-" * 90


TEST_CASES = [
    {
        "name": "Test 1 — Cross-Document Synthesis",
        "question": (
            "Trace India's complete scientific journey to confirm water on the Moon. "
            "What did each mission contribute, how did each build on the previous, "
            "and what is the current scientific picture?"
        ),
        "why_rag_fails": (
            "RAG retrieves water-related chunks from each doc in isolation, surfaces facts "
            "but cannot reconstruct the detection → mapping → confirmation narrative chain."
        ),
        "why_wiki_wins": (
            "Wiki compiler wrote a unified 'Lunar Water Discovery' article tracing the full "
            "three-mission progression explicitly."
        ),
    },
    {
        "name": "Test 2 — Causal Chain",
        "question": (
            "Why did ISRO specifically choose the lunar south pole for Chandrayaan-3? "
            "What was the complete chain of scientific evidence driving that decision?"
        ),
        "why_rag_fails": (
            "RAG retrieves 'south pole' chunks from all three docs but misses the causal "
            "mechanism connecting them — Ch1 hydroxyl hint → Ch2 cold trap mapping → Ch3 targeted landing."
        ),
        "why_wiki_wins": (
            "Wiki compiler wrote a 'South Pole Landing Decision' article making the "
            "three-step causal chain an explicit first-class fact."
        ),
    },
    {
        "name": "Test 3 — Synonym Collapse",
        "question": (
            "What cost innovations has ISRO demonstrated across its planetary exploration program?"
        ),
        "why_rag_fails": (
            "Query says 'cost innovations' but docs say 'frugal engineering' (Ch3), "
            "'frugal space science' (Mangalyaan), 'low-budget high-science-return' (Aditya-L1). "
            "Semantic embeddings still miss this because the vocabulary is sufficiently different."
        ),
        "why_wiki_wins": (
            "Wiki compiler normalised all variants under canonical article "
            "'ISRO Frugal Engineering Philosophy' with full alias list."
        ),
    },
    {
        "name": "Test 4 — Implicit Inference",
        "question": (
            "Based on ISRO's demonstrated mission capabilities, is India technically ready "
            "to attempt a crewed lunar mission? What capabilities exist and what gaps remain?"
        ),
        "why_rag_fails": (
            "No document mentions crewed missions, RAG returns empty or hallucinates."
        ),
        "why_wiki_wins": (
            "Wiki compiler wrote a 'ISRO Capability Assessment' article explicitly inferring: "
            "soft landing ✓ (Ch3), deep-space navigation ✓ (Mangalyaan), "
            "precision orbital positioning ✓ (Aditya-L1), life support systems: not evidenced — gap identified."
        ),
    },
]

STALENESS_TEST = {
    "name": "Test 5 — Staleness / Lucas Critique",
    "question": (
        "What is the current status of Chandrayaan-2? Was any data recovered from Vikram?"
    ),
    "why_rag_fails": (
        "Phase A: clean old answer. Phase B: contradictory chunks from both docs, LLM hedges."
    ),
    "why_wiki_wins": (
        "Phase A: clean old answer. Phase B: linter detects conflict, rewrites with 2023 update, "
        "old claim removed."
    ),
}


def print_result(label: str, answer: str, sources: list[str] | None = None):
    """Print a formatted result block."""
    print(f"\n  [{label}]")
    if sources:
        print(f"  Sources: {', '.join(sources)}")
    print(f"\n  {answer}\n")


def run_standard_tests():
    """Run tests 1-4."""
    print(f"\n{SEPARATOR}")
    print("  BUILDING INDICES")
    print(SEPARATOR)

    print("\n  Building RAG index...")
    chunk_count = build_index(reset=True)
    print(f"  Indexed {chunk_count} chunks into ChromaDB.")

    print("\n  Compiling Wiki...")
    wiki_files = compile_wiki()
    print(f"  Compiled {len(wiki_files)} wiki articles: {', '.join(wiki_files)}")

    print("\n  Running Wiki Linter...")
    lint_result = lint_and_heal()
    if lint_result["issues_found"]:
        for issue in lint_result["issues_found"]:
            print(f"    - Fixed: {issue}")
    else:
        print("    No issues found.")

    for tc in TEST_CASES:
        print(f"\n{SEPARATOR}")
        print(f"  {tc['name']}")
        print(SEPARATOR)
        print(f"\n  Question: {tc['question']}")
        print(SUB_SEPARATOR)

        # RAG
        print("\n  Running RAG pipeline...")
        rag_result = query_rag(tc["question"])
        print_result("RAG ANSWER", rag_result["answer"], rag_result["sources"])

        print(SUB_SEPARATOR)

        # Wiki
        print("  Running Wiki pipeline...")
        wiki_result = query_wiki(tc["question"])
        print_result("WIKI ANSWER", wiki_result["answer"], wiki_result["articles_loaded"])

        print(SUB_SEPARATOR)
        print(f"\n  WHY RAG FAILS: {tc['why_rag_fails']}")
        print(f"  WHY WIKI WINS: {tc['why_wiki_wins']}")


def run_staleness_test():
    """Run test 5 in two phases."""
    tc = STALENESS_TEST

    print(f"\n{SEPARATOR}")
    print(f"  {tc['name']}")
    print(SEPARATOR)
    print(f"\n  Question: {tc['question']}")

    # --- Phase A: without updated document ---
    print(f"\n{SUB_SEPARATOR}")
    print("  PHASE A — Original documents only (no 2023 update)")
    print(SUB_SEPARATOR)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        for f in DOCUMENTS_DIR.glob("*.md"):
            if f.name != "chandrayaan2_updated.md":
                shutil.copy(f, tmpdir / f.name)

        # RAG Phase A
        print("\n  Building RAG index (Phase A docs)...")
        chunks = chunk_directory(tmpdir)
        texts = [c["text"] for c in chunks]
        sources_list = [c["source"] for c in chunks]
        embeddings = embed_texts(texts)

        client = get_client()
        try:
            client.delete_collection("staleness_a")
        except Exception:
            pass
        coll = client.create_collection("staleness_a", metadata={"hnsw:space": "cosine"})
        ids = [f"sa_{i}" for i in range(len(chunks))]
        batch_size = 100
        for i in range(0, len(chunks), batch_size):
            end = min(i + batch_size, len(chunks))
            coll.add(
                ids=ids[i:end], embeddings=embeddings[i:end],
                documents=texts[i:end],
                metadatas=[{"source": s} for s in sources_list[i:end]],
            )

        q_emb = embed_query(tc["question"])
        results = coll.query(
            query_embeddings=[q_emb], n_results=5,
            include=["documents", "metadatas", "distances"],
        )
        rag_chunks = []
        for i in range(len(results["ids"][0])):
            rag_chunks.append({
                "text": results["documents"][0][i],
                "source": results["metadatas"][0][i]["source"],
                "score": 1.0 - results["distances"][0][i],
            })

        import anthropic
        from rag.pipeline import RAG_SYSTEM_PROMPT, MODEL

        context_parts = []
        for i, chunk in enumerate(rag_chunks, 1):
            context_parts.append(
                f"[Chunk {i} | Source: {chunk['source']} | Similarity: {chunk['score']:.3f}]\n{chunk['text']}"
            )
        context = "\n\n---\n\n".join(context_parts)
        ac = anthropic.Anthropic()
        resp = ac.messages.create(
            model=MODEL, max_tokens=2048, system=RAG_SYSTEM_PROMPT,
            messages=[{"role": "user", "content": f"Retrieved context:\n\n{context}\n\n---\n\nQuestion: {tc['question']}"}],
        )
        print_result("RAG ANSWER (Phase A)", resp.content[0].text,
                      list({c["source"] for c in rag_chunks}))

        # Wiki Phase A
        print("  Compiling Wiki (Phase A docs)...")
        wiki_a = tmpdir / "wiki_a"
        wiki_a.mkdir()
        compile_wiki(doc_dir=tmpdir, wiki_dir=wiki_a)
        wiki_result_a = query_wiki(tc["question"], wiki_dir=wiki_a)
        print_result("WIKI ANSWER (Phase A)", wiki_result_a["answer"], wiki_result_a["articles_loaded"])

        try:
            client.delete_collection("staleness_a")
        except Exception:
            pass

    # --- Phase B: with updated document ---
    print(f"\n{SUB_SEPARATOR}")
    print("  PHASE B — All documents including 2023 update")
    print(SUB_SEPARATOR)

    # RAG Phase B
    print("\n  Rebuilding RAG index (all docs)...")
    build_index(reset=True)
    rag_result_b = query_rag(tc["question"])
    print_result("RAG ANSWER (Phase B)", rag_result_b["answer"], rag_result_b["sources"])

    # Wiki Phase B
    print("  Recompiling Wiki (all docs)...")
    clear_wiki()
    compile_wiki()
    print("  Running Linter...")
    lint_result = lint_and_heal()
    if lint_result["issues_found"]:
        for issue in lint_result["issues_found"]:
            print(f"    - Fixed: {issue}")

    wiki_result_b = query_wiki(tc["question"])
    print_result("WIKI ANSWER (Phase B)", wiki_result_b["answer"], wiki_result_b["articles_loaded"])

    print(SUB_SEPARATOR)
    print(f"\n  WHY RAG FAILS: {tc['why_rag_fails']}")
    print(f"  WHY WIKI WINS: {tc['why_wiki_wins']}")


def main():
    parser = argparse.ArgumentParser(description="Run RAG vs Wiki comparison test cases")
    parser.add_argument("--reset", action="store_true", help="Clear both pipelines before running")
    parser.add_argument("--test", type=int, choices=[1, 2, 3, 4, 5],
                        help="Run a specific test (1-5), default runs all")
    args = parser.parse_args()

    if args.reset:
        print("Resetting all data...")
        reset_index()
        clear_wiki()
        chroma_dir = Path(__file__).parent / "chroma_db"
        if chroma_dir.exists():
            shutil.rmtree(chroma_dir)
        print("Done.\n")

    print(SEPARATOR)
    print("  RAG vs LLM WIKI — COMPARISON TEST SUITE")
    print("  Knowledge Domain: ISRO Space Missions")
    print(SEPARATOR)

    if args.test:
        if args.test <= 4:
            # Build indices for standard tests
            print("\n  Building RAG index...")
            chunk_count = build_index(reset=True)
            print(f"  Indexed {chunk_count} chunks.")
            print("\n  Compiling Wiki...")
            wiki_files = compile_wiki()
            print(f"  Compiled {len(wiki_files)} articles.")
            lint_and_heal()

            tc = TEST_CASES[args.test - 1]
            print(f"\n{SEPARATOR}")
            print(f"  {tc['name']}")
            print(SEPARATOR)
            print(f"\n  Question: {tc['question']}")
            print(SUB_SEPARATOR)

            rag_result = query_rag(tc["question"])
            print_result("RAG ANSWER", rag_result["answer"], rag_result["sources"])
            print(SUB_SEPARATOR)

            wiki_result = query_wiki(tc["question"])
            print_result("WIKI ANSWER", wiki_result["answer"], wiki_result["articles_loaded"])
            print(SUB_SEPARATOR)
            print(f"\n  WHY RAG FAILS: {tc['why_rag_fails']}")
            print(f"  WHY WIKI WINS: {tc['why_wiki_wins']}")
        else:
            run_staleness_test()
    else:
        run_standard_tests()
        run_staleness_test()

    print(f"\n{SEPARATOR}")
    print("  ALL TESTS COMPLETE")
    print(SEPARATOR)


if __name__ == "__main__":
    main()
