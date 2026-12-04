"""Lead-lag cross-correlations with a family-wise max-statistic null band.

methodology.md §c.3 [D-012, D-013, D-054].

rho(k) = corr(x_t, y_{t+k}) on the overlapping rows of the common-session grid,
for k = -K..K (K = 20). Positive k: x leads y.

Null band: each series is resampled with its OWN independent stationary
bootstrap (Politis-White block length per series) [R-045, R-046]. Independent
resampling breaks every cross-dependence while keeping each series'
autocorrelation, which is what drives spurious cross-correlation. For every
resample the full rho*(k) profile is computed; the band is the ``level``
quantile of M* = max_k |rho*(k)| [R-049]. Any |rho(k)| above it is significant
with family-wise error ``1 - level`` across all 2K + 1 lags. A pointwise
percentile band per lag is also returned for display only.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from crn.stats._base import pairwise_complete
from crn.stats.bootstrap import pw_block_length, stationary_indices


def _lagged_corr_rows(X: np.ndarray, Y: np.ndarray, k: int) -> np.ndarray:
    """Row-wise Pearson corr of X[:, t] and Y[:, t+k] (X, Y are reps x n)."""
    n = X.shape[1]
    if k >= 0:
        a, b = X[:, : n - k], Y[:, k:]
    else:
        a, b = X[:, -k:], Y[:, : n + k]
    a = a - a.mean(axis=1, keepdims=True)
    b = b - b.mean(axis=1, keepdims=True)
    num = np.einsum("ij,ij->i", a, b)
    den = np.sqrt(np.einsum("ij,ij->i", a, a) * np.einsum("ij,ij->i", b, b))
    with np.errstate(invalid="ignore", divide="ignore"):
        return num / den


def cross_corr(x: object, y: object, max_lag: int = 20) -> pd.Series:
    """rho(k) = corr(x_t, y_{t+k}) for k in -max_lag..max_lag (NaN rows dropped first)."""
    a, b = pairwise_complete(x, y)
    lags = np.arange(-max_lag, max_lag + 1)
    vals = [float(_lagged_corr_rows(a[None, :], b[None, :], int(k))[0]) for k in lags]
    return pd.Series(vals, index=pd.Index(lags, name="lag"), name="rho")


@dataclass(frozen=True)
class LeadLagResult:
    rho: pd.Series  # indexed by lag
    pointwise_lo: pd.Series
    pointwise_hi: pd.Series
    max_band: float  # family-wise band on |rho|
    n: int
    reps: int
    block_x: int
    block_y: int
    level: float

    @property
    def significant(self) -> pd.Series:
        """Lags whose |rho| exceeds the max-statistic band."""
        return self.rho.abs() > self.max_band


def leadlag_band(
    x: object,
    y: object,
    *,
    max_lag: int = 20,
    reps: int = 5000,
    seed: int = 0,
    level: float = 0.95,
    chunk: int = 250,
    block_x: int | None = None,
    block_y: int | None = None,
) -> LeadLagResult:
    """Observed lead-lag profile and its max-|rho| null band [D-054].

    Bootstrap work is done in chunks of ``chunk`` resamples to bound memory.
    """
    a, b = pairwise_complete(x, y)
    n = int(a.size)
    rho = cross_corr(a, b, max_lag)
    bx = block_x or pw_block_length(a)
    by = block_y or pw_block_length(b)
    rng = np.random.default_rng(seed)
    lags = list(range(-max_lag, max_lag + 1))
    profiles = np.empty((reps, len(lags)))
    done = 0
    while done < reps:
        m = min(chunk, reps - done)
        X = a[stationary_indices(n, bx, m, rng)]
        Y = b[stationary_indices(n, by, m, rng)]
        for j, k in enumerate(lags):
            profiles[done : done + m, j] = _lagged_corr_rows(X, Y, k)
        done += m
    alpha = 1.0 - level
    m_star = np.nanmax(np.abs(profiles), axis=1)
    band = float(np.quantile(m_star, level))
    idx = pd.Index(lags, name="lag")
    lo = pd.Series(np.nanquantile(profiles, alpha / 2, axis=0), index=idx)
    hi = pd.Series(np.nanquantile(profiles, 1 - alpha / 2, axis=0), index=idx)
    return LeadLagResult(rho, lo, hi, band, n, reps, int(bx), int(by), level)
