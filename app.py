from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd
import streamlit as st

from invoice_engine import (
    DB_PATH, build_run_record, evaluate_invoice, extract_pdf, get_history,
    initialize_db, save_run,
)

BASE = Path(__file__).parent
SAMPLES = BASE / "samples"
PO_PATH = BASE / "sample_po_register.csv"

st.set_page_config(page_title="AP Lens | Invoice Intelligence", page_icon="🧾", layout="wide")
initialize_db()

# Lightweight, responsive product styling.
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=Manrope:wght@500;600;700;800&display=swap');
html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
.block-container { padding-top: 1.5rem; padding-bottom: 3rem; max-width: 1420px; }
.brand { display:flex; gap:12px; align-items:center; margin-bottom:4px; }
.brand-mark { background:#172554; color:white; border-radius:12px; width:42px; height:42px; display:flex; align-items:center; justify-content:center; font-size:22px; }
.brand-title { font-family:'Manrope',sans-serif; font-size:27px; font-weight:800; color:#111827; letter-spacing:-.8px; }
.brand-sub { color:#64748b; font-size:13px; margin-top:1px; }
.eyebrow { color:#64748b; text-transform:uppercase; letter-spacing:1.4px; font-size:10px; font-weight:700; }
.section-head { font-family:'Manrope',sans-serif; font-size:20px; font-weight:700; letter-spacing:-.4px; color:#111827; }
.metric-card { background:#fff; border:1px solid #e5e7eb; border-radius:14px; padding:14px 16px; }
.metric-label { color:#64748b; font-size:12px; font-weight:600; }
.metric-value { color:#111827; font-size:25px; font-weight:800; font-family:'Manrope',sans-serif; margin-top:4px; }
.metric-note { color:#94a3b8; font-size:11px; margin-top:2px; }
.result-panel { border:1px solid #e5e7eb; border-radius:14px; padding:18px; background:#fff; }
.status-pill { display:inline-block; border-radius:999px; padding:5px 10px; font-size:11px; font-weight:800; letter-spacing:.6px; }
.status-approve { color:#166534; background:#dcfce7; }
.status-pending { color:#92400e; background:#fef3c7; }
.status-reject { color:#991b1b; background:#fee2e2; }
.step { border-left:2px solid #dbeafe; padding:1px 0 12px 14px; margin-left:7px; }
.step:last-child { border-left-color:transparent; padding-bottom:0; }
.step-dot { display:inline-block; width:8px; height:8px; border-radius:50%; background:#2563eb; margin-left:-19px; margin-right:10px; }
.small-muted { color:#64748b; font-size:12px; }
div[data-testid="stMetric"] { background:#fff; border:1px solid #e5e7eb; padding:12px 14px; border-radius:12px; }
[data-testid="stFileUploader"] { border:1px dashed #94a3b8; border-radius:12px; padding:8px; background:#f8fafc; }
</style>
""", unsafe_allow_html=True)


def load_po_register(uploaded=None) -> pd.DataFrame:
    if uploaded is not None:
        df = pd.read_csv(uploaded)
    else:
        df = pd.read_csv(PO_PATH)
    required = {"po_number", "vendor", "po_amount", "currency"}
    if not required.issubset(set(df.columns)):
        raise ValueError("PO register must include: " + ", ".join(sorted(required)))
    if "vendor_status" not in df.columns:
        df["vendor_status"] = "APPROVED"
    if "po_status" not in df.columns:
        df["po_status"] = "OPEN"
    return df


if "po_upload" not in st.session_state:
    st.session_state.po_upload = None
if "last_result" not in st.session_state:
    st.session_state.last_result = None
if "last_run_id" not in st.session_state:
    st.session_state.last_run_id = None

with st.sidebar:
    st.markdown("### AP Lens workspace")
    st.caption("Accounts Payable · Invoice operations")
    st.markdown("---")
    st.markdown("**PO register**")
    po_upload = st.file_uploader("Replace sample PO register (CSV)", type=["csv"], key="po_csv")
    if po_upload is not None:
        st.session_state.po_upload = po_upload
        st.success("Custom PO register loaded for this session")
    else:
        st.caption("Using the included demo register")
    st.download_button(
        "Download sample PO register",
        data=PO_PATH.read_bytes(),
        file_name="sample_po_register.csv",
        mime="text/csv",
        use_container_width=True,
    )
    st.markdown("---")
    st.markdown("**Control policy**")
    st.caption("Duplicate block · vendor and PO validation · 1% / ₹100 tolerance · tax arithmetic check")
    st.caption("Demo mode: no invoice is sent to a bank or payment system.")

try:
    po_df = load_po_register(st.session_state.po_upload)
except Exception as exc:
    st.error(f"Could not load PO register: {exc}")
    st.stop()

history = get_history()

st.markdown("""
<div class="brand"><div class="brand-mark">₹</div><div><div class="brand-title">AP Lens</div><div class="brand-sub">Invoice intelligence · From PDF to payment decision</div></div></div>
""", unsafe_allow_html=True)
st.markdown("<div class='small-muted'>A transparent AP workflow that extracts invoice data, validates it against procurement records, and explains the next action.</div>", unsafe_allow_html=True)
st.markdown("\n")

# Dashboard metrics. Keep placeholders so a completed run updates the KPIs immediately.
metric_slots = st.columns(4)

def render_kpis():
    current_history = get_history()
    current_df = pd.DataFrame(current_history)
    count = len(current_history)
    approved_count = int((current_df["status"] == "APPROVE").sum()) if count else 0
    pending_count = int((current_df["status"] == "PENDING").sum()) if count else 0
    rejected_count = int((current_df["status"] == "REJECT").sum()) if count else 0
    metrics = [
        ("Invoices processed", count, "All recorded runs"),
        ("Approved", approved_count, "Passed configured controls"),
        ("Pending review", pending_count, "Require AP intervention"),
        ("Rejected", rejected_count, "Failed a blocking control"),
    ]
    for slot, (label, value, note) in zip(metric_slots, metrics):
        slot.markdown(
            f"<div class='metric-card'><div class='metric-label'>{label}</div><div class='metric-value'>{value}</div><div class='metric-note'>{note}</div></div>",
            unsafe_allow_html=True,
        )

render_kpis()

st.markdown("\n")
tab_process, tab_history, tab_pos, tab_design = st.tabs(["Process invoice", "Run history", "PO register", "Decision logic"])

with tab_process:
    left, right = st.columns([1.05, 0.95], gap="large")
    with left:
        st.markdown("<div class='eyebrow'>01 · Input</div><div class='section-head'>Upload an invoice</div>", unsafe_allow_html=True)
        input_mode = st.radio("Input source", ["Upload PDF", "Use a demo scenario"], horizontal=True, label_visibility="collapsed")
        pdf_bytes = None
        filename = None
        if input_mode == "Upload PDF":
            upload = st.file_uploader("Drop a vendor invoice PDF here", type=["pdf"], key="invoice_pdf")
            if upload is not None:
                pdf_bytes = upload.getvalue()
                filename = upload.name
        else:
            samples = {
                "Happy path · clean invoice (APPROVE)": ("happy_path.pdf", "Clean fields, approved supplier, valid PO, exact amount and tax arithmetic."),
                "Edge case · duplicate invoice (REJECT after first run)": ("happy_path.pdf", "Run the happy-path invoice once, then run the same file again. The second submission should be rejected as a duplicate."),
                "Edge case · amount exceeds PO (PENDING)": ("overbilling.pdf", "Invoice total exceeds the remaining PO balance beyond the configured tolerance; it must go to AP review."),
                "Edge case · supplier does not match PO (REJECT)": ("vendor_mismatch.pdf", "The invoice supplier differs from the supplier named on the referenced PO; it must be blocked."),
                "Edge case · missing PO reference (PENDING)": ("missing_po.pdf", "Required procurement reference is absent; the system should not guess a PO."),
                "Split billing · invoice 1 of 2 (APPROVE)": ("split_invoice_1.pdf", "First partial invoice for PO-1003. Run this before invoice 2."),
                "Split billing · invoice 2 of 2 (APPROVE after invoice 1)": ("split_invoice_2.pdf", "Second partial invoice for PO-1003. It should match the remaining balance after invoice 1 has been approved."),
                "OCR path · scanned invoice (APPROVE)": ("scanned_invoice.pdf", "Image-only PDF; extraction should fall back to OCR if Tesseract is installed."),
            }
            selected = st.selectbox("Choose a test input", list(samples.keys()))
            sample_path = SAMPLES / samples[selected][0]
            if sample_path.exists():
                pdf_bytes = sample_path.read_bytes()
                filename = sample_path.name
                st.caption(f"Loaded: {filename} · {len(pdf_bytes):,} bytes")
                with st.expander("What this scenario tests"):
                    st.write(samples[selected][1])
            else:
                st.error("Demo PDF not found in the samples folder.")
        st.markdown("\n")
        run_disabled = pdf_bytes is None
        process_clicked = st.button("Run invoice workflow →", type="primary", disabled=run_disabled, use_container_width=True)
        st.caption("Supported input: PDF invoice · One invoice per run · Sample PO register included")

    with right:
        st.markdown("<div class='eyebrow'>02 · Workflow</div><div class='section-head'>What happens to your invoice</div>", unsafe_allow_html=True)
        steps = [
            ("01", "Ingest document", "Read PDF text; switch to OCR for scanned pages."),
            ("02", "Extract key fields", "Identify supplier, invoice ID, date, PO, tax and total."),
            ("03", "Run controls", "Check duplicates, supplier identity, PO status and currency."),
            ("04", "Match amounts", "Compare invoice value against the remaining PO balance."),
            ("05", "Issue decision", "Approve, send to pending review, or reject with reasons."),
        ]
        for number, heading, desc in steps:
            st.markdown(f"<div class='step'><span class='step-dot'></span><b>{number} · {heading}</b><div class='small-muted' style='margin-left:3px'>{desc}</div></div>", unsafe_allow_html=True)

    if process_clicked and pdf_bytes is not None:
        progress_box = st.status("Starting invoice workflow…", expanded=True)
        try:
            progress_box.write("**1/5 · Ingesting document** — validating PDF and reading pages.")
            time.sleep(0.25)
            extracted = extract_pdf(pdf_bytes)
            progress_box.write(f"**2/5 · Extracting fields** — {extracted['extraction_method']}.")
            time.sleep(0.25)
            progress_box.write("**3/5 · Checking controls** — searching invoice history and supplier master.")
            time.sleep(0.25)
            run_history = get_history()
            result = evaluate_invoice(extracted, pdf_bytes, filename or "invoice.pdf", po_df, run_history)
            progress_box.write("**4/5 · Matching purchase order** — checking PO balance, currency and arithmetic.")
            time.sleep(0.25)
            record = build_run_record(result)
            run_id = save_run(record)
            render_kpis()
            result["run_id"] = run_id
            st.session_state.last_result = result
            st.session_state.last_run_id = run_id
            progress_box.write("**5/5 · Decision recorded** — run history updated.")
            progress_box.update(label=f"Workflow completed · Run #{run_id}", state="complete", expanded=False)
        except Exception as exc:
            progress_box.update(label="Workflow failed", state="error", expanded=True)
            st.exception(exc)

    result = st.session_state.last_result
    if result:
        st.markdown("---")
        st.markdown(f"<div class='eyebrow'>03 · Output · Run #{result.get('run_id','—')}</div><div class='section-head'>Decision summary</div>", unsafe_allow_html=True)
        status_class = {"APPROVE": "status-approve", "PENDING": "status-pending", "REJECT": "status-reject"}[result["status"]]
        r1, r2 = st.columns([0.28, 0.72], gap="large")
        with r1:
            st.markdown(f"<div class='result-panel'><div class='status-pill {status_class}'>{result['status']}</div><div style='font-size:19px;font-weight:800;margin-top:12px'>{result['summary']}</div><div class='small-muted' style='margin-top:12px'>Recorded run #{result.get('run_id','—')}</div></div>", unsafe_allow_html=True)
        with r2:
            data = result["extracted"]
            a, b, c = st.columns(3)
            a.metric("Invoice total", f"{data.get('currency','')} {data['total']:,.2f}" if data.get("total") is not None else "Not found")
            b.metric("Invoice number", data.get("invoice_number") or "Not found")
            c.metric("PO reference", data.get("po_number") or "Not found")
            if result.get("matched_po"):
                st.caption(f"Matched supplier: **{result['matched_po'].get('vendor')}** · PO amount: **{result['po_amount']:,.2f}** · Previously approved: **{result['paid_to_date']:,.2f}**")
        st.markdown("**Control-by-control audit trail**")
        checks_df = pd.DataFrame(result["checks"])
        st.dataframe(checks_df, use_container_width=True, hide_index=True)
        if result["reasons"]:
            st.markdown("**Why this needs attention / exception notes**")
            for reason in result["reasons"]:
                st.write("• " + reason)
        with st.expander("Extracted fields and confidence"):
            display_fields = {k: v for k, v in data.items() if k not in ("raw_text", "confidence")}
            st.json({"fields": display_fields, "confidence": data.get("confidence", {})})
            st.markdown("**Raw extracted document text**")
            st.text_area("Document text", data.get("raw_text") or "No text extracted", height=140, disabled=True, label_visibility="collapsed")
        output_json = {
            "run_id": result.get("run_id"), "status": result["status"], "summary": result["summary"],
            "extracted": {k: v for k, v in data.items() if k != "raw_text"},
            "checks": result["checks"], "reasons": result["reasons"],
        }
        st.download_button("Download decision record (JSON)", json.dumps(output_json, indent=2, ensure_ascii=False), file_name=f"decision_run_{result.get('run_id','latest')}.json", mime="application/json")

with tab_history:
    st.markdown("<div class='eyebrow'>04 · Audit trail</div><div class='section-head'>Previous workflow runs</div>", unsafe_allow_html=True)
    h = get_history()
    if not h:
        st.info("No invoices processed yet. Run a PDF from the Process invoice tab to create the first record.")
    else:
        df = pd.DataFrame(h)
        view_cols = [c for c in ["id", "timestamp", "filename", "vendor", "invoice_number", "po_number", "total", "currency", "status", "summary"] if c in df.columns]
        st.dataframe(df[view_cols], use_container_width=True, hide_index=True)
        csv_data = df.drop(columns=[c for c in ["extracted_json", "checks_json", "reasons_json"] if c in df.columns]).to_csv(index=False)
        st.download_button("Export run history (CSV)", csv_data, file_name="invoice_run_history.csv", mime="text/csv")
        with st.expander("Inspect a run"):
            run_ids = [int(x) for x in df["id"].tolist()]
            selected_id = st.selectbox("Run ID", run_ids)
            row = next(x for x in h if int(x["id"]) == selected_id)
            st.json({
                "run": {k: row.get(k) for k in ["id", "timestamp", "filename", "vendor", "invoice_number", "po_number", "total", "currency", "status", "summary"]},
                "extracted": json.loads(row["extracted_json"]),
                "checks": json.loads(row["checks_json"]),
                "reasons": json.loads(row["reasons_json"]),
            })

with tab_pos:
    st.markdown("<div class='eyebrow'>05 · Procurement data</div><div class='section-head'>Purchase order register</div>", unsafe_allow_html=True)
    ledger = []
    for _, row in po_df.iterrows():
        approved_amount = sum(float(x.get("total") or 0) for x in get_history() if str(x.get("po_number")) == str(row["po_number"]) and x.get("status") == "APPROVE")
        ledger.append({
            "PO number": row["po_number"], "Vendor": row["vendor"], "PO amount": row["po_amount"],
            "Approved to date": round(approved_amount, 2), "Remaining": round(max(0, float(row["po_amount"]) - approved_amount), 2),
            "Currency": row.get("currency", "INR"), "Vendor status": row.get("vendor_status", "APPROVED"), "PO status": row.get("po_status", "OPEN"),
        })
    st.dataframe(pd.DataFrame(ledger), use_container_width=True, hide_index=True)
    st.caption("Approved invoices reduce the remaining PO balance. Pending and rejected runs do not consume the PO balance.")

with tab_design:
    st.markdown("<div class='eyebrow'>06 · Operating policy</div><div class='section-head'>How the decision is made</div>", unsafe_allow_html=True)
    st.markdown("The workflow deliberately separates **extraction** from **payment controls**. OCR and field parsing identify candidate values; deterministic checks decide the routing outcome. No invoice is paid automatically.")
    logic = pd.DataFrame([
        ["Missing vendor / invoice ID / date / total", "PENDING", "Required information must be completed or verified."],
        ["Previously seen file or vendor + invoice number", "REJECT", "Stops exact and reference-level duplicate submissions."],
        ["Supplier does not match the PO supplier", "REJECT", "Prevents one vendor from billing against another vendor's PO."],
        ["Supplier near-match", "PENDING", "Legal-entity variation requires human verification."],
        ["PO missing or not found", "PENDING", "AP must identify the correct approved PO."],
        ["Vendor not approved / PO not open", "REJECT / PENDING", "Master-data and procurement status take precedence."],
        ["Invoice exceeds remaining PO balance by > 1% / ₹100", "PENDING", "Routes overbilling for review."],
        ["Subtotal + tax differs from total by > ₹1", "PENDING", "Flags arithmetic inconsistency."],
        ["Clean match and all controls pass", "APPROVE", "Eligible to route for payment approval."],
    ], columns=["Condition", "Outcome", "Reason"])
    st.dataframe(logic, use_container_width=True, hide_index=True)
    st.warning("Human-in-the-loop boundary: APPROVE means the invoice passed this workflow's configured checks. It is not a payment instruction, and an AP approver remains responsible for release.")
    st.markdown("**Assumptions:** one invoice per PDF; PO register is the source of truth; a PO may be billed in partial invoices; only APPROVE runs reduce the remaining PO balance; the tolerance is configurable in `invoice_engine.py`.")

st.markdown("---")
st.caption("AP Lens demo build · Sample data only · Decisions are explainable and persisted locally in SQLite")
