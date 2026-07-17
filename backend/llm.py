"""
Optional GenAI layer.

If an API key is present in the environment, we call a real LLM (Anthropic or
OpenAI-compatible) to write the natural-language summary and answer chat questions
grounded in the retrieved policy sections (RAG).

If no key / no internet, we fall back to a deterministic template generator so the
demo ALWAYS produces a coherent, policy-grounded answer.

Env vars:
  ANTHROPIC_API_KEY  -> uses Claude (claude-sonnet-5 by default)
  OPENAI_API_KEY     -> uses OpenAI-compatible chat completions
  INTELLIFIN_MODEL   -> override model id
"""

import json
import os
import ssl
import urllib.request

# macOS Python installs often ship without CA certs, breaking HTTPS to LLM APIs.
# Use certifi's bundle when available so every provider call verifies correctly.
try:
    import certifi
    _SSL_CTX = ssl.create_default_context(cafile=certifi.where())
except Exception:
    _SSL_CTX = ssl.create_default_context()


def _http_json(url, headers, payload, timeout=30):
    # Some providers (e.g. Groq behind Cloudflare) reject the default
    # "Python-urllib" user-agent with a 403, so send a normal one.
    headers = {"User-Agent": "IntelliFin/1.0", **headers}
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), headers=headers, method="POST"
    )
    with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _call_anthropic(system, user):
    key = os.environ.get("ANTHROPIC_API_KEY")
    model = os.environ.get("INTELLIFIN_MODEL", "claude-sonnet-5")
    data = _http_json(
        "https://api.anthropic.com/v1/messages",
        {
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        {
            "model": model,
            "max_tokens": 700,
            "system": system,
            "messages": [{"role": "user", "content": user}],
        },
    )
    return "".join(block.get("text", "") for block in data.get("content", [])).strip()


def _call_openai(system, user):
    key = os.environ.get("OPENAI_API_KEY")
    model = os.environ.get("INTELLIFIN_MODEL", "gpt-4o-mini")
    base = os.environ.get("OPENAI_BASE_URL", "https://api.openai.com/v1")
    data = _http_json(
        f"{base}/chat/completions",
        {"Authorization": f"Bearer {key}", "content-type": "application/json"},
        {
            "model": model,
            "max_tokens": 700,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        },
    )
    return data["choices"][0]["message"]["content"].strip()


def _call_xai(system, user):
    # xAI (Grok) exposes an OpenAI-compatible chat-completions endpoint.
    key = os.environ.get("XAI_API_KEY")
    model = os.environ.get("INTELLIFIN_MODEL", "grok-4")
    data = _http_json(
        "https://api.x.ai/v1/chat/completions",
        {"Authorization": f"Bearer {key}", "content-type": "application/json"},
        {
            "model": model,
            "max_tokens": 700,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        },
    )
    return data["choices"][0]["message"]["content"].strip()


def _call_groq(system, user):
    # Groq is an OpenAI-compatible fast-inference host (Llama, etc.).
    key = os.environ.get("GROQ_API_KEY")
    model = os.environ.get("INTELLIFIN_MODEL", "llama-3.3-70b-versatile")
    data = _http_json(
        "https://api.groq.com/openai/v1/chat/completions",
        {"Authorization": f"Bearer {key}", "content-type": "application/json"},
        {
            "model": model,
            "max_tokens": 700,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
        },
    )
    return data["choices"][0]["message"]["content"].strip()


def llm_available():
    return bool(
        os.environ.get("ANTHROPIC_API_KEY")
        or os.environ.get("XAI_API_KEY")
        or os.environ.get("GROQ_API_KEY")
        or os.environ.get("OPENAI_API_KEY")
    )


def _generate(system, user):
    try:
        if os.environ.get("ANTHROPIC_API_KEY"):
            return _call_anthropic(system, user), "llm"
        if os.environ.get("XAI_API_KEY"):
            return _call_xai(system, user), "llm"
        if os.environ.get("GROQ_API_KEY"):
            return _call_groq(system, user), "llm"
        if os.environ.get("OPENAI_API_KEY"):
            return _call_openai(system, user), "llm"
    except Exception as e:
        return None, f"llm-error: {e}"
    return None, "fallback"


SYSTEM = (
    "You are IntelliFin, an AI copilot for bank loan officers. "
    "Answer ONLY using the provided bank policy excerpts and application data. "
    "Be concise, cite the policy section, and never invent facts. "
    "You may answer in the language of the user's question (Arabic or English)."
)

_EXTRACT_SYSTEM = (
    "You extract structured data from bank loan-application documents. "
    "The text may be noisy OCR output in Arabic or English with garbled separators. "
    "Return ONLY a single JSON object — no prose, no code fences."
)

_EXTRACT_KEYS = [
    "applicant_name", "national_id", "monthly_income", "loan_amount",
    "employment", "employment_tenure_months", "credit_score",
    "existing_obligations", "salary_certificate_present",
]


def extract_fields(raw_text):
    """Use the LLM to pull structured fields out of noisy OCR text (Arabic or
    English). Returns a dict of the recognized fields, or None if no LLM / on error."""
    if not raw_text or not raw_text.strip():
        return None
    user = (
        "Extract these fields from the loan application below and return JSON with exactly "
        "these keys: applicant_name (string), national_id (string), monthly_income (integer SAR), "
        "loan_amount (integer SAR), employment (string), employment_tenure_months (integer), "
        "credit_score (integer), existing_obligations (integer SAR), "
        "salary_certificate_present (boolean — false if the document says missing / غير موجود). "
        "Use null for anything you cannot find. Convert Arabic names to readable text.\n\n"
        "DOCUMENT:\n" + raw_text[:4000]
    )
    out, source = _generate(_EXTRACT_SYSTEM, user)
    if not out:
        return None
    try:
        start, end = out.find("{"), out.rfind("}")
        if start == -1 or end == -1:
            return None
        data = json.loads(out[start:end + 1])
    except Exception:
        return None
    # Keep only recognized keys with non-null values.
    return {k: data[k] for k in _EXTRACT_KEYS if k in data and data[k] not in (None, "")}


def summarize(fields, analysis, policies):
    """Natural-language summary of the credit decision."""
    ctx = _context_block(fields, analysis, policies)
    user = (
        f"{ctx}\n\nWrite a 3-4 sentence professional summary for the loan officer: "
        "state the recommended decision, the main risk drivers, and the required next step. "
        "Cite the relevant policy section."
    )
    out, source = _generate(SYSTEM, user)
    if out:
        return {"summary": out, "source": source}
    return {"summary": _fallback_summary(fields, analysis), "source": "fallback"}


def chat(question, fields, analysis, policies):
    """Grounded Q&A about the application."""
    ctx = _context_block(fields, analysis, policies)
    user = f"{ctx}\n\nLoan officer question: {question}\n\nAnswer grounded in the policy excerpts above."
    out, source = _generate(SYSTEM, user)
    if out:
        return {"answer": out, "source": source}
    return {"answer": _fallback_chat(question, fields, analysis, policies), "source": "fallback"}


def _context_block(fields, analysis, policies):
    pol = "\n".join(f"- [{p['doc_title']} · {p['section']}] {p['text'][:400]}" for p in policies)
    return (
        "APPLICATION DATA:\n" + json.dumps(fields, ensure_ascii=False, indent=2) +
        "\n\nSYSTEM ANALYSIS:\n" + json.dumps(analysis, ensure_ascii=False, indent=2) +
        "\n\nRELEVANT BANK POLICY EXCERPTS:\n" + pol
    )


def _fallback_summary(fields, analysis):
    name = fields.get("applicant_name") or "The applicant"
    dbr = analysis.get("dbr_pct")
    parts = [f"Recommended decision: {analysis['decision']} (risk: {analysis['risk_level']}, "
             f"confidence {analysis['confidence']}%)."]
    if dbr is not None:
        parts.append(f"{name}'s debt burden ratio is {dbr}%.")
    if analysis["missing_documents"]:
        parts.append("Required before disbursement: " + ", ".join(analysis["missing_documents"]) + ".")
    rp = analysis.get("relevant_policy")
    if rp:
        parts.append(f"See {rp['doc_title']} — {rp['section']}.")
    return " ".join(parts)


def _fallback_chat(question, fields, analysis, policies):
    # Very small keyword router over the retrieved policy excerpts.
    q = question.lower()
    if any(w in q for w in ["decision", "approve", "reject", "قرار", "موافقة", "رفض"]):
        return _fallback_summary(fields, analysis)
    if any(w in q for w in ["risk", "مخاطر", "خطر"]):
        return f"Risk level is {analysis['risk_level']}. Drivers: " + " ".join(analysis["reasons"][:3])
    if any(w in q for w in ["document", "missing", "مستند", "ناقص", "شهادة"]):
        md = analysis["missing_documents"]
        return ("Missing documents: " + ", ".join(md)) if md else "All required documents are present (KYC 2.1)."
    if any(w in q for w in ["dbr", "ratio", "income", "نسبة", "دخل", "الالتزام"]):
        return f"Debt burden ratio is {analysis['dbr_pct']}% (estimated installment SAR {analysis['estimated_installment']}/mo). Cap is 45% per Policy 4.2."
    # Default: surface the most relevant policy text.
    if policies:
        p = policies[0]
        return f"Per {p['doc_title']} — {p['section']}: {p['text'][:300]}"
    return "I could not find a relevant policy for that question."
