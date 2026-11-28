import numpy as np
from .contracts import reefer_Scaling, reefer_Support
from .derivations import reefer_FEATURE_NAMES, reefer_feature_facts, reefer_signal_row, reefer_scaled_inputs
from ..profile import reefer_AREA_NAMES


def reefer_as_matrix(rows):
    matrix = np.asarray([row.number for row in rows], dtype=np.float64)
    if matrix.ndim != 2 or matrix.shape[1] != len(reefer_FEATURE_NAMES):
        raise ValueError('需要非空且列宽一致的特征矩阵')
    if not np.isfinite(matrix).all():
        raise ValueError('报告含非有限特征')
    return matrix


def reefer_learn_geometry(rows):
    matrix = reefer_as_matrix(rows)
    reefer_center = np.median(matrix, axis=0)
    reefer_quantiles = np.quantile(matrix, [.15, .85], axis=0)
    reefer_width = reefer_quantiles[1] - reefer_quantiles[0]
    reefer_degenerate = reefer_width <= 1e-9
    return reefer_Scaling(tuple(reefer_center), tuple(np.where(reefer_degenerate, 1., reefer_width)),
                   tuple(name for name, reefer_closed in zip(reefer_FEATURE_NAMES, reefer_degenerate, strict=True) if reefer_closed), len(matrix))


def reefer_to_standard(matrix, geometry):
    return (np.asarray(matrix, dtype=np.float64) - geometry.centers) / geometry.scales


def reefer_support_check(row, geometry, seen_areas):
    reefer_standard = reefer_to_standard(row.number, geometry)
    reefer_raw_positions = reefer_scaled_inputs(row.source_values)
    reefer_reasons = []
    reefer_novel = [reefer_FEATURE_NAMES[i] for i, reefer_position in enumerate(reefer_raw_positions) if not -.18 <= reefer_position <= 1.18]
    if reefer_novel:
        reefer_reasons.append('OUTSIDE_READING_ENVELOPE')
    if row.area not in seen_areas:
        reefer_reasons.append('AREA_WITHOUT_HISTORY')
    reefer_columns = tuple(reefer_FEATURE_NAMES[i] for i in np.argsort(-np.abs(reefer_standard), kind='stable')[:3])
    reefer_distance = float(np.max(np.abs(reefer_standard)))
    if reefer_distance > 4.2:
        reefer_reasons.append('OUTSIDE_TRAINING_SUPPORT')
    return reefer_Support(reefer_distance, tuple(reefer_reasons), tuple(reefer_novel) or reefer_columns)


def reefer_per_area(rows):
    rows = tuple(rows)
    return {name: sum(row.area == name for row in rows) for name in reefer_AREA_NAMES}


def reefer_perturbation_paths(ticket, geometry):
    from dataclasses import replace
    from ..profile import reefer_FIELDS
    reefer_origin = reefer_signal_row(ticket)
    raw = reefer_origin.source_values
    reefer_positive = []
    reefer_negative = []
    for reefer_position, (field,reefer_label,reefer_lower,reefer_upper) in enumerate(reefer_FIELDS):
        reefer_span = float(reefer_upper)-float(reefer_lower)
        reefer_step = max(.01, reefer_span*.04)
        reefer_measure = raw[reefer_position]
        reefer_upper_perturbation = list(raw)
        reefer_lower_perturbation = list(raw)
        reefer_upper_perturbation[reefer_position] = reefer_measure + reefer_step
        reefer_lower_perturbation[reefer_position] = max(0.,reefer_measure-reefer_step)
        reefer_up = reefer_signal_row(replace(ticket,readings=tuple(reefer_upper_perturbation)))
        reefer_down = reefer_signal_row(replace(ticket,readings=tuple(reefer_lower_perturbation)))
        reefer_positive.append((field,reefer_label,reefer_measure,reefer_upper_perturbation[reefer_position],reefer_up))
        reefer_negative.append((field,reefer_label,reefer_measure,reefer_lower_perturbation[reefer_position],reefer_down))
    reefer_findings = []
    baseline = reefer_to_standard(reefer_origin.number,geometry)
    for reefer_up,reefer_down in zip(reefer_positive,reefer_negative,strict=True):
        reefer_high_delta = reefer_to_standard(reefer_up[-1].number,geometry)-baseline
        reefer_low_delta = reefer_to_standard(reefer_down[-1].number,geometry)-baseline
        reefer_fields = tuple(reefer_FEATURE_NAMES[reefer_slot] for reefer_slot,value in enumerate(reefer_high_delta) if abs(value)>1e-8)
        reefer_findings.append({'field':reefer_up[0],'label':reefer_up[1],'original':reefer_up[2],'low':reefer_down[3],'high':reefer_up[3],
                         'lower_input':reefer_down[-1].number,'upper_input':reefer_up[-1].number,'affected':reefer_fields,
                         'span_movement':float(np.linalg.norm(reefer_high_delta-reefer_low_delta))})
    return reefer_findings


def reefer_feature_quality(rows,geometry):
    samples = tuple(rows)
    matrix = reefer_to_standard(reefer_as_matrix(samples),geometry)
    reefer_violations = []
    for reefer_slot, name in enumerate(reefer_FEATURE_NAMES):
        reefer_column = matrix[:,reefer_slot]
        reefer_center = float(np.median(reefer_column))
        reefer_deviations = np.abs(reefer_column-reefer_center)
        reefer_violations.append({'feature':name,'max_robust_distance':float(np.max(reefer_deviations)),
                           'beyond_training_width':int(np.count_nonzero(reefer_deviations>1.)),
                           'same_center':int(np.count_nonzero(reefer_deviations<1e-6))})
    return reefer_violations
def reefer_summarize_feature_flags(rows, geometry, observed_areas):
    items = [reefer_support_check(row,geometry,observed_areas) for row in rows]
    reefer_counters = {}
    for reefer_item in items:
        for reefer_column in reefer_item.contributing:
            if reefer_item.reasons:
                reefer_counters[reefer_column] = reefer_counters.get(reefer_column,0) + 1
    return {'review_columns':reefer_counters,'observed':len(items),'accepted':sum(reefer_item.accepted for reefer_item in items),
            'out_of_support':sum(not reefer_item.accepted for reefer_item in items)}
