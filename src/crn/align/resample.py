"""B5 lower-frequency returns from end-of-period aligned levels [D-004, D-040].

A period's level is the aligned (common-date) level on the last aligned date in
the period; its return is 100 x ln(level_end / level_end of the previous
period). Never period averages, never pre-aggregated source series.

Periods:
* weekly: ISO week (Mon-Sun), labelled ``YYYY-Www``;
* monthly: calendar month, ``YYYY-MM``;
* annual_fy: Indian financial year April-March, ``FY17`` = Apr 2016-Mar 2017;
* annual_cy: calendar year, ``YYYY``.

The first reported period is the first whose end falls on or after
analysis_start (its base is the seed level on or before 2016-03-31) for weekly,
monthly and FY; for CY it is the first year that starts on or after
analysis_start (2016 is partial and excluded). A period is complete when its
calendar end is on or before the analytical cutoff (weekly: its Friday).
Incomplete annual periods (FY27, CY2026) are returned separately as YTD rows.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import numpy as np
import pandas as pd

from crn.align.panel import RETURN_LEVELS, log_ret

FREQS = ("weekly", "monthly", "annual_fy", "annual_cy")


def period_keys(dates: pd.Series, freq: str) -> pd.DataFrame:
    """Label, calendar start and calendar end of the period containing each date."""
    d = pd.to_datetime(dates)
    if freq == "weekly":
        iso = d.dt.isocalendar()
        start = d - pd.to_timedelta(d.dt.day_of_week, unit="D")
        end = start + pd.Timedelta(days=6)
        label = iso["year"].astype(str) + "-W" + iso["week"].astype(int).map("{:02d}".format)
        complete_by = start + pd.Timedelta(days=4)  # the week's Friday
    elif freq == "monthly":
        start = d.dt.to_period("M").dt.start_time
        end = d.dt.to_period("M").dt.end_time.dt.normalize()
        label = d.dt.strftime("%Y-%m")
        complete_by = end
    elif freq == "annual_fy":
        fy = np.where(d.dt.month >= 4, d.dt.year + 1, d.dt.year)
        start = pd.to_datetime([f"{y - 1}-04-01" for y in fy])
        end = pd.to_datetime([f"{y}-03-31" for y in fy])
        label = pd.Series([f"FY{y % 100:02d}" for y in fy], index=d.index)
        start = pd.Series(start, index=d.index)
        end = pd.Series(end, index=d.index)
        complete_by = end
    elif freq == "annual_cy":
        start = pd.to_datetime(d.dt.year.astype(str) + "-01-01")
        end = pd.to_datetime(d.dt.year.astype(str) + "-12-31")
        label = d.dt.year.astype(str)
        complete_by = end
    else:
        raise ValueError(f"unknown frequency {freq!r}")
    return pd.DataFrame(
        {
            "period": label.to_numpy(),
            "period_start": pd.Series(start).to_numpy(),
            "period_end_calendar": pd.Series(end).to_numpy(),
            "complete_by": pd.Series(complete_by).to_numpy(),
        },
        index=d.index,
    )


@dataclass
class Resampled:
    table: pd.DataFrame
    ytd: pd.DataFrame


def resample(
    panel: pd.DataFrame,
    freq: str,
    analysis_start: dt.date,
    cutoff: dt.date,
    levels: tuple[str, ...] = RETURN_LEVELS,
    *,
    retain_initial_period: bool = False,
) -> Resampled:
    """End-of-period levels and log returns, optionally retaining the initial base row."""
    p = panel.sort_values("date").reset_index(drop=True)
    keys = period_keys(p["date"], freq)
    g = pd.concat([p[["date", *levels]], keys], axis=1)
    agg = g.groupby("period", sort=False).agg(
        period_start=("period_start", "first"),
        period_end_calendar=("period_end_calendar", "first"),
        complete_by=("complete_by", "first"),
        period_end_date=("date", "max"),
        n_daily_obs=("date", "size"),
    )
    last_rows = g.loc[g.groupby("period", sort=False)["date"].idxmax(), ["period", *levels]]
    t = agg.reset_index().merge(last_rows, on="period", validate="one_to_one")
    t = t.sort_values("period_end_date").reset_index(drop=True)
    t["base_date"] = t["period_end_date"].shift(1)
    for lv in levels:
        t[f"r_{lv}"] = log_ret(t[lv], t[lv].shift(1))
    a, c = pd.Timestamp(analysis_start), pd.Timestamp(cutoff)
    t["period_complete"] = t["complete_by"] <= c
    # CY: only whole years after analysis_start; others: the first period ending
    # on or after analysis_start, whose base is the seed level.
    first_ok = (t["period_start"] if freq == "annual_cy" else t["period_end_date"]) >= a
    if not retain_initial_period:
        t = t.loc[first_ok & t["base_date"].notna()].reset_index(drop=True)
    t["in_sample"] = t["period_complete"] & (t["period_end_date"] <= c)
    t = t.drop(columns=["complete_by"])
    cols = [
        "period",
        "period_start",
        "period_end_calendar",
        "period_end_date",
        "base_date",
        "n_daily_obs",
        "period_complete",
        "in_sample",
        *levels,
        *[f"r_{lv}" for lv in levels],
    ]
    t = t[cols]
    if freq in ("annual_fy", "annual_cy"):
        ytd = t.loc[~t["period_complete"]].reset_index(drop=True)
        t = t.loc[t["period_complete"]].reset_index(drop=True)
        return Resampled(t, ytd)
    return Resampled(t, t.iloc[0:0])
