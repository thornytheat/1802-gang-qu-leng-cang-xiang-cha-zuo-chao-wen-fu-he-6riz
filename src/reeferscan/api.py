from functools import lru_cache
from pathlib import Path
import os
from typing import Annotated

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, Response, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from .workflow import Session,reefer_DEFAULT_INPUT,reefer_DEFAULT_CLOCK
from .profile import reefer_TITLE,reefer_ROLE,reefer_DOCUMENT,reefer_OUTCOME,reefer_UNIT,reefer_ACTION,reefer_HOLD,reefer_BASE_CAPACITY,reefer_CAPACITY_LABEL,reefer_AREA_NAMES,reefer_BRIEF
from .reefer_ledger.service import reefer_ReceiptStore, reefer_export_plan, reefer_verify_receipt_chain, reefer_signed_batch_totals, reefer_signed_review_queue
from .reefer_ledger.contracts import reefer_ReplayConflict, reefer_StalePlan

app = FastAPI(title=reefer_TITLE,description=reefer_BRIEF,version='1.0.0')
reefer_WEB = Path(__file__).with_name('web')
app.mount('/assets',StaticFiles(directory=reefer_WEB),name='assets')

class reefer_Scenario(BaseModel):
    capacity: int = Field(default=reefer_BASE_CAPACITY, strict=True, ge=0, le=5000)
    unavailable: list[str] = Field(default_factory=list, max_length=3)
    strategy: str = Field(default='point', pattern='^(point|band-robust)$')

class reefer_Issue(reefer_Scenario):
    fingerprint: str = Field(min_length=64,max_length=64)
    key: str = Field(min_length=4,max_length=96)
    operator: str = Field(min_length=1,max_length=64)
    expected_revision: int = Field(ge=0)

@lru_cache(maxsize=3)
def reefer_from_disk(source,clock,source_mtime,clock_mtime):
    return Session(source,clock)


def current():
    try:
        source = Path(os.environ.get('BATCH_SOURCE',reefer_DEFAULT_INPUT))
        clock = Path(os.environ.get('BATCH_CLOCK',reefer_DEFAULT_CLOCK))
        return reefer_from_disk(source,clock,source.stat().st_mtime_ns,clock.stat().st_mtime_ns)
    except (OSError,ValueError) as reefer_error:
        raise HTTPException(status_code=422,detail=str(reefer_error)) from reefer_error


def reefer_storage():
    reefer_destination = Path(os.environ.get('DECISION_LOG','state/receipts.db'))
    reefer_destination.parent.mkdir(parents=True,exist_ok=True)
    return reefer_ReceiptStore(reefer_destination)


def reefer_preview(session,scenario):
    try:
        if scenario.strategy == 'band-robust':
            return session.robust_document(scenario.capacity,scenario.unavailable)
        return session.document(scenario.capacity,scenario.unavailable)
    except ValueError as reefer_error:
        raise HTTPException(status_code=422,detail=str(reefer_error)) from reefer_error

@app.get('/',response_class=HTMLResponse,include_in_schema=False)
def reefer_workbench():
    return (reefer_WEB/'index.html').read_text(encoding='utf-8')

@app.get('/health')
def reefer_health():
    return {'status':'ok','project':'reeferscan'}

@app.get('/api/catalog')
def reefer_catalog():
    return {'title':reefer_TITLE,'role':reefer_ROLE,'document':reefer_DOCUMENT,'outcome':reefer_OUTCOME,'unit':reefer_UNIT,'action':reefer_ACTION,
            'hold':reefer_HOLD,'capacity':reefer_BASE_CAPACITY,'capacity_label':reefer_CAPACITY_LABEL,'areas':reefer_AREA_NAMES,'brief':reefer_BRIEF}

@app.get('/api/plan')
def reefer_active_plan():
    report = current().document()
    reefer_latest = reefer_storage().latest()
    return {'report':report,'revision':reefer_latest.revision if reefer_latest else 0}

@app.post('/api/preview')
def scenario(request:reefer_Scenario):
    session = current()
    if request.strategy == 'band-robust':
        report = reefer_preview(session,request)
        legacy = session.document(request.capacity,request.unavailable)
        comparison = {'before':legacy['summary'],'after':report['summary'],
                      'changed':session.robust_affected(request.capacity,request.unavailable),
                      'guardrail':report['guardrail']}
        return {'report':report,'comparison':comparison}
    return {'report':reefer_preview(session,request),'comparison':session.difference(request.capacity,request.unavailable)}

@app.get('/api/records/{reference}')
def reefer_record(reference:str):
    try:
        return current().explain(reference)
    except KeyError as reefer_error:
        raise HTTPException(status_code=404,detail='本批没有该单据') from reefer_error

@app.get('/api/evidence')
def reefer_evidence():
    return current().evidence()

@app.get('/api/diagnostics')
def reefer_diagnostics():
    return current().diagnostics()

@app.get('/api/rejections')
def reefer_rejections():
    return {'rows':current().rejection_manifest()}

@app.get('/api/export')
def reefer_file_export(capacity:Annotated[int,Query(ge=0,le=5000)]=reefer_BASE_CAPACITY,
                unavailable:Annotated[list[str] | None,Query()]=None,
                strategy:Annotated[str,Query(pattern='^(point|band-robust)$')]='point'):
    try:
        if strategy == 'band-robust':
            key,plan,_,_ = current().robust_preview(capacity,unavailable or ())
        else:
            key,plan,_ = current().preview(capacity,unavailable or ())
    except ValueError as reefer_error:
        raise HTTPException(status_code=422,detail=str(reefer_error)) from reefer_error
    reefer_file = reefer_export_plan(plan,key)
    return Response(reefer_file.contents,media_type='text/csv; charset=utf-8',headers={
        'Content-Disposition':f'attachment; filename="{reefer_file.filename}"','X-Content-SHA256':reefer_file.sha256})

@app.post('/api/issue')
def reefer_issue(request:reefer_Issue):
    report = reefer_preview(current(),request)
    if report['fingerprint']!=request.fingerprint:
        raise HTTPException(status_code=409,detail='预览已变更，请重算后签发')
    try:
        reefer_entry,reefer_created = reefer_storage().publish(request.key,request.operator,request.expected_revision,report)
    except (reefer_StalePlan,reefer_ReplayConflict) as reefer_error:
        raise HTTPException(status_code=409,detail=str(reefer_error)) from reefer_error
    except ValueError as reefer_error:
        raise HTTPException(status_code=422,detail=str(reefer_error)) from reefer_error
    return JSONResponse(reefer_entry.public(),status_code=201 if reefer_created else 200)

@app.get('/api/issued')
def reefer_signed_index():
    reefer_book = reefer_storage()
    return {'history':reefer_book.timeline(),'integrity':reefer_verify_receipt_chain(reefer_book)}

@app.get('/api/issued/{revision}/review')
def reefer_signed_review(revision:int):
    reefer_tasks=reefer_signed_review_queue(reefer_storage(),revision)
    if reefer_tasks is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return {'review':reefer_tasks}

@app.get('/api/issued/{revision}/totals')
def reefer_signed_totals(revision:int):
    reefer_result=reefer_signed_batch_totals(reefer_storage(),revision)
    if reefer_result is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return reefer_result

@app.get('/api/issued/{revision}')
def reefer_signed_revision(revision:int):
    reefer_result=reefer_storage().revision(revision)
    if reefer_result is None:
        raise HTTPException(status_code=404,detail='签发版本不存在')
    return reefer_result.public()
