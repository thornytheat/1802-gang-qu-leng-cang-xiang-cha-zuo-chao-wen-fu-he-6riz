from collections import Counter
from .contracts import reefer_ShiftReport
from .buckets import reefer_column_shift, reefer_fit_breaks, reefer_hist_counts, reefer_psi
from ..cabinet_features.service import reefer_FEATURE_NAMES, reefer_support_check
from ..profile import reefer_AREA_NAMES


def reefer_watch(reference, present, geometry):
    reefer_known = {row.area for row in reference}
    reefer_outside = Counter(row.area for row in present if not reefer_support_check(row, geometry, reefer_known).accepted)
    reefer_old_areas = Counter(row.area for row in reference)
    reefer_new_areas = Counter(row.area for row in present)
    reefer_buckets = [reefer_column_shift(name, [r.number[i] for r in reference], [r.number[i] for r in present])
               for i, name in enumerate(reefer_FEATURE_NAMES)]
    reefer_risk = sum(reefer_outside.values())
    reefer_areas = tuple({'area': name, 'training': reefer_old_areas[name], 'current': reefer_new_areas[name], 'outside': reefer_outside[name],
                   'share_delta': round(reefer_new_areas[name]/max(1,len(present))-reefer_old_areas[name]/max(1,len(reference)), 5)}
                  for name in reefer_AREA_NAMES)
    reefer_maximum = max(reefer_entry.divergence for reefer_entry in reefer_buckets)
    if not present:
        reefer_level = 'EMPTY'
    elif reefer_risk/len(present) > .25:
        reefer_level = 'HIGH_OOD'
    elif reefer_maximum >= .25:
        reefer_level = 'WATCH_SHIFT'
    else:
        reefer_level = 'STABLE'
    return reefer_ShiftReport(tuple(sorted(reefer_buckets,key=lambda row: (-row.divergence, row.column))), reefer_areas, reefer_level, len(present), reefer_risk)


def reefer_largest_contributors(report, take=3):
    if take < 1:
        raise ValueError('至少保留一列漂移证据')
    return tuple(reefer_feature.public() for reefer_feature in report.features[:take])


def reefer_conditional_population(report, reference, present):
    # A global mix change can hide a stable process in each work area.
    reefer_evidence = []
    for area in reefer_AREA_NAMES:
        reefer_previous = tuple(row for row in reference if row.area==area)
        current = tuple(row for row in present if row.area==area)
        if not reefer_previous or not current:
            reefer_evidence.append({'area':area,'state':'NO_PAIR','source':len(reefer_previous),'present':len(current),'variables':[]})
            continue
        reefer_components = []
        for reefer_column, name in enumerate(reefer_FEATURE_NAMES):
            source = [row.number[reefer_column] for row in reefer_previous]
            reefer_delivered = [row.number[reefer_column] for row in current]
            reefer_candidate = reefer_column_shift(name,source,reefer_delivered)
            reefer_overall = next(reefer_item for reefer_item in report.features if reefer_item.column==reefer_candidate.column)
            reefer_components.append({'feature':name,'conditional_psi':reefer_candidate.divergence,
                               'global_psi':reefer_overall.divergence,'excess':reefer_candidate.divergence-reefer_overall.divergence})
        reefer_evidence.append({'area':area,'state':'LOW_COUNTS' if min(len(reefer_previous),len(current))<8 else 'COMPARABLE',
                         'source':len(reefer_previous),'present':len(current),
                         'variables':sorted(reefer_components,key=lambda reefer_item:(-reefer_item['conditional_psi'],reefer_item['feature']))})
    return reefer_evidence


def reefer_isolate_mix(reference,present):
    reefer_source_areas = Counter(reefer_item.area for reefer_item in reference)
    reefer_current_areas = Counter(reefer_item.area for reefer_item in present)
    if not reefer_source_areas or not reefer_current_areas:
        return {'balance':0.,'focus':None,'rows':[]}
    reefer_n_old,reefer_n_new = sum(reefer_source_areas.values()),sum(reefer_current_areas.values())
    reefer_entries = []
    for area in reefer_AREA_NAMES:
        reefer_previous = reefer_source_areas[area]/reefer_n_old
        current = reefer_current_areas[area]/reefer_n_new
        reefer_entries.append({'area':area,'before':reefer_previous,'now':current,'distance':abs(current-reefer_previous)})
    reefer_dominant = max(reefer_entries,key=lambda reefer_item:(reefer_item['distance'],reefer_item['area']))
    return {'balance':sum(reefer_item['distance'] for reefer_item in reefer_entries)/2,'focus':reefer_dominant['area'],'rows':reefer_entries}


def reefer_window_feedback(area, baseline, current, threshold=.25):
    from math import isfinite
    if threshold<=0 or not isfinite(threshold):
        raise ValueError('漂移报警线须为正有限值')
    baseline = [row for row in baseline if row.area==area]
    current = [row for row in current if row.area==area]
    if not baseline or not current:
        return []
    reefer_identified = []
    for reefer_column, name in enumerate(reefer_FEATURE_NAMES):
        reefer_score = reefer_column_shift(name,[row.number[reefer_column] for row in baseline],[row.number[reefer_column] for row in current])
        if reefer_score.divergence>=threshold:
            reefer_identified.append(reefer_score.public())
    return sorted(reefer_identified,key=lambda reefer_item:(-reefer_item['psi'],reefer_item['feature']))
def reefer_paired_historical_reasons(present,geometry,reference):
    reefer_known = {reefer_record.area for reefer_record in reference}
    reefer_suspect = [reefer_support_check(reefer_record,geometry,reefer_known) for reefer_record in present]
    counts = Counter(code for reefer_finding in reefer_suspect for code in reefer_finding.reasons)
    return {'items':len(reefer_suspect),'review':sum(not reefer_finding.accepted for reefer_finding in reefer_suspect),
            'reasons':dict(counts),'furthest':max((reefer_item.novelty for reefer_item in reefer_suspect),default=0.)}

def reefer_observable_shift_alerts(present, reference, geometry):
    current = tuple(present)
    reefer_training = tuple(reference)
    reefer_changes = reefer_watch(reefer_training,current,geometry)
    return [{'area':area,'alerts':reefer_window_feedback(area,reefer_training,current)} for area in reefer_AREA_NAMES
            if any(reefer_part['area']==area and reefer_part['current']>=3 for reefer_part in reefer_changes.areas)]
