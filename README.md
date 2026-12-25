# LedgerGuard

**Enterprise payment risk & reconciliation intelligence**

An end-to-end finance operations prototype designed to help an accounts-payable analyst investigate suspicious or inconsistent proposed supplier payments. LedgerGuard imports vendor master, invoice and payment records; reconciles them against seven documented control policies; trains and invokes a real classifier; opens prioritized review cases; produces evidence-grounded review packets; and captures human decisions in SQLite. It never initiates, releases or blocks a real payment.

> **Demo boundary:** data and labels are synthetic, vendor names are fictional, and no customer ERP, bank or ClearTax system is connected. This is a local portfolio prototype, not production-ready financial software. ClearTax is not affiliated with this project.

## Why it exists

Corporate finance teams commonly deal with multiple source systems. A proposed payment can disagree with the approved invoice, name the wrong vendor, carry an unverified beneficiary or duplicate a prior payment. A risk score alone is insufficient: an analyst needs source references, actionable controls, a review trail and verifiable totals.

LedgerGuard is an integration-driven redesign of my transaction monitoring concept. It focuses on the accounts-payable stage after procurement, distinct from policy Q&A and compliance checks.

## Start in under five minutes (Windows / VS Code)

Requirements: Python **3.12 (64-bit)**, PowerShell, an internet connection for installing Python dependencies, and a modern browser. Node, MySQL, MongoDB and Kafka are **not required**. The supplied model was trained with the pinned scikit-learn version; do not load arbitrary model files from untrusted sources.

1. Extract the ZIP to a folder such as `D:\Projects\LedgerGuard`. Open that folder in VS Code (the folder containing `requirements.txt`).
2. Open a PowerShell terminal in VS Code and run:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn ledgerguard.main:app --host 127.0.0.1 --port 8000
```

3. Go to **http://127.0.0.1:8000**. The first launch creates `runtime/ledger.db` and imports the included mock ERP records (8 vendors, 80 invoices, 80 payments). Stop with Ctrl+C; restart with the same final command. Data is persistent. Run `http://127.0.0.1:8000/docs` for the OpenAPI interface.
4. Open **Review queue**, investigate a critical case, generate a review packet, and record a reasoned demo decision.
5. Open **Data integrations**, choose Payments, upload `data/sample_exception.csv`, click Validate preview, then Commit import. Re-uploading the same file skips the duplicate. It deliberately refers to an existing invoice and an unverified beneficiary.
6. Open **Model evaluation** to inspect actual measured test metrics. Open **Audit trail** to verify the activity history.

If port 8000 is taken, use `--port 8001` and open that port in the browser. If Python 3.12 is missing, install it and reopen VS Code. On macOS/Linux use `python3.12 -m venv .venv`, `.venv/bin/python -m pip install -r requirements.txt`, and `.venv/bin/python -m uvicorn ledgerguard.main:app --host 127.0.0.1 --port 8000`.

### Run automated checks

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m ledgerguard.train
```

Stop the application before retraining; restart to load the new artifact. Training is deterministic and regenerates both the dataset and evaluation JSON. To regenerate the fictional source exports, `python -m ledgerguard.demo`. Do not delete your existing database casually. For a fresh demo, stop the server and point `LEDGER_DB` to a new path. For an empty environment (no fixture data), use `$env:LEDGER_SEED_DEMO='0'` and a new `$env:LEDGER_DB='runtime/empty.db'` before startup.

Optional Docker packaging: `docker compose up --build` (Docker Desktop required). The compose port is bound to loopback, and a named volume persists the data. Docker execution was not verified in the build environment.

## Product workflow

| View | Purpose |
|---|---|
| Overview | Live database aggregates, payment activity, risk distribution and unresolved exposure |
| Review queue | Prioritized high/critical cases; search, filter, inspect invoice and vendor evidence, decide |
| Payment register | View all scored payment records, including low-risk records |
| ERP records | Inspect imported vendor and invoice source tables |
| Data integrations | CSV headers, validation preview, atomic import, replay protection and history |
| Investigation assistant | Read-only daily briefing or case review packet with exact references and tool trace |
| Model evaluation | Test metrics, model comparison, threshold, confusion matrix and methodology |
| Audit trail | Payment assessment, imports and reviewer decisions; case CSV export |

### Architecture

```mermaid
flowchart TD
    ERP[ERP-style CSV / JSON] --> V[FastAPI validation and transactional ingestion]
    V --> R[Source reconciliation / feature extraction]
    R --> ML[Fitted sklearn model]
    R --> P[Mandatory finance controls]
    ML --> D[Hybrid risk and case decision]
    P --> D
    D --> DB[(SQLite source records, scores, cases, audit)]
    DB --> API[Read APIs and review decisions]
    API --> UI[Browser dashboard]
    DB --> T[Read-only investigation tools]
    T --> E[Evidence packet]
    E --> UI
    E -. optional explicit consent .-> L[External chat model draft]
    L --> UI
