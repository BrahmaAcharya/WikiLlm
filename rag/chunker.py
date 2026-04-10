"""Paragraph-level text splitting for RAG pipeline."""

import re
from pathlib import Path


def chunk_document(text: str, source: str, min_chars: int = 50) -> list[dict]:
    """Split text into paragraph-level chunks.

    Splits on double newlines, filters out chunks below min_chars,
    and returns a list of dicts with 'text' and 'source' keys.
    """
    paragraphs = re.split(r"\n\s*\n", text)
    chunks = []
    for para in paragraphs:
        cleaned = para.strip()
        if len(cleaned) >= min_chars:
            chunks.append({"text": cleaned, "source": source})
    return chunks


def chunk_file(filepath: str | Path, min_chars: int = 50) -> list[dict]:
    """Read a markdown file and return paragraph chunks."""
    path = Path(filepath)
    text = path.read_text(encoding="utf-8")
    return chunk_document(text, source=path.name, min_chars=min_chars)


def chunk_directory(directory: str | Path, min_chars: int = 50) -> list[dict]:
    """Chunk all .md files in a directory."""
    dirpath = Path(directory)
    all_chunks = []
    for md_file in sorted(dirpath.glob("*.md")):
        all_chunks.extend(chunk_file(md_file, min_chars=min_chars))
    return all_chunks
