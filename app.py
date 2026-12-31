from __future__ import annotations

import html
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
:root { color-scheme: dark; }
html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
.block-container { padding-top: 1.5rem; padding-bottom: 3rem; max-width: 1420px; }

/* Consistent dark workspace: no pale text on white cards. */
.brand {
  display:flex; gap:13px; align-items:center; margin:0 0 9px 0;
  padding:7px 0 5px; min-height:56px; overflow:visible;
}
.brand-mark {
  flex:0 0 44px; background:#2563eb; color:#ffffff; border-radius:12px;
  width:44px; height:44px; display:flex; align-items:center; justify-content:center;
  font-size:22px; line-height:1; box-sizing:border-box;
}
.brand > div:last-child {
  min-width:0; overflow:visible; padding:0; margin:0;
  display:flex; flex-direction:column; justify-content:center; gap:3px;
}
/* Use a system font for the brand title to avoid remote-font clipping/rendering quirks. */
.brand-title {
  display:block; position:relative; overflow:visible; clip-path:none;
  height:auto !important; min-height:0 !important; max-height:none !important;
  margin:0 !important; padding:0 1px 2px 0 !important; border:0;
  box-sizing:border-box; font-family:Inter, 'Segoe UI', Arial, sans-serif !important;
  font-size:28px; line-height:1.3 !important; font-weight:800;
  color:#f8fafc !important; letter-spacing:-.45px; white-space:normal;
}
.brand-sub {
  display:block; overflow:visible; line-height:1.45 !important;
  color:#cbd5e1 !important; font-size:13px; margin:0;
}
.eyebrow { color:#93c5fd !important; text-transform:uppercase; letter-spacing:1.4px; font-size:10px; font-weight:700; }
.section-head { font-family:'Manrope',sans-serif; font-size:20px; font-weight:700; letter-spacing:-.4px; color:#f8fafc !important; }
.small-muted { color:#cbd5e1 !important; font-size:12px; }

.metric-card, .detail-metric-card, .result-panel {
  background:#1e293b !important; border:1px solid #334155 !important;
  border-radius:14px; color:#f8fafc !important;
}
.metric-card { padding:14px 16px; min-height:104px; }
.metric-label, .detail-metric-label { color:#cbd5e1 !important; font-size:12px; font-weight:600; }
.metric-value { color:#ffffff !important; font-size:27px; font-weight:800; font-family:'Manrope',sans-serif; margin-top:4px; }
.metric-note { color:#a8b7ca !important; font-size:11px; margin-top:2px; }
.detail-metric-card { padding:15px 16px; min-height:112px; display:flex; flex-direction:column; justify-content:space-between; gap:10px; overflow:hidden; }
.detail-metric-label { text-transform:uppercase; letter-spacing:.8px; font-size:10px; color:#a8b7ca !important; }
.detail-metric-value { color:#ffffff !important; font-family:'Manrope',sans-serif; font-size:clamp(18px, 1.8vw, 24px); line-height:1.2; font-weight:800; overflow-wrap:anywhere; word-break:normal; font-variant-numeric:tabular-nums; }
.detail-metric-value.amount { font-size:clamp(17px, 1.65vw, 23px); letter-spacing:-.45px; }
.detail-metric-value.compact { font-size:clamp(16px, 1.5vw, 21px); }
.result-panel { padding:18px; min-height:170px; }
.result-summary { color:#f8fafc !important; font-size:19px; line-height:1.5; font-weight:800; margin-top:12px; }
.status-pill { display:inline-block; border-radius:999px; padding:5px 10px; font-size:11px; font-weight:800; letter-spacing:.6px; }
.status-approve { color:#bbf7d0 !important; background:#14532d !important; }
.status-pending { color:#fde68a !important; background:#78350f !important; }
.status-reject { color:#fecaca !important; background:#7f1d1d !important; }
.step { border-left:2px solid #334155; padding:1px 0 12px 14px; margin-left:7px; color:#f8fafc !important; }
.step:last-child { border-left-color:transparent; padding-bottom:0; }
.step-dot { display:inline-block; width:8px; height:8px; border-radius:50%; background:#60a5fa; margin-left:-19px; margin-right:10px; }

/* Streamlit-native widgets and uploaders */
div[data-testid="stMetric"] { background:#1e293b !important; border:1px solid #334155 !important; padding:12px 14px; border-radius:12px; }
div[data-testid="stMetric"] label, div[data-testid="stMetric"] [data-testid="stMetricLabel"], div[data-testid="stMetric"] [data-testid="stMetricValue"] { color:#f8fafc !important; }
div[data-testid="stMetric"] [data-testid="stMetricValue"] { font-size:clamp(17px, 1.7vw, 24px) !important; overflow-wrap:anywhere !important; }
[data-testid="stFileUploader"] { border:1px dashed #64748b !important; border-radius:12px; padding:8px; background:#1e293b !important; color:#f8fafc !important; }
[data-testid="stFileUploader"] label, [data-testid="stFileUploader"] p, [data-testid="stFileUploader"] span { color:#e2e8f0 !important; }
[data-testid="stFileUploaderDropzone"] { background:#1e293b !important; border-color:#64748b !important; }
[data-testid="stFileUploaderDropzone"] button { color:#f8fafc !important; border-color:#475569 !important; }
[data-testid="stDataFrame"], [data-testid="stTable"] { border:1px solid #334155; border-radius:10px; overflow:hidden; }
.stTabs [data-baseweb="tab-list"] { gap:8px; }
.stTabs [data-baseweb="tab"] { color:#cbd5e1 !important; }
.stTabs [aria-selected="true"] { color:#93c5fd !important; }

@media (max-width: 700px) {
  .brand-title { font-size:23px; }
  .detail-metric-card { min-height:100px; padding:12px; }
  .detail-metric-value.amount { font-size:17px; }
}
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
<div class="brand"><div class="brand-mark">₹</div><div><h1 class="brand-title">AP Lens</h1><div class="brand-sub">Invoice intelligence · From PDF to payment decision</div></div></div>
""", unsafe_allow_html=True)
st.markdown("<div class='small-muted'>A transparent AP workflow that extracts invoice data, validates it against procurement records, and explains the next action.</div>", unsafe_allow_html=True)
st.markdown("\n")

# Dashboard metrics. Keep placeholders so a completed run updates the KPIs immediately.
# Stable placeholders let a completed run update the same four KPI cards.
metric_slots = [column.empty() for column in st.columns(4)]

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
            summary_html = html.escape(str(result.get("summary") or "Decision recorded"))
            status_html = html.escape(str(result.get("status") or "UNKNOWN"))
            run_html = html.escape(str(result.get("run_id", "—")))
            st.markdown(
                f"<div class='result-panel'><div class='status-pill {status_class}'>{status_html}</div>"
                f"<div class='result-summary'>{summary_html}</div>"
                f"<div class='small-muted' style='margin-top:12px'>Recorded run #{run_html}</div></div>",
                unsafe_allow_html=True,
            )
        with r2:
            data = result["extracted"]
            a, b, c = st.columns(3, gap="small")
            if data.get("total") is not None:
                currency_text = html.escape(str(data.get("currency") or ""))
                amount_text = f"{float(data['total']):,.2f}"
                total_html = f"{currency_text} {amount_text}".strip()
            else:
                total_html = "Not found"
            invoice_no_html = html.escape(str(data.get("invoice_number") or "Not found"))
            po_no_html = html.escape(str(data.get("po_number") or "Not found"))
            a.markdown(
                f"<div class='detail-metric-card'><div class='detail-metric-label'>Invoice total</div>"
                f"<div class='detail-metric-value amount'>{total_html}</div></div>",
                unsafe_allow_html=True,
            )
            b.markdown(
                f"<div class='detail-metric-card'><div class='detail-metric-label'>Invoice number</div>"
                f"<div class='detail-metric-value compact'>{invoice_no_html}</div></div>",
                unsafe_allow_html=True,
            )
            c.markdown(
                f"<div class='detail-metric-card'><div class='detail-metric-label'>PO reference</div>"
                f"<div class='detail-metric-value'>{po_no_html}</div></div>",
                unsafe_allow_html=True,
            )
            if result.get("matched_po"):
                matched_vendor = html.escape(str(result['matched_po'].get('vendor') or ''))
                currency_label = html.escape(str(data.get('currency') or ''))
                st.markdown(
                    f"<div class='small-muted' style='margin-top:12px'>Matched supplier: <b>{matched_vendor}</b>"
                    f" · PO amount: <b>{currency_label} {result['po_amount']:,.2f}</b>"
                    f" · Previously approved: <b>{currency_label} {result['paid_to_date']:,.2f}</b></div>",
                    unsafe_allow_html=True,
                )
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
