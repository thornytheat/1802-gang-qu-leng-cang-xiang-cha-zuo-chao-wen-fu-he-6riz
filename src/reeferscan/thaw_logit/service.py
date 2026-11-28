from hashlib import sha256
from math import isfinite
import numpy as np
from .contracts import reefer_Fitted
from .estimator import train
from ..profile import reefer_ALGORITHM,reefer_CLASSIFICATION
from ..cabinet_features.service import reefer_as_matrix, reefer_FEATURE_NAMES


def reefer_fit(signals):
    reefer_pool = tuple(signals)
    if len({row.reference for row in reefer_pool})!=len(reefer_pool):
        raise ValueError('训练存在重复单据')
    reefer_matured = [r for r in reefer_pool if r.target is not None and (reefer_ALGORITHM=='survival' or not r.censored)]
    if len(reefer_matured)<12:
        raise ValueError('训练至少需要 12 条已成熟单据')
    x = reefer_as_matrix(reefer_matured)
    y = np.asarray([row.target for row in reefer_matured],dtype=float)
    if not np.isfinite(y).all() or (y<0).any():
        raise ValueError('训练标签非法')
    if reefer_CLASSIFICATION and not set(y).issubset({0.,1.}):
        raise ValueError('分类标签必须为 0 或 1')
    censored = np.asarray([row.censored for row in reefer_matured],dtype=bool)
    if reefer_CLASSIFICATION and len(set(y))==1:
        reefer_rate = float((y.sum()+1)/(len(y)+2))
        reefer_callback = lambda matrix: np.full(len(matrix),reefer_rate)
        reefer_parameters = {'fallback':'SINGLE_CLASS_TRAINING','prior':reefer_rate}
    else:
        reefer_callback,reefer_parameters = train(x,y,censored)
    reefer_signature = sha256(np.asarray(np.column_stack((x,y,censored)),dtype='<f8').tobytes()).hexdigest()
    return reefer_Fitted(reefer_ALGORITHM,reefer_callback,{**reefer_parameters,'fit_sha256':reefer_signature},len(reefer_FEATURE_NAMES),reefer_CLASSIFICATION,len(x))


def reefer_paired(model, records):
    rows = tuple(records)
    if not rows:
        return ()
    reefer_forecasts = model.batch(reefer_as_matrix(rows))
    return tuple((float(reefer_estimate),row) for reefer_estimate,row in zip(reefer_forecasts,rows,strict=True))


def reefer_local_sensitivity(model, row, delta=.04):
    if not isfinite(delta) or delta<=0:
        raise ValueError('扰动尺度必须为正数')
    reefer_origin = row.vector()
    reefer_patterns = np.repeat(reefer_origin[None,:],len(reefer_origin),axis=0)
    reefer_locations = np.arange(len(reefer_origin))
    reefer_patterns[reefer_locations,reefer_locations]+=delta
    prediction = model.predict(reefer_origin)
    reefer_change = model.batch(reefer_patterns)-prediction
    return [{'feature':name,'difference':round(float(reefer_effect),8),'change':delta}
            for name,reefer_effect in zip(reefer_FEATURE_NAMES,reefer_change,strict=True)]


def reefer_measurement_uncertainty(model, measurements):
    from .contracts import reefer_Fitted
    reefer_variants = tuple(measurements)
    if not reefer_variants:
        return []
    reefer_alternatives = []
    for reefer_probe in reefer_variants:
        reefer_alternatives += [reefer_probe['lower_input'],reefer_probe['upper_input']]
    forecast = model.batch(reefer_alternatives)
    reefer_summary = []
    for reefer_position,reefer_probe in enumerate(reefer_variants):
        low,high = forecast[2*reefer_position:2*reefer_position+2]
        reefer_center = {key:reefer_probe[key] for key in ('field','label','original','low','high','affected','span_movement')}
        reefer_center.update({'forecast_at_low':float(low),'forecast_at_high':float(high),
                       'marginal_difference':float(high-low),'monotonic_here':bool(high>=low)})
        reefer_summary.append(reefer_center)
    return reefer_summary


def reefer_grouped_fit_effects(model, samples):
    from collections import defaultdict
    reefer_observations = reefer_paired(model,[reefer_item for reefer_item in samples if not reefer_item.censored and reefer_item.target is not None])
    reefer_lanes = defaultdict(list)
    for reefer_projection,reefer_point in reefer_observations:
        reefer_lanes[reefer_point.area].append((reefer_projection,reefer_point.target))
    reefer_evidence = []
    for reefer_district,pairs in sorted(reefer_lanes.items()):
        reefer_predictions, reefer_actual = np.asarray(pairs).T
        reefer_evidence.append({'district':reefer_district,'votes':len(pairs),'residual_mean':float(np.mean(reefer_actual-reefer_predictions)),
                         'prediction_min':float(reefer_predictions.min()),'prediction_max':float(reefer_predictions.max()),
                         'overestimate_count':int(np.count_nonzero(reefer_predictions>reefer_actual)),
                         'underestimate_count':int(np.count_nonzero(reefer_predictions<reefer_actual))})
    return reefer_evidence
def reefer_attribution_breakdown(model,signal):
    reefer_measures = sorted(reefer_local_sensitivity(model,signal),key=lambda reefer_item:(-abs(reefer_item['difference']),reefer_item['feature']))
    reefer_total = sum(abs(reefer_item['difference']) for reefer_item in reefer_measures)
    return [{**reefer_score,'share':abs(reefer_score['difference'])/reefer_total if reefer_total else 0.} for reefer_score in reefer_measures]


def reefer_scored_revisions(model,records):
    reefer_features = tuple(records)
    return [{'reference':row.reference,'area':row.area,'estimate':reefer_score,
             'mature':row.target is not None,'censored':row.censored} for reefer_score,row in reefer_paired(model,reefer_features)]

def reefer_low_high_accounts(model, data):
    reefer_result = list(reefer_paired(model,data))
    if not reefer_result:
        return {'smallest':None,'largest':None,'n':0}
    reefer_sorted_results = sorted(reefer_result,key=lambda reefer_item:(reefer_item[0],reefer_item[1].reference))
    reefer_edges = reefer_sorted_results[0], reefer_sorted_results[-1]
    return {'smallest':{'forecast':reefer_edges[0][0],'ref':reefer_edges[0][1].reference},
            'largest':{'forecast':reefer_edges[1][0],'ref':reefer_edges[1][1].reference},'n':len(reefer_result)}
