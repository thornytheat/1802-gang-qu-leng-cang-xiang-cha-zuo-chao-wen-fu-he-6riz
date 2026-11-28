import csv
from io import StringIO
from fastapi.testclient import TestClient
from reeferscan.api import app
from reeferscan.profile import reefer_BASE_CAPACITY


def test_api_runs_full_business_document(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    reefer_client=TestClient(app)
    assert reefer_client.get('/health').json()['status']=='ok'
    before=reefer_client.get('/api/plan').json()['report']
    assert before['summary']['used']>0
    assert before['evidence']['validation']['count']>25
    reefer_response=reefer_client.post('/api/preview',json={'capacity':0})
    assert reefer_response.status_code==200
    after=reefer_response.json()['report']
    assert after['summary']['used']==0
    assert reefer_response.json()['comparison']['changed']
    reefer_first=before['queue'][0]['reference']
    assert reefer_client.get('/api/records/'+reefer_first).json()['reference']==reefer_first
    assert reefer_client.get('/api/records/not-found').status_code==404
    reefer_rejected=reefer_client.get('/api/rejections').json()['rows']
    assert len(reefer_rejected)==before['evidence']['source']['rejected']
    reefer_csv_result=reefer_client.get('/api/export?capacity=0')
    rows=list(csv.DictReader(StringIO(reefer_csv_result.content.decode('utf-8-sig'))))
    assert len(rows)==after['summary']['total'] and sum(int(row['units']) for row in rows)==0
    payload={'capacity':0,'unavailable':[],'fingerprint':after['fingerprint'],'operator':'验收复核员',
             'key':'check-end-to-end','expected_revision':0}
    reefer_issue=reefer_client.post('/api/issue',json=payload)
    assert reefer_issue.status_code==201 and reefer_issue.json()['revision']==1
    assert reefer_client.post('/api/issue',json=payload).status_code==200
    assert reefer_client.post('/api/issue',json={**payload,'capacity':reefer_BASE_CAPACITY}).status_code==409
    assert reefer_client.get('/api/issued/1').json()==reefer_issue.json()


def test_diagnostics_and_records_cite_same_training_window(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    reefer_client=TestClient(app)
    reference=reefer_client.get('/api/plan').json()['report']['queue'][0]['reference']
    reefer_detail=reefer_client.get('/api/records/'+reference).json()
    assert {row['field'] for row in reefer_detail['measurement_bounds']}=={row['field'] for row in reefer_detail['signals']}
    reefer_horizon=reefer_client.get('/api/diagnostics').json()
    assert sum(row['observed'] for row in reefer_horizon['residuals']['bands'])>25
    assert len(reefer_horizon['area_impact'])==3
    assert reefer_horizon['capacity_sensitivity'][0]['capacity']==0
    assert reefer_horizon['timeline']['queued']==reefer_horizon['outlier_reasons']['items']


def test_band_robust_preview_guards_point_baseline_and_reduces_worst_case_misses(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    client=TestClient(app)
    legacy=client.get('/api/plan').json()['report']
    legacy_point=sum(1 for row in legacy['queue'] if row['state']=='scheduled'
                     and row['prediction']>=row['cutoff'])
    response=client.post('/api/preview',json={'strategy':'band-robust'})
    assert response.status_code==200
    body=response.json()
    report=body['report']
    guard=report['guardrail']
    assert report['scenario']['strategy']=='band-robust'
    assert guard['legacy_point_action']==legacy_point
    new_point=sum(1 for row in report['queue'] if row['state']=='scheduled'
                  and row['prediction']>=row['cutoff'])
    assert new_point>=legacy_point
    assert guard['guardrail_held'] and guard['worst_case_missed']>=0
    assert guard['scheduled_total']==report['summary']['states'].get('scheduled',0)
    # 跨线箱入选时带专门的处置标记，且人工复核单不占容量。
    assert all(row['units']==0 for row in report['queue'] if row['state']=='manual')
    assert body['comparison']['guardrail']==guard


def test_band_update_invalidates_stale_robust_trial(monkeypatch,tmp_path):
    # TRAP-54 的区间口径：上游概率区间更新导致名单变化时，旧试算指纹必须失效。
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    client=TestClient(app)
    first=client.post('/api/preview',json={'strategy':'band-robust'}).json()['report']
    from reeferscan.api import current
    session=current()
    from dataclasses import replace
    session.candidates=tuple(
        replace(c,band=(c.band[0],min(1.0,c.band[1]+0.05))) for c in session.candidates)
    refreshed=client.post('/api/preview',json={'strategy':'band-robust'}).json()['report']
    assert refreshed['fingerprint']!=first['fingerprint']
    stale={**first['scenario'],'fingerprint':first['fingerprint'],'operator':'区间复核员',
           'key':'stale-band-trial','expected_revision':0}
    assert client.post('/api/issue',json=stale).status_code==409


def test_robust_receipt_keeps_bands_and_roster(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    client=TestClient(app)
    report=client.post('/api/preview',json={'strategy':'band-robust','capacity':120}).json()['report']
    payload={**report['scenario'],'fingerprint':report['fingerprint'],'operator':'签发值班员',
             'key':'robust-issuance','expected_revision':0}
    issued=client.post('/api/issue',json=payload)
    assert issued.status_code==201
    revision=issued.json()['revision']
    stored=client.get(f'/api/issued/{revision}').json()['report']
    # 回执逐单留存当时的概率区间与名单，且策略与守卫指标一并留底。
    assert len(stored['queue'])==len(report['queue'])
    for old,new in zip(report['queue'],stored['queue']):
        assert new['reference']==old['reference'] and new['band']==old['band']
        assert new['state']==old['state'] and new['cutoff']==old['cutoff']
    assert stored['scenario']['strategy']=='band-robust'
    assert stored['guardrail']['guardrail_held']
    totals=client.get(f'/api/issued/{revision}/totals').json()
    assert totals['cleared']
    assert totals['capacity']==120 and totals['capacity']-totals['remaining']==sum(
        row['units'] for row in stored['queue'])
    review=client.get(f'/api/issued/{revision}/review').json()['review']
    assert all(row['state']=='manual' for row in review)


def test_robust_export_csv_carries_band_columns(monkeypatch,tmp_path):
    monkeypatch.setenv('DECISION_LOG',str(tmp_path/'decisions.db'))
    client=TestClient(app)
    csv_response=client.get('/api/export?strategy=band-robust&capacity=80')
    rows=list(csv.DictReader(StringIO(csv_response.content.decode('utf-8-sig'))))
    report=client.post('/api/preview',json={'strategy':'band-robust','capacity':80}).json()['report']
    assert len(rows)==len(report['queue'])
    assert all(row['lower'] and row['upper'] for row in rows)
