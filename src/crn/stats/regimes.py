"""Point-in-time regimes, regime-conditional statistics and Forbes-Rigobon.

methodology.md §c.5 [D-056, D-057].

Every regime flag at t uses data dated <= t-1 (a shift of one row on the
common-session grid), so a flag is known before day t's returns are observed:

* oil trend:  sign of the trailing ``oil_trend_window``-row sum of r_brent_usd.
* rupee trend: sign of the trailing ``fx_trend_window``-row sum of r_usdinr
  (positive = rupee weakening).
* volatility: trailing ``vol_window``-row standard deviation of the equity
  return, "high" when above the expanding median of its own past values.
* shock type: trailing 60-session demand share >= 0.5 (from shocktype.py).

Forbes-Rigobon [R-014]: rho* = rho / sqrt(1 + delta (1 - rho^2)), with delta the
relative increase in the variance of the SOURCE variable from the low- to the
high-volatility regime. It assumes no omitted common shock and no feedback;
it is reported as a sensitivity, never as the corrected "true" correlation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd

from crn.stats._base import Estimate, as_float_array, percentile_ci
from crn.stats.bootstrap import pw_block_length, stationary_indices
from crn.stats.corr import fisher_ci, pearson


def trend_regime(r: pd.Series, window: int) -> pd.Series:
    """+1 / -1 / NaN: sign of the trailing ``window`` sum ending at t-1."""
    s = r.rolling(window, min_periods=window).sum().shift(1)
    return np.sign(s).where(s.notna() & (s != 0))


def realised_vol(r: pd.Series, window: int) -> pd.Series:
    """Trailing ``window``-row sample std ending at t (NOT shifted)."""
    return r.rolling(window, min_periods=window).std(ddof=1)


def vol_regime(r: pd.Series, window: int) -> pd.Series:
    """1.0 = high, 0.0 = low, NaN until defined; uses vol up to t-1 and its
    expanding median up to t-1 [D-056]."""
    v = realised_vol(r, window).shift(1)
    med = v.expanding(min_periods=1).median()
    out = (v > med).astype(float)
    return out.where(v.notna())


def regime_frame(
    df: pd.DataFrame,
    *,
    oil: str = "r_brent_usd",
    fx: str = "r_usdinr",
    equity: str = "r_n50_tri",
    oil_trend_window: int = 60,
    fx_trend_window: int = 60,
    vol_window: int = 20,
    demand_share: pd.Series | None = None,
) -> pd.DataFrame:
    """All point-in-time regime flags on ``df``'s rows (index preserved)."""
    out = pd.DataFrame(index=df.index)
    out["oil_trend"] = trend_regime(df[oil], oil_trend_window)
    out["fx_trend"] = trend_regime(df[fx], fx_trend_window)
    out["vol_high"] = vol_regime(df[equity], vol_window)
    if demand_share is not None:
        ds = demand_share.reindex(df.index).shift(1)
        out["demand_regime"] = (ds >= 0.5).astype(float).where(ds.notna())
    return out


def conditional_corr(x: pd.Series, y: pd.Series, mask: pd.Series, level: float = 0.95) -> Estimate:
    """Pearson within ``mask`` rows, Fisher interval."""
    d = pd.concat([x.rename("x"), y.rename("y"), mask.rename("m")], axis=1).dropna()
    d = d[d["m"].astype(bool)]
    r = pearson(d["x"].to_numpy(), d["y"].to_numpy())
    lo, hi = fisher_ci(r, len(d), level)
    return Estimate(r, lo, hi, len(d), "pearson/fisher_z/regime")


def forbes_rigobon(rho_high: float, var_high: float, var_low: float) -> float:
    """Volatility-adjusted correlation rho* for the high-volatility regime [R-014]."""
    delta = var_high / var_low - 1.0
    den = 1.0 + delta * (1.0 - rho_high * rho_high)
    return rho_high / math.sqrt(den) if den > 0 else float("nan")


@dataclass(frozen=True)
class RegimeDiff:
    stat: str
    in_a: float
    in_b: float
    diff: Estimate  # a - b with stationary-bootstrap percentile CI
    p_two_sided: float


def _stat(x: np.ndarray, y: np.ndarray, kind: str) -> float:
    if x.size < 5:
        return float("nan")
    if kind == "corr":
        return pearson(x, y)
    xc = x - x.mean()
    vx = float(xc @ xc)
    return float(xc @ (y - y.mean())) / vx if vx > 0 else float("nan")


def regime_difference(
    x: pd.Series,
    y: pd.Series,
    in_a: pd.Series,
    *,
    stat: Literal["corr", "beta"] = "corr",
    reps: int = 5000,
    seed: int = 0,
    level: float = 0.95,
    block: int | None = None,
) -> RegimeDiff:
    """Bootstrap test of stat(regime a) - stat(regime b) [D-057].

    ``in_a`` is boolean/0-1 (NaN rows dropped). Rows are resampled jointly by a
    stationary bootstrap of the whole sample; each row keeps its regime label,
    so the statistic in each regime is recomputed on the resampled rows. ``beta``
    is the OLS slope of y on x. Two-sided p = 2 min(P(d* <= 0), P(d* >= 0)).
    """
    d = pd.concat([x.rename("x"), y.rename("y"), in_a.rename("a")], axis=1).dropna()
    xv, yv, av = d["x"].to_numpy(), d["y"].to_numpy(), d["a"].to_numpy().astype(bool)
    sa, sb = _stat(xv[av], yv[av], stat), _stat(xv[~av], yv[~av], stat)
    point = sa - sb
    n = len(d)
    blk = block or pw_block_length(xv * yv)
    idx = stationary_indices(n, blk, reps, np.random.default_rng(seed))
    draws = np.empty(reps)
    for i in range(reps):
        j = idx[i]
        xa, ya, aa = xv[j], yv[j], av[j]
        draws[i] = _stat(xa[aa], ya[aa], stat) - _stat(xa[~aa], ya[~aa], stat)
    lo, hi = percentile_ci(draws, level)
    fin = draws[np.isfinite(draws)]
    p = float(min(1.0, 2 * min(np.mean(fin <= 0), np.mean(fin >= 0)))) if fin.size else math.nan
    return RegimeDiff(
        stat=stat,
        in_a=sa,
        in_b=sb,
        diff=Estimate(
            point,
            lo,
            hi,
            n,
            f"{stat}_diff/stationary_bootstrap",
            {
                "reps": reps,
                "block": int(blk),
                "seed": seed,
                "n_a": int(av.sum()),
                "n_b": int((~av).sum()),
            },
        ),
        p_two_sided=p,
    )


def as_mask(values: object) -> pd.Series:
    """Helper: coerce a 0/1/NaN array or Series to a float mask Series."""
    if isinstance(values, pd.Series):
        return values.astype(float)
    return pd.Series(as_float_array(values))
