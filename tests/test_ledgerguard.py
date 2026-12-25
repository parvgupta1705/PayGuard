import unittest,tempfile,csv,io,json
from pathlib import Path
from fastapi.testclient import TestClient
from ledgerguard.main import create_app
from ledgerguard.risk import FEATURES, features, ROOT, RiskEngine
from ledgerguard.store import normalize, InputError

SAMPLE=(ROOT/'data'/'sample_exception.csv').read_bytes()
class TestAPI(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'test.db';self.client=TestClient(create_app(self.path));self.client.__enter__()
    def tearDown(self):self.client.__exit__(None,None,None);self.tmp.cleanup()
    def summary(self):return self.client.get('/api/summary').json()
    def ingest(self,body,preview=False):return self.client.post(f'/api/import/payments/csv?preview={str(preview).lower()}',content=body,headers={'Content-Type':'text/csv'})
    def test_health_and_frontend(self):
        self.assertEqual(self.client.get('/api/health').json()['status'],'ready');self.assertIn('LedgerGuard',self.client.get('/').text); self.assertEqual(self.client.get('/static/app.js').status_code,200);self.assertEqual(self.client.get('/static/style.css').status_code,200); self.assertEqual(self.client.get('/openapi.json').status_code,200)
    def test_seed_totals_are_database_reconciled(self):
        s=self.summary();rows=self.client.get('/api/records/payments').json();cases=self.client.get('/api/cases').json(); self.assertEqual(s['payments'],80);self.assertEqual(s['total_paise'],sum(p['amount_paise'] for p in rows));self.assertEqual(s['pending'],len(cases));self.assertEqual(s['exposure_paise'],sum(c['amount_paise'] for c in cases));self.assertEqual(sum(r['count'] for r in s['risk_distribution']),80)
    def test_preview_rollback_and_import_idempotency(self):
        s=self.summary();self.assertEqual(self.ingest(SAMPLE,True).json()['inserted'],1);self.assertEqual(self.summary(),s)
        self.assertEqual(self.ingest(SAMPLE).json()['inserted'],1);self.assertEqual(self.summary()['payments'],81)
        self.assertEqual(self.ingest(SAMPLE).json()['skipped'],1);self.assertEqual(self.summary()['payments'],81)
        case=self.client.get('/api/cases/CASE-PAY-DEMO-NEW').json();self.assertEqual(case['risk'],'critical');self.assertIn('AP-03',[x['code'] for x in case['evidence']]);self.assertIn('AP-06',[x['code'] for x in case['evidence']])
    def test_atomic_conflict(self):
        self.ingest(SAMPLE);parts=SAMPLE.decode().splitlines(); first=parts[1].replace('PAY-DEMO-NEW','NEW-ATOMIC');conflict=parts[1].replace('BEN-UNVERIFIED','DIFFERENT');body=('\n'.join([parts[0],first,conflict])+'\n').encode();self.assertEqual(self.ingest(body).status_code,409);self.assertEqual(self.summary()['payments'],81)
    def test_invalid_rows(self):
        self.assertEqual(self.ingest(b'foo,bar\na,b').status_code,422);self.assertEqual(self.ingest(SAMPLE.replace(b'VEN-003',b'UNKNOWN')).status_code,422);self.assertEqual(self.summary()['payments'],80)
    def test_invalid_json_and_amount(self):
        row=next(csv.DictReader(io.StringIO(SAMPLE.decode())));row['amount']='-1';self.assertEqual(self.client.post('/api/import/payments/json',json={'rows':[row]}).status_code,422);row['amount']='1.0001';self.assertEqual(self.client.post('/api/import/payments/json',json={'rows':[row]}).status_code,422);row['amount']='NaN';self.assertEqual(self.client.post('/api/import/payments/json',json={'rows':[row]}).status_code,422)
    def test_unapproved_and_missing_invoice(self):
        c=self.client.get('/api/cases/CASE-PAY-9013').json();self.assertIn('AP-05',[x['code'] for x in c['evidence']]);c=self.client.get('/api/cases/CASE-PAY-9031').json();self.assertIsNone(c['invoice']);self.assertIn('AP-01',[x['code'] for x in c['evidence']])
    def test_review_updates_and_audit(self):
        c=self.client.get('/api/cases').json()[0];s=self.summary();url='/api/cases/'+c['id']+'/decision';payload={'action':'held','note':'Independently verify beneficiary','reviewer':'Analyst','version':c['version']};r=self.client.post(url,json=payload);self.assertEqual(r.status_code,200);self.assertEqual(r.json()['status'],'held');self.assertEqual(self.summary()['pending'],s['pending']-1);self.assertEqual(self.summary()['held_paise'],c['amount_paise']);audit=self.client.get('/api/records/audit').json();self.assertEqual(audit[0]['action'],'case_held');self.assertEqual(self.client.post(url,json=payload).status_code,409)
    def test_escalation_then_clear(self):
        c=self.client.get('/api/cases').json()[0];url='/api/cases/'+c['id']+'/decision';p={'action':'escalated','note':'Request approval from AP lead','reviewer':'Analyst','version':0};self.assertEqual(self.client.post(url,json=p).status_code,200);p.update(action='cleared',version=1,note='Source system confirmation received');self.assertEqual(self.client.post(url,json=p).json()['status'],'cleared')
    def test_read_only_assistant(self):
        c=self.client.get('/api/cases').json()[0];before=self.summary();r=self.client.post('/api/assistant',json={'task':'case_review','case_id':c['id']}).json();self.assertIn('get_invoice',r['tools']);self.assertIn(c['payment_id'],[f['source'] for f in r['findings']]);self.assertEqual(before,self.summary());daily=self.client.post('/api/assistant',json={'task':'daily_briefing'}).json();self.assertEqual(daily['title'],'Daily risk briefing')
    def test_model_artifact_and_feature_contract(self):
        r=self.client.get('/api/model').json();self.assertEqual(r['features'],FEATURES);self.assertEqual(sum(r['split'][k] for k in ('train','validation','test')),r['samples']);m=r['test'][r['selected_model']];self.assertEqual(sum(sum(row) for row in m['confusion_matrix']),r['split']['test']);self.assertNotIn('synthetic_label',FEATURES);self.assertEqual(r['selection'].split(';')[0],'Highest validation average precision')
    def test_export_and_invalid_case(self):
        r=self.client.get('/api/export/cases');self.assertEqual(r.status_code,200);self.assertIn('case_id,payment_id',r.text);self.assertEqual(self.client.get('/api/cases/does-not-exist').status_code,404)
    def test_restart_preserves_records(self):
        self.ingest(SAMPLE);before=self.summary();
        with TestClient(create_app(self.path)) as second:self.assertEqual(second.get('/api/summary').json(),before)
    def test_clean_db_no_demo(self):
        with TestClient(create_app(Path(self.tmp.name)/'empty.db',seed=False)) as c:self.assertEqual(c.get('/api/summary').json()['payments'],0)

if __name__=='__main__':unittest.main()
