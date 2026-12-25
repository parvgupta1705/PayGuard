import sqlite3, os, json, csv, io
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from decimal import Decimal, InvalidOperation
from pathlib import Path
from .risk import ROOT, features

SCHEMA='''
CREATE TABLE IF NOT EXISTS vendors(id TEXT PRIMARY KEY, name TEXT NOT NULL, beneficiary TEXT NOT NULL, typical_paise INTEGER NOT NULL CHECK(typical_paise>0), age_days INTEGER NOT NULL CHECK(age_days>=0));
CREATE TABLE IF NOT EXISTS invoices(id TEXT PRIMARY KEY, vendor_id TEXT NOT NULL REFERENCES vendors(id), amount_paise INTEGER NOT NULL CHECK(amount_paise>0), po_number TEXT NOT NULL, approved INTEGER NOT NULL CHECK(approved IN(0,1)));
CREATE TABLE IF NOT EXISTS payments(id TEXT PRIMARY KEY, invoice_id TEXT NOT NULL, vendor_id TEXT NOT NULL REFERENCES vendors(id), amount_paise INTEGER NOT NULL CHECK(amount_paise>0), beneficiary TEXT NOT NULL, bank_ref TEXT NOT NULL, occurred_at TEXT NOT NULL, score REAL NOT NULL, risk TEXT NOT NULL, evidence TEXT NOT NULL, features TEXT NOT NULL, model_version TEXT NOT NULL, ingested_at TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_payments_invoice ON payments(invoice_id);
CREATE INDEX IF NOT EXISTS ix_payments_ref ON payments(bank_ref);
CREATE TABLE IF NOT EXISTS cases(id TEXT PRIMARY KEY, payment_id TEXT UNIQUE NOT NULL REFERENCES payments(id), status TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', reviewer TEXT NOT NULL DEFAULT '', version INTEGER NOT NULL DEFAULT 0, updated_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, actor TEXT NOT NULL, action TEXT NOT NULL, record_id TEXT NOT NULL, detail TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS imports(id INTEGER PRIMARY KEY AUTOINCREMENT, at TEXT NOT NULL, entity TEXT NOT NULL, inserted INTEGER NOT NULL, skipped INTEGER NOT NULL, source TEXT NOT NULL);
'''
FIELDS={'vendors':['id','name','beneficiary','typical_amount','age_days'], 'invoices':['id','vendor_id','amount','po_number','approved'], 'payments':['id','invoice_id','vendor_id','amount','beneficiary','bank_ref','occurred_at']}
DB_COLUMNS={'vendors':['id','name','beneficiary','typical_paise','age_days'],'invoices':['id','vendor_id','amount_paise','po_number','approved'],'payments':['id','invoice_id','vendor_id','amount_paise','beneficiary','bank_ref','occurred_at']}

def now(): return datetime.now(timezone.utc).isoformat(timespec='seconds')
class InputError(ValueError): pass
class Conflict(InputError): pass

def clean_text(v,field):
    if v is None or isinstance(v,(list,dict,bool)): raise InputError(f'{field}: provide a text value')
    s=str(v).strip()
    if not s or len(s)>120 or any(ord(c)<32 for c in s): raise InputError(f'{field}: provide 1–120 printable characters')
    return s

def paise(v):
    try:
        d=Decimal(str(v)); x=d*100
        if not d.is_finite() or x!=x.to_integral_value() or x<=0 or x>10**12: raise ValueError()
        return int(x)
    except (InvalidOperation,ValueError,OverflowError): raise InputError('Amount must be positive INR with at most two decimal places (max ₹10 billion)')

def normalize(entity,row):
    if set(row)!=set(FIELDS[entity]): raise InputError('Expected fields: '+', '.join(FIELDS[entity]))
    p={k:clean_text(row[k],k) for k in FIELDS[entity] if k not in ('amount','typical_amount','age_days','approved')}
    if entity=='vendors':
        p['typical_paise']=paise(row['typical_amount'])
        try:
            a=int(str(row['age_days'])); assert 0<=a<=36500
        except (ValueError,AssertionError): raise InputError('age_days must be an integer from 0 to 36500')
        p['age_days']=a
    else:
        p['amount_paise']=paise(row['amount'])
        if entity=='invoices':
            approval=str(row['approved']).lower().strip()
            if approval not in ('true','false','1','0'): raise InputError('approved must be true or false')
            p['approved']=int(approval in ('true','1'))
        else:
            try:
                dt=datetime.fromisoformat(p['occurred_at'].replace('Z','+00:00'))
                if dt.tzinfo is None: raise ValueError()
                # Store UTC; risk hours use UTC consistently.
                p['occurred_at']=dt.astimezone(timezone.utc).isoformat(timespec='seconds')
            except ValueError: raise InputError('occurred_at must be ISO-8601 with timezone, e.g. 2026-12-20T09:15:00+00:00')
    return p

