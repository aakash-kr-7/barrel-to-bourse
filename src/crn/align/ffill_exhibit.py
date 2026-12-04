"""B7 QUARANTINED forward-fill exhibit: measures the bias forward-filling would add.

Nothing in the analytical tables comes from this module. It builds the
forward-filled union-calendar panel *only* to compare it with the inner-join
panel, so that the banned, unverified attenuation claim is replaced by this
project's own evidence. It is the one place in P02 where a correlation of the
study series is computed [D-045].

Definitions
-----------
* Inner join: the aligned panel's in-sample rows (common dates, D-003); returns
  on consecutive aligned rows.
* Forward fill: the union of dates on which at least one core series has a
  native observation, from download_start to the analytical cutoff; each core
  level carried forward onto dates it lacks; returns on consecutive union rows;
  then restricted to the same in-sample window.
* Lag k (rows): ``corr(x_t, y_{t+k})``; k = +1 means x leads the equity index
  by one row, k = -1 means it lags by one row.
* 95% interval: Fisher z, ``tanh(atanh(r) +/- 1.959964 / sqrt(n - 3))``.
* Artificial zero return: a forward-filled return of exactly 0 on a date the
  series has no native observation.

USD/INR is INR per 1 USD; a positive return means the rupee weakens.
"""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass

import numpy as np
import pandas as pd

from crn.align.panel import CORE_LEVELS, log_ret

PAIRS = (("brent_usd", "n50_tri"), ("usdinr", "n50_tri"))
PAIR_SLUG = {("brent_usd", "n50_tri"): "brent_n50", ("usdinr", "n50_tri"): "usdinr_n50"}
LAGS = (-1, 0, 1)
LAG_SLUG = {-1: "lag_m1", 0: "lag0", 1: "lag_p1"}
Z975 = 1.959963984540054


@dataclass
class Exhibit:
    correlations: pd.DataFrame  # pair, lag, variant, r, n, ci_low, ci_high
    zeros: pd.DataFrame  # series, n_rows, zero_returns, artificial_zero_returns
    n_inner: int
    n_ffill: int


def fisher_ci(r: float, n: int) -> tuple[float, float]:
    if n <= 3 or not np.isfinite(r):
        return (math.nan, math.nan)
    z, h = math.atanh(r), Z975 / math.sqrt(n - 3)
    return (math.tanh(z - h), math.tanh(z + h))


def lag_corr(x: pd.Series, y: pd.Series, k: int) -> tuple[float, int]:
    """Pearson correlation of x_t with y_{t+k} on rows where both exist."""
    d = pd.DataFrame({"x": x.to_numpy(), "y": y.shift(-k).to_numpy()}).dropna()
    if len(d) < 3:
        return math.nan, len(d)
    return float(np.corrcoef(d["x"], d["y"])[0, 1]), len(d)


def ffill_panel(
    native: dict[str, pd.DataFrame], download_start: dt.date, cutoff: dt.date
) -> pd.DataFrame:
    """Union-calendar panel with forward-filled core levels (exhibit only)."""
    lo, hi = pd.Timestamp(download_start), pd.Timestamp(cutoff)
    wide = None
    for s in CORE_LEVELS:
        d = native[s][["date", "value"]].rename(columns={"value": s})
        d = d.loc[(d["date"] >= lo) & (d["date"] <= hi)]
        wide = d if wide is None else wide.merge(d, on="date", how="outer")
    assert wide is not None
    wide = wide.sort_values("date").reset_index(drop=True)
    for s in CORE_LEVELS:
        wide[f"{s}_native"] = wide[s].notna()
        wide[s] = wide[s].ffill()  # the bias being measured; never used elsewhere
        wide[f"r_{s}"] = log_ret(wide[s], wide[s].shift(1))
    return wide


def build_exhibit(
    aligned: pd.DataFrame,
    native: dict[str, pd.DataFrame],
    download_start: dt.date,
    analysis_start: dt.date,
    cutoff: dt.date,
) -> Exhibit:
    a, c = pd.Timestamp(analysis_start), pd.Timestamp(cutoff)
    inner = aligned.loc[aligned["in_sample"]].reset_index(drop=True)
    ff = ffill_panel(native, download_start, cutoff)
    ff = ff.loc[(ff["date"] >= a) & (ff["date"] <= c)].reset_index(drop=True)
    rows = []
    for x, y in PAIRS:
        for k in LAGS:
            for variant, df in (("inner", inner), ("ffill", ff)):
                r, n = lag_corr(df[f"r_{x}"], df[f"r_{y}"], k)
                lo, hi = fisher_ci(r, n)
                rows.append(
                    dict(
                        pair=PAIR_SLUG[(x, y)],
                        x=x,
                        y=y,
                        lag=k,
                        variant=variant,
                        r=r,
                        n=n,
                        ci_low=lo,
                        ci_high=hi,
                    )
                )
    corr = pd.DataFrame(rows)
    zrows = []
    for s in CORE_LEVELS:
        r_ff = ff[f"r_{s}"]
        zrows.append(
            dict(
                series=s,
                n_rows_ffill=len(ff),
                n_rows_inner=len(inner),
                zero_returns_ffill=int((r_ff == 0).sum()),
                artificial_zero_returns=int(((r_ff == 0) & ~ff[f"{s}_native"]).sum()),
                zero_returns_inner=int((inner[f"r_{s}"] == 0).sum()),
            )
        )
    return Exhibit(corr, pd.DataFrame(zrows), n_inner=len(inner), n_ffill=len(ff))
