"""A3 validation: row checks with reasons, then a strict pandera schema as the gate.

Row-level failures (a value outside its plausibility bound, a non-positive or
non-finite level, a date outside the study window) become *rejected rows* with
a reason; they are never clipped or repaired [D-034]. After rejection the
remaining frame must pass a pandera schema (unique, strictly increasing dates in
range; positive finite values within bounds). A schema failure is a hard error.

OHLC ordering and the TRI/PRI checks produce *flags*, not rejections: a broken
open never removes a valid close [D-029].
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import numpy as np
import pandas as pd
import pandera.pandas as pa

from crn.ingest.parsers import OHLC, REJECT_COLUMNS


@dataclass
class Validated:
    frame: pd.DataFrame
    rejects: pd.DataFrame


def _value_cols(df: pd.DataFrame) -> list[str]:
    return [c for c in ("value", *OHLC) if c in df.columns]


def row_checks(
    series: str,
    df: pd.DataFrame,
    bounds: tuple[float, float],
    start: dt.date,
    end: dt.date | None = None,
) -> Validated:
    """Split ``df`` into accepted rows and rejected rows with reasons."""
    lo, hi = bounds
    reasons = pd.Series("", index=df.index, dtype="object")
    for c in _value_cols(df):
        v = df[c]
        required = c in ("value", "close")
        bad_nan = v.isna() & required
        bad_inf = np.isinf(v)
        bad_pos = v.notna() & ~bad_inf & (v <= 0)
        bad_rng = v.notna() & ~bad_inf & (v > 0) & ((v < lo) | (v > hi))
        for mask, why in (
            (bad_nan, f"{c} missing"),
            (bad_inf, f"{c} not finite"),
            (bad_pos, f"{c} not positive"),
            (bad_rng, f"{c} outside plausibility bounds [{lo:g}, {hi:g}]"),
        ):
            reasons[mask] = reasons[mask].where(reasons[mask] == "", reasons[mask] + "; ") + why
    d = df["date"].dt.date
    early = d < start
    late = d > end if end is not None else pd.Series(False, index=df.index)
    reasons[early] = reasons[early].where(reasons[early] == "", reasons[early] + "; ") + (
        "dated before download_start"
    )
    reasons[late] = reasons[late].where(reasons[late] == "", reasons[late] + "; ") + (
        "dated after the snapshot date"
    )
    bad = reasons != ""
    rej = df.loc[bad, ["source_file", "source_row", "source_sha256"]].copy()
    rej.insert(0, "series", series)
    rej["reason"] = reasons[bad]
    vals = df.loc[bad, _value_cols(df)].astype(str)
    rej["raw"] = ["|".join(r) for r in vals.itertuples(index=False, name=None)]
    return Validated(df.loc[~bad].reset_index(drop=True), rej[list(REJECT_COLUMNS)])


def schema_for(
    df: pd.DataFrame, bounds: tuple[float, float], start: dt.date, end: dt.date
) -> pa.DataFrameSchema:
    lo, hi = bounds
    cols: dict[str, pa.Column] = {
        "date": pa.Column(
            "datetime64[ns]",
            checks=[
                pa.Check.ge(pd.Timestamp(start)),
                pa.Check.le(pd.Timestamp(end)),
            ],
            unique=True,
            nullable=False,
        ),
        "source_file": pa.Column(str, nullable=False),
        "source_row": pa.Column("int64", pa.Check.ge(1), nullable=False),
        "source_sha256": pa.Column(str, pa.Check.str_matches(r"^[0-9a-f]{64}$"), nullable=False),
    }
    for c in _value_cols(df):
        required = c in ("value", "close")
        cols[c] = pa.Column(
            "float64",
            checks=[pa.Check.in_range(lo, hi), pa.Check(np.isfinite, element_wise=False)]
            if required
            else [pa.Check.in_range(lo, hi)],
            nullable=not required,
        )
    return pa.DataFrameSchema(
        cols,
        checks=[
            pa.Check(
                lambda d: bool(d["date"].is_monotonic_increasing),
                error="dates must be strictly increasing",
            )
        ],
        strict=False,
        coerce=False,
    )


def schema_validate(
    df: pd.DataFrame, bounds: tuple[float, float], start: dt.date, end: dt.date
) -> pd.DataFrame:
    """Hard gate: raises ``pandera.errors.SchemaErrors`` on any failure."""
    return schema_for(df, bounds, start, end).validate(df, lazy=True)


def ohlc_flags(df: pd.DataFrame) -> pd.DataFrame:
    """Per-row OHLC consistency for a price-index frame (P01 open_valid core rule).

    ``ohlc_ok``: all four finite and positive and low <= min(open, close) <=
    max(open, close) <= high [D-029].
    """
    o, h, low, c = (df[k] for k in OHLC)
    finite = o.notna() & h.notna() & low.notna() & c.notna()
    finite &= np.isfinite(o) & np.isfinite(h) & np.isfinite(low) & np.isfinite(c)
    pos = (o > 0) & (h > 0) & (low > 0) & (c > 0)
    mn = np.minimum(o, c)
    mx = np.maximum(o, c)
    ordered = (low <= mn) & (mn <= mx) & (mx <= h)
    out = df[["date"]].copy()
    out["ohlc_ok"] = (finite & pos & ordered).astype(bool)
    out["ohlc_issue"] = np.select(
        [~finite, ~pos, ~(low <= mn), ~(mx <= h)],
        [
            "missing or non-finite OHLC",
            "non-positive OHLC",
            "low above min(open, close)",
            "high below max(open, close)",
        ],
        default="",
    )
    return out


def tri_pri_checks(
    tri: pd.DataFrame, pri: pd.DataFrame, half_unit: float, material_rel_fall: float
) -> pd.DataFrame:
    """TRI >= PRI on each common date and the TRI/PRI ratio path.

    The ratio is non-decreasing while dividends accrue. A fall is an exception
    when it exceeds what two-decimal rounding of both levels can produce:
    ratio_t < ratio_{t-1} - (half_unit/PRI_t * ratio_t + half_unit/TRI_t * ratio_t
    + the same at t-1). A fall larger than ``material_rel_fall`` (relative) is a
    material exception listed individually for review [D-036].
    """
    m = tri[["date", "value"]].merge(
        pri[["date", "close"]], on="date", how="inner", validate="one_to_one"
    )
    m = m.sort_values("date").reset_index(drop=True)
    m["ratio"] = m["value"] / m["close"]
    m["tri_ge_pri"] = m["value"] >= m["close"]
    rel_err = half_unit / m["close"] + half_unit / m["value"]
    tol = (rel_err + rel_err.shift(1)) * m["ratio"]
    m["ratio_change"] = m["ratio"].diff()
    m["ratio_rel_change"] = m["ratio"].pct_change()
    m["ratio_fall_beyond_rounding"] = (m["ratio_change"] < -tol).fillna(False).astype(bool)
    m["ratio_fall_material"] = (m["ratio_rel_change"] < -material_rel_fall).fillna(False)
    m["ratio_fall_material"] = m["ratio_fall_material"].astype(bool)
    return m.rename(columns={"value": "tri", "close": "pri"})
