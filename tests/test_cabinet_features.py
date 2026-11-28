from dataclasses import replace
import numpy as np
import pytest
from reeferscan.cabinet_features.service import reefer_signal_row,reefer_learn_geometry,reefer_as_matrix,reefer_support_check,reefer_feature_facts,reefer_FEATURE_NAMES,reefer_to_standard


def test_zero_spread_is_well_defined(session):
    # TRAP-32
    reefer_position=reefer_signal_row(session.replay.fit.booked[0])
    reefer_shape=reefer_learn_geometry([reefer_position]*15)
    assert tuple(reefer_shape.scales)==(1.,)*8
    assert set(reefer_shape.constant)==set(reefer_FEATURE_NAMES)
    assert np.array_equal(reefer_to_standard(reefer_position.number,reefer_shape), np.zeros(8))


def test_domain_signals_attach_numeric_evidence(session):
    ticket=session.replay.live[0]
    signal=reefer_signal_row(ticket)
    reefer_facts=reefer_feature_facts(ticket.readings)
    assert len(signal.number)==8 and len(reefer_facts)==4
    assert [reefer_fact['raw'] for reefer_fact in reefer_facts]==list(ticket.readings)
    assert reefer_facts[0]['derived']==round(signal.number[4],5)


def test_ood_can_veto_a_high_point_forecast(session):
    # TRAP-44
    signal=reefer_signal_row(replace(session.replay.live[0],readings=(1e3,)*4))
    report=reefer_support_check(signal,session.geometry,{signal.area})
    assert 'OUTSIDE_READING_ENVELOPE' in report.reasons
    assert report.novelty>4.2
    assert reefer_FEATURE_NAMES[0] in report.contributing


def test_no_training_peek_into_candidates(session):
    reefer_fit=[reefer_signal_row(row) for row in session.replay.fit.booked]
    assert reefer_learn_geometry(reefer_fit)==session.geometry
    reefer_extended=reefer_learn_geometry(reefer_fit+[replace(reefer_fit[0],number=(9000.,)*8)]*len(reefer_fit))
    assert reefer_extended.centers!=session.geometry.centers


def test_unknown_area_requires_review(session):
    row=reefer_signal_row(session.replay.live[0])
    reefer_result=reefer_support_check(row,session.geometry,set())
    assert not reefer_result.accepted and 'AREA_WITHOUT_HISTORY' in reefer_result.reasons


def test_empty_and_nonfinite_matrix_rejected(session):
    with pytest.raises(ValueError,match='非空'):
        reefer_as_matrix([])
    row=reefer_signal_row(session.replay.fit.booked[0])
    with pytest.raises(ValueError,match='非有限'):
        reefer_as_matrix([replace(row,number=(float('nan'),)*8)])


def test_physical_probe_updates_dependent_features(session):
    from reeferscan.cabinet_features.service import reefer_perturbation_paths
    ticket=session.replay.live[0]
    reefer_details=reefer_perturbation_paths(ticket,session.geometry)
    assert len(reefer_details)==4
    assert tuple(row['original'] for row in reefer_details)==ticket.readings
    for reefer_index,reefer_check in enumerate(reefer_details):
        assert reefer_check['upper_input'][reefer_index]>reefer_check['lower_input'][reefer_index]
        assert reefer_check['field'] in reefer_check['affected']
        assert reefer_check['span_movement']>0
    assert any(len(row['affected'])>1 for row in reefer_details)


def test_perturbation_reads_physical_lower_bound(session):
    from reeferscan.cabinet_features.service import reefer_perturbation_paths
    reefer_original=session.replay.live[0]
    reefer_at_zero=replace(reefer_original,readings=(0.,*reefer_original.readings[1:]))
    reefer_first=reefer_perturbation_paths(reefer_at_zero,session.geometry)[0]
    assert reefer_first['low']==0.
    assert reefer_first['low']==reefer_first['original']<reefer_first['high']
    assert reefer_first['lower_input']==reefer_signal_row(reefer_at_zero).number


def test_quality_flags_shift_without_refitting(session):
    from reeferscan.cabinet_features.service import reefer_feature_quality
    reefer_roster=list(session.training)
    reefer_standard=reefer_feature_quality(reefer_roster,session.geometry)
    reefer_addition=replace(reefer_roster[0],number=(1000.,)*8)
    reefer_modified=reefer_feature_quality(reefer_roster+[reefer_addition],session.geometry)
    assert all(reefer_new['max_robust_distance']>reefer_prior['max_robust_distance'] for reefer_new,reefer_prior in zip(reefer_modified,reefer_standard,strict=True))
    assert [row['feature'] for row in reefer_standard]==list(reefer_FEATURE_NAMES)
