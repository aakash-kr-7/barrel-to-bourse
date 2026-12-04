"""A5(b) and A6 cross-source checks. Data-sanity checks only, never analysis results.

USD/INR is INR per 1 USD; a positive return means the rupee weakens.
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from crn.ingest.stitch import log_returns

# ---------------------------------------------------------------------------------
# Brent: one EIA vintage against every other retrieved vintage
# ---------------------------------------------------------------------------------


@dataclass
class VintageCheck:
    files: list[str]
    n_common_dates: int
    n_mismatch: int
    mismatches: pd.DataFrame
    identical_bytes: bool


def compare_vintages(frames: dict[str, pd.DataFrame], shas: dict[str, str]) -> VintageCheck:
    """Value-for-value comparison of every retrieval of the same series."""
    names = sorted(frames)
    base = frames[names[0]][["date", "value"]]
    mism = []
    n_common = len(base)
    for other in names[1:]:
        m = base.merge(
            frames[other][["date", "value"]],
            on="date",
            how="outer",
            suffixes=("_a", "_b"),
            indicator=True,
        )
        n_common = min(n_common, int((m["_merge"] == "both").sum()))
        bad = m[(m["_merge"] != "both") | (m["value_a"] != m["value_b"])].copy()
        bad["file_b"] = other
        mism.append(bad)
    mm = pd.concat(mism, ignore_index=True) if mism else pd.DataFrame()
    return VintageCheck(
        files=names,
        n_common_dates=n_common,
        n_mismatch=len(mm),
        mismatches=mm,
        identical_bytes=len({shas[n] for n in names}) == 1,
    )


# ---------------------------------------------------------------------------------
# USD/INR: Mumbai fixing against the Board's New York noon rate (DEXINUS)
# ---------------------------------------------------------------------------------


@dataclass
class FxCrossCheck:
    n_common: int
    mean_diff: float
    mean_abs_diff: float
    sd_diff: float
    pct: dict[str, float]
    max_abs_diff: float
    max_abs_date: dt.date
    largest: pd.DataFrame
    n_return_pairs: int
    corr_returns: float
    first_date: dt.date
    last_date: dt.date


def fx_vs_dexinus(usdinr: pd.DataFrame, fred: pd.DataFrame) -> FxCrossCheck:
    """Distribution of (fixing - DEXINUS) on common dates and return correlation.

    Returns are computed on consecutive common dates (inner join first), so both
    legs of each return span the same calendar interval [D-003].
    """
    m = usdinr[["date", "value"]].merge(
        fred[["date", "value"]], on="date", suffixes=("_fix", "_ny")
    )
    m = m.sort_values("date").reset_index(drop=True)
    diff = m["value_fix"] - m["value_ny"]
    r_fix = log_returns(m["value_fix"])
    r_ny = log_returns(m["value_ny"])
    ok = r_fix.notna() & r_ny.notna()
    i_max = int(diff.abs().idxmax())
    return FxCrossCheck(
        n_common=len(m),
        mean_diff=float(diff.mean()),
        mean_abs_diff=float(diff.abs().mean()),
        sd_diff=float(diff.std(ddof=1)),
        pct={f"p{q:02d}": float(diff.quantile(q / 100)) for q in (1, 5, 25, 50, 75, 95, 99)},
        max_abs_diff=float(diff.abs().max()),
        max_abs_date=m.loc[i_max, "date"].date(),
        largest=m.assign(diff=diff).reindex(diff.abs().sort_values(ascending=False).index[:5])[
            ["date", "value_fix", "value_ny", "diff"]
        ],
        n_return_pairs=int(ok.sum()),
        corr_returns=float(np.corrcoef(r_fix[ok], r_ny[ok])[0, 1]),
        first_date=m["date"].min().date(),
        last_date=m["date"].max().date(),
    )


@dataclass
class HandoverCheck:
    rows: pd.DataFrame
    window_mean: float
    window_sd: float
    z_last_rbi: float
    z_first_fbil: float
    n_noise: int


def handover_vs_dexinus(
    usdinr: pd.DataFrame,
    fred: pd.DataFrame,
    last_rbi: dt.date,
    first_fbil: dt.date,
    window: int,
    noise_window: int,
) -> HandoverCheck:
    """Fixing minus DEXINUS around the handover, scored against a wider window."""
    m = (
        usdinr[["date", "value", "administrator"]]
        .merge(fred[["date", "value"]], on="date", suffixes=("_fix", "_ny"))
        .sort_values("date")
        .reset_index(drop=True)
    )
    m["diff"] = m["value_fix"] - m["value_ny"]
    i_last = m.index[m["date"] == pd.Timestamp(last_rbi)]
    i_first = m.index[m["date"] == pd.Timestamp(first_fbil)]
    if len(i_last) != 1 or len(i_first) != 1:
        raise ValueError("DEXINUS lacks an observation on a handover date")
    a, b = int(i_last[0]), int(i_first[0])
    noise = m.iloc[max(0, a - noise_window) : b + noise_window + 1]
    noise = noise.loc[~noise.index.isin([a, b]), "diff"]
    mu, sd = float(noise.mean()), float(noise.std(ddof=1))
    rows = m.iloc[max(0, a - window) : b + window + 1].copy()
    return HandoverCheck(
        rows=rows.reset_index(drop=True),
        window_mean=mu,
        window_sd=sd,
        z_last_rbi=(float(m.loc[a, "diff"]) - mu) / sd,
        z_first_fbil=(float(m.loc[b, "diff"]) - mu) / sd,
        n_noise=len(noise),
    )


# ---------------------------------------------------------------------------------
# Nifty: published factsheet returns against returns computed from our levels
# ---------------------------------------------------------------------------------

_ROW_RE = {
    "pri": re.compile(r"Price Return\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)"),
    "tri": re.compile(
        r"(?<!Net )Total Return\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)\s+(-?\d+\.\d+)"
    ),
}
WINDOWS = ("qtd", "ytd", "1y", "5y_cagr")


def factsheet_returns(text: str) -> dict[str, dict[str, float]]:
    """Published QTD, YTD, 1-year and 5-year (CAGR) returns in percent."""
    out: dict[str, dict[str, float]] = {}
    for variant, rx in _ROW_RE.items():
        m = rx.search(text)
        if not m:
            raise ValueError(f"factsheet row for {variant} not found")
        out[variant] = dict(zip(WINDOWS, (float(g) for g in m.groups()), strict=True))
    return out


def _on_or_before(levels: pd.Series, day: dt.date) -> tuple[dt.date, float]:
    s = levels.loc[: pd.Timestamp(day)]
    return s.index[-1].date(), float(s.iloc[-1])


@dataclass
class FactsheetCheck:
    rows: pd.DataFrame
    n_checks: int
    n_match: int
    dates_checked: list[dt.date] = field(default_factory=list)


def factsheet_spot_check(
    index: str,
    published: dict[str, dict[str, float]],
    pri: pd.Series,
    tri: pd.Series,
    as_of: dt.date,
    tolerance: float = 0.01,
) -> FactsheetCheck:
    """Recompute each published window from our native levels (indexed by date)."""
    q_start_month = ((as_of.month - 1) // 3) * 3 + 1
    bases = {
        # QTD base = last day of the previous calendar quarter.
        "qtd": dt.date(as_of.year, q_start_month, 1) - dt.timedelta(days=1),
        "ytd": dt.date(as_of.year - 1, 12, 31),
        "1y": dt.date(as_of.year - 1, as_of.month, as_of.day),
        "5y_cagr": dt.date(as_of.year - 5, as_of.month, as_of.day),
    }
    rows = []
    dates: set[dt.date] = set()
    for variant, levels in (("pri", pri), ("tri", tri)):
        end_date, end_level = _on_or_before(levels, as_of)
        dates.add(end_date)
        for w in WINDOWS:
            b_date, b_level = _on_or_before(levels, bases[w])
            dates.add(b_date)
            ratio = end_level / b_level
            ours = (ratio ** (1 / 5) - 1) * 100 if w == "5y_cagr" else (ratio - 1) * 100
            pub = published[variant][w]
            rows.append(
                dict(
                    index=index,
                    variant=variant,
                    window=w,
                    base_date=b_date,
                    end_date=end_date,
                    computed_pct=round(ours, 4),
                    published_pct=pub,
                    abs_diff=round(abs(round(ours, 2) - pub), 4),
                    match=abs(round(ours, 2) - pub) <= tolerance + 1e-9,
                )
            )
    df = pd.DataFrame(rows)
    return FactsheetCheck(df, len(df), int(df["match"].sum()), sorted(dates))
