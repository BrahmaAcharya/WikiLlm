"""Wiki compiler: reads source documents, synthesizes wiki articles via LLM."""

import os
from pathlib import Path

import anthropic
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent.parent / ".env")

DOCUMENTS_DIR = Path(__file__).parent.parent / "documents"
WIKI_DIR = Path(__file__).parent.parent / "wiki"
MODEL = "claude-sonnet-4-20250514"

COMPILER_SYSTEM_PROMPT = """You are a wiki compiler for a knowledge base about ISRO space missions.
You will receive the full text of multiple source documents. Your job is to synthesize them into
well-structured wiki articles that follow these rules:

1. CROSS-DOCUMENT SYNTHESIS: When multiple documents discuss related topics, create unified articles
   that trace connections explicitly. Do not just summarize each document separately.

2. CAUSAL CHAINS: When one mission's findings motivated or informed another mission's design,
   state this causal chain explicitly as a first-class fact. E.g., "Chandrayaan-1's hydroxyl
   detection at the south pole directly motivated Chandrayaan-2's DFSAR mapping of polar cold traps,
   which in turn informed Chandrayaan-3's landing site selection at 69.37°S."

3. SYNONYM NORMALIZATION: When different documents use different terms for the same concept,
   pick a canonical name and list all aliases. E.g., "ISRO Frugal Engineering Philosophy
   (also: frugal space science, cost-effective interplanetary exploration, low-budget high-science-return)".

4. EXPLICIT INFERENCES: When the combined evidence from multiple missions logically implies
   something not explicitly stated in any single document, state the inference explicitly with
   reasoning. E.g., "Based on demonstrated capabilities: soft landing (Ch3), deep-space navigation
   (Mangalyaan), precision orbital positioning (Aditya-L1) — ISRO has several prerequisites for
   crewed lunar missions, but life support systems are not evidenced in any mission."

5. CONFLICT RESOLUTION: If documents contain contradictory information (e.g., different status
   assessments, different dates, different measurements), resolve by preferring the most recent
   source and explicitly noting what changed. Discard the old claim; do not keep both.

6. BACKLINKS: Use [[Article Title]] notation to link between wiki articles.

Output format: Return a JSON array where each element has:
- "filename": the .md filename for this article (snake_case, e.g., "lunar_water_discovery.md")
- "title": the article title
- "content": the full markdown content of the article

Create these specific articles (plus any others you find necessary):
1. A "Lunar Water Discovery" article tracing the full three-mission progression (Ch1 → Ch2 → Ch3)
2. A "South Pole Landing Decision" article making the causal chain explicit
3. An "ISRO Frugal Engineering Philosophy" article normalizing all cost-related terminology
4. An "ISRO Capability Assessment" article with explicit inferences about readiness
5. Individual mission summary articles for each mission
6. A "Solar-Lunar Connection" article linking Aditya-L1 solar wind data to lunar water formation
7. Any other cross-cutting articles you find necessary

Be thorough. Each article should be substantial (500+ words for thematic articles, 300+ for mission summaries)."""


def read_all_documents(doc_dir: Path | None = None) -> str:
    """Read all .md files from documents directory and concatenate."""
    doc_dir = doc_dir or DOCUMENTS_DIR
    all_text = []
    for md_file in sorted(doc_dir.glob("*.md")):
        content = md_file.read_text(encoding="utf-8")
        all_text.append(f"=== SOURCE: {md_file.name} ===\n\n{content}")
    return "\n\n{'='*80}\n\n".join(all_text)


def compile_wiki(doc_dir: Path | None = None, wiki_dir: Path | None = None) -> list[str]:
    """Compile source documents into wiki articles.

    Returns list of filenames written.
    """
    import json

    doc_dir = doc_dir or DOCUMENTS_DIR
    wiki_dir = wiki_dir or WIKI_DIR
    wiki_dir.mkdir(parents=True, exist_ok=True)

    source_text = read_all_documents(doc_dir)

    client = anthropic.Anthropic()
    response = client.messages.create(
        model=MODEL,
        max_tokens=8192,
        system=COMPILER_SYSTEM_PROMPT,
        messages=[
            {
                "role": "user",
                "content": f"Here are the source documents to compile into a wiki:\n\n{source_text}",
            }
        ],
    )

    raw = response.content[0].text

    # Extract JSON from response (handle markdown code blocks)
    json_str = raw
    if "```json" in json_str:
        json_str = json_str.split("```json")[1].split("```")[0]
    elif "```" in json_str:
        json_str = json_str.split("```")[1].split("```")[0]

    articles = json.loads(json_str)

    written_files = []
    for article in articles:
        filename = article["filename"]
        title = article["title"]
        content = article["content"]

        filepath = wiki_dir / filename
        full_content = f"# {title}\n\n{content}" if not content.startswith(f"# {title}") else content
        filepath.write_text(full_content, encoding="utf-8")
        written_files.append(filename)

    return written_files


def clear_wiki(wiki_dir: Path | None = None):
    """Delete all wiki files."""
    wiki_dir = wiki_dir or WIKI_DIR
    if wiki_dir.exists():
        for f in wiki_dir.glob("*.md"):
            f.unlink()
