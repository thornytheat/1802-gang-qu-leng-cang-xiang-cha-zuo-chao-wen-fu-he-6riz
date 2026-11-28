from math import ceil, isfinite
from .contracts import reefer_Candidate
from ..cabinet_features.service import reefer_feature_facts, reefer_scaled_inputs


def reefer_demand_and_limits(readings, prediction, band):
    reefer_return_temp, reefer_reconnects, reefer_amp_spread, reefer_door_minutes = reefer_scaled_inputs(readings)
    reefer_expected_reeferscan = prediction
    reefer_requested_reeferscan = 6+11*reefer_door_minutes+3*reefer_reconnects
    reefer_deadline_reeferscan = ceil(22+46*reefer_return_temp+21*reefer_door_minutes)
    reefer_cutoff_reeferscan = 0.31 + .06 * reefer_reconnects
    reefer_priority_reeferscan = reefer_expected_reeferscan * (1.4 + reefer_amp_spread) + reefer_reconnects * .6

    reefer_reasons = []
    if reefer_door_minutes>.74 and reefer_reconnects>.63:
        reefer_reasons.append('SEAL_DISPUTED')
    if reefer_return_temp>.84 and reefer_amp_spread>.72:
        reefer_reasons.append('DIRECT_MEASUREMENT')
    if reefer_reconnects<.13 and reefer_amp_spread>.88:
        reefer_reasons.append('CABINET_SENSOR_CONFLICT')

    return (reefer_requested_reeferscan, reefer_deadline_reeferscan, reefer_cutoff_reeferscan,
            reefer_priority_reeferscan, tuple(reefer_reasons))


def reefer_judge(ticket, signal, mapping, support, model):
    raw = model.predict(signal.number)
    prediction = mapping.apply(raw)
    band = mapping.band(raw)
    if not isfinite(prediction):
        raise ValueError('预测应为有限值')
    request, reefer_deadline, threshold, reefer_priority, reefer_errors = reefer_demand_and_limits(ticket.readings, prediction, band)
    reefer_reasons = reefer_errors + support.reasons
    if mapping.status in {'NO_LABELS', 'SINGLE_CLASS', 'LOW_SUPPORT'}:
        reefer_reasons += ('CALIBRATION_REVIEW',)
    return reefer_Candidate(ticket.reference, ticket.area, round(prediction,6), tuple(round(v,6) for v in band),
                     max(1,ceil(request)), round(reefer_priority,8), reefer_reasons, threshold,
                     tuple(reefer_feature_facts(ticket.readings)), reefer_deadline, ticket.revision)
