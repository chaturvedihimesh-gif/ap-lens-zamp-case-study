"""Invoice extraction, PO matching, and explainable AP decision engine."""
from __future__ import annotations

import hashlib
import io
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import fitz  # PyMuPDF
import pandas as pd
from rapidfuzz.fuzz import ratio as fuzzy_ratio

DB_PATH = Path(__file__).with_name("invoice_runs.db")
REQUIRED_FIELDS = ("vendor", "invoice_number", "invoice_date", "total")


def normalize_name(value: str | None) -> str:
    value = (value or "").lower().strip()
    value = re.sub(r"\b(private limited|pvt\.?\s*ltd\.?|limited|ltd\.?|llp|incorporated|inc\.?)\b", "", value)
    return re.sub(r"[^a-z0-9]", "", value)


def file_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _amount(value: str | None) -> float | None:
    if not value:
        return None
    cleaned = re.sub(r"[^0-9.\-]", "", value.replace(",", ""))
    try:
        return round(float(cleaned), 2) if cleaned else None
    except ValueError:
        return None


def _capture_amount(text: str, labels: list[str]) -> float | None:
    for label in labels:
        pattern = rf"(?im)^\s*(?:{label})\s*[:\-]?\s*(?:INR|Rs\.?|₹|\$)?\s*([0-9][0-9,]*(?:\.\d{{1,2}})?)\s*$"
        match = re.search(pattern, text)
        if match:
            return _amount(match.group(1))
    return None


def extract_pdf(pdf_bytes: bytes) -> dict[str, Any]:
    """Extract text from a PDF; use OCR when the PDF has no usable text layer."""
    doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    page_texts = [page.get_text("text") for page in doc]
    text = "\n".join(page_texts).strip()
    extraction_method = "PDF text layer"
    if len(re.sub(r"\s", "", text)) < 35:
        try:
            import pytesseract
            from PIL import Image
            ocr_pages = []
            for page in doc:
                pix = page.get_pixmap(matrix=fitz.Matrix(2, 2), alpha=False)
                img = Image.open(io.BytesIO(pix.tobytes("png")))
                ocr_pages.append(pytesseract.image_to_string(img, config="--psm 6"))
            text = "\n".join(ocr_pages).strip()
            extraction_method = "OCR fallback (Tesseract)"
        except Exception as exc:  # keep the failure explicit in the run output
            text = ""
            extraction_method = f"OCR unavailable: {exc.__class__.__name__}"
    doc.close()
    return parse_invoice_text(text, extraction_method)


