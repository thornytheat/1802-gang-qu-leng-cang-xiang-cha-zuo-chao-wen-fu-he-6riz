from collections import defaultdict
from statistics import mean, median
from .calibration import reefer_calibrate, reefer_residual_radius
from .contracts import reefer_Validation


def reefer_benchmark(labels, classification):
    reefer_settled = [reefer_label for reefer_label in labels if reefer_label is not None]
    if not reefer_settled:
        raise ValueError('参考线缺少成熟结果')
    return mean(reefer_settled) if classification else median(reefer_settled)


def reefer_average_precision(points):
    reefer_total = sum(reefer_actual == 1 for _, reefer_actual in points)
    if not reefer_total:
        return None
    reefer_buckets = defaultdict(list)
    for reefer_estimate, reefer_actual in points:
        reefer_buckets[reefer_estimate].append(reefer_actual)
    reefer_considered = reefer_retrieved = 0
    reefer_result = 0.0
    for reefer_score in sorted(reefer_buckets, reverse=True):
        reefer_group = reefer_buckets[reefer_score]
        reefer_hits = int(sum(reefer_group))
        reefer_retrieved += reefer_hits
        reefer_considered += len(reefer_group)
        reefer_result += reefer_hits / reefer_total * reefer_retrieved / reefer_considered
    return reefer_result


def reefer_evaluate(pairs, mapping, baseline, classification):
    reefer_by_area = defaultdict(list)
    for raw, row in pairs:
        if row.target is None or row.censored:
            continue
        reefer_estimate = mapping.apply(raw)
        low, high = mapping.band(raw)
        reefer_by_area[row.area].append((reefer_estimate, row.target, low <= row.target <= high))
    rows = [reefer_record for reefer_group in reefer_by_area.values() for reefer_record in reefer_group]
    reefer_loss = lambda guess, reefer_actual: (guess-reefer_actual)**2 if classification else abs(guess-reefer_actual)
    reefer_strata = tuple({'area': area, 'n': len(records), 'loss': round(mean(reefer_loss(e, y) for e, y, _ in records), 6),
                    'covered': sum(reefer_covered for _, _, reefer_covered in records)} for area, records in sorted(reefer_by_area.items()))
    return reefer_Validation('Brier' if classification else 'MAE',
                      mean(reefer_loss(reefer_estimate, reefer_actual) for reefer_estimate, reefer_actual, _ in rows) if rows else None,
                      mean(reefer_loss(baseline, reefer_actual) for _, reefer_actual, _ in rows) if rows else None,
                      len(rows), sum(y == 1 for _, y, _ in rows) if classification else 0,
                      sum(reefer_overlap for _, _, reefer_overlap in rows),
                      reefer_average_precision([(e,y) for e,y,_ in rows]) if classification else None, reefer_strata)


def reefer_audit_residuals(pairs,calibration):
    from statistics import median
    residuals = [(calibration.apply(reefer_score)-row.target,row.area) for reefer_score,row in pairs
                 if row.target is not None and not row.censored]
    if not residuals:
        return {'median':None,'bias':None,'coverage':None,'bands':[]}
    reefer_buckets = []
    for area in sorted({name for _,name in residuals}):
        reefer_signed = [reefer_error for reefer_error,name in residuals if name==area]
        reefer_inside = sum(abs(reefer_error)<=calibration.radius+1e-12 for reefer_error in reefer_signed)
        reefer_buckets.append({'area':area,'observed':len(reefer_signed),'bias':mean(reefer_signed),
                        'covered':reefer_inside,'overestimate':sum(reefer_error>0 for reefer_error in reefer_signed),
                        'underestimate':sum(reefer_error<0 for reefer_error in reefer_signed)})
    reefer_global_error = [reefer_error for reefer_error,_ in residuals]
    return {'median':median(reefer_global_error),'bias':mean(reefer_global_error),'bands':reefer_buckets,
            'coverage':sum(row['covered'] for row in reefer_buckets)/len(reefer_global_error)}


def reefer_reliability_points(pairs,mapping):
    reefer_effective = [(mapping.apply(reefer_score),row.target) for reefer_score,row in pairs if row.target is not None and not row.censored]
    if not mapping.classification:
        return []
    reefer_bins = [[] for _ in range(5)]
    for reefer_projection,reefer_actual in reefer_effective:
        reefer_bins[min(4,int(reefer_projection*5))].append((reefer_projection,reefer_actual))
    reefer_reliability = []
    for reefer_index,points in enumerate(reefer_bins):
        if points:
            reefer_avg_pred = mean(prediction for prediction,_ in points)
            reefer_rate = mean(reefer_actual for _,reefer_actual in points)
        else:
            reefer_avg_pred = reefer_rate = None
        reefer_reliability.append({'bin':reefer_index,'bounds':[reefer_index/5,(reefer_index+1)/5],'n':len(points),
                            'predicted':reefer_avg_pred,'observed':reefer_rate,
                            'gap':abs(reefer_avg_pred-reefer_rate) if points else None})
    return reefer_reliability
def reefer_choose_operating_threshold(pairs,mapping,missed_cost=3.,false_cost=1.):
    if min(missed_cost,false_cost)<=0:
        raise ValueError('复核成本须为正')
    if not mapping.classification:
        return None
    labels = [(mapping.apply(reefer_score),reefer_point.target) for reefer_score,reefer_point in pairs if not reefer_point.censored and reefer_point.target is not None]
    if len({reefer_label for _,reefer_label in labels})<2:
        return None
    reefer_cases = []
    for reefer_level in (.15,.25,.35,.45,.55,.65,.75,.85):
        reefer_missed = sum(reefer_score<reefer_level and reefer_observed==1 for reefer_score,reefer_observed in labels)
        reefer_unnecessary = sum(reefer_score>=reefer_level and reefer_observed==0 for reefer_score,reefer_observed in labels)
        reefer_cases.append({'threshold':reefer_level,'missed':reefer_missed,'unnecessary':reefer_unnecessary,
                      'dispatch_loss':missed_cost*reefer_missed+false_cost*reefer_unnecessary})
    return {'minimum':min(reefer_cases,key=lambda reefer_item:(reefer_item['dispatch_loss'],reefer_item['missed'],reefer_item['threshold'])),'grid':reefer_cases}
