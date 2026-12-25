# Integration guide

The system accepts ERP-style extracts, not a proprietary ERP connection. IDs are opaque strings. All amounts are INR, positive, at most two decimals; internally stored in integer paise. UTC timestamps are required and normalized. Example beneficiary tokens are fictional; never include bank credentials.

| Dataset | Required headers |
|---|---|
| vendors | `id,name,beneficiary,typical_amount,age_days` |
| invoices | `id,vendor_id,amount,po_number,approved` |
| payments | `id,invoice_id,vendor_id,amount,beneficiary,bank_ref,occurred_at` |

Import in order vendors → invoices → payments. An unknown vendor rejects the batch; an absent invoice produces review evidence rather than rejecting a payment. `approved` is true/false/1/0. No label is accepted at scoring time. CSV maximum 1 MiB or 500 rows. Exact same ID and values skip; same ID and differing values conflict (HTTP 409). Batch is atomic. Preview performs the full scoring/import transaction and rolls it back; commit repeats validation against current state. Existing source records cannot be edited through this prototype. Create a separate controlled correction workflow before client adoption.

### REST examples

Use `/docs` (OpenAPI interactive interface), or run in PowerShell:

```powershell
$body = @{ rows = @(@{ id='VEN-999'; name='Fictional Supplier'; beneficiary='BEN-999-A'; typical_amount='12000.00'; age_days=45 }) } | ConvertTo-Json -Depth 5
Invoke-RestMethod -Uri 'http://127.0.0.1:8000/api/import/vendors/json?preview=true' -Method Post -ContentType 'application/json' -Body $body
```

To import the demo exception CSV, use the UI or `curl.exe --data-binary '@data/sample_exception.csv' -H 'Content-Type: text/csv' 'http://127.0.0.1:8000/api/import/payments/csv?preview=true'`. Use `preview=false` only when ready.

| Endpoint | Behavior |
|---|---|
| GET `/api/health` | Database readiness and model version |
| GET `/api/summary` | Reconciled counts, sums, risk distribution and daily counts |
| GET `/api/records/{entity}` | payment, invoice, vendor, import and audit records (`payments`, `invoices`, `vendors`, `imports`, `audit`) |
| POST `/api/import/{entity}/csv` | Raw CSV bytes and optional preview |
| POST `/api/import/{entity}/json` | `{ "rows": [...] }` and optional preview |
| GET `/api/templates/{entity}` | CSV headers |
| GET `/api/cases` | Status filter and risk-prioritized case listing |
| GET `/api/cases/{case_id}` | Joined details and evidence |
| POST `/api/cases/{case_id}/decision` | `action`, `note`, `reviewer`, `version`; stale version conflicts |
| POST `/api/assistant` | `task` daily_briefing/case_review; optional case_id and external_draft |
| GET `/api/model` | Training metadata & actual held-out metrics |
| GET `/api/policies` | Control policy registry |
| GET `/api/export/cases` | CSV review export |

### Control contract

AP-01 missing invoice; AP-02 amount mismatch; AP-03 beneficiary mismatch; AP-04 payment versus invoice vendor mismatch; AP-05 unapproved invoice; AP-06 invoice already seen in payment register; AP-07 bank reference already seen. AP-03 and AP-07 are critical; remaining controls are high. A high model score may independently open a high case. Medium and low payments are stored but do not create cases. Duplicates are first-seen by ingestion order, not settlement history, and should be investigated, not assumed fraudulent. This design deliberately treats partial payments as potential exceptions. Existing payments keep their original score and evidence snapshot.
