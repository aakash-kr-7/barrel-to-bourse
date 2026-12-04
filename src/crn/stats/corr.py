"""Correlations with confidence intervals (methodology.md §c.1) [D-052].

* Pearson and Spearman point estimates on pairwise-complete observations.
* Fisher-z interval: tanh(atanh(r) +/- z * se), se = 1/sqrt(n - 3 - k) where k
  is the number of partialled-out controls (0 here) [R-014 context, D-052].
* Stationary-bootstrap percentile interval using arch's ``StationaryBootstrap``
  with the Politis-White block length of the demeaned cross-product [R-045, R-046].
* Winsorised Pearson (1%/99% by default) as a robustness variant [D-071].
"""

from __future__ import annotations

import math
from typing import Literal

import numpy as np
from arch.bootstrap import StationaryBootstrap
from scipy import stats as sps

from crn.stats._base import Estimate, pairwise_complete, percentile_ci
from crn.stats.bootstrap import pw_block_length

Method = Literal["pearson", "spearman", "winsorized"]


def pearson(x: np.ndarray, y: np.ndarray) -> float:
    """Pearson correlation of two equal-length finite arrays (NaN if degenerate)."""
    if x.size < 3:
        return float("nan")
    xc, yc = x - x.mean(), y - y.mean()
    den = math.sqrt(float(xc @ xc) * float(yc @ yc))
    return float(xc @ yc) / den if den > 0 else float("nan")


def spearman(x: np.ndarray, y: np.ndarray) -> float:
    """Spearman rank correlation (average ranks for ties)."""
    if x.size < 3:
        return float("nan")
    return pearson(sps.rankdata(x), sps.rankdata(y))


def winsorize(x: np.ndarray, lo: float = 0.01, hi: float = 0.99) -> np.ndarray:
    """Clip at the empirical ``lo``/``hi`` quantiles (robustness only, never data)."""
    ql, qh = np.quantile(x, [lo, hi])
    return np.clip(x, ql, qh)


def _point(x: np.ndarray, y: np.ndarray, method: Method, winsor: tuple[float, float]) -> float:
    if method == "pearson":
        return pearson(x, y)
    if method == "spearman":
        return spearman(x, y)
    if method == "winsorized":
        return pearson(winsorize(x, *winsor), winsorize(y, *winsor))
    raise ValueError(f"unknown method {method!r}")


def fisher_ci(r: float, n: int, level: float = 0.95, k: int = 0) -> tuple[float, float]:
    """Fisher-z interval for a (partial) correlation with ``k`` controls."""
    dof = n - 3 - k
    if not math.isfinite(r) or dof <= 0 or abs(r) >= 1:
        return float("nan"), float("nan")
    z = math.atanh(r)
    half = float(sps.norm.ppf(0.5 + level / 2.0)) / math.sqrt(dof)
    return math.tanh(z - half), math.tanh(z + half)


def corr_ci(
    x: object,
    y: object,
    *,
    method: Method = "pearson",
    ci: Literal["fisher", "bootstrap"] = "fisher",
    level: float = 0.95,
    reps: int = 5000,
    seed: int = 0,
    block: int | None = None,
    winsor: tuple[float, float] = (0.01, 0.99),
) -> Estimate:
    """Correlation of x and y with a Fisher-z or stationary-bootstrap interval.

    methodology.md §c.1 [D-052]. Bootstrap: arch ``StationaryBootstrap`` with
    ``block`` (default Politis-White on the demeaned cross-product, at least 1),
    ``reps`` resamples seeded by ``seed``; percentile interval. Rows with a NaN
    in either input are dropped first. Spearman/winsorised Fisher intervals use
    the Pearson formula as an approximation (labelled in ``method``).
    """
    a, b = pairwise_complete(x, y)
    n = int(a.size)
    r = _point(a, b, method, winsor)
    if ci == "fisher":
        lo, hi = fisher_ci(r, n, level)
        return Estimate(r, lo, hi, n, f"{method}/fisher_z", {"level": level})
    if ci != "bootstrap":
        raise ValueError(f"unknown ci {ci!r}")
    if n < 10:
        return Estimate(r, float("nan"), float("nan"), n, f"{method}/stationary_bootstrap")
    if block is None:
        za = (a - a.mean()) / (a.std() or 1.0)
        zb = (b - b.mean()) / (b.std() or 1.0)
        block = pw_block_length(za * zb)
    bs = StationaryBootstrap(int(block), a, b, seed=np.random.default_rng(seed))
    draws = np.fromiter(
        (_point(pos[0], pos[1], method, winsor) for pos, _ in bs.bootstrap(reps)),
        dtype=float,
        count=reps,
    )
    lo, hi = percentile_ci(draws, level)
    return Estimate(
        r,
        lo,
        hi,
        n,
        f"{method}/stationary_bootstrap",
        {"level": level, "reps": reps, "block": int(block), "seed": seed},
    )


def corr_matrix(
    data: dict[str, np.ndarray], *, method: Method = "pearson", level: float = 0.95
) -> dict[tuple[str, str], Estimate]:
    """Fisher-interval correlations for every unordered pair of named columns."""
    keys = list(data)
    out: dict[tuple[str, str], Estimate] = {}
    for i, ki in enumerate(keys):
        for kj in keys[i + 1 :]:
            out[(ki, kj)] = corr_ci(data[ki], data[kj], method=method, ci="fisher", level=level)
    return out
