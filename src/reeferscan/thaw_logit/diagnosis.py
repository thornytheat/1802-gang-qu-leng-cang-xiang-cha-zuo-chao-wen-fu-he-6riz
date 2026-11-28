from statistics import mean, median
from .service import reefer_paired


def reefer_error_band(model, rows):
    reefer_guesses = reefer_paired(model,rows)
    reefer_errors = sorted(abs(prediction-reefer_record.target) for prediction,reefer_record in reefer_guesses if reefer_record.target is not None and not reefer_record.censored)
    if not reefer_errors:
        return {'count':0,'mean':None,'median':None,'maximum':None}
    return {'count':len(reefer_errors),'mean':mean(reefer_errors),'median':median(reefer_errors),'maximum':reefer_errors[-1]}


def reefer_stable_slice(model, rows):
    reefer_bulk = reefer_paired(model,rows)
    reefer_worst = max((abs(prediction-model.predict(reefer_item.number)) for prediction,reefer_item in reefer_bulk),default=0.)
    return {'samples':len(reefer_bulk),'singleton_delta':reefer_worst,'passed':reefer_worst<=1e-8}