class Store:
    def __init__(self, path, engine):
        self.path=Path(path);self.path.parent.mkdir(parents=True,exist_ok=True);self.engine=engine
        with self.db() as c: c.executescript(SCHEMA)

    @contextmanager
    def db(self):
        c=sqlite3.connect(self.path,timeout=15); c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON');c.execute('PRAGMA busy_timeout=15000')
        try:
            yield c;c.commit()
        except Exception:
            c.rollback();raise
        finally:c.close()

    def audit(self,c,actor,action,ref,detail):
        c.execute('INSERT INTO audit(at,actor,action,record_id,detail) VALUES(?,?,?,?,?)',(now(),actor,action,ref,detail))

    def insert(self,c,entity,p):
        cols=DB_COLUMNS[entity]
        existing=c.execute(f'SELECT * FROM {entity} WHERE id=?',(p['id'],)).fetchone()
        if existing:
            if all(existing[k]==p[k] for k in cols): return False
            raise Conflict(f"{entity} record {p['id']} already exists with different values")
        if entity!='vendors':
            vendor=c.execute('SELECT * FROM vendors WHERE id=?',(p['vendor_id'],)).fetchone()
            if not vendor:raise InputError(f"Unknown vendor {p['vendor_id']}; import vendors first")
        if entity=='payments':
            invoice=c.execute('SELECT * FROM invoices WHERE id=?',(p['invoice_id'],)).fetchone()
            dup=bool(c.execute('SELECT 1 FROM payments WHERE invoice_id=? LIMIT 1',(p['invoice_id'],)).fetchone())
            ref=bool(c.execute('SELECT 1 FROM payments WHERE bank_ref=? LIMIT 1',(p['bank_ref'],)).fetchone())
            f=features(p,invoice,vendor,dup,ref);result=self.engine.score(f)
            p={**p,'score':result['score'],'risk':result['risk'],'evidence':json.dumps(result['evidence']),'features':json.dumps(f),'model_version':result['model_version'],'ingested_at':now()}
        keys=list(p);c.execute(f"INSERT INTO {entity}({','.join(keys)}) VALUES({','.join('?' for _ in keys)})",[p[k] for k in keys])
        if entity=='payments':
            if result['review_required']:
                c.execute('INSERT INTO cases(id,payment_id,status,updated_at) VALUES(?,?,?,?)',('CASE-'+p['id'],p['id'],'open',now()))
            self.audit(c,'risk-engine','payment_assessed',p['id'],f"Risk {p['risk']}; model {p['model_version']}")
        return True

    def ingest(self,entity,rows,source='api',preview=False):
        if entity not in FIELDS: raise InputError('Unknown entity')
        if not rows or len(rows)>500: raise InputError('Import 1–500 rows per batch')
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE'); added=0; skipped=0
            for i,row in enumerate(rows,1):
                try:
                    if self.insert(c,entity,normalize(entity,row)): added+=1
                    else: skipped+=1
                except InputError as e:raise type(e)(f'Row {i}: {e}') from e
            if preview:c.rollback()
            else:
                c.execute('INSERT INTO imports(at,entity,inserted,skipped,source) VALUES(?,?,?,?,?)',(now(),entity,added,skipped,source))
                self.audit(c,'integration','import_completed',entity,f'{added} new, {skipped} unchanged ({source})')
            return {'entity':entity,'inserted':added,'skipped':skipped,'preview':preview}

    def import_csv(self,entity,raw,preview=False):
        if entity not in FIELDS: raise InputError('Unknown entity')
        try:
            reader=csv.DictReader(io.StringIO(raw.decode('utf-8-sig')),strict=True)
            if reader.fieldnames is None or len(reader.fieldnames)!=len(FIELDS[entity]) or set(reader.fieldnames)!=set(FIELDS[entity]):raise InputError('CSV headers: '+', '.join(FIELDS[entity]))
            rows=list(reader)
            if any(None in r or any(v is None for v in r.values()) for r in rows):raise InputError('Every CSV row must have exactly the header column count')
        except (UnicodeDecodeError,csv.Error) as e: raise InputError('Invalid UTF-8 CSV') from e
        return self.ingest(entity,rows,'csv',preview)

    @staticmethod
    def unpack(row):
        d=dict(row)
        for k in ('evidence','features'):
            if k in d:d[k]=json.loads(d[k])
        return d

    def list(self,entity,limit=100):
        if entity not in ('vendors','invoices','payments','audit','imports'):raise InputError('Unknown list')
        order={'payments':'ingested_at DESC, rowid DESC','audit':'id DESC','imports':'id DESC'}.get(entity,'id ASC')
        with self.db() as c:return [self.unpack(r) for r in c.execute(f'SELECT * FROM {entity} ORDER BY {order} LIMIT ?',(limit,))]

    def cases(self,status='all',limit=250):
        q='''SELECT c.*,p.risk,p.score,p.amount_paise,p.vendor_id,p.invoice_id,p.bank_ref,p.occurred_at,p.evidence,p.features,p.model_version,v.name AS vendor_name FROM cases c JOIN payments p ON c.payment_id=p.id JOIN vendors v ON p.vendor_id=v.id'''
        args=[]
        if status!='all':q+=' WHERE c.status=?';args.append(status)
        q+=" ORDER BY CASE c.status WHEN 'open' THEN 0 WHEN 'escalated' THEN 1 ELSE 2 END, CASE p.risk WHEN 'critical' THEN 0 ELSE 1 END,p.score DESC LIMIT ?";args.append(limit)
        with self.db() as c:return [self.unpack(r) for r in c.execute(q,args)]

    def detail(self,case_id):
        with self.db() as c:
            r=c.execute('SELECT c.*,p.risk,p.score,p.amount_paise,p.vendor_id,p.invoice_id,p.bank_ref,p.occurred_at,p.beneficiary,p.evidence,p.features,p.model_version,v.name AS vendor_name,v.beneficiary AS expected_beneficiary,v.typical_paise FROM cases c JOIN payments p ON p.id=c.payment_id JOIN vendors v ON p.vendor_id=v.id WHERE c.id=?',(case_id,)).fetchone()
            if not r:return None
            d=self.unpack(r); inv=c.execute('SELECT * FROM invoices WHERE id=?',(d['invoice_id'],)).fetchone(); d['invoice']=dict(inv) if inv else None
            d['related_payments']=[dict(x) for x in c.execute('SELECT id,amount_paise,bank_ref,risk FROM payments WHERE id<>? AND (invoice_id=? OR bank_ref=?) LIMIT 20',(d['payment_id'],d['invoice_id'],d['bank_ref']))]
            d['history']=[dict(x) for x in c.execute('SELECT * FROM audit WHERE record_id IN (?,?) ORDER BY id DESC',(case_id,d['payment_id']))];return d

    def decide(self,case_id,action,note,reviewer,version):
        if action not in ('held','cleared','escalated'):raise InputError('Invalid action')
        note=clean_text(note,'review note');reviewer=clean_text(reviewer,'reviewer')
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE');r=c.execute('SELECT * FROM cases WHERE id=?',(case_id,)).fetchone()
            if not r:return None
            if r['version']!=version:raise Conflict('Case changed since you opened it; refresh before deciding')
            if r['status'] not in ('open','escalated'):raise Conflict('Case already resolved')
            if r['status']==action:raise Conflict('Case is already escalated')
            c.execute('UPDATE cases SET status=?,note=?,reviewer=?,version=version+1,updated_at=? WHERE id=?',(action,note,reviewer,now(),case_id))
            self.audit(c,reviewer,'case_'+action,case_id,note)
        return self.detail(case_id)

    def summary(self):
        with self.db() as c:
            totals=dict(c.execute('SELECT COUNT(*) AS payments,COALESCE(SUM(amount_paise),0) AS total_paise FROM payments').fetchone())
            totals.update(dict(c.execute("SELECT COUNT(*) AS cases, SUM(CASE WHEN status IN ('open','escalated') THEN 1 ELSE 0 END) AS pending, COALESCE(SUM(CASE WHEN status IN ('open','escalated') THEN amount_paise ELSE 0 END),0) AS exposure_paise, COALESCE(SUM(CASE WHEN status='held' THEN amount_paise ELSE 0 END),0) AS held_paise FROM cases JOIN payments ON payment_id=payments.id").fetchone()))
            totals['pending']=totals['pending'] or 0
            totals['risk_distribution']=[dict(r) for r in c.execute('SELECT risk,COUNT(*) AS count FROM payments GROUP BY risk')]
            totals['trend']=[dict(r) for r in c.execute("SELECT substr(occurred_at,1,10) AS day,COUNT(*) AS total,SUM(CASE WHEN risk IN ('critical','high') THEN 1 ELSE 0 END) AS flagged FROM payments GROUP BY day ORDER BY day DESC LIMIT 14")][::-1]
            totals['vendor_count']=c.execute('SELECT COUNT(*) FROM vendors').fetchone()[0]
            totals['invoice_count']=c.execute('SELECT COUNT(*) FROM invoices').fetchone()[0]
            return totals

    def seed(self):
        with self.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if c.execute('SELECT COUNT(*) FROM vendors').fetchone()[0]:return
            for entity in ('vendors','invoices','payments'):
                with (ROOT/'data'/f'demo_{entity}.csv').open(encoding='utf-8',newline='') as fp:
                    rows=list(csv.DictReader(fp))
                for row in rows:self.insert(c,entity,normalize(entity,row))
                c.execute('INSERT INTO imports(at,entity,inserted,skipped,source) VALUES(?,?,?,?,?)',(now(),entity,len(rows),0,'demo-seed'))
                self.audit(c,'integration','import_completed',entity,f'{len(rows)} new, 0 unchanged (demo-seed)')
