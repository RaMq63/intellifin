"""
PDF credit-decision report generator for IntelliFin.

Turns an analyzed application into a downloadable, bank-style PDF report — the real
artifact behind the "Report Generated" tile in the UI. Built with reportlab (pure
Python, no system binary). Applicant/analysis data is English so the PDF renders
cleanly without Arabic RTL shaping.
"""

import io
import re
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, HRFlowable,
)

NAVY = colors.HexColor("#14213d")
PURPLE = colors.HexColor("#8b7cc4")
GREEN = colors.HexColor("#1f9d63")
AMBER = colors.HexColor("#d98a17")
RED = colors.HexColor("#c0392b")
LINE = colors.HexColor("#e6e0da")


def _latin(s):
    """Keep the Latin/English half of bilingual text — reportlab's core fonts have no
    Arabic glyphs, so Arabic would render as boxes. Drops Arabic runs and tidies the
    leftover separators (— / •) so the English text reads cleanly."""
    if not isinstance(s, str):
        return s
    s = re.sub(r"[؀-ۿݐ-ݿﭐ-﷿ﹰ-﻿]+", "", s)
    s = re.sub(r"\s*[—–/]\s*(?=$|[—–/.,;:)])", "", s)  # separator before end/punct
    s = re.sub(r"[—–/]\s*$", "", s).strip()             # trailing separator
    return re.sub(r"\s{2,}", " ", s)


def _risk_color(level):
    return {"Low": GREEN, "Medium": AMBER, "High": RED}.get(level, NAVY)


def _sar(n):
    return f"SAR {n:,.0f}" if isinstance(n, (int, float)) else "—"


def build_report(fields: dict, analysis: dict, summary: str) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm, topMargin=16 * mm, bottomMargin=16 * mm,
        title="IntelliFin Credit Decision Report",
    )
    styles = getSampleStyleSheet()
    h_title = ParagraphStyle("t", parent=styles["Title"], textColor=NAVY, fontSize=20, spaceAfter=2)
    h_sub = ParagraphStyle("s", parent=styles["Normal"], textColor=colors.grey, fontSize=9)
    h_sec = ParagraphStyle("sec", parent=styles["Heading2"], textColor=NAVY, fontSize=12, spaceBefore=12, spaceAfter=4)
    body = ParagraphStyle("b", parent=styles["Normal"], fontSize=10, leading=15)
    story = []

    # Header
    story.append(Paragraph("IntelliFin — Credit Decision Report", h_title))
    story.append(Paragraph(
        f"Bank Employee Copilot &nbsp;•&nbsp; Generated {datetime.now():%Y-%m-%d %H:%M} "
        f"&nbsp;•&nbsp; Confidence {analysis.get('confidence','—')}%", h_sub))
    story.append(Spacer(1, 6))
    story.append(HRFlowable(width="100%", color=LINE, thickness=1))

    # Decision banner
    risk = analysis.get("risk_level", "—")
    banner = Table(
        [[Paragraph(f"<b>RECOMMENDED DECISION</b><br/><font size=14>{analysis.get('decision','—')}</font>", body),
          Paragraph(f"<b>RISK LEVEL</b><br/><font size=14 color='{_risk_color(risk).hexval()}'>{risk}</font>", body),
          Paragraph(f"<b>DEBT-TO-INCOME</b><br/><font size=14>{analysis.get('dbr_pct','—')}%</font>", body)]],
        colWidths=[70 * mm, 45 * mm, 45 * mm],
    )
    banner.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#f7f2ee")),
        ("BOX", (0, 0), (-1, -1), 0.5, LINE),
        ("INNERGRID", (0, 0), (-1, -1), 0.5, LINE),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 10), ("BOTTOMPADDING", (0, 0), (-1, -1), 10),
        ("LEFTPADDING", (0, 0), (-1, -1), 10),
    ]))
    story.append(Spacer(1, 10))
    story.append(banner)

    # Applicant details
    story.append(Paragraph("Applicant Details", h_sec))
    cert = "Provided" if fields.get("salary_certificate_present") else "MISSING"
    rows = [
        ["Applicant Name", fields.get("applicant_name") or "—", "National ID", fields.get("national_id") or "—"],
        ["Monthly Income", _sar(fields.get("monthly_income")), "Loan Amount", _sar(fields.get("loan_amount"))],
        ["Employment", fields.get("employment") or "—", "Credit Score", fields.get("credit_score") or "—"],
        ["Est. Installment", _sar(analysis.get("estimated_installment")), "Salary Certificate", cert],
    ]
    tbl = Table(rows, colWidths=[35 * mm, 55 * mm, 35 * mm, 40 * mm])
    tbl.setStyle(TableStyle([
        ("FONTSIZE", (0, 0), (-1, -1), 9.5),
        ("TEXTCOLOR", (0, 0), (0, -1), colors.grey), ("TEXTCOLOR", (2, 0), (2, -1), colors.grey),
        ("FONTNAME", (1, 0), (1, -1), "Helvetica-Bold"), ("FONTNAME", (3, 0), (3, -1), "Helvetica-Bold"),
        ("LINEBELOW", (0, 0), (-1, -2), 0.4, LINE),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    story.append(tbl)

    # Missing documents
    md = analysis.get("missing_documents") or []
    if md:
        story.append(Paragraph("Required Before Disbursement", h_sec))
        for d in md:
            story.append(Paragraph(f"• {d}", body))

    # Reasoning
    story.append(Paragraph("Decision Rationale (policy-cited)", h_sec))
    for r in analysis.get("reasons", []):
        story.append(Paragraph(f"• {r}", body))

    # Summary
    if summary:
        story.append(Paragraph("Summary", h_sec))
        story.append(Paragraph(_latin(summary), body))

    # Policy reference
    rp = analysis.get("relevant_policy")
    if rp:
        story.append(Spacer(1, 8))
        story.append(HRFlowable(width="100%", color=LINE, thickness=1))
        story.append(Paragraph(
            f"<font color='{PURPLE.hexval()}'>Relevant policy:</font> "
            f"{_latin(rp['doc_title'])} — {_latin(rp['section'])}", h_sub))

    story.append(Spacer(1, 6))
    story.append(Paragraph(
        "Generated by IntelliFin Bank Employee Copilot. AI-assisted recommendation for a "
        "loan officer — final approval remains with the authorized bank employee.", h_sub))

    doc.build(story)
    return buf.getvalue()
