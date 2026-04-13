"""Wiki compiler: reads source documents, synthesizes wiki articles via LLM.

Architecture: Per-Document Compilation + Cross-Document Synthesis
  Phase 1: Per-document article writing — one LLM call per CHANGED document (skip unchanged)
  Phase 2: Cross-document synthesis — one LLM call reading all per-doc articles

Incremental compilation:
  - Tracks SHA-256 hashes of source documents in doc_hashes.json
  - Skips compilation for unchanged documents (keeps existing wiki articles)
  - Recompiles all if compilation_rules.md changes
  - Cleans up wiki articles from deleted documents
"""

import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path

from llm_client import generate, CLAUDE

logger = logging.getLogger(__name__)

DOCUMENTS_DIR = Path(__file__).parent.parent / "documents"
WIKI_DIR = Path(__file__).parent.parent / "wiki"
HASH_FILENAME = "doc_hashes.json"

# --- Per-document compilation prompt ---

PER_DOC_COMPILER_PROMPT = """You are a wiki compiler. You will receive a SINGLE source document.

Your job is to create wiki articles that thoroughly cover THIS document's content.

Rules:
1. COMPLETENESS: Every data point, fact, measurement, and item from the document MUST appear
   in your articles. Nothing is too minor to include.
2. SYNONYM NORMALIZATION: If the document uses different terms for the same concept,
   pick a canonical name and list aliases.
3. CONFLICT RESOLUTION: If the document contains contradictory information, prefer the most
   recent or most specific claim.
4. BACKLINKS: Use [[Article Title]] notation for references to topics from other documents
   (these will be resolved later).

This document is part of a larger wiki. Cross-document synthesis articles will be created
separately — focus on thorough coverage of THIS document only.

Output format: Return a JSON array where each element has:
- "filename": snake_case .md filename (e.g., "day_1_workout.md")
- "title": the article title
- "content": full markdown content

Create 1-3 articles covering this document. Be thorough — include ALL details."""

# --- Cross-document synthesis prompt ---

SYNTHESIS_COMPILER_PROMPT = """You are a wiki synthesis compiler. You will receive a set of wiki articles
that were compiled from individual source documents. Your job is to create NEW cross-cutting
articles that trace connections, patterns, and themes ACROSS these documents.

IMPORTANT: Do NOT repeat content already in the per-document articles. Only create NEW articles
that synthesize information across multiple documents.

Rules:
1. CROSS-DOCUMENT SYNTHESIS: Identify themes, patterns, and connections that span multiple
   per-document articles. Create unified articles that trace these explicitly.
2. CAUSAL CHAINS: When findings from one document motivated or informed another, state the
   causal chain explicitly.
3. EXPLICIT INFERENCES: When combined evidence from multiple documents implies something not
   stated in any single document, state the inference with reasoning.
4. SYNONYM NORMALIZATION: If different documents use different terms for the same concept,
   create a canonical reference.
5. BACKLINKS: Use [[Article Title]] to link to the per-document articles.

Output format: Return a JSON array where each element has:
- "filename": snake_case .md filename
- "title": the article title
- "content": full markdown content

Create 2-5 cross-cutting synthesis articles. If there are no meaningful cross-document
connections, return an empty array: []"""


# --- Hashing ---

def _hash_content(content: str) -> str:
    """Compute SHA-256 hash of a string."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _load_hashes(doc_dir: Path) -> dict:
    """Load doc_hashes.json from the use case directory."""
    hash_path = doc_dir.parent / HASH_FILENAME
    if hash_path.exists():
        return json.loads(hash_path.read_text(encoding="utf-8"))
    return {"compilation_rules_hash": None, "documents": {}}


def _save_hashes(doc_dir: Path, hashes: dict):
    """Save doc_hashes.json to the use case directory."""
    hash_path = doc_dir.parent / HASH_FILENAME
    hash_path.write_text(json.dumps(hashes, indent=2), encoding="utf-8")


# --- Helpers ---

def _get_config_dir(doc_dir: Path) -> Path:
    """Get the use case's config directory (parent of documents/)."""
    return doc_dir.parent


