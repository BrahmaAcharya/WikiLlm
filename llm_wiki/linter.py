"""Wiki linter: scans wiki for conflicts, gaps, missing links, and heals."""

import json
from pathlib import Path

import anthropic
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

WIKI_DIR = Path(__file__).parent.parent / "wiki"
MODEL = "claude-sonnet-4-20250514"

LINTER_SYSTEM_PROMPT = """You are a wiki linter and healer. You will receive the full content of a compiled wiki
(multiple articles). Your job is to:

1. DETECT CONFLICTS: Find any contradictory facts between articles (e.g., different dates,
   different status labels, different measurements for the same thing). For each conflict,
   resolve it by keeping the most recent or most authoritative claim and discarding the old one.

2. DETECT GAPS: Find references to topics that don't have their own article, or claims that
   lack supporting detail available in other articles.

3. FIX BROKEN LINKS: Find [[Article Title]] references that don't match any existing article
   title and either fix the link or note the gap.

4. ENSURE CONSISTENCY: Make sure terminology is consistent across all articles (same names,
   same status labels, same measurements).

5. HEAL: Rewrite any articles that have conflicts or gaps. Do not just flag issues — fix them.

Output format: Return a JSON object with:
- "issues_found": list of strings describing what you found and fixed
- "rewritten_articles": list of objects with "filename" and "content" for any articles you rewrote
- "new_articles": list of objects with "filename", "title", and "content" for any new articles needed

If no issues are found, return {"issues_found": [], "rewritten_articles": [], "new_articles": []}."""


def read_wiki(wiki_dir: Path | None = None) -> dict[str, str]:
    """Read all wiki articles. Returns {filename: content}."""
    wiki_dir = wiki_dir or WIKI_DIR
    articles = {}
    for md_file in sorted(wiki_dir.glob("*.md")):
        articles[md_file.name] = md_file.read_text(encoding="utf-8")
    return articles


def lint_and_heal(wiki_dir: Path | None = None) -> dict:
    """Lint the wiki and heal any issues found.

    Returns dict with 'issues_found', 'files_rewritten', and 'files_created'.
    """
    wiki_dir = wiki_dir or WIKI_DIR
    articles = read_wiki(wiki_dir)

    if not articles:
        return {"issues_found": [], "files_rewritten": [], "files_created": []}

    # Format wiki content for the linter
    wiki_text_parts = []
    for filename, content in articles.items():
        wiki_text_parts.append(f"=== ARTICLE: {filename} ===\n\n{content}")
    wiki_text = "\n\n{'='*80}\n\n".join(wiki_text_parts)

    client = anthropic.Anthropic()
    response = client.messages.create(
        model=MODEL,
        max_tokens=8192,
        system=LINTER_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": f"Here is the current wiki to lint and heal:\n\n{wiki_text}",
            }
        ],
    )

    raw = response.content[0].text

    # Extract JSON
    json_str = raw
    if "```json" in json_str:
        json_str = json_str.split("```json")[1].split("```")[0]
    elif "```" in json_str:
        json_str = json_str.split("```")[1].split("```")[0]

    result = json.loads(json_str)

    files_rewritten = []
    files_created = []

    # Apply rewrites
    for article in result.get("rewritten_articles", []):
        filename = article["filename"]
        content = article["content"]
        filepath = wiki_dir / filename
        filepath.write_text(content, encoding="utf-8")
        files_rewritten.append(filename)

    # Create new articles
    for article in result.get("new_articles", []):
        filename = article["filename"]
        title = article["title"]
        content = article["content"]
        filepath = wiki_dir / filename
        full_content = f"# {title}\n\n{content}" if not content.startswith(f"# {title}") else content
        filepath.write_text(full_content, encoding="utf-8")
        files_created.append(filename)

    return {
        "issues_found": result.get("issues_found", []),
        "files_rewritten": files_rewritten,
        "files_created": files_created,
    }
