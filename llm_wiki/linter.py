"""Wiki linter: scans wiki for conflicts, gaps, missing links, and heals.

Also provides verify_against_sources() which cross-checks compiled wiki
against original source documents to catch any omissions.
"""

import json
import logging
from difflib import get_close_matches
from pathlib import Path

from llm_client import generate, CLAUDE

logger = logging.getLogger(__name__)

WIKI_DIR = Path(__file__).parent.parent / "wiki"
DOCUMENTS_DIR = Path(__file__).parent.parent / "documents"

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


VERIFICATION_SYSTEM_PROMPT = """You are a verification auditor. You will receive TWO inputs:
1. ORIGINAL SOURCE DOCUMENTS — the raw source material
2. COMPILED WIKI ARTICLES — what was produced from those sources

Your job is to perform a COMPLETENESS AUDIT: check that every data point, fact, item, exercise,
measurement, number, date, and detail from the source documents appears correctly in the wiki.

AUDIT PROCEDURE:
1. Go through each source document line by line.
2. For every specific data point (exercise, measurement, date, number, instruction, etc.),
   check whether it appears in the wiki articles.
3. Pay special attention to:
   - Items that might seem "minor" (accessory exercises, finishers, warm-ups, footnotes)
   - Exact numbers (sets, reps, weights, durations, dates, measurements)
   - Items listed in groups or tables (every row/item must be present)
4. If ANY item is missing or has wrong numbers in the wiki, you MUST rewrite the affected
   wiki article to include it correctly.

CRITICAL RULES:
- For rewritten_articles, the "filename" MUST be the EXACT filename from the "=== WIKI ARTICLE: {filename} ===" header.
- If you find ANY omission or error, you MUST provide the corrected article in "rewritten_articles".
- Only use filenames from the VALID FILENAMES list.
- Be exhaustive in your checking. Missing a "minor" item is a verification FAILURE.

Output format: Return a JSON object with:
- "verification_status": "PASS" or "FAIL"
- "items_checked": number of data points you verified
- "issues_found": list of strings describing what was missing or wrong, and what you fixed
- "rewritten_articles": list of objects with "filename" and "content" for any articles you corrected
- "new_articles": list of objects with "filename", "title", and "content" for any new articles needed

If everything checks out: {"verification_status": "PASS", "items_checked": N, "issues_found": [], "rewritten_articles": [], "new_articles": []}"""


def _parse_json(raw: str) -> any:
    """Extract and parse JSON from an LLM response, handling code blocks and control chars."""
    json_str = raw
    if "```json" in json_str:
        json_str = json_str.split("```json")[1].split("```")[0]
    elif "```" in json_str:
        json_str = json_str.split("```")[1].split("```")[0]
    return json.loads(json_str, strict=False)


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
    if filename in existing_filenames:
        return filename

    matches = get_close_matches(filename, list(existing_filenames), n=1, cutoff=0.4)
    if matches:
        logger.warning("Linter returned filename '%s' — fuzzy-matched to '%s'.", filename, matches[0])
        return matches[0]

    bare = filename.replace(".md", "")
    for fn in existing_filenames:
        if bare in fn or fn.replace(".md", "") in filename:
            logger.warning("Linter returned filename '%s' — substring-matched to '%s'.", filename, fn)
            return fn

    return None