def parse_invoice_text(text: str, extraction_method: str = "PDF text layer") -> dict[str, Any]:
    """Parse common invoice layouts using labelled fields and conservative patterns."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]

    def first_group(patterns: list[str]) -> str | None:
        for pattern in patterns:
            match = re.search(pattern, text, flags=re.IGNORECASE | re.MULTILINE)
            if match:
                return match.group(1).strip(" \t:#-")
        return None

    vendor = first_group([
        r"^\s*(?:Vendor|Supplier|Billed\s+From|From)\s*:\s*(.+?)\s*$",
        r"^\s*Vendor\s+Name\s*:\s*(.+?)\s*$",
    ])
    invoice_number = first_group([
        r"^\s*Invoice\s*(?:No\.?|Number|#)\s*[:#-]?\s*([A-Z0-9][A-Z0-9/_.-]+)\s*$",
        r"^\s*Invoice\s*ID\s*[:#-]?\s*([A-Z0-9][A-Z0-9/_.-]+)\s*$",
    ])
    invoice_date_raw = first_group([
        r"^\s*Invoice\s*Date\s*[:#-]?\s*([0-9]{1,2}[/-][0-9]{1,2}[/-][0-9]{2,4})\s*$",
        r"^\s*Date\s*[:#-]?\s*([0-9]{1,2}[/-][0-9]{1,2}[/-][0-9]{2,4})\s*$",
    ])
    po_number = first_group([
        r"^\s*(?:PO|P\.O\.)\s*(?:No\.?|Number|#|Reference)?\s*[:#-]?\s*([A-Z0-9][A-Z0-9/_.-]+)\s*$",
        r"^\s*Purchase\s+Order\s*(?:No\.?|Number|#)?\s*[:#-]?\s*([A-Z0-9][A-Z0-9/_.-]+)\s*$",
    ])
    subtotal = _capture_amount(text, [r"Sub\s*total", r"Taxable\s+Value"])
    tax = _capture_amount(text, [r"Total\s+Tax", r"Tax\s+Amount", r"GST(?:\s*\([^)]+\))?", r"Tax"])
    if tax is None:
        tax_components = re.findall(
            r"(?im)^\s*(?:CGST|SGST|IGST|VAT)(?:\s*\([^)]+\))?\s*[:\-]?\s*(?:INR|Rs\.?|₹|\$)?\s*([0-9][0-9,]*(?:\.\d{1,2})?)\s*$",
            text,
        )
        if tax_components:
            tax = round(sum(_amount(value) or 0 for value in tax_components), 2)
    total = _capture_amount(text, [r"Grand\s+Total", r"Invoice\s+Total", r"Total\s+Due", r"Amount\s+Due"])

    # Currency is surfaced, not assumed from the candidate's location.
    if "₹" in text or re.search(r"\bINR\b|\bRs\.?\s", text, re.I):
        currency = "INR"
    elif "$" in text or re.search(r"\bUSD\b", text, re.I):
        currency = "USD"
    elif "€" in text or re.search(r"\bEUR\b", text, re.I):
        currency = "EUR"
    else:
        currency = "UNKNOWN"

    invoice_date = None
    if invoice_date_raw:
        try:
            parts = re.split(r"[/-]", invoice_date_raw)
            day, month, year = int(parts[0]), int(parts[1]), int(parts[2])
            if year < 100:
                year += 2000 if year < 70 else 1900
            invoice_date = datetime(year, month, day).date().isoformat()
        except (ValueError, IndexError):
            invoice_date = None

    confidence: dict[str, float] = {
        "vendor": 0.96 if vendor else 0.0,
        "invoice_number": 0.98 if invoice_number else 0.0,
        "invoice_date": 0.94 if invoice_date else 0.0,
        "po_number": 0.96 if po_number else 0.0,
        "subtotal": 0.90 if subtotal is not None else 0.0,
        "tax": 0.88 if tax is not None else 0.0,
        "total": 0.98 if total is not None else 0.0,
    }
    if extraction_method.startswith("OCR"):
        confidence = {k: round(v * 0.88, 2) for k, v in confidence.items()}

    return {
        "vendor": vendor,
        "invoice_number": invoice_number,
        "invoice_date": invoice_date,
        "po_number": po_number,
        "subtotal": subtotal,
        "tax": tax,
        "total": total,
        "currency": currency,
        "confidence": confidence,
        "extraction_method": extraction_method,
        "raw_text": text,
    }


def initialize_db(db_path: Path = DB_PATH) -> None:
    with sqlite3.connect(db_path) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                filename TEXT NOT NULL,
                file_hash TEXT NOT NULL,
                vendor TEXT,
                invoice_number TEXT,
                invoice_date TEXT,
                po_number TEXT,
                subtotal REAL,
                tax REAL,
                total REAL,
                currency TEXT,
                status TEXT NOT NULL,
                summary TEXT NOT NULL,
                extracted_json TEXT NOT NULL,
                checks_json TEXT NOT NULL,
                reasons_json TEXT NOT NULL
            )
        """)
        conn.commit()


def get_history(db_path: Path = DB_PATH) -> list[dict[str, Any]]:
    initialize_db(db_path)
    with sqlite3.connect(db_path) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute("SELECT * FROM runs ORDER BY id DESC").fetchall()
    return [dict(row) for row in rows]


def save_run(record: dict[str, Any], db_path: Path = DB_PATH) -> int:
    initialize_db(db_path)
    fields = [
        "timestamp", "filename", "file_hash", "vendor", "invoice_number", "invoice_date",
        "po_number", "subtotal", "tax", "total", "currency", "status", "summary",
        "extracted_json", "checks_json", "reasons_json"
    ]
    with sqlite3.connect(db_path) as conn:
        cursor = conn.execute(
            f"INSERT INTO runs ({','.join(fields)}) VALUES ({','.join(['?'] * len(fields))})",
            [record.get(field) for field in fields],
        )
        conn.commit()
        return int(cursor.lastrowid)


