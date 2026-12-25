import os, csv, io
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Literal
from fastapi import FastAPI, Request, HTTPException, Query
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field
from .risk import ROOT, RiskEngine, POLICY
from .store import Store, InputError, Conflict, FIELDS
from .assistant import investigate
from .synthesis import configured, synthesize, SynthesisError

class Decision(BaseModel):
    model_config=ConfigDict(extra='forbid')
    action:Literal['held','cleared','escalated']; note:str=Field(min_length=3,max_length=120); reviewer:str=Field(min_length=2,max_length=120);version:int=Field(ge=0)
class Batch(BaseModel):
    model_config=ConfigDict(extra='forbid')
    rows:list[dict]=Field(min_length=1,max_length=500)
class Investigation(BaseModel):
    model_config=ConfigDict(extra='forbid')
    task:Literal['daily_briefing','case_review'];case_id:str|None=None; external_draft:bool=False

def create_app(db_path=None,seed=True):
    @asynccontextmanager
    async def lifespan(app):
        app.state.store=Store(db_path or os.getenv('LEDGER_DB',str(ROOT/'runtime'/'ledger.db')),RiskEngine())
        if seed:app.state.store.seed()
        yield
    app=FastAPI(title='LedgerGuard API',version='1.0.0',description='Local finance-risk decision support prototype; does not move money.',lifespan=lifespan)
    app.mount('/static',StaticFiles(directory=ROOT/'static'),name='static')
    def s():return app.state.store
    @app.exception_handler(InputError)
    async def bad_input(req,exc):return JSONResponse(status_code=409 if isinstance(exc,Conflict) else 422,content={'detail':str(exc)})
    @app.get('/',include_in_schema=False)
    def home():return FileResponse(ROOT/'static'/'index.html')
    @app.get('/api/health')
    def health():
        with s().db() as c:c.execute('SELECT 1').fetchone()
        return {'status':'ready','database':'sqlite','model':s().engine.report['model_version'],'deployment':'local prototype','payments_executed':False}
    @app.get('/api/summary')
    def get_summary():return s().summary()
    @app.get('/api/model')
    def model():return s().engine.report
    @app.get('/api/policies')
    def policies():return [{'code':v[0],'title':v[1],'action':v[2]} for v in POLICY.values()]
    @app.get('/api/records/{entity}')
    def records(entity:Literal['payments','vendors','invoices','audit','imports'],limit:int=Query(200,ge=1,le=500)):return s().list(entity,limit)
    @app.get('/api/cases')
    def cases(status:Literal['all','open','escalated','held','cleared']='all',limit:int=Query(250,ge=1,le=500)):return s().cases(status,limit)
    @app.get('/api/cases/{case_id}')
    def detail(case_id:str):
        result=s().detail(case_id)
        if not result:raise HTTPException(404,'Case not found')
        return result
    @app.post('/api/cases/{case_id}/decision')
    def decide(case_id:str,p:Decision):
        result=s().decide(case_id,p.action,p.note,p.reviewer,p.version)
        if not result:raise HTTPException(404,'Case not found')
        return result
    @app.post('/api/import/{entity}/json')
    def ingest_json(entity:Literal['vendors','invoices','payments'],batch:Batch,preview:bool=False):return s().ingest(entity,batch.rows,'json',preview)
    @app.post('/api/import/{entity}/csv')
    async def ingest_csv(entity:Literal['vendors','invoices','payments'],req:Request,preview:bool=False):
        data=bytearray()
        async for chunk in req.stream():
            if len(data)+len(chunk)>1024*1024:raise HTTPException(413,'CSV must be 1 MiB or smaller')
            data.extend(chunk)
        from starlette.concurrency import run_in_threadpool
        return await run_in_threadpool(s().import_csv,entity,bytes(data),preview)
    @app.get('/api/templates/{entity}')
    def template(entity:Literal['vendors','invoices','payments']):
        return Response(','.join(FIELDS[entity])+'\n',media_type='text/csv',headers={'Content-Disposition':f'attachment; filename={entity}_template.csv'})
    @app.get('/api/sample')
    def sample():return FileResponse(ROOT/'data'/'sample_exception.csv',filename='sample_exception.csv',media_type='text/csv')
    @app.get('/api/assistant/config')
    def assistant_config():return {'external_enabled':configured()}
    @app.post('/api/assistant')
    def assistant(p:Investigation):
        packet=investigate(s(),p.task,p.case_id)
        if p.external_draft:
            try:packet['external_draft']=synthesize(packet)
            except SynthesisError as e:packet['external_error']=str(e)
        return packet
    @app.get('/api/export/cases')
    def export():
        out=io.StringIO();writer=csv.writer(out);writer.writerow(['case_id','payment_id','vendor','amount_inr','risk','status','score','reviewer','note'])
        def safe(v):
            v=str(v); return "'"+v if v.startswith(('=','+','-','@','\t','\r')) else v
        for c in s().cases(limit=100000):writer.writerow([safe(c['id']),safe(c['payment_id']),safe(c['vendor_name']),f"{c['amount_paise']/100:.2f}",c['risk'],c['status'],c['score'],safe(c['reviewer']),safe(c['note'])])
        return Response(out.getvalue(),media_type='text/csv',headers={'Content-Disposition':'attachment; filename=ledgerguard_cases.csv'})
    return app

app=create_app(seed=os.getenv('LEDGER_SEED_DEMO','1')=='1')
