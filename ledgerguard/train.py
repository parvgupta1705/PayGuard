"""Reproducible synthetic experiment; no customer records or claimed real-world accuracy."""
import csv, json, math
from pathlib import Path
import numpy as np
import joblib
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.model_selection import train_test_split
from sklearn.metrics import (precision_score, recall_score, f1_score, average_precision_score,
                             roc_auc_score, confusion_matrix, accuracy_score)
from .risk import FEATURES, ROOT, features, vector


def samples(n=6000, seed=42):
    rng = np.random.default_rng(seed)
    for i in range(n):
        typical = int(rng.integers(100000, 18000000))
        amount = max(100, int(typical * rng.lognormal(0,.55)))
        vendor = {'typical_paise': typical, 'beneficiary':'B-1', 'age_days':int(rng.integers(1,900))}
        invoice = {'vendor_id':'V-1','amount_paise':amount,'approved':True}
        payment = {'vendor_id':'V-1','amount_paise':amount,'beneficiary':'B-1','occurred_at':f'2026-01-01T{int(rng.integers(0,24)):02}:00:00'}
        # Independent, overlapping control failure simulations; labels probabilistic, not an input.
        if rng.random()<.045: invoice=None
        if invoice and rng.random()<.075: payment['amount_paise']+=int(rng.integers(1000, 250000))
        if rng.random()<.055: payment['beneficiary']='B-2'
        if invoice and rng.random()<.025: invoice['vendor_id']='V-2'
        if invoice and rng.random()<.065: invoice['approved']=False
        f = features(payment, invoice, vendor, rng.random()<.07, rng.random()<.035)
        logit = -4.4 + 2.4*f['beneficiary_changed'] + 2.0*f['reference_reused'] + 1.8*f['duplicate_invoice'] + 1.4*f['invoice_missing'] + 1.2*f['unapproved'] + 1.6*f['vendor_mismatch'] + .85*f['amount_mismatch'] + .9*f['new_vendor'] + .45*f['off_hours'] + .48*min(f['amount_ratio'],6) + 1.1*(f['beneficiary_changed'] and f['new_vendor'])
        probability = 1/(1+math.exp(-logit))
        yield f, int(rng.random()<probability)


def metrics(y,p,t):
    pred=p>=t
    return {'precision':float(precision_score(y,pred,zero_division=0)), 'recall':float(recall_score(y,pred,zero_division=0)),
            'f1':float(f1_score(y,pred,zero_division=0)), 'pr_auc':float(average_precision_score(y,p)),
            'roc_auc':float(roc_auc_score(y,p)), 'accuracy':float(accuracy_score(y,pred)),
            'confusion_matrix':confusion_matrix(y,pred,labels=[0,1]).tolist()}


def train(root=ROOT):
    rows=list(samples()); X=np.array([vector(f) for f,_ in rows]); y=np.array([label for _,label in rows]);
    indices=np.arange(len(y)); train_idx, held=train_test_split(indices,test_size=.4,random_state=42,stratify=y)
    val_idx,test_idx=train_test_split(held,test_size=.5,random_state=43,stratify=y[held])
    candidates={'logistic_baseline':make_pipeline(StandardScaler(),LogisticRegression(max_iter=1000,class_weight='balanced',random_state=42)),
                'random_forest':RandomForestClassifier(n_estimators=100,max_depth=7,min_samples_leaf=12,class_weight='balanced',random_state=42,n_jobs=2)}
    fitted={}; validation={}; thresholds={}
    for name,model in candidates.items():
        model.fit(X[train_idx],y[train_idx]); fitted[name]=model
        probs=model.predict_proba(X[val_idx])[:,1]
        threshold=max(np.arange(.10,.91,.025),key=lambda t:f1_score(y[val_idx],probs>=t,zero_division=0))
        thresholds[name]=float(threshold); validation[name]=metrics(y[val_idx],probs,threshold)
    # Select model by validation average precision, not on test set.
    selected=max(validation,key=lambda n:validation[n]['pr_auc']); model=fitted[selected]
    results={n:metrics(y[test_idx],m.predict_proba(X[test_idx])[:,1],thresholds[n]) for n,m in fitted.items()}
    report={'model_version':'ledger-risk-1.0','dataset':'Seeded synthetic payment-control experiment (not bank or customer data)', 'seed':42,
            'samples':len(y),'positive_count':int(y.sum()),'positive_rate':float(y.mean()),'split':{'train':len(train_idx),'validation':len(val_idx),'test':len(test_idx),'test_positive':int(y[test_idx].sum())},
            'features':FEATURES,'selected_model':selected,'threshold':thresholds[selected],'selection':'Highest validation average precision; threshold maximizes validation F1. Test set untouched during selection.',
            'validation':validation,'test':results,'test_thresholds':thresholds,
            'limitations':'Synthetic labels use a probabilistic generator based on control risks. Class-weighted model scores are not calibrated fraud probabilities. Test metrics measure synthetic generalization only.'}
    (root/'models').mkdir(exist_ok=True); (root/'data').mkdir(exist_ok=True)
    joblib.dump(model,root/'models'/'risk_model.joblib',compress=3)
    (root/'models'/'evaluation.json').write_text(json.dumps(report,indent=2))
    partitions={int(i):label for ids,label in [(train_idx,'train'),(val_idx,'validation'),(test_idx,'test')] for i in ids}
    with (root/'data'/'training_experiment.csv').open('w',newline='') as fp:
        w=csv.writer(fp);w.writerow(FEATURES+['synthetic_label','partition'])
        for i,(f,label) in enumerate(rows):w.writerow(vector(f)+[label,partitions[i]])
    return report

if __name__=='__main__':
    print(json.dumps(train(),indent=2))
