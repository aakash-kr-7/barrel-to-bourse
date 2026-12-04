"""B2/B11 raw union calendar, absence classification and the XBOM cross-check.

One row per calendar date from download_start to the latest native date of any
series. For every series: a presence flag and, when absent, a reason code
assigned mechanically from ``config/holidays/`` [D-030, D-043]:

========================  ==========================================================
WEEKEND                   Saturday or Sunday
NSE_HOLIDAY               equity absent on an NSE holiday (calendar NSE)
FBIL_NOT_PUBLISHED        USD/INR absent on a Mumbai bank holiday (calendar MUMBAI);
                          covers the RBI era too
UK_HOLIDAY                Brent absent on an England and Wales bank holiday
US_HOLIDAY                Brent or a US series absent on a US_FED / US_OPTIONS_RTH holiday
SOURCE_GAP                absent on a weekday that no calendar explains; each needs an
                          entry in config/gap_explanations.yaml
AFTER_LATEST              dated after the series' latest native observation (not yet
                          published in this snapshot)
SPECIAL_SESSION           row-level only: an NSE special session (Muhurat, budget,
                          weekend session) on which the other core series are absent
========================  ==========================================================
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from crn import paths

CALENDAR_SERIES = (
    "brent_usd",
    "usdinr",
    "n50_tri",
    "n500_tri",
    "n50_pri",
    "n500_pri",
    "usd_broad",
    "usdinr_fred",
    "vix",
)
CORE = ("brent_usd", "usdinr", "n50_tri", "n500_tri")
EQUITY = ("n50_tri", "n500_tri", "n50_pri", "n500_pri")
# Calendars that explain an absence, per series, checked in order.
SERIES_CALENDARS: dict[str, tuple[tuple[str, str], ...]] = {
    "brent_usd": (("UK_EW", "UK_HOLIDAY"), ("US_FED", "US_HOLIDAY")),
    "usdinr": (("MUMBAI", "FBIL_NOT_PUBLISHED"),),
    **{s: (("NSE", "NSE_HOLIDAY"),) for s in EQUITY},
    "usd_broad": (("US_FED", "US_HOLIDAY"), ("US_OPTIONS_RTH", "US_HOLIDAY")),
    "usdinr_fred": (("US_FED", "US_HOLIDAY"), ("US_OPTIONS_RTH", "US_HOLIDAY")),
    "vix": (("US_OPTIONS_RTH", "US_HOLIDAY"), ("US_FED", "US_HOLIDAY")),
}
# Row-level exclusion reason when several core series are absent [D-043].
ROW_PRIORITY = (
    "SPECIAL_SESSION",
    "WEEKEND",
    "NSE_HOLIDAY",
    "FBIL_NOT_PUBLISHED",
    "UK_HOLIDAY",
    "US_HOLIDAY",
    "SOURCE_GAP",
    "AFTER_LATEST",
)
REASON_CODES = (*ROW_PRIORITY,)


class CalendarError(ValueError):
    """A SOURCE_GAP has no explanation, or the union calendar does not reconcile."""


def load_holidays(holidays_dir: Path | None = None) -> pd.DataFrame:
    d = holidays_dir or paths.HOLIDAYS_DIR
    frames = [pd.read_csv(p, dtype=str) for p in sorted(d.glob("*.csv"))]
    h = pd.concat(frames, ignore_index=True)
    h["date"] = pd.to_datetime(h["date"])
    return h


def load_explanations(path: Path | None = None) -> dict[str, Any]:
    with (path or paths.CONFIG_DIR / "gap_explanations.yaml").open(encoding="utf-8") as fh:
        return yaml.safe_load(fh)


@dataclass
class UnionCalendar:
    table: pd.DataFrame
    gaps: pd.DataFrame  # one row per (date, series) SOURCE_GAP with its explanation


def _cal_sets(h: pd.DataFrame) -> dict[str, set[pd.Timestamp]]:
    return {c: set(g["date"]) for c, g in h.groupby("calendar")}


def build_union_calendar(
    present: dict[str, set[pd.Timestamp]],
    holidays: pd.DataFrame,
    start: dt.date,
    explanations: dict[str, Any],
    missing_markers: pd.DataFrame,
) -> UnionCalendar:
    """Classify every absence; fail if a SOURCE_GAP has no explanation."""
    latest = {s: max(v) for s, v in present.items()}
    end = max(latest.values())
    days = pd.date_range(pd.Timestamp(start), end, freq="D")
    cals = _cal_sets(holidays)
    names = (
        holidays.assign(tag=holidays["calendar"] + ": " + holidays["name"].fillna(""))
        .groupby("date")["tag"]
        .apply(lambda s: "; ".join(sorted(s)))
    )
    nse_special = cals.get("NSE_SPECIAL", set())
    nse_hol = cals.get("NSE", set())
    marker = {(r.series, r.date) for r in missing_markers.itertuples()}

    rows: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    for d in days:
        row: dict[str, Any] = {"date": d, "weekday": d.strftime("%a")}
        for s in CALENDAR_SERIES:
            if d in present[s]:
                row[f"{s}_present"] = True
                row[f"{s}_absence"] = ""
                continue
            row[f"{s}_present"] = False
            if d > latest[s]:
                code = "AFTER_LATEST"
            elif d.weekday() >= 5:
                code = "WEEKEND"
            else:
                code = "SOURCE_GAP"
                for cal, c in SERIES_CALENDARS[s]:
                    if d in cals.get(cal, set()):
                        code = c
                        break
            row[f"{s}_absence"] = code
            if code == "SOURCE_GAP":
                gaps.append(dict(date=d, series=s))
        core_present = [row[f"{s}_present"] for s in CORE]
        row["aligned"] = all(core_present)
        if row["aligned"]:
            row["exclusion_reason"] = ""
        elif d in nse_special and row["n50_tri_present"]:
            row["exclusion_reason"] = "SPECIAL_SESSION"
        else:
            codes = {row[f"{s}_absence"] for s in CORE if not row[f"{s}_present"]}
            row["exclusion_reason"] = next(c for c in ROW_PRIORITY if c in codes)
        row["calendar_entries"] = names.get(d, "")
        rows.append(row)
    table = pd.DataFrame(rows)

    # --- explanations -----------------------------------------------------------
    by_date: dict[tuple[pd.Timestamp, str], dict[str, Any]] = {}
    for e in explanations.get("dates", []):
        for s in e["series"]:
            by_date[(pd.Timestamp(e["date"]), s)] = e
    out_gaps = []
    unexplained = []
    for g in gaps:
        d, s = g["date"], g["series"]
        hit: dict[str, Any] | None = by_date.get((d, s))
        rule_id = f"date:{d.date()}" if hit else ""
        if hit is None:
            for rule in explanations.get("rules", []):
                if s not in rule["series"]:
                    continue
                applies = (rule["when"] == "publisher_missing_marker" and (s, d) in marker) or (
                    rule["when"] == "nse_holiday_same_day" and d in nse_hol
                )
                if applies:
                    hit, rule_id = rule, rule["id"]
                if hit:
                    break
        if hit is None:
            unexplained.append(f"{d.date()} {s}")
            continue
        out_gaps.append(
            dict(
                date=d,
                series=s,
                explanation_id=rule_id,
                status=hit["status"],
                explanation=" ".join(str(hit["explanation"]).split()),
            )
        )
    if unexplained:
        raise CalendarError(
            "unexplained SOURCE_GAPs (add config/gap_explanations.yaml entries or list "
            "them as blockers):\n  " + "\n  ".join(unexplained)
        )
    gap_df = pd.DataFrame(
        out_gaps, columns=["date", "series", "explanation_id", "status", "explanation"]
    )
    notes = (
        gap_df.assign(t=gap_df["series"] + " [" + gap_df["explanation_id"] + "]")
        .groupby("date")["t"]
        .apply(lambda s: "; ".join(s))
    )
    table["source_gap_explanations"] = table["date"].map(notes).fillna("")
    return UnionCalendar(table=table, gaps=gap_df)


def xbom_crosscheck(
    nse_dates: set[pd.Timestamp], holidays: pd.DataFrame, start: dt.date, end: dt.date
) -> pd.DataFrame:
    """Compare native NSE sessions with exchange_calendars XBOM regular sessions."""
    import exchange_calendars as xc

    cal = xc.get_calendar("XBOM", start=str(start), end=str(end))
    xbom = set(cal.sessions_in_range(str(start), str(end)))
    nse = {d for d in nse_dates if pd.Timestamp(start) <= d <= pd.Timestamp(end)}
    cals = _cal_sets(holidays)
    special = (
        holidays.loc[holidays["calendar"] == "NSE_SPECIAL"].set_index("date")["name"].to_dict()
    )
    rows = []
    for d in sorted(nse - xbom):
        why = (
            f"NSE special session ({special[d]}), not a regular XBOM session"
            if d in special
            else "UNEXPLAINED"
        )
        rows.append(dict(date=d, side="NSE session, XBOM closed", explanation=why))
    for d in sorted(xbom - nse):
        why = "NSE holiday per nse.csv" if d in cals.get("NSE", set()) else "UNEXPLAINED"
        rows.append(dict(date=d, side="XBOM session, NSE closed", explanation=why))
    return pd.DataFrame(rows, columns=["date", "side", "explanation"])


def audit_summary(table: pd.DataFrame, analysis_start: dt.date, cutoff: dt.date) -> pd.DataFrame:
    """Excluded dates by reason by year, with the union = aligned + excluded check.

    ``aligned_in_sample`` counts aligned rows inside analysis_start..cutoff.
    """
    t = table.copy()
    t["year"] = t["date"].dt.year
    in_sample = (t["date"] >= pd.Timestamp(analysis_start)) & (t["date"] <= pd.Timestamp(cutoff))
    t["aligned_in_sample"] = t["aligned"] & in_sample
    rows = []
    for year, g in t.groupby("year"):
        rec: dict[str, Any] = {
            "year": str(year),
            "union_rows": len(g),
            "aligned_rows": int(g["aligned"].sum()),
            "aligned_in_sample": int(g["aligned_in_sample"].sum()),
        }
        for code in REASON_CODES:
            rec[f"excluded_{code.lower()}"] = int((g["exclusion_reason"] == code).sum())
        rec["excluded_rows"] = int((~g["aligned"]).sum())
        rec["reconciles"] = rec["union_rows"] == rec["aligned_rows"] + rec["excluded_rows"]
        rows.append(rec)
    out = pd.DataFrame(rows)
    total = {c: out[c].sum() if c not in ("year", "reconciles") else "" for c in out.columns}
    total["year"] = "total"
    total["reconciles"] = bool(
        total["union_rows"] == total["aligned_rows"] + total["excluded_rows"]
    )
    out = pd.concat([out, pd.DataFrame([total])], ignore_index=True)
    out["reconciles"] = out["reconciles"].astype(bool)
    if not out["reconciles"].all():
        raise CalendarError("calendar reconciliation failed: union != aligned + excluded")
    excl_sum = out[[f"excluded_{c.lower()}" for c in REASON_CODES]].sum(axis=1)
    if not (excl_sum == out["excluded_rows"]).all():
        raise CalendarError("calendar reconciliation failed: reasons do not sum to excluded")
    return out