def evaluate_invoice(
    extracted: dict[str, Any],
    pdf_bytes: bytes,
    filename: str,
    po_df: pd.DataFrame,
    history: list[dict[str, Any]],
) -> dict[str, Any]:
    """Apply transparent AP controls and return an explainable decision."""
    checks: list[dict[str, str]] = []
    reasons: list[str] = []
    status = "APPROVE"
    digest = file_hash(pdf_bytes)

    def add_check(name: str, outcome: str, detail: str) -> None:
        checks.append({"Control": name, "Result": outcome, "Details": detail})

    missing = [field for field in REQUIRED_FIELDS if not extracted.get(field)]
    if missing:
        status = "PENDING"
        human_names = {"vendor": "vendor name", "invoice_number": "invoice number", "invoice_date": "invoice date", "total": "invoice total"}
        reasons.append("Missing required field(s): " + ", ".join(human_names[x] for x in missing) + ".")
        add_check("Required fields", "REVIEW", "Missing: " + ", ".join(missing))
    else:
        add_check("Required fields", "PASS", "Vendor, invoice number, date and total were extracted.")

    # Duplicate checks: exact file fingerprint OR same vendor + invoice number.
    duplicate_hash = any(row.get("file_hash") == digest for row in history)
    duplicate_key = any(
        normalize_name(row.get("vendor")) == normalize_name(extracted.get("vendor"))
        and str(row.get("invoice_number") or "").strip().lower() == str(extracted.get("invoice_number") or "").strip().lower()
        for row in history
    )
    if duplicate_hash or duplicate_key:
        status = "REJECT"
        reasons.append("Duplicate detected: this file or the vendor/invoice-number combination already exists in run history.")
        add_check("Duplicate detection", "FAIL", "Matching file fingerprint or vendor + invoice number found in history.")
    else:
        add_check("Duplicate detection", "PASS", "No matching file fingerprint or vendor + invoice number in run history.")

    po_number = extracted.get("po_number")
    po_row = None
    if not po_number:
        if status != "REJECT":
            status = "PENDING"
        reasons.append("No purchase-order reference was extracted; AP review is required to identify the correct PO.")
        add_check("PO reference", "REVIEW", "Invoice does not contain a readable PO number.")
    else:
        matches = po_df[po_df["po_number"].astype(str).str.strip().str.casefold() == str(po_number).strip().casefold()]
        if matches.empty:
            if status != "REJECT":
                status = "PENDING"
            reasons.append(f"PO {po_number} was not found in the supplied PO register.")
            add_check("PO lookup", "REVIEW", f"PO {po_number} is not present in the register.")
        else:
            po_row = matches.iloc[0].to_dict()
            add_check("PO lookup", "PASS", f"Matched {po_number} in the PO register.")

    if po_row:
        po_vendor = str(po_row.get("vendor", ""))
        invoice_vendor = str(extracted.get("vendor") or "")
        similarity = fuzzy_ratio(normalize_name(invoice_vendor), normalize_name(po_vendor)) if invoice_vendor else 0
        if similarity >= 95:
            add_check("Vendor-to-PO match", "PASS", f"Vendor matches PO supplier ({similarity:.0f}% text similarity).")
        elif similarity >= 82:
            if status != "REJECT":
                status = "PENDING"
            reasons.append(f"Vendor name is similar to, but does not exactly match, the PO supplier ({po_vendor}); verify the legal entity.")
            add_check("Vendor-to-PO match", "REVIEW", f"Near match only ({similarity:.0f}% similarity).")
        else:
            status = "REJECT"
            reasons.append(f"Vendor on invoice ({invoice_vendor or 'missing'}) does not match PO supplier ({po_vendor}).")
            add_check("Vendor-to-PO match", "FAIL", f"Supplier mismatch ({similarity:.0f}% similarity).")

        vendor_status = str(po_row.get("vendor_status", "APPROVED")).upper()
        if vendor_status != "APPROVED":
            status = "REJECT"
            reasons.append(f"Vendor is marked {vendor_status} in the vendor master; it cannot be auto-approved.")
            add_check("Vendor master status", "FAIL", f"Vendor status is {vendor_status}.")
        else:
            add_check("Vendor master status", "PASS", "Vendor is marked APPROVED in the PO register.")

        po_status = str(po_row.get("po_status", "OPEN")).upper()
        if po_status not in ("OPEN", "APPROVED"):
            if status != "REJECT":
                status = "PENDING"
            reasons.append(f"PO status is {po_status}; it is not open for invoice matching.")
            add_check("PO status", "REVIEW", f"PO status is {po_status}.")
        else:
            add_check("PO status", "PASS", f"PO status is {po_status}.")

        currency = str(extracted.get("currency", "UNKNOWN")).upper()
        po_currency = str(po_row.get("currency", "INR")).upper()
        if currency == "UNKNOWN":
            if status != "REJECT":
                status = "PENDING"
            reasons.append("Invoice currency could not be identified; AP must verify the denomination before matching amounts.")
            add_check("Currency", "REVIEW", f"Invoice currency unreadable; PO currency is {po_currency}.")
        elif currency != po_currency:
            if status != "REJECT":
                status = "PENDING"
            reasons.append(f"Currency mismatch: invoice is {currency}, while PO is {po_currency}.")
            add_check("Currency", "REVIEW", f"Invoice {currency} vs PO {po_currency}.")
        else:
            add_check("Currency", "PASS", f"Invoice and PO currency both equal {po_currency}.")

        po_amount = float(po_row.get("po_amount", 0) or 0)
        paid_to_date = sum(
            float(row.get("total") or 0)
            for row in history
            if str(row.get("po_number") or "").strip().casefold() == str(po_number).strip().casefold()
            and row.get("status") == "APPROVE"
        )
        remaining = max(0.0, round(po_amount - paid_to_date, 2))
        invoice_total = extracted.get("total")
        money_currency = currency if currency != "UNKNOWN" else po_currency
        fmt_money = lambda value: f"{money_currency} {value:,.2f}"
        if invoice_total is not None:
            tolerance = max(100.0, round(po_amount * 0.01, 2))
            if invoice_total > remaining + tolerance:
                if status != "REJECT":
                    status = "PENDING"
                reasons.append(f"Invoice total {fmt_money(invoice_total)} exceeds the remaining PO balance {fmt_money(remaining)} by more than the allowed tolerance {fmt_money(tolerance)}.")
                add_check("Amount vs PO balance", "REVIEW", f"Invoice {fmt_money(invoice_total)}; remaining {fmt_money(remaining)}; tolerance {fmt_money(tolerance)}.")
            elif invoice_total > remaining:
                add_check("Amount vs PO balance", "PASS WITH TOLERANCE", f"Invoice is within the {fmt_money(tolerance)} overage tolerance; remaining before invoice {fmt_money(remaining)}.")
                reasons.append(f"Invoice is slightly above the remaining PO balance but falls within the configured 1% / {money_currency} 100 tolerance; record the exception for audit.")
            else:
                add_check("Amount vs PO balance", "PASS", f"Invoice {fmt_money(invoice_total)} is within remaining PO balance {fmt_money(remaining)}.")
        else:
            add_check("Amount vs PO balance", "SKIPPED", "Invoice total could not be extracted.")
    else:
        paid_to_date = 0.0
        remaining = None
        po_amount = None

    subtotal, tax, total = extracted.get("subtotal"), extracted.get("tax"), extracted.get("total")
    if subtotal is not None and tax is not None and total is not None:
        arithmetic_delta = round(abs((subtotal + tax) - total), 2)
        if arithmetic_delta <= 1.0:
            add_check("Invoice arithmetic", "PASS", f"Subtotal + tax reconciles to total (difference ₹{arithmetic_delta:,.2f}).")
        else:
            if status != "REJECT":
                status = "PENDING"
            arithmetic_currency = extracted.get("currency", "UNKNOWN")
            reasons.append(f"Invoice arithmetic does not reconcile: subtotal + tax differs from total by {arithmetic_currency} {arithmetic_delta:,.2f}.")
            add_check("Invoice arithmetic", "REVIEW", f"Subtotal + tax differs from total by {arithmetic_currency} {arithmetic_delta:,.2f}.")
    else:
        add_check("Invoice arithmetic", "NOT CHECKED", "Subtotal or tax was not extracted; total-level matching still ran.")

    if extracted.get("total") is not None and extracted["total"] <= 0:
        status = "PENDING" if status != "REJECT" else status
        reasons.append("Invoice total must be greater than zero.")
        add_check("Positive invoice amount", "REVIEW", "Total is zero or negative.")
    elif extracted.get("total") is not None:
        add_check("Positive invoice amount", "PASS", "Invoice total is greater than zero.")

    if status == "APPROVE" and not reasons:
        summary = "All configured checks passed. Invoice can be routed for payment approval."
    elif status == "APPROVE":
        summary = "Invoice passed the controls with a documented tolerance exception."
    elif status == "PENDING":
        summary = "Invoice needs AP review before it can be approved."
    else:
        summary = "Invoice failed a blocking control and should not be paid as submitted."

    return {
        "status": status,
        "summary": summary,
        "checks": checks,
        "reasons": reasons,
        "file_hash": digest,
        "matched_po": po_row,
        "po_amount": po_amount,
        "paid_to_date": round(paid_to_date, 2),
        "remaining_before_invoice": remaining,
        "extracted": extracted,
        "filename": filename,
    }


def build_run_record(result: dict[str, Any]) -> dict[str, Any]:
    data = result["extracted"]
    return {
        "timestamp": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "filename": result["filename"],
        "file_hash": result["file_hash"],
        "vendor": data.get("vendor"),
        "invoice_number": data.get("invoice_number"),
        "invoice_date": data.get("invoice_date"),
        "po_number": data.get("po_number"),
        "subtotal": data.get("subtotal"),
        "tax": data.get("tax"),
        "total": data.get("total"),
        "currency": data.get("currency"),
        "status": result["status"],
        "summary": result["summary"],
        "extracted_json": json.dumps({k: v for k, v in data.items() if k != "raw_text"}, ensure_ascii=False),
        "checks_json": json.dumps(result["checks"], ensure_ascii=False),
        "reasons_json": json.dumps(result["reasons"], ensure_ascii=False),
    }
