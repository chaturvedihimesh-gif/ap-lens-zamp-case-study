# Test results

Last local core-engine verification: 7 tests passed.

Covered scenarios:

1. Standard invoice extracts correctly and is approved.
2. Exact duplicate is rejected.
3. Invoice above the remaining PO balance is pending.
4. Supplier / PO mismatch is rejected.
5. Missing PO reference is pending.
6. Image-only PDF uses OCR fallback and extracts the invoice successfully.
7. Two partial invoices against one PO are approved in sequence using the remaining balance.

Validation performed with Python compilation (`py_compile`) and `pytest`. The Streamlit front-end itself was not launched in this environment because the Streamlit package was not preinstalled and outbound package installation was unavailable. Install from `requirements.txt` before local use or deploy via Streamlit Community Cloud.
