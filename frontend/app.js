const $ = (id) => document.getElementById(id);
let currentState = { fields: {}, analysis: {}, policies: [] };

// ---------- boot ----------
async function boot() {
  try {
    const h = await fetch("/api/health").then((r) => r.json());
    const badge = $("llmBadge");
    if (h.llm === "connected") {
      badge.textContent = "● LLM connected";
      badge.className = "badge badge-green";
    } else {
      badge.textContent = "● offline mode (rule engine)";
      badge.className = "badge badge-amber";
    }
  } catch { $("llmBadge").textContent = "● API unreachable"; }

  const samples = await fetch("/api/samples").then((r) => r.json());
  const list = $("sampleList");
  samples.forEach((s) => {
    const b = document.createElement("button");
    b.className = "sample-btn";
    b.textContent = s.label;
    b.onclick = () => { $("pasteArea").value = s.text; analyze({ text: s.text }); };
    list.appendChild(b);
  });
  // Auto-load the first sample so the dashboard isn't empty on open.
  if (samples[0]) { $("pasteArea").value = samples[0].text; analyze({ text: samples[0].text }); }
}

// ---------- analyze ----------
async function analyze({ text, file }) {
  const btn = $("analyzeBtn");
  btn.disabled = true; btn.textContent = "Analyzing…";
  try {
    const fd = new FormData();
    if (file) fd.append("file", file);
    else fd.append("text", text || "");
    const res = await fetch("/api/analyze", { method: "POST", body: fd }).then((r) => r.json());
    currentState = res;
    render(res);
  } catch (e) {
    alert("Analysis failed: " + e);
  } finally {
    btn.disabled = false; btn.textContent = "Run Copilot Analysis";
  }
}

const sar = (n) => (n || n === 0 ? "SAR " + Number(n).toLocaleString() : "—");

function render(res) {
  const f = res.fields, a = res.analysis;
  $("analysisCard").classList.remove("hidden");

  // preview panel (editable)
  $("f_name").value = f.applicant_name || "";
  $("f_id").value = f.national_id || "";
  $("f_income").value = f.monthly_income ?? "";
  $("f_loan").value = f.loan_amount ?? "";
  $("f_emp").value = f.employment || "";
  $("f_cert").value = f.salary_certificate_present ? "true" : "false";
  $("rowCert").className = f.salary_certificate_present ? "" : "warn";
  $("f_score").value = f.credit_score ?? "";

  // metrics
  const risk = a.risk_level;
  const riskEl = $("riskLevel");
  riskEl.textContent = (risk === "High" ? "⛔ " : risk === "Medium" ? "⚠️ " : "✅ ") + risk;
  riskEl.style.color = risk === "High" ? "var(--red)" : risk === "Medium" ? "var(--amber)" : "var(--green)";

  const decEl = $("decision");
  const approved = a.decision.startsWith("Approved");
  decEl.textContent = (approved ? "✓ " : "✗ ") + a.decision;
  decEl.style.color = a.decision.startsWith("Rejected") ? "var(--red)" : approved ? "var(--green)" : "var(--ink)";

  $("missingDocs").textContent = a.missing_documents.length ? "✗ " + a.missing_documents.join(", ") : "None";
  $("missingDocs").style.color = a.missing_documents.length ? "var(--red)" : "var(--green)";

  $("dbr").textContent = a.dbr_pct != null ? a.dbr_pct + "%" : "—";
  const pct = Math.min(a.dbr_pct || 0, 100);
  const bar = $("dbrBar");
  bar.style.width = pct + "%";
  bar.style.background = pct > 45 ? "var(--red)" : pct > 33 ? "var(--amber)" : "var(--green)";

  $("confidence").textContent = a.confidence + "% Confidence";

  if (a.relevant_policy) $("policy").textContent = a.relevant_policy.doc_title + " · " + a.relevant_policy.section;
  $("summaryBox").textContent = res.summary + (res.summary_source === "fallback" ? "  (rule-based)" : "");
  const refMatch = ($("pasteArea").value || "").match(/Ref:\s*([A-Z0-9\-]+)/i);
  $("ref").textContent = "Ref: " + (refMatch ? refMatch[1] : "—");
  $("ocrMethod").textContent = res.ocr_method ? "(" + res.ocr_method + ")" : "";
  $("chatLog").innerHTML = "";
}

