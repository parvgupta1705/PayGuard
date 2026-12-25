"""Generate a reproducible mock ERP export for the demo (fictional names and references)."""
import csv, random
from datetime import datetime, timedelta, timezone
from .store import FIELDS, ROOT

def generate():
    rng=random.Random(42); vendors=[]; invoices=[]; payments=[]
    names=['Aster Office Systems','Blue Cedar Logistics','Kaveri Components','Mosaic Facilities','Saffron Packaging','Juniper Technologies','Northline Industrial','Silverleaf Consulting']
    for i,name in enumerate(names,1):vendors.append(dict(id=f'VEN-{i:03}',name=name,beneficiary=f'BEN-{i:03}-A',typical_amount=rng.randint(15000,90000),age_days=12 if i==8 else rng.randint(120,800)))
    for i in range(1,81):
        v=vendors[(i-1)%len(vendors)]; amount=round(v['typical_amount']*rng.uniform(.65,1.6),2)
        inv=dict(id=f'INV-{2026000+i}',vendor_id=v['id'],amount=amount,po_number=f'PO-{6000+i}',approved='false' if i in (13,51) else 'true');invoices.append(inv)
        dt=datetime(2026,12,10,10,0,tzinfo=timezone.utc)+timedelta(days=(i-1)//6,hours=i%8)
        p=dict(id=f'PAY-{9000+i}',invoice_id=inv['id'],vendor_id=v['id'],amount=amount,beneficiary=v['beneficiary'],bank_ref=f'BNK-{10000+i}',occurred_at=dt.isoformat())
        if i in (15,55):p['beneficiary']='BEN-UNVERIFIED'
        if i in (22,66):p['amount']=round(amount*1.23,2)
        if i==31:p['invoice_id']='INV-MISSING'
        if i==44:p['invoice_id']=invoices[40]['id']
        if i==73:p['bank_ref']=payments[12]['bank_ref']
        if i==76:p['amount']=round(amount*3.3,2)
        payments.append(p)
    for entity,rows in [('vendors',vendors),('invoices',invoices),('payments',payments)]:
        with (ROOT/'data'/f'demo_{entity}.csv').open('w',newline='') as fp:
            w=csv.DictWriter(fp,fieldnames=FIELDS[entity]);w.writeheader();w.writerows(rows)
    # Standalone replay packet: existing vendor and invoice population from demo needed.
    sample=dict(payments[2]);sample.update(id='PAY-DEMO-NEW',bank_ref='BNK-DEMO-NEW',beneficiary='BEN-UNVERIFIED')
    with (ROOT/'data'/'sample_exception.csv').open('w',newline='') as fp:
        w=csv.DictWriter(fp,fieldnames=FIELDS['payments']);w.writeheader();w.writerow(sample)
if __name__=='__main__':generate()
