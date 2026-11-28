from collections import Counter
from .contracts import reefer_Placement
from .rules import reefer_judge, reefer_demand_and_limits
from .solver import reefer_ranking, reefer_reconcile
from ..profile import reefer_AREA_NAMES


def reefer_build_plan(candidates, budget, excluded=()):
    if not isinstance(budget, int) or isinstance(budget,bool) or not 0 <= budget <= 5000:
        raise ValueError('可用容量须为 0 至 5000 的整数')
    scope = set(excluded)
    if scope.difference(reefer_AREA_NAMES):
        raise ValueError('不可用分区不存在')
    reefer_remaining = budget
    quantities = Counter()
    placements = []
    reefer_sequence = 0
    for reefer_item in reefer_ranking(candidates):
        if reefer_item.reasons:
            reefer_placement = reefer_Placement(reefer_item,'manual',0,None,reefer_item.reasons)
        elif reefer_item.area in scope:
            reefer_placement = reefer_Placement(reefer_item,'held',0,None,('AREA_UNAVAILABLE',))
        elif reefer_item.prediction < reefer_item.cutoff:
            reefer_placement = reefer_Placement(reefer_item,'monitor',0,None,('BELOW_ACTION_THRESHOLD',))
        elif reefer_item.request > reefer_remaining:
            reefer_placement = reefer_Placement(reefer_item,'waiting',0,None,('CAPACITY_SHORTFALL',))
        else:
            reefer_sequence += 1
            reefer_remaining -= reefer_item.request
            quantities[reefer_item.area] += reefer_item.request
            reefer_placement = reefer_Placement(reefer_item,'scheduled',reefer_item.request,reefer_sequence,('CAPACITY_RESERVED',))
        placements.append(reefer_placement)
    return reefer_reconcile(placements,budget,quantities)


def reefer_affected(before, after):
    reefer_previous = {reefer_item.candidate.reference: reefer_item for reefer_item in before.queue}
    if set(reefer_previous) != {reefer_item.candidate.reference for reefer_item in after.queue}:
        raise ValueError('待比较方案不属于同一批单据')
    return [{'reference': reefer_item.candidate.reference,'from': reefer_previous[reefer_item.candidate.reference].state,
             'to': reefer_item.state, 'units_delta': reefer_item.units-reefer_previous[reefer_item.candidate.reference].units}
            for reefer_item in after.queue if reefer_item.state != reefer_previous[reefer_item.candidate.reference].state or reefer_item.units != reefer_previous[reefer_item.candidate.reference].units]


def reefer_reserve_sensitivity(candidates, budget, scope):
    reefer_pool = tuple(candidates)
    reefer_scenarios = sorted({0, max(0,budget//2), budget, min(5000,budget+max(1,budget//4))})
    reefer_previous = None
    reefer_output = []
    for reefer_tests in reefer_scenarios:
        reefer_projected = reefer_build_plan(reefer_pool,reefer_tests,scope)
        reefer_totals = reefer_projected.summary()
        reefer_winner = {reefer_job.candidate.reference for reefer_job in reefer_projected.queue if reefer_job.state=='scheduled'}
        reefer_output.append({'capacity':reefer_tests,'used':reefer_totals['used'],'remaining':reefer_totals['remaining'],
                       'routed':sorted(reefer_winner),'gained':sorted(reefer_winner-reefer_previous) if reefer_previous is not None else [],
                       'lost':sorted(reefer_previous-reefer_winner) if reefer_previous is not None else []})
        reefer_previous = reefer_winner
    return reefer_output


def reefer_availability_impact(candidates, budget):
    reefer_frozen = tuple(candidates)
    reefer_actual = reefer_build_plan(reefer_frozen,budget)
    reefer_studies = []
    for area in reefer_AREA_NAMES:
        reefer_withheld = reefer_build_plan(reefer_frozen,budget,[area])
        reefer_changes = reefer_affected(reefer_actual,reefer_withheld)
        reefer_studies.append({'area':area,'released':reefer_actual.remaining-reefer_withheld.remaining,
                        'affected':len(reefer_changes),'released_from_area':dict(reefer_actual.area_usage)[area],
                        'newly_scheduled':sum(row['to']=='scheduled' and row['from']!='scheduled' for row in reefer_changes)})
    return reefer_studies
