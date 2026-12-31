# AP Lens — Invoice Intelligence

A deployable, explainable invoice-to-decision workflow for the Zamp AI Solutions Analyst case study (PS-1: Finance / AP).

## What the app does

1. Accepts a vendor invoice PDF as a real input.
2. Reads a native PDF text layer; uses Tesseract OCR for image-only/scanned PDFs.
3. Extracts vendor, invoice number, invoice date, PO reference, subtotal, tax, total and currency.
4. Checks duplicate file fingerprints and duplicate vendor + invoice-number pairs against prior runs.
5. Looks up the PO, checks vendor identity, vendor status, PO status and currency.
6. Compares the invoice against the remaining PO balance, allowing a documented tolerance configured in the decision engine.
7. Reconciles subtotal + tax against grand total.
8. Produces APPROVE, PENDING or REJECT with a control-by-control audit trail.
9. Stores runs in local SQLite and shows a history dashboard and PO balance ledger.

The app does not release payments. APPROVE means the invoice passed the demo controls and can be routed for an authorised AP approval.

## Run locally

Requires Python 3.10+ and the Tesseract OCR binary for scanned-PDF fallback.

```bash
python -m venv .venv
# Windows PowerShell:
.venv\\Scripts\\Activate.ps1
# macOS/Linux:
source .venv/bin/activate

pip install -r requirements.txt
streamlit run app.py
```

On Windows, install Tesseract separately and ensure `tesseract.exe` is on PATH. On Ubuntu/Debian, install it with `sudo apt-get install tesseract-ocr`.

## Test the decision engine

```bash
python -m pytest -q
```

The bundled sample inputs are in `samples/`:

| File | Expected result | What it demonstrates |
|---|---|---|
| `happy_path.pdf` | APPROVE | Clean invoice, exact PO/vendor match and arithmetic reconciliation |
| `overbilling.pdf` | PENDING | Invoice exceeds the available PO amount beyond tolerance |
| `vendor_mismatch.pdf` | REJECT | Supplier on invoice differs from the PO supplier |
| `missing_po.pdf` | PENDING | No PO reference is present |
| `scanned_invoice.pdf` | APPROVE | Image-only PDF invokes OCR fallback |
| `split_invoice_1.pdf` + `split_invoice_2.pdf` | APPROVE + APPROVE | Two partial invoices consume one PO balance in sequence |

To demonstrate duplicate protection, run `happy_path.pdf` once, then run the same file again. The second run is rejected and recorded in history.

## Data contract

The PO register is a CSV with these required columns:

- `po_number`
- `vendor`
- `po_amount`
- `currency`

Optional columns: `vendor_status` (`APPROVED` / other), `po_status` (`OPEN`, `APPROVED`, `CLOSED`, etc.), and `description`. A sample register is included as `sample_po_register.csv`. The sidebar allows a different CSV to be supplied at runtime.

## Decision policy and assumptions

- Required fields: vendor, invoice number, invoice date and total. If any are missing, status is PENDING.
- Duplicate file fingerprint or same vendor + invoice number: REJECT.
- Supplier mismatch to the PO: REJECT. A close but non-identical supplier name is PENDING for legal-entity review.
- Missing or unknown PO: PENDING.
- Vendor not marked APPROVED: REJECT. PO not OPEN / APPROVED: PENDING.
- Currency mismatch or unreadable currency: PENDING.
- Amount tolerance: maximum of 1% of PO value or INR 100. An invoice above the remaining PO balance beyond tolerance is PENDING. An invoice below the balance is allowed as a partial invoice; approved invoices reduce the remaining balance.
- Arithmetic tolerance: subtotal + tax must be within INR 1 of the grand total.
- Only APPROVE runs consume PO balance. PENDING and REJECT runs do not.
- The demo uses a local SQLite database (`invoice_runs.db`). Delete that file to reset history before a fresh demo.

These are explicit demonstration assumptions, not universal accounting policy. They are surfaced in the UI so an interviewer can challenge or change them.

## Deploy on Streamlit Community Cloud

1. Push the contents of this folder to a GitHub repository (keep `app.py`, `invoice_engine.py`, `requirements.txt`, `packages.txt`, `sample_po_register.csv` and `samples/`).
2. In Streamlit Community Cloud, create an app from that repo and set the main file to `app.py`.
3. Deploy. `packages.txt` installs Tesseract for the OCR fallback.
4. Test one happy-path invoice and at least one edge case on the deployed URL. Keep the app URL for the case-study submission.

The SQLite database is local to the app instance; for a short demo this is acceptable. For a production workflow, move run history and PO data to a managed database with access controls and backups.

## Five-minute demo order

1. Upload `happy_path.pdf` and show the five live execution stages and APPROVE result.
2. Upload the same invoice again and show duplicate detection → REJECT.
3. Upload `overbilling.pdf` and show PO-balance overage → PENDING.
4. Open Run history and show all three decisions and their audit reasons.
5. Briefly show the Decision logic tab and explain that payment release remains human-authorised.

Optional: use `scanned_invoice.pdf` to demonstrate OCR fallback if time permits.