def _read_config_file(doc_dir: Path, filename: str) -> str | None:
    """Read an optional config file from the use case directory."""
    config_dir = _get_config_dir(doc_dir)
    config_path = config_dir / filename
    if config_path.exists():
        content = config_path.read_text(encoding="utf-8").strip()
        if content:
            logger.info("Found config file: %s (%d chars)", config_path, len(content))
            return content
    return None


def _parse_json(raw: str) -> any:
    """Extract and parse JSON from an LLM response, handling code blocks and control chars."""
    json_str = raw
    if "```json" in json_str:
        json_str = json_str.split("```json")[1].split("```")[0]
    elif "```" in json_str:
        json_str = json_str.split("```")[1].split("```")[0]
    return json.loads(json_str, strict=False)


def _generate_and_parse_json(
    system_prompt: str,
    user_message: str,
    max_tokens: int,
    retries: int = 2,
    phase: str = "compilation",
    label: str = "LLM call",
) -> list:
    """Call generate() with Claude and parse JSON response, with retries."""
    last_error = None
    for attempt in range(retries):
        raw = generate(
            system_prompt=system_prompt,
            user_message=user_message,
            max_tokens=max_tokens,
            model=CLAUDE,
            phase=phase,
            label=f"{label} (attempt {attempt+1})",
        )
        logger.info("%s: output %d chars (attempt %d)", label, len(raw), attempt + 1)

        try:
            result = _parse_json(raw)
            return result
        except json.JSONDecodeError as e:
            logger.warning("%s: JSON parse failed (attempt %d): %s\nFirst 300 chars: %s",
                           label, attempt + 1, e, raw[:300])
            last_error = e

    raise last_error


def _write_articles(articles: list[dict], wiki_dir: Path) -> list[str]:
    """Write a list of article dicts to wiki_dir. Returns filenames written."""
    written = []
    for article in articles:
        filename = article["filename"]
        title = article["title"]
        content = article["content"]
        filepath = wiki_dir / filename
        full_content = f"# {title}\n\n{content}" if not content.startswith(f"# {title}") else content
        filepath.write_text(full_content, encoding="utf-8")
        written.append(filename)
    return written


def _delete_articles(filenames: list[str], wiki_dir: Path):
    """Delete specific wiki articles from disk."""
    for fn in filenames:
        filepath = wiki_dir / fn
        if filepath.exists():
            filepath.unlink()
            logger.info("  Deleted stale article: %s", fn)


# --- Index Generation ---

INDEX_ENTRY_SYSTEM_PROMPT = """You are generating a compact index entry for a wiki article.

Return exactly this format (two lines, no other text):

SUMMARY: <one sentence, max 20 words, what this article covers>
ENTITIES: <comma-separated list of max 15 specific terms from this article>

ENTITY SELECTION RULES:
- Include terms that are PRIMARY subjects of this specific article, not terms that merely appear in it
- Include: specific dates (April 7 2026), specific measurements unique to this article (680kg, 48 minutes), named phenomena (DOMS, neural adaptation), specific equipment or techniques unique to this article
- Include exercise names ONLY if this article is specifically about that exercise or it is a defining exercise of this article (not just mentioned)
- Do NOT include exercise names that appear across many articles (push-ups, squats, crunches) unless this article is specifically focused on that exercise
- For cross-cutting analysis articles: include the analytical concepts and named patterns, NOT the individual exercises they reference

Example for a per-day article:
SUMMARY: Day 4 strength session covering barbell squats, Romanian deadlifts, and weighted core work.
ENTITIES: April 10 2026, barbell squat, Romanian deadlift, dumbbell rows, weighted crunches, 60kg, 40kg, 71 minutes, Day 4

Example for an analysis article:
SUMMARY: Analysis of left-right movement asymmetries and injury risk patterns across training days.
ENTITIES: left hip tightness, right shoulder stiffness, knee valgus, push-to-pull ratio, IT band, pigeon pose, asymmetry, injury risk, corrective intervention"""


