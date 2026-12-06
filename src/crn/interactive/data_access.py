"""Aligned data access for interactive exploration."""

from __future__ import annotations

import datetime as dt
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from crn import paths
from crn.align.panel import RETURN_LEVELS
from crn.align.pipeline import FX_NOTE
from crn.align.resample import FREQS, resample
from crn.config import StudyConfig, load_config

FREQUENCIES = ("daily", *FREQS)
OUTSIDE_DATASET = ["positioning", "intraday volume", "foreign flows / FPI"]


@lru_cache(maxsize=1)
def study_config() -> StudyConfig:
    return load_config()


@lru_cache(maxsize=2)
def _read_panel(path: Path, modified: int, size: int) -> pd.DataFrame:
    frame = pd.read_parquet(path) if path.suffix == ".parquet" else pd.read_csv(path)
    frame["date"] = pd.to_datetime(frame["date"])
    if frame["date"].isna().any() or frame["date"].duplicated().any():
        raise ValueError("The aligned panel must have one valid date per row.")
    return frame.sort_values("date").reset_index(drop=True)


def load_daily_panel() -> pd.DataFrame:
    """Read the cached aligned panel, returning an independent copy to callers."""
    path = paths.FINAL_DIR / "dataset_daily.parquet"
    if not path.is_file():
        path = path.with_suffix(".csv")
    try:
        stat = path.stat()
    except FileNotFoundError as exc:
        raise FileNotFoundError("Aligned dataset missing. Build or install dataset_daily.") from exc
    return _read_panel(path, stat.st_mtime_ns, stat.st_size).copy()


def parse_date(value: str | None, field: str) -> dt.date | None:
    if value is None:
        return None
    try:
        parsed = dt.date.fromisoformat(value)
        if parsed.isoformat() == value:
            return parsed
    except (ValueError, TypeError):
        pass
    raise ValueError(f"{field} must be an ISO calendar date (YYYY-MM-DD).")


def date_range(start_date: str | None, end_date: str | None) -> tuple[Any, Any]:
    start, end = parse_date(start_date, "start_date"), parse_date(end_date, "end_date")
    if start is not None and end is not None and start > end:
        raise ValueError("start_date must be on or before end_date.")
    return pd.Timestamp(start) if start else None, pd.Timestamp(end) if end else None


def slice_dates(frame: pd.DataFrame, start: Any, end: Any) -> pd.DataFrame:
    dates = frame["date"]
    if start is not None:
        frame = frame.loc[dates >= start]
    if end is not None:
        frame = frame.loc[frame["date"] <= end]
    return frame.copy()


def records(frame: pd.DataFrame) -> list[dict[str, Any]]:
    """Convert tabular dates and missing values to strict JSON primitives."""

    def value_to_json(value: Any) -> Any:
        if value is pd.NaT or value is pd.NA:
            return None
        if isinstance(value, dt.datetime):
            return value.date().isoformat()
        if isinstance(value, float) and not math.isfinite(value):
            return None
        return value

    return [
        {key: value_to_json(value) for key, value in row.items()}
        for row in frame.to_dict(orient="records")
    ]


def _period_panel(
    daily: pd.DataFrame, freq: str, start: Any, end: Any, sources: list[str]
) -> pd.DataFrame:
    levels = tuple(column for column in RETURN_LEVELS if column in daily)
    periods = resample(daily, freq, start.date(), end.date(), levels, retain_initial_period=True)
    frame = pd.concat([periods.table, periods.ytd], ignore_index=True)
    frame = frame.rename(columns={"period_end_date": "date"}).sort_values("date")
    frame["period_complete"] &= frame["period_start"] >= start
    frame["in_sample"] = frame["date"].map(daily.set_index("date")["in_sample"]).astype(bool)
    if sources:
        frame = frame.join(daily.set_index("date")[sources], on="date")
    return frame


def data_frame(
    start_date: str | None,
    end_date: str | None,
    freq: str = "daily",
    columns: list[str] | None = None,
    include_provenance: bool = False,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Full-precision DataFrame and metadata for UI and statistical consumers."""
    if freq not in FREQUENCIES:
        raise ValueError(f"Unknown frequency {freq!r}. Choose from {', '.join(FREQUENCIES)}.")
    start, end = date_range(start_date, end_date)
    panel = load_daily_panel()
    first, last = panel["date"].min(), panel["date"].max()
    daily = slice_dates(panel, start, end)
    sources = [c for c in panel if c.startswith("src_")]
    if not include_provenance:
        daily = daily.drop(columns=sources)
    frame = (
        daily
        if freq == "daily"
        else _period_panel(
            daily,
            freq,
            max(start, first) if start is not None else first,
            min(end, last) if end is not None else last,
            sources if include_provenance else [],
        )
    )
    if columns is not None:
        unknown = sorted(set(columns) - set(frame.columns))
        if unknown:
            raise ValueError(
                f"Unknown or unavailable columns {unknown} for {freq}. "
                f"Available columns: {', '.join(frame.columns)}."
            )
        frame = frame[list(dict.fromkeys(["date", *columns]))]

    cutoff = pd.Timestamp(study_config().split.dev_end)
    if daily.empty:
        split = "no_data"
    elif daily["date"].max() <= cutoff:
        split = "in_sample"
    elif daily["date"].min() > cutoff:
        split = "post_2023"
    else:
        split = "full_sample"
    n = len(frame)
    return frame, (
        {
            "start_date": start_date or first.date().isoformat(),
            "end_date": end_date or last.date().isoformat(),
            "observed_start_date": None if daily.empty else daily["date"].min().date().isoformat(),
            "observed_end_date": None if daily.empty else daily["date"].max().date().isoformat(),
            "freq": freq,
            "n_obs": n,
            "sample_split": split,
            "sample_split_note": (
                f"Chronological coverage: {split}. Development ends {cutoff.date()}. "
                "Full sample means observations on both sides of that split. "
                "The dataset's in_sample flag labels the frozen study period."
            ),
            "small_sample_warning": (
                "At most 15 annual levels. The first period has no within-range return."
                if freq.startswith("annual_") and n <= 15
                else None
            ),
            "power_note": (
                "The frozen study has about 10 annual periods and about 40 post-2023 monthly "
                "periods. Narrower slices and missing values further reduce statistical power."
            ),
            "outside_dataset": OUTSIDE_DATASET.copy(),
            "fx_note": FX_NOTE,
            "return_note": (
                "Log returns times 100 on common dates, without forward-fill. "
                "Daily returns use the preceding aligned session, which may precede the slice. "
                "Aggregated returns start at the second observed period. Boundary periods may "
                "be partial. Aggregated provenance identifies the end level."
            ),
        }
    )


def get_data(
    start_date: str | None,
    end_date: str | None,
    freq: str = "daily",
    columns: list[str] | None = None,
    include_provenance: bool = False,
) -> dict[str, Any]:
    """Return aligned levels and returns with coverage and provenance metadata."""
    frame, metadata = data_frame(start_date, end_date, freq, columns, include_provenance)
    warning = metadata["small_sample_warning"]
    return {
        "status": "ok" if len(frame) else "insufficient_data",
        "summary": f"{len(frame)} aligned {freq} observations.",
        "data": records(frame),
        "stats": {"n": len(frame)},
        "metadata": metadata,
        "warnings": [warning] if warning else [],
    }