def _apply_rewrites(result: dict, wiki_dir: Path, existing_filenames: set[str]) -> tuple[list[str], list[str]]:
    """Apply rewritten and new articles from an LLM result dict. Returns (files_rewritten, files_created)."""
    files_rewritten = []
    files_created = []

    for article in result.get("rewritten_articles", []):
        filename = article["filename"]
        content = article["content"]
        resolved = _resolve_filename(filename, existing_filenames)
        if resolved is None:
            logger.warning("Returned filename '%s' doesn't match any existing file. Skipping.", filename)
            continue
        filepath = wiki_dir / resolved
        filepath.write_text(content, encoding="utf-8")
        files_rewritten.append(resolved)

    for article in result.get("new_articles", []):
        filename = article["filename"]
        title = article["title"]
        content = article["content"]
        filepath = wiki_dir / filename
        full_content = f"# {title}\n\n{content}" if not content.startswith(f"# {title}") else content
        filepath.write_text(full_content, encoding="utf-8")
        files_created.append(filename)

    return files_rewritten, files_created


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

    valid_filenames = list(articles.keys())
    filename_list = "\n".join(f"  - {fn}" for fn in valid_filenames)
    user_msg = (
        f"VALID FILENAMES (use these exactly for rewritten_articles):\n{filename_list}\n\n"
        f"Here is the current wiki to lint and heal:\n\n{wiki_text}"
    )

    raw = generate(
        system_prompt=LINTER_SYSTEM_PROMPT,
        user_message=user_msg,
        max_tokens=16000,
        model=CLAUDE,
        phase="lint",
        label="lint-and-heal",
    )

    result = _parse_json(raw)

    issues = result.get("issues_found", [])
    rewrites = result.get("rewritten_articles", [])
    heal_incomplete = bool(issues and not rewrites)

    if heal_incomplete:
        logger.warning(
            "Linter found %d issue(s) but returned no rewritten articles. Issues: %s",
            len(issues), issues,
        )

    existing_filenames = set(articles.keys())
    files_rewritten, files_created = _apply_rewrites(result, wiki_dir, existing_filenames)

    return {
        "issues_found": issues,
        "files_rewritten": files_rewritten,
        "files_created": files_created,
        "heal_incomplete": heal_incomplete,
    }


