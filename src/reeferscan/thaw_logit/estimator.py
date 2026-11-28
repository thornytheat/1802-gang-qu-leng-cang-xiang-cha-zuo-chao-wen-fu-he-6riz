import numpy as np


def reefer_logistic(logit):
    return np.exp(-np.logaddexp(0.,-logit))


def train(x,y,censored):
    reefer_center = x.mean(axis=0)
    reefer_width = np.maximum(x.std(axis=0),.05)
    reefer_design = np.column_stack((np.ones(len(x)),(x-reefer_center)/reefer_width))
    reefer_coefficients = np.zeros(reefer_design.shape[1])
    reefer_regularization = np.diag([0]+[.8]*x.shape[1])
    for _ in range(35):
        reefer_probability = reefer_logistic(reefer_design@reefer_coefficients)
        reefer_curvature = np.maximum(reefer_probability*(1-reefer_probability),1e-8)
        reefer_slope = reefer_design.T@(reefer_probability-y)+reefer_regularization@reefer_coefficients
        reefer_hessian = (reefer_design.T*reefer_curvature)@reefer_design+reefer_regularization+np.eye(reefer_design.shape[1])*1e-8
        reefer_change = np.linalg.solve(reefer_hessian,reefer_slope)
        reefer_coefficients -= np.clip(reefer_change,-2.,2.)
        if np.max(np.abs(reefer_change)) < 1e-6:
            break
    def predict(matrix):
        return reefer_logistic(reefer_coefficients[0]+(matrix-reefer_center)/reefer_width@reefer_coefficients[1:])
    return predict, {'log_odds_weights':reefer_coefficients.tolist(), 'stabilized_curvature':True}