```

- **Python / FastAPI / Pydantic** for integration API, validation, orchestration and model inference.
- **SQLite** with atomic write transactions and unique primary keys for easy reproducible local setup.
- **scikit-learn** genuine trained Logistic Regression and Random Forest comparison, validation-based selection, held-out evaluation; model packaged via joblib.
- **HTML / CSS / JavaScript** light enterprise UI, no frontend dependency installation or browser-side scoring.
- **unittest / FastAPI TestClient**, optional Docker, GitHub Actions CI configuration.

The earlier React/Kafka/MongoDB architecture is intentionally replaced with a smaller integrated service. This avoids maintaining two risk engines or requiring a broker for a student demo. Future clients can use the JSON API directly; asynchronous ingestion and a broker are production extensions, not implemented features.

## ML methodology and limitations

The 6,000-row generated experiment has 421 synthetic positive labels (7.02%). Both models use the same 11 label-free features. Samples are stratified into training (3,600), validation (1,200), and test (1,200). Class weighting addresses imbalance. Choose the classifier by validation average precision and classification threshold by validation F1. Final results in `models/evaluation.json` are computed on the untouched test split. The selected model is Logistic Regression; Random Forest is the challenger.

| Selected logistic model, synthetic test | Measured result |
|---|---:|
| Average precision (PR-AUC convention) | 0.3962 |
| ROC-AUC | 0.8083 |
| Precision | 20.4% |
| Recall | 60.7% |
| F1 | 0.3054 |
| True negative / false positive | 917 / 199 |
| False negative / true positive | 33 / 51 |

The experiment is deliberately difficult: overlapping risks and probabilistic labels produce imperfect performance. These results are **not real-world fraud-detection accuracy**. Scores are uncalibrated class-weighted outputs. The test metrics assess model-only classification, not mandatory rule review performance. The feature-based control findings are not SHAP explanations. Recalibration, real labels, model drift validation and customer-approved controls are necessary before external adoption. See [model card](docs/MODEL_CARD.md).

## Optional external AI drafting

No external key is required for the default read-only assistant. It deterministically retrieves a case, matching invoice, vendor master, related payments and the relevant policy controls. It then assembles source-tagged recommendations. Daily briefing retrieves summary and prioritized unresolved cases.

For an approved chat model with a compatible JSON chat endpoint, set `LEDGER_LLM_ENDPOINT`, `LEDGER_LLM_MODEL` and optionally `LEDGER_LLM_TOKEN` in the launching shell. The Investigation assistant page then shows an explicit opt-in checkbox before sending retrieved evidence to the configured endpoint. The adapter requests structured JSON and rejects references not present in the packet. It cannot change records. Reference validation is not factual entailment verification; always review the draft. Network failures fall back to the local packet. The adapter is tested with mocked responses; no live external model was tested. Use synthetic or explicitly authorized data, never production financial records in an unapproved model.

## Integration and controls

See [integration guide](docs/INTEGRATION.md) for CSV schema, JSON example, validation behavior and API list; [architecture and FDE demo](docs/FDE_PLAYBOOK.md) for stakeholder workflow, requirements mapping, and interview walkthrough.

## Repository layout

```text
ledgerguard/    Python application, persistence, risk, synthetic generator, training, assistant
static/         Responsive finance analyst console
models/         Trained model artifact and exact evaluation metadata
data/           Generated experiment CSV and fictional ERP source data
tests/          Automated API, workflow and adapter tests
docs/           Model card, integration guide, FDE walkthrough and verification notes
.github/        CI configuration
```

## Safety, limitations and deployment

Local demonstration only. It binds to loopback by default, contains no real financial account numbers or credentials, has no destructive cleanup endpoint, validates inputs, parameterizes SQL, escapes HTML and guards spreadsheet CSV output. It does not implement authenticated users or RBAC; reviewer names are demo labels. Audit records are not tamper-proof. Other limits: single-currency INR, exact amount matching (no allocation/partial-payment reconciliation), local database, synchronous ingestion, no live ERP connector, no live bank payment integration, no real user adoption evidence. Do not expose it on the internet without identity, authorization, HTTPS, tenant isolation, secret management, redaction, monitoring, load testing and customer security review.

## Author / usage

Portfolio prototype prepared for Parv Gupta. Before publishing, run it yourself, study the design and tests, and describe only the functionality and results you can verify. This repo is not a claim of employment, customer deployment or independent production adoption.
