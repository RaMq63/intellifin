"""
OCR + field extraction for IntelliFin.

extract_text():   turns an uploaded PDF / image / text file into raw text.
                  - PDF  -> pdfplumber if installed
                  - image -> pytesseract if installed
                  - .txt -> read directly (always works, used by the sample flow)
parse_fields():   pulls structured loan-application fields out of raw text with regex,
                  so the copilot works even on messy scanned documents.
"""

import io
import re


def extract_text(filename: str, data: bytes) -> dict:
    name = (filename or "").lower()
    method = "text"
    text = ""

    if name.endswith(".pdf"):
        try:
            import pdfplumber  # optional
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                text = "\n".join((p.extract_text() or "") for p in pdf.pages)
            method = "pdfplumber"
        except Exception:
            text = data.decode("utf-8", errors="ignore")
            method = "text-fallback"
    elif name.endswith((".png", ".jpg", ".jpeg", ".tif", ".tiff", ".bmp")):
        try:
            import pytesseract  # optional
            from PIL import Image  # optional
            img = Image.open(io.BytesIO(data))
            # Arabic + English; --psm 6 = assume a uniform block of text (forms).
            text = pytesseract.image_to_string(
                img, lang="ara+eng", config="--oem 1 --psm 6"
            )
            method = "tesseract(ara+eng)"
        except Exception:
            method = "ocr-unavailable"
            text = ""
    else:
        text = data.decode("utf-8", errors="ignore")
        method = "text"

    return {"method": method, "text": _normalize_digits(text)}


# Arabic-Indic (٠-٩) and Persian (۰-۹) digits -> ASCII, so numeric fields parse.
_DIGIT_MAP = {ord(a): ord(b) for a, b in zip("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")}


def _normalize_digits(text: str) -> str:
    return (text or "").translate(_DIGIT_MAP)


def _num(text):
    return int(re.sub(r"[,\s]", "", text)) if text else None


def parse_fields(text: str) -> dict:
    """Best-effort structured extraction. Missing values come back as None."""
    t = _normalize_digits(text or "")

    def find(pattern):
        m = re.search(pattern, t, re.IGNORECASE)
        return m.group(1).strip() if m else None

    # SEP tolerates OCR-garbled separators (the ":" often misreads as junk on
    # Arabic scans) — skip up to a few non-value characters after the label.
    NSEP = r"[^\n0-9]{0,12}"        # before a numeric value (skip "SAR"/"ريال"/garbled sep)
    TSEP = r"[\s:：\-\.\|،]{0,6}"    # before a text value (separators only — don't eat the value)

    name = find(r"(?:Applicant\s*Name|اسم\s*المتقدم|الاسم)" + TSEP + r"([A-Za-z؀-ۿ][^\n]{2,40})")
    national_id = find(r"(?:National\s*ID|رقم\s*الهوية|الهوية)" + NSEP + r"([0-9Xx]{6,12})")
    monthly_income = find(r"(?:Monthly\s*Income|الدخل\s*الشهري|الراتب)" + NSEP + r"([0-9,]{3,})")
    loan_amount = find(r"(?:Loan\s*Amount|مبلغ\s*التمويل|قيمة\s*التمويل)" + NSEP + r"([0-9,]{3,})")
    employment = find(r"(?:Employment|Employer|جهة\s*العمل|التوظيف)" + TSEP + r"([A-Za-z؀-ۿ][^\n]{2,40})")
    credit_score = find(r"(?:Credit\s*Score|التقييم\s*الائتماني|سمة)" + NSEP + r"([0-9]{3})")
    obligations = find(r"(?:Existing\s*Obligations|Monthly\s*Obligations|الالتزامات)" + NSEP + r"([0-9,]{2,})")
    tenure_months = find(r"(?:(\d+)\s*(?:yrs?|years?|سنوات|سنة))")
    salary_cert = find(r"(?:Salary\s*Cert(?:ificate)?|شهادة\s*(?:ال)?راتب)" + TSEP + r"([^\n]{2,40})")

    tenure = None
    if tenure_months:
        tenure = int(tenure_months) * 12  # value captured is years -> months

    # Salary certificate present unless it literally says missing / غير موجود.
    salary_cert_present = True
    if salary_cert and re.search(r"missing|غير\s*موجود|غير\s*مرفق|لا\s*يوجد|\[MISSING\]", salary_cert, re.IGNORECASE):
        salary_cert_present = False
    elif salary_cert is None:
        salary_cert_present = False

    return {
        "applicant_name": name,
        "national_id": national_id,
        "monthly_income": _num(monthly_income),
        "loan_amount": _num(loan_amount),
        "employment": employment,
        "employment_tenure_months": tenure,
        "credit_score": int(credit_score) if credit_score else None,
        "existing_obligations": _num(obligations) or 0,
        "salary_certificate_present": salary_cert_present,
    }
