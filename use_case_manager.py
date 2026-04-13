"""Use case manager: CRUD for use cases with JSON persistence."""

import json
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path

from rag.vector_store import clear as clear_collection

BASE_DIR = Path(__file__).parent
DATA_DIR = BASE_DIR / "data"
CONFIG_FILE = BASE_DIR / "use_cases.json"
OLD_DOCUMENTS_DIR = BASE_DIR / "documents"
OLD_WIKI_DIR = BASE_DIR / "wiki"


def _slugify(name: str) -> str:
    """Convert a name to a URL-safe slug."""
    slug = name.lower().strip()
    slug = re.sub(r"[^a-z0-9]+", "-", slug)
    slug = slug.strip("-")
    return slug or "unnamed"


def _collection_name(slug: str) -> str:
    """Convert slug to a valid ChromaDB collection name (alphanumeric + underscores)."""
    name = slug.replace("-", "_")
    # ChromaDB requires 3-63 chars, start/end with alphanumeric
    if len(name) < 3:
        name = name + "_uc"
    return name[:63]


def load_config() -> dict:
    """Load use cases config from disk."""
    if CONFIG_FILE.exists():
        return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    return {"use_cases": []}


def save_config(config: dict):
    """Write use cases config to disk."""
    CONFIG_FILE.write_text(json.dumps(config, indent=2), encoding="utf-8")


def list_use_cases() -> list[dict]:
    """Return all use cases."""
    return load_config()["use_cases"]


def get_use_case(use_case_id: str) -> dict | None:
    """Look up a use case by ID."""
    for uc in load_config()["use_cases"]:
        if uc["id"] == use_case_id:
            return uc
    return None


def get_paths(use_case_id: str) -> tuple[Path, Path, str]:
    """Resolve a use case's directories and collection name.

    Returns (doc_dir, wiki_dir, collection_name) as absolute paths.
    Raises ValueError if use case not found.
    """
    uc = get_use_case(use_case_id)
    if not uc:
        raise ValueError(f"Use case '{use_case_id}' not found")
    doc_dir = BASE_DIR / uc["doc_dir"]
    wiki_dir = BASE_DIR / uc["wiki_dir"]
    return doc_dir, wiki_dir, uc["collection_name"]


def create_use_case(name: str) -> dict:
    """Create a new use case. Returns the created use case dict."""
    config = load_config()
    slug = _slugify(name)

    # Ensure unique ID
    existing_ids = {uc["id"] for uc in config["use_cases"]}
    final_id = slug
    counter = 1
    while final_id in existing_ids:
        counter += 1
        final_id = f"{slug}-{counter}"

    doc_dir = f"data/{final_id}/documents"
    wiki_dir = f"data/{final_id}/wiki"

    # Create directories
    (BASE_DIR / doc_dir).mkdir(parents=True, exist_ok=True)
    (BASE_DIR / wiki_dir).mkdir(parents=True, exist_ok=True)

    uc = {
        "id": final_id,
        "name": name,
        "doc_dir": doc_dir,
        "wiki_dir": wiki_dir,
        "collection_name": _collection_name(final_id),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "empty",
    }

    config["use_cases"].append(uc)
    save_config(config)
    return uc


def delete_use_case(use_case_id: str) -> bool:
    """Delete a use case and all its data. Returns True if found and deleted."""
    config = load_config()
    uc = None
    for i, item in enumerate(config["use_cases"]):
        if item["id"] == use_case_id:
            uc = config["use_cases"].pop(i)
            break

    if not uc:
        return False

    # Delete ChromaDB collection
    try:
        clear_collection(uc["collection_name"])
    except Exception:
        pass

    # Delete data directory
    data_path = BASE_DIR / "data" / use_case_id
    if data_path.exists():
        shutil.rmtree(data_path)

    save_config(config)
    return True


def update_status(use_case_id: str, status: str):
    """Update a use case's status field."""
    config = load_config()
    for uc in config["use_cases"]:
        if uc["id"] == use_case_id:
            uc["status"] = status
            save_config(config)
            return
    raise ValueError(f"Use case '{use_case_id}' not found")


def migrate_if_needed():
    """One-time migration: create ISRO use case from legacy documents/ folder."""
    if CONFIG_FILE.exists():
        return  # Already migrated

    if not OLD_DOCUMENTS_DIR.exists():
        # No legacy data, just create empty config
        save_config({"use_cases": []})
        return

    # Check if there are any .md files to migrate
    md_files = list(OLD_DOCUMENTS_DIR.glob("*.md"))
    if not md_files:
        save_config({"use_cases": []})
        return

    # Create the ISRO use case
    slug = "isro-missions"
    doc_dir = f"data/{slug}/documents"
    wiki_dir = f"data/{slug}/wiki"

    (BASE_DIR / doc_dir).mkdir(parents=True, exist_ok=True)
    (BASE_DIR / wiki_dir).mkdir(parents=True, exist_ok=True)

    # Copy document files
    for md_file in md_files:
        dest = BASE_DIR / doc_dir / md_file.name
        shutil.copy2(md_file, dest)

    # Copy wiki files if they exist
    if OLD_WIKI_DIR.exists():
        for md_file in OLD_WIKI_DIR.glob("*.md"):
            dest = BASE_DIR / wiki_dir / md_file.name
            shutil.copy2(md_file, dest)

    uc = {
        "id": slug,
        "name": "ISRO Missions",
        "doc_dir": doc_dir,
        "wiki_dir": wiki_dir,
        "collection_name": _collection_name(slug),
        "created_at": datetime.now(timezone.utc).isoformat(),
        "status": "ready" if (BASE_DIR / wiki_dir).glob("*.md") else "empty",
    }

    save_config({"use_cases": [uc]})