def generate_index_entry(article_name: str, article_content: str) -> str:
    """Generate a compact index entry for a single wiki article.

    Returns a formatted string:
        ### {article_name}
        {summary}
        Entities: {entity list}
    """
    raw = generate(
        system_prompt=INDEX_ENTRY_SYSTEM_PROMPT,
        user_message=f"Generate an index entry for this wiki article:\n\n{article_content}",
        max_tokens=300,
        model=CLAUDE,
        phase="index",
        label=f"index-entry {article_name}",
    )

    lines = [l.strip() for l in raw.strip().split("\n") if l.strip()]
    summary = "No summary"
    entities = "No entities"

    for line in lines:
        if line.upper().startswith("SUMMARY:"):
            summary = line.split(":", 1)[1].strip()
        elif line.upper().startswith("ENTITIES:"):
            entities = line.split(":", 1)[1].strip()

    # Fallback: if no labels found, use first two lines
    if summary == "No summary" and len(lines) >= 1:
        summary = lines[0]
    if entities == "No entities" and len(lines) >= 2:
        entities = lines[1]

    return f"### {article_name}\n{summary}\nEntities: {entities}"


def build_index(wiki_dir: Path | None = None) -> str:
    """Build index.md from all wiki articles in wiki_dir.

    Reads every .md file (excluding index.md), generates an index entry for each,
    and writes the assembled index to wiki_dir/index.md.

    Returns the index content as a string.
    """
    wiki_dir = wiki_dir or WIKI_DIR

    articles = []
    for md_file in sorted(wiki_dir.glob("*.md")):
        if md_file.name == "index.md":
            continue
        articles.append((md_file.name, md_file.read_text(encoding="utf-8")))

    if not articles:
        logger.info("No wiki articles found — skipping index build")
        return ""

    logger.info("Building index.md for %d articles...", len(articles))

    entries = []
    for name, content in articles:
        entry = generate_index_entry(name, content)
        entries.append(entry)
        logger.info("  Indexed: %s", name)

    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    header = f"# Knowledge Base Index\nLast updated: {timestamp} | Articles: {len(articles)}\n\n---\n"
    index_content = header + "\n\n".join(entries) + "\n"

    index_path = wiki_dir / "index.md"
    index_path.write_text(index_content, encoding="utf-8")
    logger.info("index.md written: %d articles, %d chars", len(articles), len(index_content))

    return index_content


# --- Public API ---

def read_all_documents(doc_dir: Path | None = None) -> str:
    """Read all .md files from documents directory and concatenate."""
    doc_dir = doc_dir or DOCUMENTS_DIR
    all_text = []
    for md_file in sorted(doc_dir.glob("*.md")):
        content = md_file.read_text(encoding="utf-8")
        all_text.append(f"=== SOURCE: {md_file.name} ===\n\n{content}")
    return f"\n\n{'='*80}\n\n".join(all_text)


