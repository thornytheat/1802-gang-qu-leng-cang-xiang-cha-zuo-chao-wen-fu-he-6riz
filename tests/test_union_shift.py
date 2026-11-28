import math
from reeferscan.union_shift.service import reefer_fit_breaks,reefer_hist_counts,reefer_psi,reefer_watch,reefer_largest_contributors
from reeferscan.cabinet_features.service import reefer_signal_row


def test_constant_baseline_keeps_off_center_buckets():
    reference=[12.]*20
    cuts=reefer_fit_breaks(reference)
    assert len(cuts)==2
    assert reefer_hist_counts(reference,cuts).tolist()==[0,20,0]
    assert reefer_hist_counts([11.,12.,15.],cuts).tolist()==[1,1,1]


def test_psi_empty_live_is_defined():
    assert reefer_psi([0,15,5],[0,0,0])==0
    assert reefer_psi([0,15,5],[0,15,5])==0


def test_psi_compares_known_distribution():
    expected=(8.5/10-1.5/10)*math.log(8.5/1.5)+(1.5/10-8.5/10)*math.log(1.5/8.5)
    assert math.isclose(reefer_psi([1,8],[8,1]),expected)


def test_area_totals_are_reconciled(session):
    report=session.shift.public()
    assert sum(row['current'] for row in report['areas'])==report['live_count']
    assert sum(row['outside'] for row in report['areas'])==report['outside']
    assert all(sum(reefer_entry['current_buckets'])==report['live_count'] for reefer_entry in report['features'])


def test_missing_live_batch_does_not_raise_alarm(session):
    reference=[reefer_signal_row(row) for row in session.replay.fit.booked]
    reefer_empty=reefer_watch(reference,(),session.geometry)
    assert reefer_empty.level=='EMPTY' and reefer_empty.reviewed==0
    assert all(value.divergence==0 for value in reefer_empty.features)


def test_report_preserves_training_fences(session):
    reference=[reefer_signal_row(row) for row in session.replay.fit.booked]
    reefer_empty=reefer_watch(reference,(),session.geometry)
    reefer_full=reefer_largest_contributors(session.shift,take=8)
    reefer_limits={reefer_entry.column:reefer_entry.cuts for reefer_entry in reefer_empty.features}
    assert all(tuple(reefer_entry['cuts'])==reefer_limits[reefer_entry['feature']] for reefer_entry in reefer_full)


def test_area_drill_down_preserves_only_same_work_area(session):
    from reeferscan.union_shift.service import reefer_conditional_population
    reference=session.training
    live=tuple(session.live_signals.values())
    report=reefer_conditional_population(session.shift,reference,live)
    assert sum(row['source'] for row in report)==len(reference)
    assert sum(row['present'] for row in report)==len(live)
    for reefer_subset in report:
        assert len(reefer_subset['variables'])==8
        for reefer_variable in reefer_subset['variables']:
            assert reefer_variable['excess']==reefer_variable['conditional_psi']-reefer_variable['global_psi']


def test_composition_variation_has_exact_limit(session):
    from reeferscan.union_shift.service import reefer_isolate_mix
    reefer_full=session.training
    reefer_left=reefer_full[0].area
    reefer_first=[reefer_part for reefer_part in reefer_full if reefer_part.area==reefer_left]
    reefer_rest=[reefer_part for reefer_part in reefer_full if reefer_part.area!=reefer_left]
    assert reefer_isolate_mix(reefer_first,reefer_rest)['balance']>0.999
    assert reefer_isolate_mix(reefer_first,reefer_first)['balance']==0.
    assert reefer_isolate_mix(reefer_first,[])['focus'] is None


def test_reason_counters_match_ood_gate(session):
    from reeferscan.union_shift.service import reefer_paired_historical_reasons
    live=tuple(session.live_signals.values())
    values=reefer_paired_historical_reasons(live,session.geometry,session.training)
    expected=session.shift.abnormal
    assert values['items']==len(live) and values['review']==expected
    assert values['furthest']>1
    assert sum(values['reasons'].values())>=expected
