"""Read-only tool orchestration. Deliberately no autonomous financial actions or invented LLM claims."""
from .risk import POLICY

def investigate(store, task, case_id=None):
    if task=='case_review':
        case=store.detail(case_id) if case_id else None
        if not case: return {'title':'Case not found','summary':'Select an existing case to inspect its evidence.','findings':[],'recommendations':[],'tools':[]}
        tools=['get_case','get_invoice','get_vendor_master','find_related_payments','lookup_control_policy']
        findings=[{'text':f"{case['risk'].upper()} risk; INR {case['amount_paise']/100:,.2f}; status {case['status']}. Model score {case['score']:.3f} (not a calibrated probability).",'source':case['payment_id']}]
        if case['invoice']:
            inv=case['invoice'];findings.append({'text':f"Invoice amount INR {inv['amount_paise']/100:,.2f}; approval {'present' if inv['approved'] else 'missing'}; PO {inv['po_number']}.",'source':inv['id']})
        else: findings.append({'text':'The invoice is absent from the imported register.','source':case['invoice_id']})
        findings.append({'text':f"Master beneficiary {case['expected_beneficiary']}; proposed beneficiary {case['beneficiary']}.",'source':case['vendor_id']})
        for related in case['related_payments']:
            findings.append({'text':f"Related payment shares invoice or bank reference; INR {related['amount_paise']/100:,.2f}.",'source':related['id']})
        findings += [{'text':e['title'],'source':e['code']} for e in case['evidence']]
        recommendations=[{'text':e['recommendation'],'source':e['code']} for e in case['evidence']]
        if not recommendations:recommendations=[{'text':'Request original source records and obtain authorized review.','source':'HUMAN-REVIEW'}]
        return {'title':f"Review packet · {case_id}",'summary':'Evidence is sourced from imported records and documented controls. A finance reviewer must decide; this assistant cannot release or block a payment.','findings':findings,'recommendations':recommendations,'tools':tools}
    summary=store.summary(); cases=[c for c in store.cases() if c['status'] in ('open','escalated')][:5]
    return {'title':'Daily risk briefing','summary':f"{summary['pending']} unresolved cases representing INR {summary['exposure_paise']/100:,.2f} of proposed payment exposure. Exposure is not loss or savings.",
            'findings':[{'text':f"{c['vendor_name']} · {c['risk']} · INR {c['amount_paise']/100:,.2f} · {', '.join(e['title'] for e in c['evidence'][:2])}",'source':c['id']} for c in cases],
            'recommendations':[{'text':'Start with critical reconciliation exceptions; verify the source ERP before recording a decision.','source':'AP-03 / AP-07'},{'text':'Review remaining high-risk records with the finance team.','source':'HUMAN-REVIEW'}],
            'tools':['get_portfolio_summary','list_unresolved_cases','prioritize_by_risk','lookup_control_policy']}