def lint_affected(affected_articles: list[str], wiki_dir: Path | None = None) -> dict:
    """Scoped lint: only check affected articles + their backlink neighbours.

    Runs on every ingest. Much cheaper than full lint.
    Returns dict with 'issues_found', 'files_rewritten', 'scope'.
    """
    wiki_dir = wiki_dir or WIKI_DIR

    # Find backlink neighbours: articles that reference any affected article
    all_articles = read_wiki(wiki_dir)
    affected_set = set(affected_articles)
    neighbours = set()

    for fn, content in all_articles.items():
        if fn in affected_set:
            continue
        for affected_name in affected_articles:
            # Check for backlinks like [[Article Title]] where the title might match
            stem = affected_name.replace(".md", "").replace("_", " ")
            if f"[[{stem}" in content.lower() or affected_name in content:
                neighbours.add(fn)
                break

    scope = list(affected_set | neighbours)
    scope_articles = {fn: all_articles[fn] for fn in scope if fn in all_articles}

    if not scope_articles:
        return {"issues_found": [], "files_rewritten": [], "scope": []}

    # Calculate context savings
    scope_tokens = sum(len(c) // 4 for c in scope_articles.values())
    full_tokens = sum(len(c) // 4 for c in all_articles.values())
    saving_pct = ((full_tokens - scope_tokens) / full_tokens * 100) if full_tokens > 0 else 0

    logger.info("[LINT AFFECTED] Scope: %d affected + %d neighbours = %d total articles",
                len(affected_set), len(neighbours), len(scope))
    logger.info("[LINT AFFECTED] Context: ~%dK tokens", scope_tokens // 1000)
    logger.info("[LINT AFFECTED] vs full lint: ~%dK tokens", full_tokens // 1000)
    logger.info("[LINT AFFECTED] Saving: %.1f%%", saving_pct)

    # Format scoped wiki content
    wiki_text_parts = []
    for fn, content in scope_articles.items():
        wiki_text_parts.append(f"=== ARTICLE: {fn} ===\n\n{content}")
    wiki_text = f"\n\n{'='*80}\n\n".join(wiki_text_parts)

    valid_filenames = list(scope_articles.keys())
    filename_list = "\n".join(f"  - {fn}" for fn in valid_filenames)
    user_msg = (
        f"VALID FILENAMES (use these exactly for rewritten_articles):\n{filename_list}\n\n"
        f"Here is the current wiki subset to lint and heal:\n\n{wiki_text}"
    )

    raw = generate(
        system_prompt=LINTER_SYSTEM_PROMPT,
        user_message=user_msg,
        max_tokens=16000,
        model=CLAUDE,
        phase="lint-affected",
        label=f"lint-affected ({len(scope)} articles)",
    )

    result = _parse_json(raw)
    existing_filenames = set(scope_articles.keys())
    files_rewritten, files_created = _apply_rewrites(result, wiki_dir, existing_filenames)

    logger.info("[LINT AFFECTED] Articles rewritten: %s", files_rewritten)

    return {
        "issues_found": result.get("issues_found", []),
        "files_rewritten": files_rewritten,
        "files_created": files_created,
        "scope": scope,
    }


def lint_full(wiki_dir: Path | None = None) -> dict:
    """Full lint: check all wiki articles. Same as lint_and_heal but also rebuilds index.md.

    Use for scheduled/manual runs, not on every ingest.
    """
    from llm_wiki.compiler import build_index

    result = lint_and_heal(wiki_dir)

    # Rebuild index from scratch after full lint
    wiki_dir = wiki_dir or WIKI_DIR
    build_index(wiki_dir)
    logger.info("[LINT FULL] Index rebuilt after full lint")

    return result


def verify_against_sources(
    doc_dir: Path | None = None,
    wiki_dir: Path | None = None,
) -> dict:
    """Verification pass: cross-check compiled wiki against source documents.

    Only runs if verification_rules.md exists in the use case directory.
    If not present, returns a SKIP result.

    Reads all source docs and all wiki articles, sends both to the LLM to check
    that every data point from the sources appears correctly in the wiki.
    Rewrites any articles that have omissions or errors.

    Returns dict with 'verification_status', 'items_checked', 'issues_found',
    'files_rewritten', and 'files_created'.
    """
    from llm_wiki.compiler import read_all_documents

    doc_dir = doc_dir or DOCUMENTS_DIR
    wiki_dir = wiki_dir or WIKI_DIR

    # Check for verification_rules.md config file
    config_dir = doc_dir.parent
    verification_rules_path = config_dir / "verification_rules.md"
    if not verification_rules_path.exists():
        logger.info("No verification_rules.md found — skipping verification pass")
        return {
            "verification_status": "SKIP",
            "items_checked": 0,
            "issues_found": [],
            "files_rewritten": [],
            "files_created": [],
        }

    verification_rules = verification_rules_path.read_text(encoding="utf-8").strip()
    logger.info("Found verification_rules.md (%d chars) — running verification pass", len(verification_rules))

    source_text = read_all_documents(doc_dir)
    articles = read_wiki(wiki_dir)

    if not articles:
        return {
            "verification_status": "SKIP",
            "items_checked": 0,
            "issues_found": ["No wiki articles to verify"],
            "files_rewritten": [],
            "files_created": [],
        }

    # Format wiki content
    wiki_text_parts = []
    for filename, content in articles.items():
        wiki_text_parts.append(f"=== WIKI ARTICLE: {filename} ===\n\n{content}")
    wiki_text = f"\n\n{'='*80}\n\n".join(wiki_text_parts)

    valid_filenames = list(articles.keys())
    filename_list = "\n".join(f"  - {fn}" for fn in valid_filenames)

    user_msg = (
        f"VALID FILENAMES (use these exactly for rewritten_articles):\n{filename_list}\n\n"
        f"=== ORIGINAL SOURCE DOCUMENTS ===\n\n{source_text}\n\n"
        f"{'='*80}\n\n"
        f"=== COMPILED WIKI ARTICLES ===\n\n{wiki_text}"
    )

    logger.info("Verification pass: checking wiki against source documents...")

    # Append domain-specific verification rules to the system prompt
    system_prompt = VERIFICATION_SYSTEM_PROMPT
    if verification_rules:
        system_prompt += f"\n\nDOMAIN-SPECIFIC VERIFICATION RULES (from verification_rules.md):\n{verification_rules}"

    raw = generate(
        system_prompt=system_prompt,
        user_message=user_msg,
        max_tokens=16000,
        model=CLAUDE,
        phase="verify",
        label="verify-against-sources",
    )

    result = _parse_json(raw)

    verification_status = result.get("verification_status", "UNKNOWN")
    items_checked = result.get("items_checked", 0)
    issues = result.get("issues_found", [])

    logger.info(
        "Verification result: %s (%d items checked, %d issues found)",
        verification_status, items_checked, len(issues),
    )

    existing_filenames = set(articles.keys())
    files_rewritten, files_created = _apply_rewrites(result, wiki_dir, existing_filenames)

    if issues:
        logger.info("Verification issues:\n%s", "\n".join(f"  - {i}" for i in issues))

    return {
        "verification_status": verification_status,
        "items_checked": items_checked,
        "issues_found": issues,
        "files_rewritten": files_rewritten,
        "files_created": files_created,
    }
