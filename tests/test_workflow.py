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
