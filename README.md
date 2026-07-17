# IntelliFin — Bank Employee Copilot 🏦🤖

MVP for **هاكاثون امد** (Tuwaiq Academy · Alinma). An AI copilot that helps a bank
loan officer analyze a financing application: it reads the document (OCR), searches the
bank's internal policies (RAG), and recommends a decision with a risk level, debt-to-income
ratio, missing documents, and a policy-cited explanation.

## What actually works (the MVP)

| Slide claim | In this MVP |
|---|---|
| **OCR** — read documents | Extracts text from PDF/image (if OCR libs installed) or text/paste; regex field extraction |
| **RAG** — search bank policies | Real retrieval: policy docs → chunks → TF-IDF vectors → cosine similarity search |
| **GenAI / LLM** — generate answers | Real LLM if an API key is set; otherwise a deterministic rule-based generator so the demo never fails |
| **Decision support** | Rule engine → risk tier, decision, DBR, missing docs, confidence — all traceable to a policy section |
| **UI** | Dashboard matching the pitch mockup: application preview, AI response cards, grounded chat |

## Run it

Requires **Python 3.10+**.

**macOS / Linux:**
```bash
cd intellifin
./run.sh
```

**Windows:**
```bat
cd intellifin
run.bat
```

Then open **http://localhost:8000**. A demo application loads automatically; try the
sample applicants in the sidebar (low / medium / high risk / Arabic), upload a document,
or paste text.

> If `./run.sh` says "permission denied" on macOS/Linux, run `chmod +x run.sh` once first.

### Optional: real GenAI answers
The app works fully offline. To switch the summaries + chat to a real LLM:

```bash
export ANTHROPIC_API_KEY=sk-ant-...     # uses Claude
# or
export OPENAI_API_KEY=sk-...            # uses an OpenAI-compatible endpoint
```

### Optional: real OCR on PDFs/images
Uncomment the optional lines in `backend/requirements.txt` and install the `tesseract` binary.
Without them, PDFs fall back to text extraction and the `.txt`/paste/sample flows still work.

## Architecture

```
Document ──OCR──▶ fields ──┐
                           ├──▶ Rule engine ──▶ risk / decision / DBR / missing docs
Bank policies ──RAG──▶ top sections ──┘                 │
                                                        ▼
                                         GenAI/LLM (or fallback) ──▶ summary + grounded chat
```

- `backend/ocr.py` — text extraction + field parsing
- `backend/rag.py` — policy indexing + vector search
- `backend/analyzer.py` — policy-driven decision engine
- `backend/llm.py` — GenAI layer with offline fallback
- `backend/main.py` — FastAPI API + serves the dashboard
- `backend/policies/*.md` — the bank's internal policies (RAG knowledge base)
- `frontend/` — the dashboard UI

## Team
رغد سليمان الملق · رهف سليمان الملق · شموخ عيد التوم · وسمية سليمان الحربي
```
