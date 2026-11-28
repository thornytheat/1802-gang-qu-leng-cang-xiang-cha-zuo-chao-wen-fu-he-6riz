from dataclasses import replace
import numpy as np
import pytest
from reeferscan.inspection_quality.service import reefer_calibrate,reefer_evaluate,reefer_average_precision,reefer_benchmark,reefer_residual_radius
from reeferscan.inspection_quality.calibration import reefer_stable_probability


def test_empty_calibration_signals_manual_review(session):
    reefer_rule=reefer_calibrate([],session.model.classification)
    assert reefer_rule.status=='NO_LABELS' and reefer_rule.count==0
    reefer_result=reefer_evaluate([],reefer_rule,0.,session.model.classification)
    assert reefer_result.model is None and reefer_result.baseline is None and reefer_result.count==0


def test_class_prior_never_explodes():
    # TRAP-43
    assert reefer_average_precision([(.9,0),(.2,0)]) is None
    assert reefer_average_precision([(.9,1),(.2,0)])==1.
    assert reefer_average_precision([(.9,1),(.9,0)])==.5


def test_probability_extremes_against_reference():
    values=reefer_stable_probability([-500.,0.,500.])
    assert np.isfinite(values).all()
    assert values[0]==pytest.approx(7.124576406741286e-218,rel=1e-12,abs=0.)
    assert values[1:].tolist()==[.5,1.]


def test_quantile_rank_preserves_ties():
    assert reefer_residual_radius([3,1,7,2,2])==7.
    assert reefer_residual_radius([.5])==.5
    assert reefer_residual_radius([])==0.


def test_benchmark_uses_median_or_probability():
    assert reefer_benchmark([1,1,100],False)==1
    assert reefer_benchmark([0,1,1],True)==pytest.approx(2/3)
    with pytest.raises(ValueError,match='成熟'):
        reefer_benchmark([],False)


def test_audit_compares_same_eligible_people(session):
    row=session.validation.public()
    assert row['count']>25
    assert row['model']>=0 and row['baseline']>0
    assert sum(reefer_group['n'] for reefer_group in row['strata'])==row['count']
    assert sum(reefer_group['covered'] for reefer_group in row['strata'])==row['covered']


def test_censoring_excludes_truth_from_audit(session):
    reefer_anchor=next(iter(session.live_signals.values()))
    reefer_pair=[(.9,replace(reefer_anchor,target=1.,censored=True))]
    assert reefer_evaluate(reefer_pair,session.calibration,.5,session.model.classification).count==0


def test_residual_bias_respects_cutoff_and_censor(session):
    from reeferscan.inspection_quality.service import reefer_audit_residuals
    reefer_anchor=next(iter(session.live_signals.values()))
    reefer_known=replace(reefer_anchor,target=.8,censored=False)
    pairs=[(.5,reefer_known),(.9,replace(reefer_known,censored=True))]
    report=reefer_audit_residuals(pairs,session.calibration)
    assert report['bias']==session.calibration.apply(.5)-.8
    assert report['bands'][0]['observed']==1
    assert report['coverage'] in (0.,1.)


def test_reliability_bins_preserve_octet_counts(session):
    from reeferscan.inspection_quality.service import reefer_reliability_points
    reefer_anchor=next(iter(session.live_signals.values()))
    reefer_given=[(p,replace(reefer_anchor,target=float(i%2))) for i,p in enumerate([0.,.08,.19,.2,.5,.73,.95,1.])]
    reefer_output=reefer_reliability_points(reefer_given,session.calibration)
    if session.model.classification:
        assert sum(x['n'] for x in reefer_output)==len(reefer_given)
        assert reefer_output[-1]['bounds']==[.8,1.]
        assert all(reefer_item['predicted'] is None for reefer_item in reefer_output if reefer_item['n']==0)
    else:
        assert reefer_output==[]


def test_threshold_grid_scores_instead_of_guessing(session):
    from reeferscan.inspection_quality.service import reefer_choose_operating_threshold
    reefer_anchor=next(iter(session.live_signals.values()))
    reefer_measured=[(.1,replace(reefer_anchor,target=0.)),(.7,replace(reefer_anchor,target=1.))]
    with pytest.raises(ValueError,match='正'):
        reefer_choose_operating_threshold(reefer_measured,session.calibration,missed_cost=0)
    reefer_result=reefer_choose_operating_threshold(reefer_measured,session.calibration)
    if session.model.classification:
        reefer_best=reefer_result['minimum']
        assert reefer_best['dispatch_loss']==min(reefer_item['dispatch_loss'] for reefer_item in reefer_result['grid'])
    else:
        assert reefer_result is None
