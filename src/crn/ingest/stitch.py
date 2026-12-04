"""A4 dedupe and A5 USD/INR stitch with continuity evidence (pure functions).

USD/INR is INR per 1 USD; a positive return means the rupee weakens.

Stitch rule [D-028]: RBI reference rate for dates <= 2018-07-09, FBIL reference
rate for dates >= 2018-07-10. Every overlapping date is compared value for value
at the common published precision (4 decimals); a mismatch is a hard failure.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import numpy as np
import pandas as pd

from crn.ingest.parsers import OHLC, PROVENANCE


class DedupeError(ValueError):
    """Two raw rows for one date carry different values."""


def value_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in ("value", *OHLC) if c in df.columns]


def dedupe(df: pd.DataFrame, decimals: int) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Collapse duplicate dates whose values agree at ``decimals``; fail otherwise.

    The kept row is the first by (date, source_file, source_row); the other
    provenance triples are listed in ``alt_sources`` ("file#row", ';'-joined)
    so both raw rows remain traceable [D-035]. Returns (deduped, duplicates).
    """
    vc = value_columns(df)
    d = df.sort_values(["date", "source_file", "source_row"], kind="mergesort").reset_index(
        drop=True
    )
    dup_mask = d["date"].duplicated(keep=False)
    dups = d.loc[dup_mask].copy()
    problems: list[str] = []
    for day, grp in dups.groupby("date", sort=True):
        rounded = grp[vc].round(decimals)
        same = all(rounded[c].nunique(dropna=False) == 1 for c in vc)
        if not same:
            where = "; ".join(f"{r.source_file}#{r.source_row}" for r in grp.itertuples())
            problems.append(f"{day.date()}: values differ across {where}")
    if problems:
        raise DedupeError("duplicate dates with different values:\n  " + "\n  ".join(problems))
    alt = (
        dups.assign(ref=dups["source_file"] + "#" + dups["source_row"].astype(str))
        .groupby("date")["ref"]
        .apply(lambda s: ";".join(s.iloc[1:]))
    )
    out = d.loc[~d["date"].duplicated(keep="first")].reset_index(drop=True)
    out["alt_sources"] = out["date"].map(alt).fillna("").astype(str)
    return out, dups


@dataclass
class StitchResult:
    usdinr: pd.DataFrame
    overlap: pd.DataFrame
    n_overlap: int
    n_mismatch: int
    max_abs_diff: float
    last_rbi_date: dt.date
    first_fbil_date: dt.date


def stitch_usdinr(
    rbi: pd.DataFrame, fbil: pd.DataFrame, rbi_through: dt.date, fbil_from: dt.date
) -> StitchResult:
    """Build the canonical usdinr table and the overlap comparison."""
    ov = rbi[["date", "value", *PROVENANCE]].merge(
        fbil[["date", "value", *PROVENANCE]], on="date", suffixes=("_rbi", "_fbil")
    )
    ov["diff"] = (ov["value_rbi"] - ov["value_fbil"]).round(10)
    ov["match_4dp"] = ov["value_rbi"].round(4) == ov["value_fbil"].round(4)
    n_mis = int((~ov["match_4dp"]).sum())
    if n_mis:
        raise DedupeError(
            "RBI and FBIL disagree on overlapping dates: "
            + ", ".join(str(d.date()) for d in ov.loc[~ov["match_4dp"], "date"])
        )
    keep = ["date", "value", *PROVENANCE, "alt_sources"]
    r = rbi.loc[rbi["date"] <= pd.Timestamp(rbi_through), keep].copy()
    r["administrator"] = "RBI"
    f = fbil.loc[fbil["date"] >= pd.Timestamp(fbil_from), keep].copy()
    f["administrator"] = "FBIL"
    # A date that both administrators published stays traceable to both rows.
    other = ov.set_index("date")
    for frame, tag in ((r, "fbil"), (f, "rbi")):
        hit = frame["date"].isin(other.index)
        refs = (
            other.loc[frame.loc[hit, "date"], f"source_file_{tag}"].astype(str)
            + "#"
            + (other.loc[frame.loc[hit, "date"], f"source_row_{tag}"].astype(str))
        )
        frame.loc[hit, "alt_sources"] = [
            ";".join(x for x in (a, b) if x)
            for a, b in zip(frame.loc[hit, "alt_sources"], refs.to_numpy(), strict=True)
        ]
    out = pd.concat([r, f], ignore_index=True).sort_values("date").reset_index(drop=True)
    if out["date"].duplicated().any():
        raise DedupeError("stitched usdinr has duplicate dates")
    return StitchResult(
        usdinr=out,
        overlap=ov,
        n_overlap=len(ov),
        n_mismatch=n_mis,
        max_abs_diff=float(ov["diff"].abs().max()) if len(ov) else 0.0,
        last_rbi_date=r["date"].max().date(),
        first_fbil_date=f["date"].min().date(),
    )


def log_returns(levels: pd.Series) -> pd.Series:
    """100 x ln(P_t / P_{t-1}) on consecutive rows of ``levels`` [D-002]."""
    return 100.0 * np.log(levels / levels.shift(1))


@dataclass
class SpliceEvidence:
    splice_return: float
    z: float
    window_mean: float
    window_sd: float
    n_window: int
    pct_rank: float
    returns: pd.DataFrame


def splice_return_evidence(
    usdinr: pd.DataFrame, first_fbil: dt.date, window: int
) -> SpliceEvidence:
    """z-score of the handover log return against ``window`` native FX returns each side."""
    s = usdinr.sort_values("date").reset_index(drop=True)
    s["r"] = log_returns(s["value"])
    idx = int(s.index[s["date"] == pd.Timestamp(first_fbil)][0])
    win = s.iloc[max(1, idx - window) : idx + window + 1]
    others = win.loc[win.index != idx, "r"].dropna()
    r0 = float(s.loc[idx, "r"])
    mu, sd = float(others.mean()), float(others.std(ddof=1))
    rank = float((others.abs() < abs(r0)).mean())
    return SpliceEvidence(
        splice_return=r0,
        z=(r0 - mu) / sd,
        window_mean=mu,
        window_sd=sd,
        n_window=len(others),
        pct_rank=rank,
        returns=win[["date", "value", "r", "administrator"]].reset_index(drop=True),
    )
