from dataclasses import replace
from datetime import timedelta
from reeferscan.plug_journal.service import reefer_for_decision, reefer_revision_chain,reefer_embargo_audit
from reeferscan.plug_journal.timeline import reefer_visible_versions


def test_future_correction_cannot_reach_training(session):
    # TRAP-42
    reefer_original=session.replay.fit.booked[0]
    reefer_future=replace(reefer_original,revision=99,received=session.clock.scored+timedelta(days=1),outcome=999.)
    reefer_second=reefer_for_decision(session.source.rows+(reefer_future,),session.clock)
    assert reefer_second.fit.booked==session.replay.fit.booked
    assert reefer_second.calibration.booked==session.replay.calibration.booked
    assert reefer_second.audit.booked==session.replay.audit.booked


def test_windows_never_share_an_identity(session):
    reefer_groups=[session.replay.fit.row_keys(),session.replay.calibration.row_keys(),session.replay.audit.row_keys()]
    assert all(reefer_groups[i].isdisjoint(reefer_groups[j]) for i in range(len(reefer_groups)) for j in range(i+1,len(reefer_groups)))
    assert sum(map(len,reefer_groups))==reefer_embargo_audit(session.replay)['eligible']


def test_late_delivery_retained_in_report(session):
    reefer_delays=[reefer_reason for window in (session.replay.fit,session.replay.calibration,session.replay.audit) for _,reefer_reason in window.excluded]
    assert 'LATE_DELIVERY' in reefer_delays
    assert 'EMBARGO' in reefer_delays
    assert 'LABEL_NOT_MATURE' in reefer_delays


def test_revision_chain_marks_future_unavailable(session):
    reefer_original=next(row for row in session.replay.live if row.revision>1)
    reefer_history=reefer_revision_chain(session.source.rows,reefer_original.reference,session.clock.scored)
    assert [row['state'] for row in reefer_history]==['已替代','使用中','未到达']
    assert reefer_history[1]['revision']==reefer_original.revision


def test_order_of_delivery_does_not_change_replay(session):
    reefer_reversed_replay=reefer_for_decision(reversed(session.source.rows),session.clock)
    assert reefer_reversed_replay.fit.booked==session.replay.fit.booked
    assert reefer_reversed_replay.live==session.replay.live


def test_event_and_receipt_must_both_be_visible(session):
    # TRAP-23
    reefer_record=session.replay.live[0]
    reefer_later=replace(reefer_record,received=session.clock.scored+timedelta(minutes=1))
    assert not reefer_visible_versions([reefer_later],session.clock.scored)
    assert reefer_visible_versions([reefer_record],session.clock.scored)==(reefer_record,)


def test_clock_reconciles_every_stored_revision(session):
    from reeferscan.plug_journal.service import reefer_clock_diagnostics
    reefer_total=reefer_clock_diagnostics(session.source.rows,session.replay,session.clock)
    assert reefer_total['total']==len(session.source.rows)
    assert reefer_total['by_status']['FUTURE']>=1
    assert reefer_total['by_status']['SUPERSEDED']>=1
    assert reefer_total['queued']==len(session.replay.live)
    assert reefer_total['changes'][0]['excluded_revision']==3


def test_comparison_replays_selected_document(session):
    from reeferscan.plug_journal.service import reefer_cutoff_comparison
    ticket=next(reefer_item for reefer_item in session.replay.live if reefer_item.revision==2)
    reefer_result=reefer_cutoff_comparison(session.source.rows,ticket.reference,session.clock.fit_end,session.clock.scored)
    assert reefer_result['before'] is None
    assert reefer_result['after']['revision']==2
    assert reefer_result['changed']
    reefer_same=reefer_cutoff_comparison(session.source.rows,ticket.reference,session.clock.scored,session.clock.scored)
    assert reefer_same['before']==reefer_same['after']
    assert not reefer_same['changed']


def test_overlapping_identity_removed_even_when_event_is_revised(session):
    from reeferscan.plug_journal.contracts import reefer_Window
    from reeferscan.plug_journal.timeline import reefer_drop_overlaps
    reefer_record=session.replay.calibration.booked[0]
    window=reefer_Window('later',(session.clock.fit_end,session.clock.calibration_end),(reefer_record,),())
    after=reefer_drop_overlaps(window,{reefer_record.reference})
    assert after.count()==0
    assert after.excluded==((reefer_record.reference,'ALREADY_SEEN'),)
