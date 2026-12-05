"""Deterministic windows for descriptive event proposals."""

from __future__ import annotations

from typing import TypedDict

import numpy as np
import pandas as pd

from crn.analysis.common import PAIRS, Analysis, short


class Window(TypedDict):
    """An observed trigger and its search bounds on the aligned session calendar."""

    window_id: str
    kind: str
    series: str
    center: str
    start: str
    end: str


def build_windows(
    daily: pd.DataFrame, anomalies: pd.DataFrame, rolling: pd.DataFrame
) -> list[Window]:
    """Expand each trigger by ten aligned sessions [D-106]."""
    dates = daily.index
    windows: list[Window] = []

    def add(
        key: str,
        kind: str,
        series: str,
        center: pd.Timestamp,
        first: pd.Timestamp,
        last: pd.Timestamp,
    ) -> None:
        start, end = dates.get_loc(first), dates.get_loc(last)
        windows.append(
            Window(
                window_id=key,
                kind=kind,
                series=series,
                center=center.date().isoformat(),
                start=dates[max(0, start - 10)].date().isoformat(),
                end=dates[min(len(dates) - 1, end + 10)].date().isoformat(),
            )
        )

    for row in anomalies.sort_values("anomaly_id").itertuples(index=False):
        add(
            str(row.anomaly_id),
            "anomaly",
            str(row.pair),
            pd.Timestamp(row.peak_date),
            pd.Timestamp(row.start),
            pd.Timestamp(row.end),
        )
    for series in ("brent_usd", "usdinr"):
        ranked = daily[f"r_{series}"].abs().dropna().sort_values(ascending=False, kind="stable")
        for rank, day in enumerate(ranked.index[:15], 1):
            add(f"T-{series}-{rank:02}", "return", series, day, day, day)
    pairs = {f"{short(x)}__{short(y)}" for x, y in PAIRS}
    selected = rolling.loc[rolling["window"].eq(180) & rolling["pair"].isin(pairs)]
    for pair, group in selected.sort_values("date").groupby("pair", sort=True):
        # Exact zeros bridge a crossing; a missing estimate breaks the history.
        segment = group["rho"].isna().cumsum()
        sign = np.sign(group["rho"])
        nonzero = sign.loc[sign.notna() & sign.ne(0)]
        previous = nonzero.groupby(segment).shift()
        crossings = nonzero.index[(nonzero * previous).lt(0)]
        for day in group.loc[crossings, "date"]:
            stamp = pd.Timestamp(day)
            add(f"S-{pair}-{stamp.date().isoformat()}", "sign", str(pair), stamp, stamp, stamp)
    return windows


def load_windows(ctx: Analysis) -> list[Window]:
    """Read aligned daily returns and the existing descriptive Q2 artifacts."""
    q2 = ctx.results_dir / "q2"
    return build_windows(
        ctx.frame(),
        pd.read_parquet(q2 / "anomalies.parquet"),
        pd.read_parquet(q2 / "rolling.parquet"),
    )
