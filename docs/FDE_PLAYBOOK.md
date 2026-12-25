# Forward Deployed Engineer walkthrough

## Customer discovery scenario (fictional)

A finance operations lead at a mid-sized manufacturer receives vendor master, invoice and payment exports from disconnected systems. The controller wants potential duplicate payments and beneficiary changes surfaced before approval. They need a review queue, source evidence and a clear audit record. Start by asking: Which source is authoritative? Who approves? How are credit notes, partial and recurring payments managed? What is the current exception volume? What data can leave the customer environment? Define a pilot scoped to a single INR payment register.

### Proposed acceptance criteria (not actual customer validation)

- Imported counts and integer-paise totals reconcile with the source extract.
- Duplicate replays do not create duplicate records or cases.
- Invalid or conflicting batches do not partially write.
- Known control failure scenarios create the expected review cases and source evidence.
- Every analyst decision has a rationale, timestamp and previous version protection.
- Review reports cite stored source IDs; outside AI is opt-in, no automatic release.
- Measure analyst review time and alert precision in a customer-approved pilot before claiming savings.

## 4-minute demo

1. Show the dashboard and identify unresolved exposure. Explain exposure versus confirmed loss. Reconcile the totals against the register.
2. Open the beneficiary-mismatch case; compare master and proposed beneficiary, invoice approval and amount. Generate the evidence packet. Explain that a source discrepancy is not fraudulent proof.
3. Save a hold recommendation with a rationale. Show the status and audit event; explain that this is decision support, not a banking API.
4. Open integrations; validate `sample_exception.csv` then commit. Re-import to demonstrate exact ID replay protection. Show the new exception. Explain the synchronous transaction boundary.
5. Open model evaluation: compare the logistic baseline and random forest, validation threshold, confusion matrix. Be honest about synthetic labels, false positives and class imbalance. Explain why the rule overlay exists.
6. Open Swagger and demonstrate the JSON contract. Discuss how you would implement a client-approved ERP connector and identity management.

## JD alignment

- Finance: AP workflow, approved invoice, vendor master, payment register, reconciliation controls, review and audit.
- Integration: data import contract, preview, replay handling, JSON and CSV, source identifiers.
- AI engineering: same feature contract for training and inference, model choice, validation, evaluation and read-only evidence retrieval; optional external model adapter.
- Ownership and testing: runnable local artifact, verification tests, explicit limitations and pilot acceptance criteria.
- Customer relationship: hypothetical discovery and rollout; no real customer was interviewed or deployed to.

## Interview prompts

**Why not Kafka?** Local AP batches are bounded; synchronous SQLite transactions are easier to reproduce and verify. At production volumes, use durable queues/outbox, idempotent consumer and explicit retry/dead-letter handling, not a second browser risk engine.

**Why choose Logistic Regression over Random Forest?** We compared both on validation average precision, selected the logistic candidate, then reported untouched test performance. A complex model is not intrinsically superior.

**How is AI used?** A fitted classifier scores label-free features; a deterministic tool orchestrator builds source-grounded review packets. Optional configured chat model produces a draft with citation reference checks. Neither can execute a financial decision.

**What if the model misses a duplicate?** Hard reconciliation policy can create a review case independently of the classifier. A low score cannot bypass mandatory controls.

**What if the same file is uploaded again?** Identical primary key and payload is skipped; differing payload with same key rejects the full batch. This is replay idempotency, not distributed exactly-once processing.

**What is next for production?** SSO/RBAC, source system read-only adapter, field-level redaction, tenant boundaries, concurrent ingestion strategy, settlement/credit-note matching, independent real-label validation, operational metrics, human acceptance, security review and monitored staged rollout.

## Resume wording after you run and understand it

**LedgerGuard — Payment Risk & Reconciliation Intelligence** | Python, FastAPI, SQLite, scikit-learn, REST APIs
- Built a finance operations prototype integrating ERP-style vendor, invoice and payment records through atomic CSV/JSON ingestion, explainable control checks and an auditable human-review workflow.
- Trained and evaluated two classifiers on 6,000 synthetic examples using separated train/validation/test splits; built an evidence-grounded investigation assistant and automated API/workflow tests.

Do not claim ClearTax employment, production rollout, business impact or real fraud accuracy. Study the code and reproduce the demo before using these bullets.
