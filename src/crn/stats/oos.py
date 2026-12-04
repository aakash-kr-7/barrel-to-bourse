"""Expanding-window one-step out-of-sample R² (methodology.md §d) [D-078].

At the first row of each calendar month the spec is re-estimated by OLS on
every earlier row (expanding window, at least ``min_train`` rows); the fitted
coefficients predict every row of that month from the same-row regressors.
The benchmark predicts the expanding mean of y. OOS R² = 1 - SSE_model / SSE_mean
over all predicted rows. This measures the stability of contemporaneous betas,
not forecasting skill (the regressors are same-day returns).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from crn.stats._base import Estimate


def oos_r2_expanding(y: pd.Series, X: pd.DataFrame, *, min_train: int = 252) -> Estimate:
    """Expanding-window, monthly re-estimated OOS R² of y on X (DatetimeIndex required)."""
    d = pd.concat([y.rename("__y"), X], axis=1).dropna()
    if not isinstance(d.index, pd.DatetimeIndex):
        raise TypeError("oos_r2_expanding needs a DatetimeIndex")
    names = list(X.columns)
    months = d.index.to_period("M")
    yv = d["__y"].to_numpy(float)
    Xv = np.column_stack([np.ones(len(d)), d[names].to_numpy(float)])
    pred = np.full(len(d), np.nan)
    bench = np.full(len(d), np.nan)
    for m in months.unique():
        pos = np.flatnonzero(months == m)
        start = int(pos[0])
        if start < min_train:
            continue
        coef, *_ = np.linalg.lstsq(Xv[:start], yv[:start], rcond=None)
        pred[pos] = Xv[pos] @ coef
        bench[pos] = yv[:start].mean()
    ok = np.isfinite(pred)
    sse_m = float(np.sum((yv[ok] - pred[ok]) ** 2))
    sse_b = float(np.sum((yv[ok] - bench[ok]) ** 2))
    r2 = 1.0 - sse_m / sse_b if sse_b > 0 else float("nan")
    return Estimate(
        r2,
        float("nan"),
        float("nan"),
        int(ok.sum()),
        "oos_r2/expanding_monthly",
        {"min_train": min_train, "sse_model": sse_m, "sse_mean": sse_b},
    )
