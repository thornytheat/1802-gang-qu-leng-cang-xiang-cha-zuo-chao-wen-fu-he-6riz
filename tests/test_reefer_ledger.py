from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from csv import DictReader
from io import StringIO
import pytest
from reeferscan.reefer_ledger.service import reefer_ReceiptStore,reefer_export_plan,reefer_fingerprint
from reeferscan.reefer_ledger.contracts import reefer_StalePlan,reefer_ReplayConflict


def test_delivery_csv_has_exact_count_and_capacity(session):
    key,plan,_=session.preview()
    reefer_result=reefer_export_plan(plan,key)
    rows=list(DictReader(StringIO(reefer_result.contents.decode('utf-8-sig'))))
    assert len(rows)==reefer_result.row_count==len(plan.queue)
    assert sum(int(row['units']) for row in rows)==plan.summary()['used']
    assert sha256(reefer_result.contents).hexdigest()==reefer_result.sha256


def test_issue_is_idempotent_and_versioned(tmp_path):
    store=reefer_ReceiptStore(tmp_path/'book.db')
    reefer_first,reefer_fresh=store.publish('same-key','测试复核员',0,{'slots':9})
    reefer_again,reefer_replayed=store.publish('same-key','测试复核员',0,{'slots':9})
    assert reefer_first==reefer_again and reefer_fresh and not reefer_replayed
    reefer_next_row,_=store.publish('different-key','测试复核员',1,{'slots':10})
    assert reefer_next_row.revision==2 and reefer_next_row.supersedes==reefer_first.fingerprint
    assert store.revision(1)==reefer_first


def test_changed_input_rejects_old_preview(session):
    # TRAP-54
    before,_,_=session.preview()
    reefer_different,_,_=session.preview(0)
    assert before!=reefer_different
    assert before==session.preview()[0]
    assert reefer_fingerprint({'b':2,'a':1})==reefer_fingerprint({'a':1,'b':2})


def test_changed_replay_payload_reports_conflict(tmp_path):
    store=reefer_ReceiptStore(tmp_path/'book.db')
    store.publish('same-key','测试复核员',0,{'slots':9})
    with pytest.raises(reefer_ReplayConflict):
        store.publish('same-key','测试复核员',1,{'slots':15})
    assert len(store.timeline())==1


def test_concurrent_version_collision_never_double_signs(tmp_path):
    store=reefer_ReceiptStore(tmp_path/'book.db')
    def perform(j):
        try:
            return store.publish(f'key-{j}','测试复核员',0,{'candidate':j})[0].revision
        except reefer_StalePlan:
            return None
    with ThreadPoolExecutor(max_workers=3) as reefer_workers:
        reefer_results=list(reefer_workers.map(perform,range(3)))
    assert reefer_results.count(1)==1
    assert len(store.timeline())==1


def test_sql_parameters_keep_operator_text(tmp_path):
    store=reefer_ReceiptStore(tmp_path/'book.db')
    operator="O'Liu / 晚班"
    reefer_result,_=store.publish('safe-idempotency',operator,0,{'sheet':'完整'})
    assert reefer_result.operator==operator
    assert store.latest().payload=={'sheet':'完整'}


def test_signoff_verification_detects_changed_payload(tmp_path):
    from reeferscan.reefer_ledger.service import reefer_verify_receipt_chain
    store=reefer_ReceiptStore(tmp_path/'book.db')
    reefer_original,_=store.publish('version-one','测试复核员',0,{'slots':9})
    store.publish('version-two','测试复核员',1,{'slots':10})
    assert reefer_verify_receipt_chain(store)['healthy']
    from contextlib import closing
    with closing(store.connect()) as reefer_conn:
        reefer_conn.execute('UPDATE runbook SET document=? WHERE revision=?',('{"slots":11}',reefer_original.revision))
    reefer_audit=reefer_verify_receipt_chain(store)
    assert not reefer_audit['healthy']
    assert reefer_audit['violations']==['PAYLOAD_MISMATCH:1']


def test_signed_report_totals_can_be_replayed(session,tmp_path):
    from reeferscan.reefer_ledger.service import reefer_signed_batch_totals,reefer_signed_review_queue
    store=reefer_ReceiptStore(tmp_path/'book.db')
    reefer_signed=session.document()
    reefer_entry,_=store.publish('docket-check','测试复核员',0,reefer_signed)
    report=reefer_signed_batch_totals(store,reefer_entry.revision)
    assert report['cleared'] and report['total']==reefer_signed['summary']['total']
    assert sum(report['by_area'].values())==reefer_signed['summary']['used']
    reefer_jobs=reefer_signed_review_queue(store,reefer_entry.revision)
    assert all(row['state']=='manual' for row in reefer_jobs)
    assert len(reefer_jobs)==reefer_signed['summary']['states']['manual']
    assert reefer_signed_batch_totals(store,77) is None
    assert reefer_signed_review_queue(store,77) is None
