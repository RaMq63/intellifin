"""
IntelliFin — Bank Employee Copilot API.

Endpoints
  GET  /                -> serves the dashboard
  GET  /api/health      -> status + whether a real LLM is wired up
  GET  /api/samples     -> demo loan applications
  POST /api/analyze     -> OCR + RAG + rule engine + GenAI summary on an application
  POST /api/chat        -> grounded Q&A about an analyzed application
"""

import json
from pathlib import Path

from fastapi import FastAPI, UploadFile, File, Form, Body
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles

import ocr
import analyzer
import llm
import report
from rag import engine as rag

FRONTEND = Path(__file__).parent.parent / "frontend"
SAMPLES = Path(__file__).parent.parent / "sample_data" / "samples.json"

app = FastAPI(title="IntelliFin — Bank Employee Copilot")


def _pipeline(text, prefilled=None):
    """Shared OCR->extract->RAG->analyze->summarize pipeline."""
    # Regex extraction (always works offline) is the base.
    fields = ocr.parse_fields(text)
    # If an LLM is available, let it re-extract from the raw (possibly noisy /
    # Arabic) OCR text — it's far more robust — and override the regex values.
    extract_source = "regex"
    if llm.llm_available():
        llm_fields = llm.extract_fields(text)
        if llm_fields:
            fields.update(llm_fields)
            extract_source = "llm"
    if prefilled:
        # Allow the UI to override / fill fields the OCR missed.
        for k, v in prefilled.items():
            if v not in (None, ""):
                fields[k] = v
    return _finish(fields, extract_source)


def _coerce_fields(f):
    """Normalize types coming from the editable UI (strings -> ints/bool)."""
    out = dict(f)

    def to_int(x):
        try:
            return int(float(str(x).replace(",", "").strip()))
        except (TypeError, ValueError):
            return None

    for k in ("monthly_income", "loan_amount", "credit_score",
              "existing_obligations", "employment_tenure_months"):
        if k in out:
            out[k] = to_int(out[k])
    out["existing_obligations"] = out.get("existing_obligations") or 0
    out["salary_certificate_present"] = bool(out.get("salary_certificate_present"))
    return out


def _finish(fields, extract_source):
    """RAG -> analyze -> summarize, shared by fresh analysis and manual edits."""
    query = " ".join(str(v) for v in [
        "loan financing eligibility risk",
        fields.get("employment"),
        "credit score debt ratio salary certificate",
    ] if v)
    policies = rag.search(query, k=3)
    analysis = analyzer.analyze(fields, policies)
    summary = llm.summarize(fields, analysis, policies)
    return {
        "fields": fields,
        "analysis": analysis,
        "policies": policies,
        "summary": summary["summary"],
        "summary_source": summary["source"],
        "extract_source": extract_source,
    }


@app.get("/api/health")
def health():
    return {
        "status": "ok",
        "llm": "connected" if llm.llm_available() else "offline-fallback",
        "policies_indexed": len(rag.chunks),
    }


@app.get("/api/samples")
def samples():
    return json.loads(SAMPLES.read_text(encoding="utf-8"))


@app.get("/api/policies")
def policies():
    """The full RAG knowledge base — powers the 'Policies' tab."""
    return [
        {"doc_title": c.doc_title, "section": c.section, "text": c.text}
        for c in rag.chunks
    ]


@app.post("/api/analyze")
async def analyze_endpoint(
    file: UploadFile = File(None),
    text: str = Form(None),
):
    ocr_method = "text"
    if file is not None:
        data = await file.read()
        extracted = ocr.extract_text(file.filename, data)
        raw_text, ocr_method = extracted["text"], extracted["method"]
    else:
        raw_text = text or ""

    result = _pipeline(raw_text)
    result["ocr_method"] = ocr_method
    return result


@app.post("/api/reanalyze")
def reanalyze_endpoint(payload: dict = Body(...)):
    """Recompute the decision after a loan officer corrects OCR-extracted fields."""
    fields = _coerce_fields(payload.get("fields", {}))
    result = _finish(fields, extract_source="manual")
    result["ocr_method"] = "manual-edit"
    return result


@app.post("/api/report")
def report_endpoint(payload: dict = Body(...)):
    fields = payload.get("fields", {})
    analysis = payload.get("analysis", {})
    summary = payload.get("summary", "")
    pdf = report.build_report(fields, analysis, summary)
    name = (fields.get("applicant_name") or "application").replace(" ", "_")
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="IntelliFin_Report_{name}.pdf"'},
    )


@app.post("/api/chat")
def chat_endpoint(payload: dict = Body(...)):
    question = payload.get("question", "")
    fields = payload.get("fields", {})
    analysis = payload.get("analysis", {})
    # Re-retrieve policies relevant to the specific question for a grounded answer.
    policies = rag.search(question or "bank policy", k=3)
    result = llm.chat(question, fields, analysis, policies)
    result["policies"] = policies
    return result


# --- Static frontend (mounted last so /api/* wins) ---
@app.get("/")
def index():
    return FileResponse(FRONTEND / "index.html")


app.mount("/", StaticFiles(directory=FRONTEND), name="static")