def compile_wiki(doc_dir: Path | None = None, wiki_dir: Path | None = None) -> list[str]:
    """Compile source documents into wiki articles with incremental support.

    Tracks file hashes to skip unchanged documents. Only recompiles new/changed docs.
    Always re-runs synthesis (Phase 2) since it needs all articles.

    If compilation_rules.md changes, forces full recompile of all documents.

    Returns list of all filenames written (including kept unchanged ones).
    """
    doc_dir = doc_dir or DOCUMENTS_DIR
    wiki_dir = wiki_dir or WIKI_DIR
    wiki_dir.mkdir(parents=True, exist_ok=True)

    # Load config and hashes
    compilation_rules = _read_config_file(doc_dir, "compilation_rules.md")
    old_hashes = _load_hashes(doc_dir)
    new_hashes = {"compilation_rules_hash": None, "documents": {}}

    # Check if compilation_rules.md changed
    rules_hash = _hash_content(compilation_rules or "")
    new_hashes["compilation_rules_hash"] = rules_hash
    rules_changed = (rules_hash != old_hashes.get("compilation_rules_hash"))
    if rules_changed and old_hashes.get("compilation_rules_hash") is not None:
        logger.info("compilation_rules.md changed — forcing full recompile")

    # Determine which docs need compilation
    md_files = sorted(doc_dir.glob("*.md"))
    current_doc_names = {f.name for f in md_files}
    old_doc_names = set(old_hashes.get("documents", {}).keys())

    docs_to_compile = []
    docs_to_skip = []

    for md_file in md_files:
        content = md_file.read_text(encoding="utf-8")
        content_hash = _hash_content(content)
        old_entry = old_hashes.get("documents", {}).get(md_file.name)

        if rules_changed:
            # Rules changed → recompile everything
            docs_to_compile.append(md_file)
        elif old_entry is None:
            # New document
            logger.info("  NEW: %s", md_file.name)
            docs_to_compile.append(md_file)
        elif old_entry.get("content_hash") != content_hash:
            # Content changed
            logger.info("  CHANGED: %s", md_file.name)
            docs_to_compile.append(md_file)
        else:
            # Unchanged
            docs_to_skip.append(md_file)

        # Store hash (we'll add wiki_articles after compilation)
        new_hashes["documents"][md_file.name] = {
            "content_hash": content_hash,
            "wiki_articles": [],  # filled in below
        }

    # Handle deleted documents — remove their old wiki articles
    deleted_docs = old_doc_names - current_doc_names
    for deleted_name in deleted_docs:
        old_articles = old_hashes["documents"][deleted_name].get("wiki_articles", [])
        if old_articles:
            logger.info("  DELETED doc %s — removing %d wiki articles", deleted_name, len(old_articles))
            _delete_articles(old_articles, wiki_dir)

    # Clean up old articles from docs that will be recompiled
    for md_file in docs_to_compile:
        old_entry = old_hashes.get("documents", {}).get(md_file.name)
        if old_entry and old_entry.get("wiki_articles"):
            logger.info("  Cleaning old articles for %s: %s", md_file.name, old_entry["wiki_articles"])
            _delete_articles(old_entry["wiki_articles"], wiki_dir)

    # Also clean old synthesis articles (they'll be regenerated in Phase 2)
    old_synthesis = old_hashes.get("synthesis_articles", [])
    if old_synthesis:
        _delete_articles(old_synthesis, wiki_dir)

    logger.info("Incremental status: %d to compile, %d unchanged, %d deleted",
                len(docs_to_compile), len(docs_to_skip), len(deleted_docs))

    # --- Phase 1: Per-document compilation (only changed/new docs) ---
    if docs_to_compile:
        logger.info("Phase 1: Compiling %d document(s)...", len(docs_to_compile))
    else:
        logger.info("Phase 1: All documents unchanged — skipping per-doc compilation")

    for md_file in docs_to_compile:
        content = md_file.read_text(encoding="utf-8")

        prompt = PER_DOC_COMPILER_PROMPT
        user_msg = f"=== SOURCE DOCUMENT: {md_file.name} ===\n\n{content}"

        if compilation_rules:
            prompt += f"\n\nDOMAIN-SPECIFIC RULES:\n{compilation_rules}"

        logger.info("  Compiling articles for %s...", md_file.name)

        articles = _generate_and_parse_json(
            system_prompt=prompt,
            user_message=user_msg,
            max_tokens=5000,
            phase="compilation",
            label=f"per-doc {md_file.name}",
        )

        written = _write_articles(articles, wiki_dir)
        new_hashes["documents"][md_file.name]["wiki_articles"] = written
        logger.info("  -> wrote %d articles: %s", len(written), written)

    # Carry forward article lists for skipped (unchanged) docs
    for md_file in docs_to_skip:
        old_entry = old_hashes.get("documents", {}).get(md_file.name, {})
        new_hashes["documents"][md_file.name]["wiki_articles"] = old_entry.get("wiki_articles", [])
        logger.info("  SKIPPED (unchanged): %s — keeping %d articles",
                     md_file.name, len(new_hashes["documents"][md_file.name]["wiki_articles"]))

    # --- Phase 2: Cross-document synthesis (always runs) ---
    logger.info("Phase 2: Cross-document synthesis...")

    phase1_parts = []
    for md_file in sorted(wiki_dir.glob("*.md")):
        article_content = md_file.read_text(encoding="utf-8")
        phase1_parts.append(f"=== ARTICLE: {md_file.name} ===\n\n{article_content}")
    phase1_text = f"\n\n{'='*60}\n\n".join(phase1_parts)

    synthesis_prompt = SYNTHESIS_COMPILER_PROMPT
    if compilation_rules:
        synthesis_prompt += f"\n\nDOMAIN-SPECIFIC RULES:\n{compilation_rules}"

    synthesis_articles = _generate_and_parse_json(
        system_prompt=synthesis_prompt,
        user_message=f"Here are the per-document wiki articles. Create cross-cutting synthesis articles:\n\n{phase1_text}",
        max_tokens=10000,
        phase="synthesis",
        label="cross-document",
    )

    synthesis_written = _write_articles(synthesis_articles, wiki_dir)
    new_hashes["synthesis_articles"] = synthesis_written
    logger.info("Synthesis wrote %d articles: %s", len(synthesis_written), synthesis_written)

    # Save updated hashes
    _save_hashes(doc_dir, new_hashes)

    # Collect all article filenames
    all_written = []
    for doc_name, doc_info in new_hashes["documents"].items():
        all_written.extend(doc_info.get("wiki_articles", []))
    all_written.extend(synthesis_written)

    logger.info("Compilation complete: %d total articles", len(all_written))
    return all_written


