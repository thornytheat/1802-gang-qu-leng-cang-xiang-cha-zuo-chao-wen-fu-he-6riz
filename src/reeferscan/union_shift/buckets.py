import numpy as np
from .contracts import reefer_FeatureShift


def reefer_hist_counts(values, cuts):
    reefer_assignments = np.searchsorted(cuts, values, side='right')
    return np.bincount(reefer_assignments, minlength=len(cuts)+1)


def reefer_fit_breaks(values):
    if not len(values):
        raise ValueError('漂移参考窗为空')
    source = np.asarray(values, dtype=float)
    raw = np.quantile(source, [.10,.25,.5,.75,.90])
    if np.ptp(source)<1e-9:
        reefer_center = float(source[0])
        return (reefer_center-max(1e-8, abs(reefer_center)*1e-7), reefer_center+max(1e-8, abs(reefer_center)*1e-7))
    return tuple(float(reefer_bound) for reefer_bound in np.unique(raw) if source.min() < reefer_bound < source.max())


def reefer_stabilized_distribution(counts):
    reefer_padded = np.asarray(counts, dtype=float) + .5
    return reefer_padded / reefer_padded.sum()


def reefer_psi(reference_counts, live_counts):
    if not sum(live_counts):
        return 0.0
    reefer_ref = reefer_stabilized_distribution(reference_counts)
    reefer_new = reefer_stabilized_distribution(live_counts)
    return float(np.sum((reefer_new-reefer_ref)*np.log(reefer_new/reefer_ref)))


def reefer_column_shift(name, train, live):
    cuts = reefer_fit_breaks(train)
    reefer_old = reefer_hist_counts(train, cuts)
    reefer_new = reefer_hist_counts(live, cuts)
    return reefer_FeatureShift(name, reefer_psi(reefer_old,reefer_new), len(train), len(live),
                        tuple(int(v) for v in reefer_old), tuple(int(v) for v in reefer_new), cuts)
