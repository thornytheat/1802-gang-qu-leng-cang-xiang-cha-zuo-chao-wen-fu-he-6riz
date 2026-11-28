from dataclasses import replace
import pytest
from reeferscan.socket_round.contracts import reefer_Candidate
from reeferscan.socket_round.service import (
    reefer_build_plan, reefer_build_robust_plan, reefer_point_action_baseline,
)
from reeferscan.socket_round.band_solver import reefer_band_eligibility, reefer_robust_selection
from reeferscan.profile import reefer_BASE_CAPACITY, reefer_AREA_NAMES


def reefer_ticket(reference, prediction, band, request, cutoff=0.5, area=reefer_AREA_NAMES[0],
                  reasons=(), deadline=100):
    return reefer_Candidate(reference=reference, area=area, prediction=prediction, band=tuple(band),
                            request=request, priority=prediction, reasons=tuple(reasons), cutoff=cutoff,
                            signals=(), deadline=deadline, source_revision=1)


def test_band_eligibility_classifies_point_straddle_and_safe():
    point = reefer_ticket('REE-P', 0.6, (0.4, 0.8), 10)
    straddle = reefer_ticket('REE-S', 0.4, (0.3, 0.62), 10)
    safe = reefer_ticket('REE-OK', 0.2, (0.1, 0.3), 10)
    assert reefer_band_eligibility(point) == {'eligible': True, 'point_action': True,
                                              'band_cross': False, 'worst_case': True}
    facts = reefer_band_eligibility(straddle)
    assert facts['eligible'] and facts['band_cross'] and facts['worst_case']
    facts = reefer_band_eligibility(safe)
    assert not facts['eligible'] and not facts['worst_case']


def test_straddler_with_low_point_but_high_upper_gets_selected():
    # 点概率低但区间上沿越过处置线的箱，在容量允许时必须能入选巡线。
    straddle = reefer_ticket('REE-S', 0.35, (0.2, 0.7), 8)
    plan, guard = reefer_build_robust_plan([straddle], 20)
    entry = plan.queue[0]
    assert entry.state == 'scheduled'
    assert entry.resolution == ('BAND_CROSS_RESERVED',)
    assert guard['scheduled_band_cross'] == 1 and guard['worst_case_missed'] == 0


def test_robust_plan_beats_point_greedy_on_worst_case_coverage():
    # 原方案按点概率贪心会先吞掉大请求箱；区间方案用背包换入更多轻量箱，
    # 在不减少点概率达线箱数的前提下覆盖更多最坏情况失温箱。
    heavy = reefer_ticket('REE-HEAVY', 0.9, (0.8, 0.95), 15)
    light_a = reefer_ticket('REE-A', 0.62, (0.5, 0.8), 8)
    light_b = reefer_ticket('REE-B', 0.58, (0.45, 0.75), 8)
    legacy = reefer_build_plan([heavy, light_a, light_b], 16)
    legacy_scheduled = {p.candidate.reference for p in legacy.queue if p.state == 'scheduled'}
    assert legacy_scheduled == {'REE-HEAVY'}  # 贪心被大请求箱占满，只排 1 单
    plan, guard = reefer_build_robust_plan([heavy, light_a, light_b], 16)
    scheduled = {p.candidate.reference for p in plan.queue if p.state == 'scheduled'}
    assert scheduled == {'REE-A', 'REE-B'}
    baseline = reefer_point_action_baseline([heavy, light_a, light_b], 16)
    assert guard['scheduled_point_action'] >= baseline == 1
    assert guard['scheduled_total'] == 2 and guard['worst_case_missed'] == 1


def test_guardrail_never_drops_below_legacy_point_count(session):
    # TRAP 守卫：同一班容量下，按点概率预计查到的失温箱数不能少于原方案。
    legacy = reefer_build_plan(session.candidates, reefer_BASE_CAPACITY)
    baseline = sum(1 for p in legacy.queue if p.state == 'scheduled'
                   and p.candidate.prediction >= p.candidate.cutoff)
    plan, guard = reefer_build_robust_plan(session.candidates, reefer_BASE_CAPACITY)
    new_point = sum(1 for p in plan.queue if p.state == 'scheduled'
                    and p.candidate.prediction >= p.candidate.cutoff)
    assert new_point >= baseline == guard['baseline_point_action']
    assert guard['guardrail_held']
    # 容量守恒、单据不拆分等原不变量仍然成立。
    used = sum(p.units for p in plan.queue)
    assert used + plan.remaining == reefer_BASE_CAPACITY
    assert all(p.units in (0, p.candidate.request) for p in plan.queue)


def test_manual_review_tickets_never_consume_capacity(session):
    flagged = replace(session.candidates[0], reasons=('HARD_REVIEW',))
    plan, guard = reefer_build_robust_plan([flagged, *session.candidates[1:]], reefer_BASE_CAPACITY)
    manual = next(p for p in plan.queue if p.candidate.reference == flagged.reference)
    assert manual.state == 'manual' and manual.units == 0
    assert manual.resolution == ('HARD_REVIEW',)
    assert all(p.candidate.reference != flagged.reference for p in plan.queue if p.state == 'scheduled')


def test_unavailable_area_excludes_straddlers_too(session):
    area = reefer_AREA_NAMES[1]
    plan, guard = reefer_build_robust_plan(session.candidates, reefer_BASE_CAPACITY, [area])
    assert all(p.candidate.area != area for p in plan.queue if p.state == 'scheduled')
    assert any(p.state == 'held' and p.resolution == ('AREA_UNAVAILABLE',) for p in plan.queue)


def test_zero_capacity_leaves_everyone_outside_manual(session):
    plan, guard = reefer_build_robust_plan(session.candidates, 0)
    assert plan.remaining == 0 and plan.summary()['used'] == 0
    assert 'scheduled' not in plan.summary()['states']
    assert guard['scheduled_total'] == 0 and guard['baseline_point_action'] == 0


def test_selection_is_deterministic_and_input_order_invariant(session):
    first, _ = reefer_build_robust_plan(session.candidates, reefer_BASE_CAPACITY)
    second, _ = reefer_build_robust_plan(tuple(reversed(session.candidates)), reefer_BASE_CAPACITY)
    assert {p.candidate.reference for p in first.queue if p.state == 'scheduled'} == \
           {p.candidate.reference for p in second.queue if p.state == 'scheduled'}


def test_solver_rejects_infeasible_baseline():
    only = [reefer_ticket('REE-1', 0.6, (0.5, 0.7), 10)]
    with pytest.raises(ValueError, match='基线'):
        reefer_robust_selection(tuple(only), 5, baseline=1)


def test_solver_maximizes_cardinality_under_weight_constraint():
    # 重量受限的 0/1 背包：两件轻箱严格优于一件重箱。
    items = (reefer_ticket('REE-H', 0.9, (0.8, 0.95), 12),
             reefer_ticket('REE-L1', 0.6, (0.5, 0.7), 6),
             reefer_ticket('REE-L2', 0.55, (0.45, 0.65), 6))
    chosen, guard = reefer_robust_selection(items, 12, baseline=0)
    assert chosen == {'REE-L1', 'REE-L2'}
    assert guard['scheduled_total'] == 2 and guard['used'] == 12


def test_invalid_capacity_fails_closed(session):
    for bad in (-1, True, 5001, 3.5):
        with pytest.raises(ValueError, match='容量'):
            reefer_build_robust_plan(session.candidates, bad)
    with pytest.raises(ValueError, match='分区'):
        reefer_build_robust_plan(session.candidates, 0, ['不存在'])
