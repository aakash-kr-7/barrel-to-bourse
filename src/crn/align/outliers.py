"""B6 outlier audit: flag, re-check against the raw row and a second source.

Flags on the aligned daily panel (in-sample rows only):

* ``|z| > z_abs`` where z is computed per series on in-sample daily log returns
  (mean and sample standard deviation over the same rows), or
* ``|r| > return_abs_pct`` (log return x 100).

Stale runs: ``stale_run`` or more identical consecutive levels on the series'
own native calendar.

For every flag the module (1) re-reads the raw file named in the row's
provenance, checks its SHA-256 against the manifest, re-parses it and confirms
that the level at ``source_row`` is the level used, for both ends of the
return; (2) consults a second source: DEXINUS for USD/INR, the other Nifty index
and the PRI/TRI twin for equities, the components for Brent-INR, and the
event anchor list (+/- 3 calendar days) for every series. The status is set
from those checks; nothing is edited here [D-041]. VIX is local-only and not
audited in this tracked log [D-027].
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from crn import paths
from crn.ingest.parsers import parse_file

OUTLIER_SERIES = (
    "brent_usd",
    "usdinr",
    "brent_inr",
    "n50_tri",
    "n500_tri",
    "n50_pri",
    "n500_pri",
    "usd_broad",
)
OUTLIER_COLUMNS = [
    "date",
    "series",
    "return_pct",
    "z",
    "rule",
    "level_prev",
    "level",
    "prev_date",
    "gap_days",
    "source_prev",
    "source",
    "raw_row_check",
    "second_source",
    "second_source_detail",
    "event_anchor",
    "run_start",
    "run_length",
    "status",
    "action",
]
STATUSES = (
    "real_move_second_source",
    "real_move_event_anchor",
    "derived_components_confirmed",
    "raw_confirmed_single_source",
    "stale_run_raw_confirmed",
    "raw_mismatch",
)
TWIN = {
    "n50_tri": "n500_tri",
    "n500_tri": "n50_tri",
    "n50_pri": "n500_pri",
    "n500_pri": "n50_pri",
}
PRI_TRI = {
    "n50_tri": "n50_pri",
    "n50_pri": "n50_tri",
    "n500_tri": "n500_pri",
    "n500_pri": "n500_tri",
}
VALUE_COL = {"n50_pri": "close", "n500_pri": "close"}


@dataclass
class OutlierAudit:
    log: pd.DataFrame
    stats: pd.DataFrame  # per series: n, mean, sd used for z


def _raw_series_for(series: str, source_file: str) -> str:
    if series == "usdinr":
        return "usdinr_fbil" if source_file.startswith("fx/fbil/") else "usdinr_rbi"
    return series


class RawRowChecker:
    """Re-parse raw files on demand (cached) and look up a level by source row."""

    def __init__(self, raw_dir: Path | None = None, manifest: pd.DataFrame | None = None):
        self.raw = raw_dir or paths.RAW_DIR
        man = manifest if manifest is not None else pd.read_csv(paths.RAW_MANIFEST_CSV, dtype=str)
        self.sha = dict(zip(man["source_file"], man["sha256"], strict=True))
        self._cache: dict[tuple[str, str], dict[int, float]] = {}

    def level(self, series: str, src: str) -> tuple[float | None, str]:
        """Level at ``src`` = 'file#row'; returns (value, note)."""
        if not src:
            return None, "no provenance"
        file_part, row = src.rsplit("#", 1)
        disk = file_part.split("!", 1)[0]
        rid = _raw_series_for(series, disk)
        key = (rid, disk)
        if key not in self._cache:
            import hashlib

            payload = (self.raw / disk).read_bytes()
            got = hashlib.sha256(payload).hexdigest()
            want = self.sha.get(disk)
            if want != got:
                return None, f"sha256 mismatch for {disk}"
            p = parse_file(rid, payload, disk, got)
            col = VALUE_COL.get(rid, "value")
            self._cache[key] = dict(
                zip(p.frame["source_row"].astype(int), p.frame[col].astype(float), strict=True)
            )
        v = self._cache[key].get(int(row))
        return v, "ok" if v is not None else f"row {row} not found in {disk}"


def _event_near(d: pd.Timestamp, anchors: pd.DataFrame, days: int = 3) -> str:
    if anchors.empty:
        return ""
    near = anchors.loc[(anchors["date"] - d).abs() <= pd.Timedelta(days=days)]
    return "; ".join(f"{r.date.date()} {r.title}" for r in near.itertuples())


def _return_on(df: pd.DataFrame, col: str, d0: pd.Timestamp, d1: pd.Timestamp) -> float | None:
    s = df.set_index("date")[col]
    if d0 in s.index and d1 in s.index:
        return float(100.0 * np.log(s[d1] / s[d0]))
    return None


def audit(
    panel: pd.DataFrame,
    native: dict[str, pd.DataFrame],
    dexinus: pd.DataFrame,
    anchors: pd.DataFrame,
    z_abs: float,
    return_abs_pct: float,
    stale_run: int,
    checker: RawRowChecker | None = None,
) -> OutlierAudit:
    """Build the outlier log and the stale-run log (pure apart from raw reads)."""
    p = panel.sort_values("date").reset_index(drop=True)
    p["prev_date"] = p["date"].shift(1)
    ins = p.loc[p["in_sample"]]
    chk = checker or RawRowChecker()
    rows: list[dict[str, Any]] = []
    stats = []
    for s in OUTLIER_SERIES:
        r = ins[f"r_{s}"].dropna()
        mu, sd = float(r.mean()), float(r.std(ddof=1))
        stats.append(dict(series=s, n=len(r), mean=mu, sd=sd))
        z = (ins[f"r_{s}"] - mu) / sd
        flag = (z.abs() > z_abs) | (ins[f"r_{s}"].abs() > return_abs_pct)
        for i in ins.index[flag.fillna(False)]:
            rows.append(
                _check_row(
                    p, i, s, float(z[i]), z_abs, return_abs_pct, native, dexinus, anchors, chk
                )
            )
    rows.extend(stale_runs(native, stale_run, chk))
    log = pd.DataFrame(rows, columns=OUTLIER_COLUMNS)
    log = log.sort_values(["date", "series", "rule"]).reset_index(drop=True)
    return OutlierAudit(log=log, stats=pd.DataFrame(stats))


def _check_row(
    p: pd.DataFrame,
    i: int,
    s: str,
    z: float,
    z_abs: float,
    r_abs: float,
    native: dict[str, pd.DataFrame],
    dexinus: pd.DataFrame,
    anchors: pd.DataFrame,
    chk: RawRowChecker,
) -> dict[str, Any]:
    row = p.loc[i]
    prev = p.loc[i - 1]
    r = float(row[f"r_{s}"])
    tests = ((f"|z|>{z_abs:g}", abs(z) > z_abs), (f"|r|>{r_abs:g}", abs(r) > r_abs))
    rule = " & ".join(x for x, ok in tests if ok)
    d0, d1 = prev["date"], row["date"]

    # (1) raw-row re-check of both ends.
    parts = ["brent_usd", "usdinr"] if s == "brent_inr" else [s]
    notes, ok_all = [], True
    for part in parts:
        for when, rr in (("prev", prev), ("cur", row)):
            v, note = chk.level(part, rr[f"src_{part}"])
            good = v is not None and np.isclose(v, rr[part], rtol=0, atol=1e-9)
            ok_all &= bool(good)
            if not good:
                notes.append(f"{part} {when}: {note}; raw={v} used={rr[part]}")
    raw_check = "confirmed" if ok_all else "MISMATCH: " + "; ".join(notes)
    src_prev = " | ".join(str(prev[f"src_{x}"]) for x in parts)
    src_cur = " | ".join(str(row[f"src_{x}"]) for x in parts)

    # (2) second source.
    second, detail = "", ""
    if s == "usdinr":
        alt = _return_on(dexinus, "value", d0, d1)
        second = "DEXINUS (FRB H.10, noon New York)"
        if alt is None:
            detail = "DEXINUS lacks one of the two dates"
        else:
            agree = np.sign(alt) == np.sign(r)
            word = "agrees" if agree else "differs"
            detail = f"DEXINUS return {alt:+.3f}% over the same dates; sign {word}"
    elif s in TWIN:
        alt_t = float(row[f"r_{TWIN[s]}"])
        alt_p = float(row[f"r_{PRI_TRI[s]}"])
        second = f"{TWIN[s]} and {PRI_TRI[s]} (separate NSE index files)"
        detail = f"{TWIN[s]} {alt_t:+.3f}%, {PRI_TRI[s]} {alt_p:+.3f}%"
    elif s == "brent_inr":
        second = "components brent_usd and usdinr"
        detail = f"brent_usd {row['r_brent_usd']:+.3f}%, usdinr {row['r_usdinr']:+.3f}%"
    elif s == "brent_usd":
        second = "EIA RBRTEd.xls repeat retrieval"
        detail = "byte-identical repeat; no independent daily Brent source [D-038]"
    elif s == "usd_broad":
        second = "H.10 repeat retrieval"
        detail = "byte-identical repeat; no independent broad-dollar source"
    event = _event_near(d1, anchors)

    # Status.
    if not ok_all:
        status = "raw_mismatch"
    elif (s == "usdinr" and "agrees" in detail) or (
        s in TWIN
        and np.sign(row[f"r_{TWIN[s]}"]) == np.sign(r)
        and np.sign(row[f"r_{PRI_TRI[s]}"]) == np.sign(r)
    ):
        status = "real_move_second_source"
    elif s == "brent_inr":
        status = "derived_components_confirmed"
    elif event:
        status = "real_move_event_anchor"
    else:
        status = "raw_confirmed_single_source"
    action = "kept" if status != "raw_mismatch" else "REVIEW: exclude the bad raw value"
    return dict(
        date=d1,
        series=s,
        return_pct=r,
        z=z,
        rule=rule,
        level_prev=float(prev[s]),
        level=float(row[s]),
        prev_date=d0,
        gap_days=int(row["gap_days"]),
        source_prev=src_prev,
        source=src_cur,
        raw_row_check=raw_check,
        second_source=second,
        second_source_detail=detail,
        event_anchor=event,
        run_start=pd.NaT,
        run_length=pd.NA,
        status=status,
        action=action,
    )


def stale_runs(
    native: dict[str, pd.DataFrame], min_run: int, chk: RawRowChecker
) -> list[dict[str, Any]]:
    """Runs of >= min_run identical consecutive levels on each native calendar."""
    out: list[dict[str, Any]] = []
    for s in sorted(native):
        df = native[s]
        col = VALUE_COL.get(s, "value")
        d = df.sort_values("date").reset_index(drop=True)
        v = d[col].to_numpy()
        run_id = np.concatenate([[0], np.cumsum(v[1:] != v[:-1])])
        for _, g in d.groupby(run_id):
            if len(g) < min_run:
                continue
            srcs = (g["source_file"].astype(str) + "#" + g["source_row"].astype(str)).tolist()
            ok = all(
                (lv := chk.level(s, x)[0]) is not None and np.isclose(lv, g[col].iloc[0], atol=1e-9)
                for x in srcs
            )
            out.append(
                dict(
                    date=g["date"].iloc[-1],
                    series=s,
                    return_pct=np.nan,
                    z=np.nan,
                    rule=f"stale_run>={min_run}",
                    level_prev=float(g[col].iloc[0]),
                    level=float(g[col].iloc[-1]),
                    prev_date=g["date"].iloc[0],
                    gap_days=pd.NA,
                    source_prev=srcs[0],
                    source="; ".join(srcs[1:]),
                    raw_row_check="confirmed" if ok else "MISMATCH",
                    second_source="",
                    second_source_detail="no independent source to test "
                    "whether the publisher repeated a stale assessment",
                    event_anchor="",
                    run_start=g["date"].iloc[0],
                    run_length=len(g),
                    status="stale_run_raw_confirmed" if ok else "raw_mismatch",
                    action="kept; REVIEW-P03" if ok else "REVIEW: exclude the bad raw value",
                )
            )
    return out


def load_anchors(path: Path | None = None) -> pd.DataFrame:
    a = pd.read_csv(path or paths.EVENT_ANCHOR_LIST_CSV, dtype=str)
    a["date"] = pd.to_datetime(a["date"])
    return a[["date", "title"]]
