"""Partial correlations with controls (methodology.md §e) [D-075].

partial_corr(x, y | Z): residualise x and y on [1, Z] by OLS and correlate the
residuals; Fisher interval with n - 3 - k degrees of freedom (k = number of
controls). Controls for the H1 defence: dVIX (contemporaneous and t-1, local
only [D-027]) and dlog USD-broad. US-close controls are asynchronous with the
15:30 IST Nifty close; the t-1 version is the conservative timing.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from crn.stats._base import Estimate
from crn.stats.corr import fisher_ci, pearson


def residualise(v: np.ndarray, Z: np.ndarray) -> np.ndarray:
    """Residual of v on [1, Z] (least squares)."""
    A = np.column_stack([np.ones(len(v)), Z]) if Z.size else np.ones((len(v), 1))
    coef, *_ = np.linalg.lstsq(A, v, rcond=None)
    return v - A @ coef


def partial_corr(
    x: pd.Series, y: pd.Series, controls: pd.DataFrame, level: float = 0.95
) -> Estimate:
    """Partial correlation of x and y given ``controls`` (rows with NaN dropped)."""
    d = pd.concat([x.rename("__x"), y.rename("__y"), controls], axis=1).dropna()
    Z = d.drop(columns=["__x", "__y"]).to_numpy(dtype=float)
    k = Z.shape[1]
    rx = residualise(d["__x"].to_numpy(float), Z)
    ry = residualise(d["__y"].to_numpy(float), Z)
    r = pearson(rx, ry)
    lo, hi = fisher_ci(r, len(d), level, k=k)
    return Estimate(
        r, lo, hi, len(d), f"partial_pearson/fisher_z_k{k}", {"controls": list(controls.columns)}
    )
