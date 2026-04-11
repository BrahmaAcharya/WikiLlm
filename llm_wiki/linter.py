"""Wiki linter: scans wiki for conflicts, gaps, missing links, and heals."""

import json
import logging
from difflib import get_close_matches
from pathlib import Path

from llm_client import generate

logger = logging.getLogger(__name__)

WIKI_DIR = Path(__file__).parent.parent / "wiki"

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

CRITICAL RULES:
- For rewritten_articles, the "filename" MUST be the EXACT filename from the "=== ARTICLE: {filename} ===" header. Do NOT shorten, rename, or invent new filenames.
- If you report ANY issue in "issues_found", you MUST provide the corrected article in "rewritten_articles". Never report a problem without providing the fixed article content.
- Only use filenames from the VALID FILENAMES list provided in the user message.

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


def _resolve_filename(filename: str, existing_filenames: set[str]) -> str | None:
    """Resolve a filename from the LLM to an existing wiki file.

    Tries exact match, then fuzzy match, then substring match.
    Returns the resolved filename or None if no match found.
    """
    # Exact match
    if filename in existing_filenames:
        return filename

    # Fuzzy match
    matches = get_close_matches(filename, list(existing_filenames), n=1, cutoff=0.4)
    if matches:
        logger.warning(
            "Linter returned filename '%s' — fuzzy-matched to '%s'.",
            filename, matches[0],
        )
        return matches[0]

    # Substring match
    bare = filename.replace(".md", "")
    for fn in existing_filenames:
        if bare in fn or fn.replace(".md", "") in filename:
            logger.warning(
                "Linter returned filename '%s' — substring-matched to '%s'.",
                filename, fn,
            )
            return fn

    return None


def lint_and_heal(wiki_dir: Path | None = None) -> dict:
    """Lint the wiki and heal any issues found.

    Returns dict with 'issues_found', 'files_rewritten', 'files_created',
    and 'heal_incomplete' (True if issues found but no rewrites provided).
    """
    wiki_dir = wiki_dir or WIKI_DIR
    articles = read_wiki(wiki_dir)

    if not articles:
        return {"issues_found": [], "files_rewritten": [], "files_created": [], "heal_incomplete": False}

    # Format wiki content for the linter
    wiki_text_parts = []
    for filename, content in articles.items():
        wiki_text_parts.append(f"=== ARTICLE: {filename} ===\n\n{content}")
    wiki_text = f"\n\n{'='*80}\n\n".join(wiki_text_parts)

    # Prepend valid filenames so the LLM uses exact names
    valid_filenames = list(articles.keys())
    filename_list = "\n".join(f"  - {fn}" for fn in valid_filenames)
    user_msg = (
        f"VALID FILENAMES (use these exactly for rewritten_articles):\n{filename_list}\n\n"
        f"Here is the current wiki to lint and heal:\n\n{wiki_text}"
    )

    raw = generate(
        system_prompt=LINTER_SYSTEM_PROMPT,
        user_message=user_msg,
        max_tokens=10000,
    )

    # Extract JSON
    json_str = raw
    if "```json" in json_str:
        json_str = json_str.split("```json")[1].split("```")[0]
    elif "```" in json_str:
        json_str = json_str.split("```")[1].split("```")[0]

    result = json.loads(json_str)

    issues = result.get("issues_found", [])
    rewrites = result.get("rewritten_articles", [])
    heal_incomplete = bool(issues and not rewrites)

    if heal_incomplete:
        logger.warning(
            "Linter found %d issue(s) but returned no rewritten articles. Issues: %s",
            len(issues), issues,
        )

    existing_filenames = set(articles.keys())
    files_rewritten = []
    files_created = []

    # Apply rewrites with filename validation
    for article in rewrites:
        filename = article["filename"]
        content = article["content"]

        resolved = _resolve_filename(filename, existing_filenames)
        if resolved is None:
            logger.warning(
                "Linter returned filename '%s' which doesn't match any existing file. Skipping.",
                filename,
            )
            continue

        filepath = wiki_dir / resolved
        filepath.write_text(content, encoding="utf-8")
        files_rewritten.append(resolved)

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
        "issues_found": issues,
        "files_rewritten": files_rewritten,
        "files_created": files_created,
        "heal_incomplete": heal_incomplete,
    }
