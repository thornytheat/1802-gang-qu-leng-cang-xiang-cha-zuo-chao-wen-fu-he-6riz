import math
import numpy as np
from .contracts import reefer_Calibration


def reefer_stable_probability(logits):
    return np.exp(-np.logaddexp(0.0, -np.asarray(logits, dtype=float)))


def reefer_observed_pairs(pairs):
    return [(forecast, row.target) for forecast, row in pairs if row.target is not None and not row.censored]


def reefer_residual_radius(residuals):
    residuals = sorted(float(abs(reefer_error)) for reefer_error in residuals)
    if not residuals:
        return 0.0
    reefer_rank = min(len(residuals), math.ceil((len(residuals) + 1) * .80))
    return residuals[reefer_rank - 1]


def reefer_calibrate(pairs, classification):
    reefer_known = reefer_observed_pairs(pairs)
    if not reefer_known:
        return reefer_Calibration(0., 1., 1. if classification else 0., 0, 'NO_LABELS', classification)
    reefer_estimated, reefer_measured = np.asarray(reefer_known, dtype=float).T
    if classification and len(set(reefer_measured)) < 2:
        return reefer_Calibration(0., 1., reefer_residual_radius(reefer_estimated-reefer_measured), len(reefer_known), 'SINGLE_CLASS', classification)
    if len(reefer_known) < 8:
        return reefer_Calibration(0., 1., reefer_residual_radius(reefer_estimated-reefer_measured), len(reefer_known), 'LOW_SUPPORT', classification)
    if classification:
        reefer_limited = np.clip(reefer_estimated, 1e-6, 1.-1e-6)
        logits = np.log(reefer_limited / (1-reefer_limited))
        reefer_alternatives = []
        for reefer_temp in (.70, .85, 1., 1.15, 1.4, 1.8):
            reefer_probabilities = reefer_stable_probability(logits / reefer_temp)
            reefer_alternatives.append((float(np.mean((reefer_probabilities-reefer_measured)**2)), abs(reefer_temp-1.), reefer_temp))
        reefer_temperature = min(reefer_alternatives)[2]
        reefer_shaped = reefer_stable_probability(logits / reefer_temperature)
        reefer_spread = float(np.var(reefer_shaped))
        reefer_slope = float(np.clip(np.mean((reefer_shaped-reefer_shaped.mean()) * (reefer_measured-reefer_measured.mean())) / (reefer_spread+.022), .50, 1.35))
        reefer_bias = float((reefer_measured.mean() - reefer_slope * reefer_shaped.mean())*.65)
        # Keep the exported calibrator affine in raw probability and compare on the calibrator window.
        reefer_candidate = np.clip(reefer_bias+reefer_slope*reefer_estimated, 0., 1.)
        if np.mean((reefer_candidate-reefer_measured)**2) >= np.mean((reefer_estimated-reefer_measured)**2):
            reefer_bias, reefer_slope, reefer_candidate = 0., 1., reefer_estimated
        return reefer_Calibration(reefer_bias, reefer_slope, reefer_residual_radius(reefer_candidate-reefer_measured), len(reefer_known), 'AFFINE_VALIDATED', True)
    reefer_bias = float(np.median(reefer_measured-reefer_estimated))
    return reefer_Calibration(reefer_bias, 1., reefer_residual_radius(reefer_measured-reefer_estimated-reefer_bias), len(reefer_known), 'RESIDUAL_VALIDATED', False)