// ---------- modal helpers ----------
function openModal(title, html) {
  $("modalTitle").textContent = title;
  $("modalBody").innerHTML = html;
  $("modal").classList.remove("hidden");
}
const esc = (s) => (s || "").replace(/[&<>]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;" }[c]));

// ---------- source modal ----------
$("viewSource").onclick = () => {
  const p = currentState.policies && currentState.policies[0];
  if (!p) return;
  openModal(p.doc_title + " · " + p.section, "<pre style='white-space:pre-wrap'>" + esc(p.text) + "</pre>");
};

// ---------- left navigation ----------
async function showPolicies() {
  const pols = await fetch("/api/policies").then((r) => r.json());
  const html = pols.map((p) =>
    `<div style="margin-bottom:16px"><div style="font-weight:700;color:#8b7cc4">${esc(p.section)}</div>` +
    `<div style="font-size:11px;color:#7b8794;margin-bottom:4px">${esc(p.doc_title)}</div>` +
    `<div style="white-space:pre-wrap">${esc(p.text)}</div></div>`
  ).join("<hr style='border:none;border-top:1px solid #eee;margin:12px 0'>");
  openModal("📘 Bank Policies — RAG Knowledge Base", html);
}

async function showApplications() {
  const s = await fetch("/api/samples").then((r) => r.json());
  const html = s.map((a) =>
    `<button class="modal-app" data-i="${s.indexOf(a)}" style="display:block;width:100%;text-align:left;` +
    `background:#f7f2ee;border:1px solid #e6e0da;border-radius:8px;padding:12px;margin-bottom:10px;cursor:pointer">` +
    `<b>${esc(a.label)}</b><br><span style="font-size:11px;color:#7b8794">${esc(a.id)}</span></button>`
  ).join("");
  openModal("📄 Loan Applications", html);
  document.querySelectorAll(".modal-app").forEach((btn) => {
    btn.onclick = () => {
      const a = s[+btn.dataset.i];
      $("pasteArea").value = a.text;
      $("modal").classList.add("hidden");
      analyze({ text: a.text });
    };
  });
}

function navigate(view) {
  if (view === "policies") return showPolicies();
  if (view === "applications") return showApplications();
  if (view === "documents") {
    $("fileInput").click();
    return;
  }
  if (view === "reports") {
    if (currentState.analysis && currentState.analysis.decision) downloadReport();
    else alert("Analyze an application first, then a report can be generated.");
    return;
  }
  // copilot / dashboard = the main working view, already visible.
}

document.querySelectorAll(".nav-item").forEach((item) => {
  item.onclick = () => {
    document.querySelectorAll(".nav-item").forEach((n) => n.classList.remove("active"));
    item.classList.add("active");
    navigate(item.dataset.view);
  };
});
$("modalClose").onclick = () => $("modal").classList.add("hidden");
$("modal").onclick = (e) => { if (e.target.id === "modal") $("modal").classList.add("hidden"); };

// ---------- chat ----------
async function sendChat() {
  const q = $("chatInput").value.trim();
  if (!q) return;
  $("chatInput").value = "";
  addMsg(q, "chat-q");
  const res = await fetch("/api/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ question: q, fields: currentState.fields, analysis: currentState.analysis }),
  }).then((r) => r.json());
  addMsg(res.answer, "chat-a", res.source);
}
function addMsg(text, cls, source) {
  const d = document.createElement("div");
  d.className = "chat-msg " + cls;
  d.textContent = text;
  if (source) {
    const s = document.createElement("span");
    s.className = "src";
    s.textContent = source === "fallback" ? "grounded · rule engine" : "grounded · LLM";
    d.appendChild(s);
  }
  $("chatLog").appendChild(d);
  d.scrollIntoView({ behavior: "smooth" });
}
// ---------- editable fields: re-analyze after corrections ----------
function collectEditedFields() {
  const num = (v) => {
    v = (v || "").toString().replace(/[^\d]/g, "");
    return v ? parseInt(v, 10) : null;
  };
  return {
    ...currentState.fields, // keep fields not shown in the UI (obligations, tenure)
    applicant_name: $("f_name").value.trim() || null,
    national_id: $("f_id").value.trim() || null,
    monthly_income: num($("f_income").value),
    loan_amount: num($("f_loan").value),
    employment: $("f_emp").value.trim() || null,
    credit_score: num($("f_score").value),
    salary_certificate_present: $("f_cert").value === "true",
  };
}

async function reanalyze() {
  const btn = $("reanalyzeBtn");
  btn.disabled = true;
  btn.textContent = "↻ Updating…";
  try {
    const res = await fetch("/api/reanalyze", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ fields: collectEditedFields() }),
    }).then((r) => r.json());
    currentState = res;
    render(res);
  } catch (e) {
    alert("Update failed: " + e);
  } finally {
    btn.disabled = false;
    btn.textContent = "↻ Update analysis";
  }
}
$("reanalyzeBtn").onclick = reanalyze;
// Toggle the missing-doc row color live when the cert dropdown changes.
$("f_cert").addEventListener("change", () => {
  $("rowCert").className = $("f_cert").value === "true" ? "" : "warn";
});

// ---------- PDF report ----------
async function downloadReport() {
  const btn = $("reportPill");
  if (!currentState.analysis || !currentState.analysis.decision) return;
  btn.disabled = true;
  const label = btn.textContent;
  btn.textContent = "🧾 Generating…";
  try {
    const res = await fetch("/api/report", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        fields: currentState.fields,
        analysis: currentState.analysis,
        summary: currentState.summary,
      }),
    });
    if (!res.ok) throw new Error(await res.text());
    const blob = await res.blob();
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    const name = (currentState.fields.applicant_name || "application").replace(/\s+/g, "_");
    a.download = `IntelliFin_Report_${name}.pdf`;
    a.click();
    URL.revokeObjectURL(url);
  } catch (e) {
    alert("Report failed: " + e);
  } finally {
    btn.disabled = false;
    btn.textContent = label;
  }
}
$("reportPill").onclick = downloadReport;

$("chatSend").onclick = sendChat;
$("chatInput").addEventListener("keydown", (e) => { if (e.key === "Enter") sendChat(); });

// ---------- upload / analyze buttons ----------
$("fileInput").addEventListener("change", (e) => {
  const file = e.target.files[0];
  if (file) analyze({ file });
});
$("analyzeBtn").onclick = () => {
  const file = $("fileInput").files[0];
  if (file) analyze({ file });
  else analyze({ text: $("pasteArea").value });
};

boot();
