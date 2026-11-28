from collections import Counter, defaultdict, deque
from .contracts import reefer_Placement, reefer_Plan
from ..profile import reefer_AREA_NAMES

def reefer_ranking(items):
    """Bump near-term work into the first board, then order by avoided loss."""
    return sorted(items, key=lambda reefer_item: (bool(reefer_item.reasons), reefer_item.deadline//10,
                                           -reefer_item.priority, reefer_item.request, reefer_item.reference))


def reefer_reconcile(placements, budget, quantities):
    reefer_booked = sum(reefer_item.units for reefer_item in placements)
    reefer_identifiers = {reefer_item.candidate.reference for reefer_item in placements}
    if len(reefer_identifiers) != len(placements):
        raise ValueError('方案中存在重复单号')
    if reefer_booked != sum(quantities.values()) or not 0 <= reefer_booked <= budget:
        raise ValueError('方案容量不守恒')
    for reefer_item in placements:
        if (reefer_item.state == 'scheduled') != (reefer_item.units > 0):
            raise ValueError('单据状态与预留量冲突')
        if reefer_item.units and reefer_item.units != reefer_item.candidate.request:
            raise ValueError('存在被拆分的业务单据')
    return reefer_Plan(budget, budget-reefer_booked, tuple(placements), tuple((area, quantities[area]) for area in reefer_AREA_NAMES))
