# Ledger-risk-1.0 model card

**Intended use:** prioritize proposed payment exception review in a fictional accounts-payable demo. Not intended for automated payment authorization, fraud accusation, regulated decisions, or any production deployment.

**Training data:** `data/training_experiment.csv` is generated from seeded fictional features and probabilistic labels. It includes `partition` and `synthetic_label` for reproduction only. The runtime model receives only 11 features, never the label or partition. Training includes noise and overlapping classes. The independent demo ERP records are not an external test set.

**Features:** amount ratio relative to typical vendor, log amount, missing invoice, amount mismatch, beneficiary changed, vendor mismatch, unapproved, duplicate invoice, reused reference, new vendor, and off-hours UTC. Compare the function in `ledgerguard/risk.py` used in both training and runtime.

**Training:** fit candidates on 60%, tune threshold and compare candidates on 20%, evaluate on remaining 20%. Logistic Regression (standardized, class-weighted) and Random Forest (class-weighted, capped depth). Selection metric average precision; threshold chosen by maximum validation F1. Fixed seeds 42/43, pinned packages. Run `python -m ledgerguard.train` and inspect `models/evaluation.json` for exact numbers.

**Limitations:** synthetic data is generated from assumptions, so no generalization to real payment systems is established. Class weights and threshold selection do not produce calibrated probabilities. Labels are noisy and not independent ground truth from a fraud investigator. Time-series behavior and account-specific leakage are not evaluated; use temporal and vendor group validation with real approved data. Model metrics do not include the mandatory control overlay. A control failure indicates a need for review, not proof of fraud. Evidence is descriptive reconciliation, not causal feature attribution. Investigate fairness, stability, false-positive burden, calibration and false-negative costs with finance and risk owners. Model artifacts are trusted local builds only.

**Evaluation:** selected logistic candidate on held-out data: average precision 0.3962, ROC-AUC 0.8083, precision 0.204, recall 0.6071, F1 0.3054, confusion matrix [[917,199],[33,51]]. See the evaluation file for both candidates; do not report accuracy as proof of business value.
