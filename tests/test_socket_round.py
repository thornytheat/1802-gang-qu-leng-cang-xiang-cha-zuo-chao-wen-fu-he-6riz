from dataclasses import replace
import pytest
from reeferscan.socket_round.service import reefer_build_plan,reefer_affected,reefer_demand_and_limits
from reeferscan.profile import reefer_BASE_CAPACITY,reefer_AREA_NAMES


def test_default_reservation_reconciles(session):
    # TRAP-24
    plan=reefer_build_plan(session.candidates,reefer_BASE_CAPACITY)
    reefer_used=sum(reefer_entry.units for reefer_entry in plan.queue)
    assert reefer_used>0
    assert reefer_used+plan.remaining==reefer_BASE_CAPACITY
    assert reefer_used==sum(value for _,value in plan.area_usage)
    assert all(reefer_entry.units in (0,reefer_entry.candidate.request) for reefer_entry in plan.queue)


def test_zero_capacity_has_no_phantom_reservations(session):
    reefer_result=reefer_build_plan(session.candidates,0)
    assert reefer_result.remaining==0 and reefer_result.summary()['used']==0
    assert 'scheduled' not in reefer_result.summary()['states']
    assert reefer_result.summary()['total']==len(session.candidates)


def test_rule_order_is_explicit_when_failures_overlap(session):
    # TRAP-19
    reefer_force=replace(session.candidates[0],reasons=('HARD_REVIEW','SECOND_REASON'),prediction=0.)
    reefer_item=reefer_build_plan([reefer_force],0,[reefer_force.area]).queue[0]
    assert reefer_item.state=='manual'
    assert reefer_item.resolution==('HARD_REVIEW','SECOND_REASON')


def test_scope_changes_preserve_other_singletons(session):
    area=reefer_AREA_NAMES[0]
    reefer_narrow=reefer_build_plan(session.candidates,reefer_BASE_CAPACITY,[area])
    assert 'held' in reefer_narrow.summary()['states']
    assert all(reefer_entry.candidate.area!=area for reefer_entry in reefer_narrow.queue if reefer_entry.state=='scheduled')


def test_reordering_does_not_reassign_capacity(session):
    reefer_standard=reefer_build_plan(session.candidates,reefer_BASE_CAPACITY)
    reefer_reversed_result=reefer_build_plan(reversed(session.candidates),reefer_BASE_CAPACITY)
    assert reefer_standard==reefer_reversed_result
    assert reefer_affected(reefer_standard,reefer_reversed_result)==[]


def test_invalid_capacity_or_zone_fails_closed(session):
    for reefer_bad in (-1,True,5001,3.5):
        with pytest.raises(ValueError,match='容量'):
            reefer_build_plan(session.candidates,reefer_bad)
    with pytest.raises(ValueError,match='分区'):
        reefer_build_plan(session.candidates,0,['不存在'])


def test_domain_fixture_crosses_hold_rule(session):
    reefer_checked=[reefer_demand_and_limits(reefer_item.readings,10.,(3.,18.)) for reefer_item in session.replay.live]
    assert all(request>0 and reefer_deadline>0 for request,reefer_deadline,_,_,_ in reefer_checked)
    assert any(reefer_reasons for _,_,_,_,reefer_reasons in reefer_checked)


def test_capacity_sensitivity_matches_exact_counterfactual(session):
    from reeferscan.socket_round.service import reefer_reserve_sensitivity
    reefer_checkpoints=reefer_reserve_sensitivity(session.candidates,reefer_BASE_CAPACITY,())
    assert reefer_checkpoints[0]['capacity']==0 and reefer_checkpoints[0]['routed']==[]
    for before,after in zip(reefer_checkpoints,reefer_checkpoints[1:]):
        assert before['capacity']<after['capacity']
        assert after['used']+after['remaining']==after['capacity']
        assert len(set(after['routed']))==len(after['routed'])
        assert set(after['gained'])==set(after['routed'])-set(before['routed'])
        assert set(after['lost'])==set(before['routed'])-set(after['routed'])


def test_area_impact_accounts_for_reallocation(session):
    from reeferscan.socket_round.service import reefer_availability_impact
    reefer_default=reefer_build_plan(session.candidates,reefer_BASE_CAPACITY)
    for reefer_result in reefer_availability_impact(session.candidates,reefer_BASE_CAPACITY):
        assert reefer_result['released_from_area']==dict(reefer_default.area_usage)[reefer_result['area']]
        after=reefer_build_plan(session.candidates,reefer_BASE_CAPACITY,[reefer_result['area']])
        assert reefer_result['released']==reefer_default.remaining-after.remaining
        assert reefer_result['affected']==len(reefer_affected(reefer_default,after))
