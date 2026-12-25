"""One consistent, label-free feature contract for training and online inference."""
from pathlib import Path
import json
import joblib
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
FEATURES = ['amount_ratio', 'amount_log', 'invoice_missing', 'amount_mismatch',
            'beneficiary_changed', 'vendor_mismatch', 'unapproved', 'duplicate_invoice',
            'reference_reused', 'new_vendor', 'off_hours']
POLICY = {
    'invoice_missing': ('AP-01', 'Invoice not found', 'Locate an approved invoice in the ERP before release.'),
    'amount_mismatch': ('AP-02', 'Payment / invoice amount mismatch', 'Reconcile invoice and payment amounts; inspect credit notes or split payment history.'),
    'beneficiary_changed': ('AP-03', 'Beneficiary account differs from vendor master', 'Verify the change through an independently established vendor contact.'),
    'vendor_mismatch': ('AP-04', 'Invoice vendor differs from payment vendor', 'Confirm the vendor master and invoice ownership.'),
    'unapproved': ('AP-05', 'Invoice not approved', 'Route to an authorized finance approver.'),
    'duplicate_invoice': ('AP-06', 'Invoice has an existing payment record', 'Check whether the earlier payment was settled, reversed or intentionally partial.'),
    'reference_reused': ('AP-07', 'Bank reference already recorded', 'Reconcile bank reference and investigate possible duplicate or import error.'),
}

def features(payment, invoice, vendor, duplicate_invoice=False, reference_reused=False):
    amount = payment['amount_paise']
    return {
        'amount_ratio': min(20.0, amount / max(1, vendor['typical_paise'])) if vendor else 1.0,
        'amount_log': float(np.log1p(amount / 100)),
        'invoice_missing': int(invoice is None),
        'amount_mismatch': int(invoice is not None and amount != invoice['amount_paise']),
        'beneficiary_changed': int(vendor is None or payment['beneficiary'] != vendor['beneficiary']),
        'vendor_mismatch': int(invoice is not None and invoice['vendor_id'] != payment['vendor_id']),
        'unapproved': int(invoice is not None and not invoice['approved']),
        'duplicate_invoice': int(duplicate_invoice),
        'reference_reused': int(reference_reused),
        'new_vendor': int(vendor is None or vendor['age_days'] < 30),
        'off_hours': int(int(payment['occurred_at'][11:13]) in (0,1,2,3,4,5,22,23)),
    }

def vector(row):
    return [row[k] for k in FEATURES]

class RiskEngine:
    def __init__(self, model_dir=ROOT/'models'):
        self.model = joblib.load(model_dir/'risk_model.joblib')
        self.report = json.loads((model_dir/'evaluation.json').read_text())
        if self.report['features'] != FEATURES:
            raise RuntimeError('Model feature contract mismatch; retrain the model.')

    def score(self, f):
        p = float(self.model.predict_proba([vector(f)])[0, 1])
        evidence = [{'code': code, 'title': title, 'recommendation': recommendation}
                    for feature, (code, title, recommendation) in POLICY.items() if f[feature]]
        if f['amount_ratio'] >= 2.5:
            evidence.append({'code':'ML-01','title':f"{f['amount_ratio']:.1f}× typical vendor amount",'recommendation':'Compare with historical expenditure and purchase approval.'})
        if f['new_vendor']:
            evidence.append({'code':'ML-02','title':'New or unknown vendor','recommendation':'Confirm onboarding and vendor master controls.'})
        if f['off_hours']:
            evidence.append({'code':'ML-03','title':'Out-of-hours payment','recommendation':'Confirm the origin and batch schedule.'})
        hard = any(f[k] for k in POLICY)
        threshold = self.report['threshold']
        level = 'critical' if (f['beneficiary_changed'] or f['reference_reused']) else ('high' if hard or p >= threshold else ('medium' if p >= threshold * .55 else 'low'))
        if not evidence and level in ('high','critical'):
            evidence.append({'code':'ML-04','title':'Model score exceeds validation threshold','recommendation':'Review transaction evidence; score alone is not proof of fraud.'})
        return {'score': round(p, 5), 'risk': level, 'evidence': evidence, 'model_version': self.report['model_version'], 'review_required': level in ('high','critical')}