def clear_wiki(wiki_dir: Path | None = None):
    """Delete all wiki files and hash cache."""
    wiki_dir = wiki_dir or WIKI_DIR
    if wiki_dir.exists():
        for f in wiki_dir.glob("*.md"):
            f.unlink()
    # Also clear the hash cache so next compile is a full rebuild
    hash_path = wiki_dir.parent / HASH_FILENAME if wiki_dir else None
    if hash_path and hash_path.exists():
        hash_path.unlink()
        logger.info("Cleared doc_hashes.json")


# --- Index-Routed Incremental Ingestion ---

ROUTING_SYSTEM_PROMPT = """You are a routing system for a wiki knowledge base.

You will receive:
1. An index of existing wiki articles with summaries and entity lists
2. A new document being ingested

Your task: identify which existing wiki articles need updating or cross-referencing given the new document's content.

Rules:
- Include an article only if the new document introduces information that extends, contradicts, corrects, or meaningfully connects to that article's specific subject or entities
- Do NOT include articles that share only a broad topic at surface level
- Maximum 6 articles
- If no meaningful connections exist, return []
- Return ONLY valid JSON: ["article1.md", "article2.md"]
- No explanation. No other text. Just JSON."""

CROSS_REF_SYSTEM_PROMPT = """You are updating a wiki knowledge base with a new document.

You will receive:
1. A new document that has just been ingested
2. Existing wiki articles that are relevant to the new document

Your tasks:
1. Write a NEW wiki article for the new document (thorough coverage, 1-3 articles)
2. Update the provided existing wiki articles to incorporate any connections, extensions, contradictions, or corrections that the new document introduces

Rules:
- Preserve all existing content in each article unless the new document specifically changes it
- Where the new document contradicts existing content, prefer the new document and note the correction
- Add [[backlink]] notation when referencing related articles
- Return ALL articles (new + updated) in JSON format

Output format: Return a JSON array where each element has:
- "filename": the .md filename (use existing filenames for updates, new snake_case name for new articles)
- "title": the article title
- "content": full markdown content
- "is_new": true if this is a new article, false if updating an existing one"""


