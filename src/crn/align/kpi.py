"""B8 KPI support table: latest native levels and year-to-date changes.

For each series: the latest native level and its date; the CY2026 year-to-date
simple % change from the level on the last common (aligned) date of 2025; and
the FY27-to-date simple % change from the level on the last common date of
FY26 (on or before 2026-03-31). End levels are native-latest (each series' own
last observation), so the end dates can differ by series; both dates are kept.
Brent-INR has no native series: its end is the last aligned date.

USD/INR is INR per 1 USD; a positive change means the rupee weakened.
"""

from __future__ import annotations

import pandas as pd

KPI_SERIES = (
    "brent_usd",
    "usdinr",
    "brent_inr",
    "n50_tri",
    "n500_tri",
    "n50_pri",
    "n500_pri",
    "usd_broad",
)
VALUE_COL = {"n50_pri": "close", "n500_pri": "close"}
KPI_COLUMNS = [
    "series",
    "latest_date",
    "latest_level",
    "cy2026_base_date",
    "cy2026_base_level",
    "ytd_cy2026_pct",
    "fy27_base_date",
    "fy27_base_level",
    "ytd_fy27_pct",
]


def _base(aligned: pd.DataFrame, s: str, on_or_before: str) -> tuple[pd.Timestamp, float]:
    a = aligned.loc[(aligned["date"] <= pd.Timestamp(on_or_before)) & aligned[s].notna()]
    last = a.iloc[-1]
    return last["date"], float(last[s])


def kpi_levels(aligned: pd.DataFrame, native: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One row per series (pure function)."""
    rows = []
    for s in KPI_SERIES:
        if s == "brent_inr":
            last = aligned.dropna(subset=[s]).iloc[-1]
            d1, v1 = last["date"], float(last[s])
        else:
            n = native[s].sort_values("date")
            d1, v1 = n["date"].iloc[-1], float(n[VALUE_COL.get(s, "value")].iloc[-1])
        cd, cv = _base(aligned, s, "2025-12-31")
        fd, fv = _base(aligned, s, "2026-03-31")
        rows.append(
            dict(
                series=s,
                latest_date=d1,
                latest_level=v1,
                cy2026_base_date=cd,
                cy2026_base_level=cv,
                ytd_cy2026_pct=100.0 * (v1 / cv - 1.0),
                fy27_base_date=fd,
                fy27_base_level=fv,
                ytd_fy27_pct=100.0 * (v1 / fv - 1.0),
            )
        )
    return pd.DataFrame(rows, columns=KPI_COLUMNS)
