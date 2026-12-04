"""Shared result type and input helpers for the statistical engine [D-052]."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import Any

import numpy as np
import pandas as pd


def _frozen(m: Mapping[str, Any] | None) -> Mapping[str, Any]:
    return MappingProxyType(dict(m or {}))


@dataclass(frozen=True)
class Estimate:
    """A point estimate with its interval.

    ``ci_lo``/``ci_hi`` are NaN when no interval is defined (e.g. n too small).
    ``extras`` holds method-specific values (p-values, block lengths, reps).
    """

    point: float
    ci_lo: float
    ci_hi: float
    n: int
    method: str
    extras: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))

    def __post_init__(self) -> None:
        object.__setattr__(self, "extras", _frozen(self.extras))

    @property
    def excludes_zero(self) -> bool:
        """True when the whole interval lies strictly on one side of zero."""
        return bool(
            np.isfinite(self.ci_lo)
            and np.isfinite(self.ci_hi)
            and (self.ci_lo > 0 or self.ci_hi < 0)
        )


def as_float_array(x: Any) -> np.ndarray:
    """1-D float64 array from a list, ndarray or Series (index dropped)."""
    if isinstance(x, pd.Series | pd.DataFrame):
        x = x.to_numpy()
    a = np.asarray(x, dtype=float)
    if a.ndim != 1:
        a = a.reshape(-1)
    return a


def pairwise_complete(x: Any, y: Any) -> tuple[np.ndarray, np.ndarray]:
    """Drop positions where either input is NaN; inputs must have equal length."""
    a, b = as_float_array(x), as_float_array(y)
    if a.shape != b.shape:
        raise ValueError(f"length mismatch: {a.shape} vs {b.shape}")
    keep = np.isfinite(a) & np.isfinite(b)
    return a[keep], b[keep]


def percentile_ci(draws: np.ndarray, level: float) -> tuple[float, float]:
    """Percentile interval of finite bootstrap draws (NaN if none are finite)."""
    d = np.asarray(draws, dtype=float)
    d = d[np.isfinite(d)]
    if d.size == 0:
        return float("nan"), float("nan")
    a = (1.0 - level) / 2.0
    lo, hi = np.quantile(d, [a, 1.0 - a])
    return float(lo), float(hi)
