"""Nifty 500 minus Nifty 50 paired spread (Q4, H5) (methodology.md §f) [D-077].

The spread s_t = r500_t - r50_t is regressed on the two factors with HAC
errors. By linearity of OLS on identical rows, beta(s) = beta500 - beta50. The
interval on beta500 - beta50 resamples DATES jointly (stationary bootstrap of
rows), so the two indices always share the same resampled days.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from crn.stats._base import Estimate, percentile_ci
from crn.stats.bootstrap import pw_block_length, stationary_indices
from crn.stats.regress import RegResult, ols_hac


@dataclass(frozen=True)
class SpreadResult:
    hac: RegResult  # spread on factors
    diff: dict[str, Estimate]  # per factor: beta500 - beta50 with joint-date bootstrap CI


def _ols_beta(Xc: np.ndarray, y: np.ndarray) -> np.ndarray:
    coef, *_ = np.linalg.lstsq(Xc, y, rcond=None)
    return coef[1:]


def spread_regression(
    r500: pd.Series,
    r50: pd.Series,
    factors: pd.DataFrame,
    *,
    reps: int = 5000,
    seed: int = 0,
    level: float = 0.95,
    lags: int | None = None,
) -> SpreadResult:
    """HAC regression of r500 - r50 on ``factors`` plus joint-date bootstrap of beta500 - beta50."""
    d = pd.concat([r500.rename("__a"), r50.rename("__b"), factors], axis=1).dropna()
    names = list(factors.columns)
    spread = (d["__a"] - d["__b"]).rename("spread")
    hac = ols_hac(spread, d[names], lags=lags)
    Xc = np.column_stack([np.ones(len(d)), d[names].to_numpy(float)])
    ya, yb = d["__a"].to_numpy(float), d["__b"].to_numpy(float)
    point = _ols_beta(Xc, ya) - _ols_beta(Xc, yb)
    blk = pw_block_length(ya - yb, *[d[c].to_numpy(float) for c in names])
    idx = stationary_indices(len(d), blk, reps, np.random.default_rng(seed))
    draws = np.empty((reps, len(names)))
    for i in range(reps):
        j = idx[i]
        draws[i] = _ols_beta(Xc[j], ya[j]) - _ols_beta(Xc[j], yb[j])
    out: dict[str, Estimate] = {}
    for c_i, c in enumerate(names):
        lo, hi = percentile_ci(draws[:, c_i], level)
        out[c] = Estimate(
            float(point[c_i]),
            lo,
            hi,
            len(d),
            "beta_diff/joint_date_stationary_bootstrap",
            {"reps": reps, "block": int(blk), "seed": seed},
        )
    return SpreadResult(hac=hac, diff=out)
