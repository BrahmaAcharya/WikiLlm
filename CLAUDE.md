# RAG vs LLM Wiki — Comparison Demo

## What This Is
A demonstration of 5 failure modes of conventional RAG versus Andrej Karpathy's LLM Wiki approach, using ISRO space missions as the knowledge domain.

## Architecture
- **RAG pipeline**: `rag/` — paragraph chunking → sentence-transformers (all-MiniLM-L6-v2) → ChromaDB → Claude generation
- **Wiki pipeline**: `llm_wiki/` — LLM compiler reads all docs, synthesizes cross-linked wiki articles → linter heals conflicts → query loads full wiki context
- **Backend**: `app.py` — FastAPI with endpoints for both pipelines
- **Frontend**: `frontend/index.html` — side-by-side comparison UI (vanilla JS)
- **Tests**: `test_cases.py` — 5 test cases runnable from terminal

## Setup on a New Machine

```bash
# 1. Clone
git clone https://github.com/BrahmaAcharya/WikiLlm.git
cd WikiLlm

# 2. Create virtual environment
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
source .venv/bin/activate

# 3. Install dependencies
pip install -r requirements.txt

# 4. Set your Anthropic API key
#    Edit .env and replace the placeholder:
echo ANTHROPIC_API_KEY=sk-ant-your-key-here > .env

# 5. Run test suite (all 5 tests)
python test_cases.py

# Or run a single test (1-5)
python test_cases.py --test 1

# Or start fresh (clears vector store + wiki)
python test_cases.py --reset

# 6. Run the web UI
uvicorn app:app --reload
# Open http://localhost:8000
# Click "Initialize Both Pipelines" first, then select test cases
```

## The 5 Test Cases
1. **Cross-Document Synthesis** — tracing the 3-mission lunar water discovery arc
2. **Causal Chain** — why ISRO chose the south pole for Ch3
3. **Synonym Collapse** — "cost innovations" vs "frugal engineering" vs "low-budget high-science-return"
4. **Implicit Inference** — crewed lunar mission readiness (not in any source doc)
5. **Staleness / Lucas Critique** — Ch2 status contradicts between original and 2023 update (two-phase test)

## Key Directories
- `documents/` — 6 source documents (raw knowledge)
- `wiki/` — compiled wiki output (generated at runtime, gitignored)
- `chroma_db/` — vector store (generated at runtime, gitignored)
- `.env` — not required (AWS credentials configured via AWS CLI)

## Tech Stack
- LLM: Amazon Nova Lite via AWS Bedrock (amazon.nova-lite-v1:0)
- Embeddings: sentence-transformers all-MiniLM-L6-v2 (local)
- Vector store: ChromaDB (persistent, local)
- Backend: FastAPI
- Frontend: vanilla HTML/JS

## For Claude Code
When resuming work on this project, read this file and `test_cases.py` for full context on the 5 failure modes and how both pipelines are wired together.
