from dataclasses import replace
import numpy as np
import pytest
from reeferscan.thaw_logit.service import reefer_fit,reefer_paired,reefer_local_sensitivity
from reeferscan.thaw_logit.diagnosis import reefer_stable_slice,reefer_error_band
from reeferscan.cabinet_features.service import reefer_signal_row


def test_batch_and_singleton_agree(session):
    # TRAP-53
    reefer_result=reefer_stable_slice(session.model,list(session.live_signals.values())[::2])
    assert reefer_result['passed'] and reefer_result['samples']>=10


def test_shape_validation_rejects_ragged_projection(session):
    with pytest.raises(ValueError,match='列数'):
        session.model.batch(np.ones((7,4)))
    with pytest.raises(ValueError,match='非有限'):
        session.model.batch(np.full((7,8), np.inf))
    assert session.model.batch(np.empty((0,8))).shape==(0,)


def test_model_parameter_signature_has_no_holdout(session):
    reefer_matured=tuple(reefer_signal_row(row) for row in session.replay.fit.booked)
    assert reefer_fit(reefer_matured).describe()==session.model.describe()
    reefer_modified=replace(reefer_matured[0],target=1.-reefer_matured[0].target if session.model.classification else reefer_matured[0].target+4)
    assert reefer_fit((reefer_modified,)+reefer_matured[1:]).parameters['fit_sha256']!=session.model.parameters['fit_sha256']


def test_duplicate_fit_cannot_silently_change_weight(session):
    row=reefer_signal_row(session.replay.fit.booked[0])
    with pytest.raises(ValueError,match='重复'):
        reefer_fit([row]*13)


def test_sensitivity_matches_independent_probe(session):
    ticket=next(iter(session.live_signals.values()))
    reefer_base=session.model.predict(ticket.number)
    reefer_facts=reefer_local_sensitivity(session.model,ticket)
    reefer_revised=list(ticket.number)
    reefer_revised[0]+=.04
    assert reefer_facts[0]['difference']==pytest.approx(session.model.predict(reefer_revised)-reefer_base,abs=1e-8)
    assert len(reefer_facts)==8


def test_training_error_summary_matches_paired_projection(session):
    rows=tuple(reefer_signal_row(row) for row in session.replay.fit.booked)
    reefer_actual=reefer_error_band(session.model,rows)
    reefer_comparison=[abs(reefer_estimate-row.target) for reefer_estimate,row in reefer_paired(session.model,rows) if not row.censored]
    assert reefer_actual['count']==len(reefer_comparison)
    assert reefer_actual['maximum']==max(reefer_comparison)


def test_grouped_effects_match_raw_training(session):
    from reeferscan.thaw_logit.service import reefer_grouped_fit_effects
    reefer_groups=reefer_grouped_fit_effects(session.model,session.training)
    expected=sum(not reefer_record.censored for reefer_record in session.training)
    assert sum(reefer_group['votes'] for reefer_group in reefer_groups)==expected
    for reefer_group in reefer_groups:
        assert reefer_group['prediction_min']<=reefer_group['prediction_max']
        assert reefer_group['underestimate_count']+reefer_group['overestimate_count']<=reefer_group['votes']


def test_physical_bounds_equal_direct_scoring(session):
    from reeferscan.thaw_logit.service import reefer_measurement_uncertainty
    from reeferscan.cabinet_features.service import reefer_perturbation_paths
    reefer_paths=reefer_perturbation_paths(session.replay.live[0],session.geometry)
    reefer_reported=reefer_measurement_uncertainty(session.model,reefer_paths)
    for reefer_item,expected in zip(reefer_reported,reefer_paths,strict=True):
        reefer_estimate=session.model.predict(expected['upper_input'])
        assert reefer_item['forecast_at_high']==pytest.approx(reefer_estimate,abs=1e-8)
        assert reefer_item['forecast_at_high']-reefer_item['forecast_at_low']==reefer_item['marginal_difference']
    assert not reefer_measurement_uncertainty(session.model,[])


def test_attribution_shares_reconcile(session):
    from reeferscan.thaw_logit.service import reefer_attribution_breakdown
    row=next(iter(session.live_signals.values()))
    reefer_facts=reefer_attribution_breakdown(session.model,row)
    reefer_magnitudes=[abs(reefer_item['difference']) for reefer_item in reefer_facts]
    assert reefer_magnitudes==sorted(reefer_magnitudes,reverse=True)
    expected=1 if any(reefer_magnitudes) else 0
    assert sum(row['share'] for row in reefer_facts)==pytest.approx(expected)
