"""Resampling helpers: Politis-White block length and stationary-bootstrap indices.

methodology.md §c.1 [D-013, D-052]. The stationary bootstrap (Politis and
Romano 1994, [R-045]) draws blocks of geometric length with mean ``block``;
the Politis-White (2004) rule [R-046] chooses ``block`` automatically.
``corr.py`` uses arch's ``StationaryBootstrap`` directly; the vectorised
:func:`stationary_indices` serves the heavier resampling loops (lead-lag bands,
decision-layer metrics) and is tested against the geometric mean block length.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import numpy as np
from arch.bootstrap import optimal_block_length

from crn.stats._base import as_float_array, percentile_ci


def pw_block_length(*series: np.ndarray, minimum: int = 1, maximum: int | None = None) -> int:
    """Politis-White stationary block length: the max over the given series, ceiled.

    Each series is demeaned and NaNs are dropped. Returns at least ``minimum``
    and at most ``maximum`` (default: n // 4) [D-052].
    """
    lengths: list[float] = []
    n_min = None
    for s in series:
        a = as_float_array(s)
        a = a[np.isfinite(a)]
        if a.size < 8:
            continue
        n_min = a.size if n_min is None else min(n_min, a.size)
        b = float(optimal_block_length(a - a.mean())["stationary"].iloc[0])
        if math.isfinite(b):
            lengths.append(b)
    if not lengths:
        return minimum
    out = max(minimum, math.ceil(max(lengths)))
    cap = maximum if maximum is not None else max(minimum, (n_min or 4) // 4)
    return int(min(out, cap))


def stationary_indices(n: int, block: float, reps: int, rng: np.random.Generator) -> np.ndarray:
    """``reps`` x ``n`` int32 index matrix of stationary-bootstrap resamples.

    Position 0 of each row is uniform on [0, n); each later position starts a
    new block with probability 1/block, else continues the previous index + 1
    (wrapping circularly), so block lengths are geometric with mean ``block``.
    """
    if n <= 0 or reps <= 0:
        raise ValueError("n and reps must be positive")
    p = 1.0 / max(float(block), 1.0)
    out = np.empty((reps, n), dtype=np.int32)
    out[:, 0] = rng.integers(0, n, size=reps)
    if n == 1:
        return out
    new_start = rng.random((reps, n)) < p
    starts = rng.integers(0, n, size=(reps, n))
    for t in range(1, n):
        cont = (out[:, t - 1] + 1) % n
        out[:, t] = np.where(new_start[:, t], starts[:, t], cont)
    return out


def block_indices(n_blocks: int, reps: int, rng: np.random.Generator) -> np.ndarray:
    """``reps`` x ``n_blocks`` iid draws of block (cluster) labels with replacement."""
    return rng.integers(0, n_blocks, size=(reps, n_blocks))


def stationary_intervals(
    rows: np.ndarray,
    statistic: Callable[[np.ndarray], dict[str, float]],
    *,
    block: int,
    reps: int,
    seed: int,
    level: float = 0.95,
) -> dict[str, tuple[float, float]]:
    """Percentile intervals for named statistics on jointly resampled rows."""
    rng = np.random.default_rng(seed)
    draws: dict[str, list[float]] = {}
    for offset in range(0, reps, 250):
        indices = stationary_indices(len(rows), block, min(250, reps - offset), rng)
        for sample in indices:
            for key, value in statistic(rows[sample]).items():
                draws.setdefault(key, []).append(value)
    return {key: percentile_ci(np.asarray(values), level) for key, values in draws.items()}
