"""Wiki query engine: loads full wiki context and answers questions."""

import os
from pathlib import Path

import anthropic
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

WIKI_DIR = Path(__file__).parent.parent / "wiki"
MODEL = "claude-sonnet-4-20250514"

WIKI_QUERY_SYSTEM_PROMPT = """You are a knowledge base assistant answering questions from a pre-compiled wiki
about ISRO space missions.

This wiki has been pre-synthesized by an LLM compiler that:
- Traced causal chains across multiple missions explicitly
- Normalized synonyms under canonical terms with alias lists
- Made logical inferences explicit with supporting reasoning
- Resolved any conflicts between sources using the most recent data
- Created cross-references between related articles

The wiki is authoritative and pre-verified. Answer confidently from it.
When the wiki contains explicit inferences or synthesized narratives, present them as
established analysis rather than speculation.
Always reference which wiki article(s) your answer draws from."""


def load_wiki(wiki_dir: Path | None = None) -> tuple[str, list[str]]:
    """Load all wiki articles into a single context string.

    Returns (context_string, list_of_filenames).
    Karpathy's insight: at personal scale, just load the whole thing.
    """
    wiki_dir = wiki_dir or WIKI_DIR
    articles = []
    filenames = []
    for md_file in sorted(wiki_dir.glob("*.md")):
        content = md_file.read_text(encoding="utf-8")
        articles.append(f"=== WIKI ARTICLE: {md_file.stem} ===\n\n{content}")
        filenames.append(md_file.name)

    context = "\n\n---\n\n".join(articles)
    return context, filenames


def query_wiki(question: str, wiki_dir: Path | None = None) -> dict:
    """Answer a question using the full wiki context.

    Returns dict with 'answer', 'articles_loaded', and 'wiki_context'.
    """
    wiki_dir = wiki_dir or WIKI_DIR
    context, filenames = load_wiki(wiki_dir)

    if not filenames:
        return {
            "answer": "Wiki has not been compiled yet. Please run the compiler first.",
            "articles_loaded": [],
            "wiki_context": "",
        }

    client = anthropic.Anthropic()
    response = client.messages.create(
        model=MODEL,
        max_tokens=2048,
        system=WIKI_QUERY_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": f"Wiki knowledge base:\n\n{context}\n\n---\n\nQuestion: {question}",
            }
        ],
    )

    answer = response.content[0].text

    return {
        "answer": answer,
        "articles_loaded": filenames,
        "wiki_context": context,
    }
