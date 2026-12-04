"""Rule-based, point-in-time shock-type classifier (H3) [D-058].

methodology.md §g. A day t is

* ``demand``  when sign(r_oil) == -sign(dVIX): oil rises as US implied
  volatility falls (risk-on), or oil falls as volatility rises;
* ``supply``  (supply or risk-off dominated) when sign(r_oil) == sign(dVIX);
* ``flat``    when |r_oil| < oil_band or |dVIX| < vix_band (dead-band), or
  either input is missing.

The dead-bands are the development-sample ``q`` quantiles (q = 0.20) of the
absolute moves, fixed before the holdout [D-058]. The window version is the
share of demand days among classified days over the trailing ``window``
sessions (t-window+1..t), NaN until ``min_classified`` days are classified.
Pre-registered expectation (H3): corr(oil, equity) is positive on demand days
and negative on supply days [R-016].

VIX is a local-only input [D-027]: labels and shares stay in local outputs;
only bucket-level aggregates may become facts.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

DEMAND, SUPPLY, FLAT = "demand", "supply", "flat"


@dataclass(frozen=True)
class DeadBands:
    oil: float
    vix: float
    quantile: float
    n: int


def deadbands(r_oil: pd.Series, d_vix: pd.Series, q: float = 0.20) -> DeadBands:
    """Dead-band thresholds = q-quantiles of |r_oil| and |dVIX| on complete rows."""
    d = pd.concat([r_oil.rename("o"), d_vix.rename("v")], axis=1).dropna()
    return DeadBands(
        oil=float(d["o"].abs().quantile(q)),
        vix=float(d["v"].abs().quantile(q)),
        quantile=q,
        n=len(d),
    )


def classify(r_oil: pd.Series, d_vix: pd.Series, bands: DeadBands) -> pd.Series:
    """Label each row demand / supply / flat (same-row inputs only; no lookahead)."""
    o, v = r_oil.astype(float), d_vix.reindex(r_oil.index).astype(float)
    so, sv = np.sign(o), np.sign(v)
    lab = np.where(so == -sv, DEMAND, SUPPLY)
    flat = (
        o.isna() | v.isna() | (o.abs() < bands.oil) | (v.abs() < bands.vix) | (so == 0) | (sv == 0)
    )
    return pd.Series(np.where(flat, FLAT, lab), index=r_oil.index, name="shock_type")


def demand_share(labels: pd.Series, window: int = 60, min_classified: int = 20) -> pd.Series:
    """Trailing share of demand days among classified days (rows t-window+1..t)."""
    dem = (labels == DEMAND).astype(float)
    cls = (labels != FLAT).astype(float)
    nd = dem.rolling(window, min_periods=window).sum()
    nc = cls.rolling(window, min_periods=window).sum()
    share = nd / nc
    return share.where(nc >= min_classified).rename("demand_share")