def route_new_document(new_doc_content: str, wiki_dir: Path) -> list[str]:
    """Route a new document against the wiki index to find affected articles.

    Reads index.md, sends it + the new document to the LLM, gets back
    a list of article filenames that need cross-referencing.

    Returns empty list if no index exists (signals: run full compilation).
    """
    index_path = wiki_dir / "index.md"
    if not index_path.exists():
        logger.info("[ROUTER] No index.md found — will run full compilation")
        return []

    index_content = index_path.read_text(encoding="utf-8")
    index_tokens = len(index_content) // 4  # rough estimate

    # Count total wiki tokens for comparison
    total_wiki_tokens = 0
    article_count = 0
    for md_file in wiki_dir.glob("*.md"):
        if md_file.name != "index.md":
            total_wiki_tokens += len(md_file.read_text(encoding="utf-8")) // 4
            article_count += 1

    raw = generate(
        system_prompt=ROUTING_SYSTEM_PROMPT,
        user_message=f"=== WIKI INDEX ===\n\n{index_content}\n\n{'='*60}\n\n=== NEW DOCUMENT ===\n\n{new_doc_content}",
        max_tokens=500,
        model=CLAUDE,
        phase="routing",
        label="route-new-document",
    )

    # Parse JSON response
    try:
        json_str = raw.strip()
        if "```" in json_str:
            json_str = json_str.split("```json")[-1].split("```")[0] if "```json" in json_str else json_str.split("```")[1].split("```")[0]
        selected = json.loads(json_str, strict=False)
        if not isinstance(selected, list):
            selected = []
    except (json.JSONDecodeError, IndexError) as e:
        logger.warning("[ROUTER] JSON parse error: %s — falling back to full compilation", e)
        return []

    # Calculate context savings
    selected_tokens = 0
    for fn in selected:
        fp = wiki_dir / fn
        if fp.exists():
            selected_tokens += len(fp.read_text(encoding="utf-8")) // 4

    new_doc_tokens = len(new_doc_content) // 4
    targeted_context = index_tokens + selected_tokens + new_doc_tokens
    full_context = total_wiki_tokens + new_doc_tokens
    saving_pct = ((full_context - targeted_context) / full_context * 100) if full_context > 0 else 0

    logger.info("[ROUTER] Document routed against index")
    logger.info("[ROUTER] Index: %d articles, ~%dK tokens", article_count, index_tokens // 1000)
    logger.info("[ROUTER] Selected %d articles: %s", len(selected), selected)
    logger.info("[ROUTER] Context for cross-reference: ~%dK tokens", targeted_context // 1000)
    logger.info("[ROUTER] vs full corpus: ~%dK tokens", full_context // 1000)
    logger.info("[ROUTER] Token saving this ingest: %.1f%%", saving_pct)

    return selected


def targeted_cross_reference(
    new_doc_name: str,
    new_doc_content: str,
    affected_articles: list[str],
    wiki_dir: Path,
    compilation_rules: str | None = None,
) -> tuple[list[str], list[str]]:
    """Targeted cross-reference: update only affected articles + create new article.

    Returns (updated_article_names, new_article_names).
    """
    # Load affected articles
    affected_parts = []
    affected_tokens = 0
    for fn in affected_articles:
        fp = wiki_dir / fn
        if fp.exists():
            content = fp.read_text(encoding="utf-8")
            affected_parts.append(f"=== EXISTING ARTICLE: {fn} ===\n\n{content}")
            affected_tokens += len(content) // 4

    new_doc_tokens = len(new_doc_content) // 4
    total_context = affected_tokens + new_doc_tokens

    # Calculate full corpus size for comparison
    full_corpus_tokens = 0
    for md_file in wiki_dir.glob("*.md"):
        if md_file.name != "index.md":
            full_corpus_tokens += len(md_file.read_text(encoding="utf-8")) // 4
    full_context = full_corpus_tokens + new_doc_tokens
    saving_pct = ((full_context - total_context) / full_context * 100) if full_context > 0 else 0

    logger.info("[CROSS-REF] Loading %d affected articles: ~%dK tokens", len(affected_articles), affected_tokens // 1000)
    logger.info("[CROSS-REF] New document: ~%dK tokens", new_doc_tokens // 1000)
    logger.info("[CROSS-REF] Total context: ~%dK tokens", total_context // 1000)
    logger.info("[CROSS-REF] vs full corpus: ~%dK tokens", full_context // 1000)
    logger.info("[CROSS-REF] Token saving: %.1f%%", saving_pct)

    affected_text = f"\n\n{'='*60}\n\n".join(affected_parts)

    prompt = CROSS_REF_SYSTEM_PROMPT
    if compilation_rules:
        prompt += f"\n\nDOMAIN-SPECIFIC RULES:\n{compilation_rules}"

    user_msg = (
        f"=== NEW DOCUMENT: {new_doc_name} ===\n\n{new_doc_content}\n\n"
        f"{'='*60}\n\n"
        f"=== EXISTING WIKI ARTICLES TO UPDATE ===\n\n{affected_text}"
    )

    articles = _generate_and_parse_json(
        system_prompt=prompt,
        user_message=user_msg,
        max_tokens=10000,
        phase="cross-ref",
        label=f"targeted {new_doc_name}",
    )

    updated_names = []
    new_names = []

    for article in articles:
        filename = article["filename"]
        title = article["title"]
        content = article["content"]
        is_new = article.get("is_new", filename not in set(affected_articles))

        filepath = wiki_dir / filename
        full_content = f"# {title}\n\n{content}" if not content.startswith(f"# {title}") else content
        filepath.write_text(full_content, encoding="utf-8")

        if is_new:
            new_names.append(filename)
        else:
            updated_names.append(filename)

    logger.info("[CROSS-REF] Articles updated: %s", updated_names)
    logger.info("[CROSS-REF] New articles written: %s", new_names)

    return updated_names, new_names


def update_index_entries(updated_article_names: list[str], wiki_dir: Path):
    """Partially update index.md for only the specified articles.

    Reads current index.md, regenerates entries for changed articles,
    appends entries for new articles, writes back.
    """
    index_path = wiki_dir / "index.md"
    if not index_path.exists():
        logger.info("[INDEX] No index.md to update — run build_index first")
        return

    index_content = index_path.read_text(encoding="utf-8")

    for article_name in updated_article_names:
        article_path = wiki_dir / article_name
        if not article_path.exists():
            logger.warning("[INDEX] Article %s not found on disk — skipping", article_name)
            continue

        article_content = article_path.read_text(encoding="utf-8")
        new_entry = generate_index_entry(article_name, article_content)

        # Check if this article already has an entry in index.md
        marker = f"### {article_name}"
        if marker in index_content:
            # Replace existing entry (from ### marker to next ### or end)
            parts = index_content.split(marker)
            before = parts[0]
            after = parts[1]

            # Find the next ### marker in 'after'
            next_marker_pos = after.find("\n### ")
            if next_marker_pos != -1:
                remaining = after[next_marker_pos:]
            else:
                remaining = ""

            index_content = before + new_entry + "\n\n" + remaining.lstrip("\n")
            logger.info("[INDEX] Updated entry: %s", article_name)
        else:
            # Append new entry
            index_content = index_content.rstrip() + "\n\n" + new_entry + "\n"
            logger.info("[INDEX] Appended new entry: %s", article_name)

    # Update article count and timestamp in header
    article_count = index_content.count("\n### ")
    timestamp = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    # Replace the header line
    lines = index_content.split("\n")
    for i, line in enumerate(lines):
        if line.startswith("Last updated:"):
            lines[i] = f"Last updated: {timestamp} | Articles: {article_count}"
            break
    index_content = "\n".join(lines)

    index_path.write_text(index_content, encoding="utf-8")
    logger.info("[INDEX] Partial update complete: %d entries touched", len(updated_article_names))
