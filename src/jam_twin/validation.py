"""Data validation (FR-1.5): physical range, rate of change, robust outlier detection."""
import numpy as np


def validate(x, lo, hi, max_rate, z_max=5.0):
    """Boolean mask of valid samples for a 1-D signal (True = valid). `max_rate` is the largest plausible change per sample."""
    x = np.asarray(x, float)
    ok = (x >= lo) & (x <= hi) & np.isfinite(x)
    rate = np.abs(np.diff(x, prepend=x[0]))
    ok &= rate <= max_rate
    med = np.nanmedian(x[ok]) if ok.any() else 0.0
    mad = np.nanmedian(np.abs(x[ok] - med)) * 1.4826 if ok.any() else 1.0
    ok &= np.abs(x - med) <= z_max * max(mad, 1e-9)
    return ok
