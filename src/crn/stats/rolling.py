"""Rolling correlations, Fisher bands and the point-in-time anomaly detector.

methodology.md §c.4 [D-055].

Anomaly score at t (window W = 60 sessions):
    z_t   = atanh(rho_W(t))  (rho_W uses rows t-W+1..t)
    ref_t = { z_s : s <= t - W }   (windows that share no row with t's window)
    score = (z_t - mean(ref_t)) / sd(ref_t), defined once |ref_t| >= min_ref.
A flag is |score| > c. c is calibrated on the development sample by simulation
under a stationary null (joint stationary bootstrap of the pair, which keeps
the average dependence and autocorrelation but has no break), so that the
per-session false-alarm rate is ``target_rate``. Because overlapping windows
make z_t highly autocorrelated and ref_t's moments are estimated, c is larger
than the normal quantile; the simulation measures exactly that.
Nothing at t uses data after t (tested by perturbation).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy import stats as sps

from crn.stats._base import as_float_array
from crn.stats.bootstrap import pw_block_length, stationary_indices


def rolling_corr(x: pd.Series, y: pd.Series, window: int) -> pd.Series:
    """Rolling Pearson over ``window`` complete rows (NaN until the window is full)."""
    df = pd.concat([x.rename("x"), y.rename("y")], axis=1)
    return df["x"].rolling(window, min_periods=window).corr(df["y"])


def fisher_band(r: pd.Series, n: int, level: float = 0.95) -> pd.DataFrame:
    """Pointwise Fisher-z band for each rolling value computed from ``n`` rows."""
    half = float(sps.norm.ppf(0.5 + level / 2.0)) / math.sqrt(max(n - 3, 1))
    z = np.arctanh(r.clip(-0.999999, 0.999999))
    return pd.DataFrame({"rho": r, "lo": np.tanh(z - half), "hi": np.tanh(z + half)})


def _scores_from_z(z: np.ndarray, window: int, min_ref: int) -> np.ndarray:
    """Expanding mean/sd of z[: t-window+1] (positions s <= t - window)."""
    n = z.size
    out = np.full(n, np.nan)
    valid = np.isfinite(z)
    zz = np.where(valid, z, 0.0)
    c1 = np.concatenate([[0.0], np.cumsum(zz)])
    c2 = np.concatenate([[0.0], np.cumsum(zz * zz)])
    cn = np.concatenate([[0], np.cumsum(valid)])
    for t in range(n):
        end = t - window + 1  # exclusive end: positions 0..t-window
        if end <= 0 or not valid[t]:
            continue
        k = cn[end]
        if k < max(min_ref, 2):
            continue
        mean = c1[end] / k
        var = (c2[end] - k * mean * mean) / (k - 1)
        if var > 0:
            out[t] = (z[t] - mean) / math.sqrt(var)
    return out


def anomaly_scores(roll: pd.Series, window: int, min_ref: int = 250) -> pd.Series:
    """Point-in-time anomaly score of a rolling-correlation series [D-055]."""
    z = np.arctanh(as_float_array(roll).clip(-0.999999, 0.999999))
    z[~np.isfinite(as_float_array(roll))] = np.nan
    return pd.Series(_scores_from_z(z, window, min_ref), index=roll.index, name="score")


def anomaly_flags(scores: pd.Series, threshold: float) -> pd.Series:
    """True where |score| exceeds the calibrated threshold (NaN scores -> False)."""
    return scores.abs() > threshold


def _roll_corr_np(a: np.ndarray, b: np.ndarray, w: int) -> np.ndarray:
    n = a.size
    out = np.full(n, np.nan)
    if n < w:
        return out
    ca, cb = np.cumsum(np.r_[0.0, a]), np.cumsum(np.r_[0.0, b])
    caa, cbb = np.cumsum(np.r_[0.0, a * a]), np.cumsum(np.r_[0.0, b * b])
    cab = np.cumsum(np.r_[0.0, a * b])
    sa, sb = ca[w:] - ca[:-w], cb[w:] - cb[:-w]
    saa, sbb, sab = caa[w:] - caa[:-w], cbb[w:] - cbb[:-w], cab[w:] - cab[:-w]
    cov = sab - sa * sb / w
    va, vb = saa - sa * sa / w, sbb - sb * sb / w
    with np.errstate(invalid="ignore", divide="ignore"):
        out[w - 1 :] = cov / np.sqrt(va * vb)
    return out


@dataclass(frozen=True)
class AnomalyCalibration:
    threshold: float
    target_rate: float
    achieved_rate: float
    sims: int
    block: int
    n: int
    window: int
    min_ref: int


def calibrate_threshold(
    x: object,
    y: object,
    *,
    window: int = 60,
    min_ref: int = 250,
    target_rate: float = 0.01,
    sims: int = 200,
    seed: int = 0,
) -> AnomalyCalibration:
    """Calibrate c so the null per-session false-alarm rate equals ``target_rate``.

    Null: joint stationary bootstrap of the (x, y) rows (same indices for both;
    Politis-White block length of the cross-product), which preserves the
    average dependence and each series' autocorrelation but contains no break.
    c = (1 - target_rate) quantile of the pooled |score| over all simulated
    sessions with a defined score [D-055].
    """
    a, b = as_float_array(x), as_float_array(y)
    keep = np.isfinite(a) & np.isfinite(b)
    a, b = a[keep], b[keep]
    n = a.size
    za, zb = (a - a.mean()) / a.std(), (b - b.mean()) / b.std()
    block = pw_block_length(za * zb)
    rng = np.random.default_rng(seed)
    idx = stationary_indices(n, block, sims, rng)
    pooled: list[np.ndarray] = []
    for i in range(sims):
        r = _roll_corr_np(a[idx[i]], b[idx[i]], window)
        z = np.arctanh(np.clip(r, -0.999999, 0.999999))
        z[~np.isfinite(r)] = np.nan
        s = _scores_from_z(z, window, min_ref)
        pooled.append(np.abs(s[np.isfinite(s)]))
    allv = np.concatenate(pooled)
    c = float(np.quantile(allv, 1.0 - target_rate))
    return AnomalyCalibration(
        threshold=c,
        target_rate=target_rate,
        achieved_rate=float(np.mean(allv > c)),
        sims=sims,
        block=int(block),
        n=int(n),
        window=window,
        min_ref=min_ref,
    )
