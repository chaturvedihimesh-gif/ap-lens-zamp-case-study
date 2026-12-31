# AP Lens — 5-minute demo walkthrough

Use your own voice and keep the app visible. Do not use an AI voice. Aim for 4:30–4:50 so the recording stays below the 5-minute limit.

## 0:00–0:30 — Set the context

“I'm demonstrating AP Lens, an invoice-processing workflow for an accounts-payable team. The input is a vendor invoice PDF and a purchase-order register. The output is not just extracted text: the workflow decides whether the invoice can proceed, needs review, or should be rejected, and it records why. For this case study I'm using realistic synthetic invoices and a sample PO register.”

## 0:30–1:35 — Happy path

“First I'll process a standard invoice. The app ingests the PDF and extracts the supplier, invoice number, date, PO reference, subtotal, tax and total. It then checks whether this invoice has been seen before, finds the PO, verifies the supplier and PO status, compares the invoice against the available PO balance, and checks that subtotal plus tax reconciles to the grand total.”

Run `happy_path.pdf` and show the stages and the `APPROVE` result.

“The important distinction is that extraction and decisioning are separate. OCR or text parsing identifies candidate fields, while deterministic controls decide the outcome. This makes the result explainable and avoids asking a generative model to make an unbounded payment decision.”

## 1:35–2:25 — Duplicate edge case

“Now I'll submit the exact same invoice again. The system checks both the file fingerprint and the vendor-plus-invoice-number combination against previous runs. It identifies the duplicate and rejects the second submission, with the reason visible in the audit trail.”

Run `happy_path.pdf` again. Show `REJECT` and the duplicate-control row.

## 2:25–3:15 — Overbilling edge case

“Next is an invoice that references a valid PO and supplier, but the invoice total exceeds the remaining PO value beyond the configured tolerance. This is not automatically rejected because it could be a legitimate amendment or a data issue. It is routed to `PENDING` so AP can investigate before payment.”

Run `overbilling.pdf`. Show the amount-vs-PO-balance check and the `PENDING` reason.

## 3:15–3:55 — Missing reference or mismatch

“Here's another example of a deliberate exception. An invoice with no PO reference is not matched by guesswork; it goes to `PENDING`. A vendor that does not match the supplier on the PO is blocked as `REJECT`, which helps prevent cross-vendor billing.”

Run either `missing_po.pdf` or `vendor_mismatch.pdf` depending on time.

## 3:55–4:30 — History and PO balance

“Every execution is stored with its status, extracted fields, checks and reasons. The run-history page gives the AP team an audit trail, while the PO register view shows approved amounts and the remaining balance. The workflow also supports split invoices: two partial invoices can consume one PO balance across separate runs.”

Show Run history and PO register. Optionally run `split_invoice_1.pdf`, then `split_invoice_2.pdf` if you have time.

## 4:30–4:50 — Close with the human boundary

“The scope is intentionally a decision-support workflow, not an autonomous payment system. `APPROVE` means the configured controls passed and the invoice can be routed to an authorised AP approver. In a production deployment, I would add vendor-master integration, role-based approvals, secure storage, monitoring and a managed database. The rules and thresholds are explicit, so the finance team can tune them to its own policy.”
