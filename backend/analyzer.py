"""
Decision engine for IntelliFin.

Given the extracted application fields + retrieved policy sections, it computes:
- debt-to-income ratio (DBR)
- missing documents
- risk level (LOW / MEDIUM / HIGH)
- recommended decision (Approve / Approve with Conditions / Reject)
- a confidence score and human-readable reasons

The thresholds are driven by the bank policies in policies/*.md, so the numbers you
see in the UI are traceable to a real rule, not hard-coded per applicant.
"""

ANNUAL_RATE = 0.05
DEFAULT_TERM_MONTHS = 60


def _installment(loan_amount, term_months=DEFAULT_TERM_MONTHS, annual_rate=ANNUAL_RATE):
    if not loan_amount:
        return 0
    r = annual_rate / 12
    n = term_months
    if r == 0:
        return loan_amount / n
    factor = r * (1 + r) ** n / ((1 + r) ** n - 1)
    return loan_amount * factor


def analyze(fields: dict, policies: list) -> dict:
    income = fields.get("monthly_income") or 0
    loan = fields.get("loan_amount") or 0
    score = fields.get("credit_score")
    tenure = fields.get("employment_tenure_months")
    obligations = fields.get("existing_obligations") or 0
    salary_cert = fields.get("salary_certificate_present", False)

    installment = _installment(loan)
    total_monthly = installment + obligations
    dbr = (total_monthly / income) if income else None
    dbr_pct = round(dbr * 100) if dbr is not None else None

    reasons = []
    risk_points = 0  # higher = riskier

    # --- Debt burden ratio (Consumer Finance Policy 4.2 / Risk 5.2) ---
    if dbr is not None:
        if dbr > 0.45:
            risk_points += 3
            reasons.append(f"Debt burden ratio {dbr_pct}% exceeds the 45% regulatory cap (Policy 4.2).")
        elif dbr > 0.33:
            risk_points += 1
            reasons.append(f"Debt burden ratio {dbr_pct}% is above 33% — allowed only with conditions (Policy 4.2).")
        else:
            reasons.append(f"Debt burden ratio {dbr_pct}% is within the safe limit (Policy 4.2).")
    else:
        risk_points += 1
        reasons.append("Monthly income missing — cannot verify debt burden ratio.")

    # --- Credit score (Policy 4.3 / Risk 5.2) ---
    if score is not None:
        if score < 650:
            risk_points += 3
            reasons.append(f"Credit score {score} is below 650 — high risk, senior approval required (Policy 4.3).")
        elif score < 700:
            risk_points += 1
            reasons.append(f"Credit score {score} is acceptable but flagged medium risk (Policy 4.3).")
        else:
            reasons.append(f"Credit score {score} is good / low risk (Policy 4.3).")
    else:
        risk_points += 1
        reasons.append("Credit score not found in the file.")

    # --- Employment tenure (KYC 2.3) ---
    if tenure is not None and tenure < 3:
        risk_points += 2
        reasons.append(f"Employment tenure {tenure} month(s) is within probation — high risk (KYC 2.3).")
    elif tenure is not None:
        reasons.append(f"Employment tenure {tenure} months meets the stability requirement (KYC 2.3).")

    # --- Missing documents (KYC 2.1) ---
    missing_documents = []
    if not salary_cert:
        missing_documents.append("Latest Salary Certificate")
        risk_points += 1
        reasons.append("Latest salary certificate is missing — file is incomplete (KYC 2.1).")
    if not fields.get("national_id"):
        missing_documents.append("National ID")
        reasons.append("National ID not detected in the file (KYC 2.2).")

    # --- Loan limit (Risk 5.1) ---
    if income and loan and loan > 20 * income:
        risk_points += 2
        reasons.append("Requested amount exceeds 20x monthly salary limit (Policy 5.1).")

    # --- Map points to risk tier + decision ---
    if risk_points >= 3:
        risk_level = "High"
    elif risk_points >= 1:
        risk_level = "Medium"
    else:
        risk_level = "Low"

    if risk_level == "High":
        decision = "Rejected / Escalate"
    elif risk_level == "Medium" or missing_documents:
        decision = "Approved with Conditions"
        if risk_level == "Low":
            risk_level = "Medium"
    else:
        decision = "Approved"

    # Confidence: how complete the file is drives how sure we are.
    present = sum(1 for v in [income, loan, score, tenure, fields.get("national_id")] if v)
    confidence = 60 + present * 7  # 60%..95%
    confidence = min(confidence, 96)

    top_policy = policies[0] if policies else None

    return {
        "risk_level": risk_level,
        "decision": decision,
        "dbr_pct": dbr_pct,
        "estimated_installment": round(installment),
        "missing_documents": missing_documents,
        "confidence": confidence,
        "reasons": reasons,
        "relevant_policy": (
            {"doc_title": top_policy["doc_title"], "section": top_policy["section"]}
            if top_policy else None
        ),
    }
