"""`crn align`: interim series -> cutoff, calendar audit, aligned panel, final files.

Reads only ``data/interim/`` (written by ``crn data``) and ``config/``. Writes:

* ``build/results/cutoffs.json`` (B1), ``kpi_levels.parquet`` (B8),
  ``ffill_exhibit.csv`` (B7, quarantined);
* ``data/final/raw_union_calendar.csv``, ``calendar_audit_summary.csv``,
  ``calendar_xbom_differences.csv``, ``source_gap_explanations.csv`` (B2, B11);
* ``data/final/dataset_daily.csv|.parquet``, ``dataset_daily_native_nse.parquet``
  (B3), ``dataset_weekly|monthly|annual_fy|annual_cy.csv`` and the two annual
  YTD files (B5), ``outlier_log.csv`` (B6);
* ``data/final/local/dataset_daily_vix.csv`` (VIX on the aligned dates; local only,
  D-027);
* ``data/final/data_dictionary.csv``, ``docs/data_dictionary.md`` (B9) and the
  Excel bundle (B10);
* facts ``data.native_latest.*``, ``data.analytical_cutoff.*``, ``data.calendar.*``,
  ``data.panel.*``, ``data.outliers.*``, ``data.ffill_exhibit.*``, ``kpi.*``.

CSV output is deterministic: fixed column order, sorted rows, ISO dates, ``\\n``
line endings, shortest round-trip float text, no timestamps.
"""

from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from crn import paths
from crn.align import calendar as cal
from crn.align import ffill_exhibit as ffx
from crn.align import kpi as kpimod
from crn.align import outliers as outl
from crn.align import panel as pnl
from crn.align import resample as rs
from crn.config import StudyConfig, load_config
from crn.ingest.pipeline import read_interim
from crn.ingest.sources import load_sources, load_validation

PASS_ID = "P02"
FX_NOTE = "USD/INR is INR per 1 USD; a positive return means the rupee weakens."
NATIVE_SERIES = (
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
CORE = pnl.CORE_LEVELS


class AlignError(RuntimeError):
    """An align-stage gate failed."""


# --------------------------------------------------------------------------------
# I/O helpers
# --------------------------------------------------------------------------------


def write_csv(df: pd.DataFrame, path: Path) -> Path:
    """Deterministic CSV: ISO dates, '\\n' endings, repr floats, UTF-8 without BOM."""
    path.parent.mkdir(parents=True, exist_ok=True)
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = out[c].dt.strftime("%Y-%m-%d").fillna("")
    out.to_csv(path, index=False, lineterminator="\n", encoding="utf-8")
    return path


def write_parquet(df: pd.DataFrame, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return path


def load_native(interim_dir: Path | None = None) -> dict[str, pd.DataFrame]:
    out: dict[str, pd.DataFrame] = {}
    for sid in NATIVE_SERIES:
        if sid == "vix":
            d = interim_dir / "local" if interim_dir else paths.INTERIM_LOCAL_DIR
            out[sid] = pd.read_parquet(d / "vix.parquet")
        else:
            out[sid] = read_interim(sid, interim_dir)
        out[sid]["date"] = pd.to_datetime(out[sid]["date"])
    return out


# --------------------------------------------------------------------------------
# B1 cutoff
# --------------------------------------------------------------------------------


def native_latest(native: dict[str, pd.DataFrame]) -> dict[str, dt.date]:
    return {s: native[s]["date"].max().date() for s in NATIVE_SERIES}


def cutoffs_payload(latest: dict[str, dt.date], snapshot: dt.date) -> dict[str, Any]:
    cutoff = min(latest[s] for s in CORE)
    binding = sorted(s for s in CORE if latest[s] == cutoff)
    return {
        "analytical_cutoff": cutoff.isoformat(),
        "binding_series": binding,
        "core_series": list(CORE),
        "generated_by": "crn align (P02); do not hand-edit",
        "native_latest": {s: latest[s].isoformat() for s in sorted(latest)},
        "rule": "analytical_cutoff = min native latest date over the four core series [D-031]",
        "snapshot_date": snapshot.isoformat(),
    }


def write_cutoffs(payload: dict[str, Any], path: Path | None = None) -> Path:
    p = path or paths.CUTOFFS_JSON
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True)
        fh.write("\n")
    return p


# --------------------------------------------------------------------------------
# column orders
# --------------------------------------------------------------------------------

DAILY_COLUMNS = [
    "date",
    "in_sample",
    "gap_days",
    "brent_usd",
    "usdinr",
    "brent_inr",
    "n50_tri",
    "n500_tri",
    "n50_pri",
    "n500_pri",
    "n50_open",
    "n500_open",
    "usd_broad",
    "usd_broad_missing",
    "r_brent_usd",
    "r_usdinr",
    "r_brent_inr",
    "r_n50_tri",
    "r_n500_tri",
    "r_n50_pri",
    "r_n500_pri",
    "r_usd_broad",
    "n50_open_valid",
    "n50_gap_valid",
    "n50_open_eq_prev_close",
    "r_n50_overnight",
    "r_n50_intraday",
    "n500_open_valid",
    "n500_gap_valid",
    "n500_open_eq_prev_close",
    "r_n500_overnight",
    "r_n500_intraday",
    "usdinr_administrator",
    "src_brent_usd",
    "src_usdinr",
    "src_n50_tri",
    "src_n500_tri",
    "src_n50_pri",
    "src_n500_pri",
    "src_usd_broad",
]
NATIVE_NSE_COLUMNS = [
    "date",
    "in_sample",
    "in_aligned_panel",
    "gap_days",
    "n50_tri",
    "n50_pri",
    "n50_open",
    "n50_high",
    "n50_low",
    "n500_tri",
    "n500_pri",
    "n500_open",
    "n500_high",
    "n500_low",
    "r_n50_tri",
    "r_n50_pri",
    "r_n500_tri",
    "r_n500_pri",
    "n50_open_valid",
    "n50_open_eq_prev_close",
    "r_n50_overnight",
    "r_n50_intraday",
    "n500_open_valid",
    "n500_open_eq_prev_close",
    "r_n500_overnight",
    "r_n500_intraday",
    "src_n50_tri",
    "src_n50_pri",
    "src_n500_tri",
    "src_n500_pri",
]
VIX_COLUMNS = ["date", "in_sample", "vix", "vix_missing", "r_vix", "src_vix"]


def vix_on_aligned(aligned: pd.DataFrame, vix: pd.DataFrame) -> pd.DataFrame:
    """VIX on the aligned dates: NaN and flagged where Cboe has no close [D-046]."""
    v = vix[["date", "value"]].rename(columns={"value": "vix"})
    v["src_vix"] = vix["source_file"].astype(str) + "#" + vix["source_row"].astype(str)
    out = aligned[["date", "in_sample"]].merge(v, on="date", how="left", validate="one_to_one")
    out["vix_missing"] = out["vix"].isna()
    out["src_vix"] = out["src_vix"].fillna("")
    out["r_vix"] = pnl.log_ret(out["vix"], out["vix"].shift(1))
    return out[VIX_COLUMNS]


# --------------------------------------------------------------------------------
# the run
# --------------------------------------------------------------------------------


@dataclass
class AlignBuild:
    cutoffs: dict[str, Any]
    cutoff: dt.date
    union: cal.UnionCalendar
    audit: pd.DataFrame
    xbom: pd.DataFrame
    daily: pd.DataFrame
    native_nse: pd.DataFrame
    vix: pd.DataFrame
    resampled: dict[str, rs.Resampled]
    outliers: outl.OutlierAudit
    exhibit: ffx.Exhibit
    kpi: pd.DataFrame
    identity_max: float
    written: list[Path] = field(default_factory=list)


def build_align(
    cfg: StudyConfig | None = None,
    interim_dir: Path | None = None,
    raw_dir: Path | None = None,
) -> AlignBuild:
    """Compute every align output in memory (no writes)."""
    c = cfg or load_config()
    src = load_sources()
    val = load_validation()
    snapshot = dt.date.fromisoformat(str(src.raw["as_of_ist"]))
    native = load_native(interim_dir)
    latest = native_latest(native)
    cut = cutoffs_payload(latest, snapshot)
    cutoff = dt.date.fromisoformat(cut["analytical_cutoff"])
    if c.sample.analytical_cutoff != "auto" and c.sample.analytical_cutoff != cutoff:
        raise AlignError(
            f"study.yaml fixes analytical_cutoff={c.sample.analytical_cutoff}, but the data "
            f"give {cutoff}"
        )
    start = c.sample.download_start
    a_start = c.sample.analysis_start

    # B2 union calendar.
    mm_path = (interim_dir or paths.INTERIM_DIR) / "missing_markers.csv"
    markers = pd.read_csv(mm_path, dtype=str)
    markers["date"] = pd.to_datetime(markers["date"])
    holidays = cal.load_holidays()
    present = {s: set(native[s]["date"]) for s in cal.CALENDAR_SERIES}
    union = cal.build_union_calendar(present, holidays, start, cal.load_explanations(), markers)
    xbom = cal.xbom_crosscheck(present["n50_tri"], holidays, start, max(latest.values()))
    if (xbom["explanation"] == "UNEXPLAINED").any():
        raise AlignError("NSE vs XBOM differences without an explanation:\n" + xbom.to_string())
    audit = cal.audit_summary(union.table, a_start, cutoff)

    # B3/B4 aligned panel.
    daily = pnl.build_aligned(native, a_start, cutoff, start)
    identity_max = pnl.check_identity(daily)
    cal_aligned = set(union.table.loc[union.table["aligned"], "date"])
    if set(daily["date"]) != {d for d in cal_aligned if d <= pd.Timestamp(cutoff)}:
        raise AlignError("aligned panel dates differ from the union calendar's aligned rows")
    daily = daily[DAILY_COLUMNS]
    native_nse = pnl.build_native_nse(native, set(daily["date"]), a_start, cutoff)
    native_nse = native_nse.loc[native_nse["date"] <= pd.Timestamp(cutoff)]
    native_nse = native_nse[NATIVE_NSE_COLUMNS].reset_index(drop=True)
    vix = vix_on_aligned(daily, native["vix"])

    # B5 resampling.
    resampled = {f: rs.resample(daily, f, a_start, cutoff) for f in rs.FREQS}

    # B6 outliers.
    o = val["outliers"]
    checker = outl.RawRowChecker(raw_dir)
    audit_o = outl.audit(
        daily,
        {s: native[s] for s in outl.OUTLIER_SERIES if s in native},
        native["usdinr_fred"],
        outl.load_anchors(),
        float(o["z_abs"]),
        float(o["return_abs_pct"]),
        int(o["stale_run"]),
        checker,
    )
    if (audit_o.log["status"] == "raw_mismatch").any():
        raise AlignError("outlier audit found a raw-row mismatch; see outlier_log")

    # B7, B8.
    exhibit = ffx.build_exhibit(daily, native, start, a_start, cutoff)
    kpi = kpimod.kpi_levels(daily, native)
    return AlignBuild(
        cutoffs=cut,
        cutoff=cutoff,
        union=union,
        audit=audit,
        xbom=xbom,
        daily=daily,
        native_nse=native_nse,
        vix=vix,
        resampled=resampled,
        outliers=audit_o,
        exhibit=exhibit,
        kpi=kpi,
        identity_max=identity_max,
    )


def final_tables(b: AlignBuild) -> dict[str, pd.DataFrame]:
    """Every tabular final file, keyed by its path relative to the repository root."""
    t: dict[str, pd.DataFrame] = {
        "data/final/raw_union_calendar.csv": b.union.table,
        "data/final/calendar_audit_summary.csv": b.audit,
        "data/final/calendar_xbom_differences.csv": b.xbom,
        "data/final/source_gap_explanations.csv": b.union.gaps,
        "data/final/dataset_daily.csv": b.daily,
        "data/final/dataset_daily.parquet": b.daily,
        "data/final/dataset_daily_native_nse.parquet": b.native_nse,
        "data/final/dataset_weekly.csv": b.resampled["weekly"].table,
        "data/final/dataset_monthly.csv": b.resampled["monthly"].table,
        "data/final/dataset_annual_fy.csv": b.resampled["annual_fy"].table,
        "data/final/dataset_annual_fy_ytd.csv": b.resampled["annual_fy"].ytd,
        "data/final/dataset_annual_cy.csv": b.resampled["annual_cy"].table,
        "data/final/dataset_annual_cy_ytd.csv": b.resampled["annual_cy"].ytd,
        "data/final/outlier_log.csv": b.outliers.log,
        "data/final/local/dataset_daily_vix.csv": b.vix,
        "build/results/kpi_levels.parquet": b.kpi,
    }
    return t


def write_align(b: AlignBuild, root: Path | None = None) -> list[Path]:
    """Write cutoffs.json, every final table and the exhibit CSV."""
    r = root or paths.ROOT
    out = [write_cutoffs(b.cutoffs, r / "build/results/cutoffs.json")]
    for rel, df in final_tables(b).items():
        p = r / rel
        out.append(write_parquet(df, p) if rel.endswith(".parquet") else write_csv(df, p))
    out.append(write_csv(b.exhibit.correlations, r / "build/results/ffill_exhibit.csv"))
    out.append(write_csv(b.exhibit.zeros, r / "build/results/ffill_exhibit_zeros.csv"))
    b.written = out
    return out


# --------------------------------------------------------------------------------
# facts
# --------------------------------------------------------------------------------


def register_align_facts(b: AlignBuild, staging_dir: Path | None = None) -> list[str]:
    """Stage the P02 align facts (B1, B7, B8, B11 and panel/outlier counts)."""
    from crn import facts as F

    ids: list[str] = []

    def reg(fid: str, value: Any, kind: str, unit: str, method: str, src: str, **kw: Any) -> None:
        F.register(
            fid,
            value,
            unit=unit,
            kind=kind,
            method=method,
            source_table=src,
            pass_id=PASS_ID,
            staging_dir=staging_dir,
            **kw,
        )
        ids.append(fid)

    cj = "build/results/cutoffs.json"
    for s, d in b.cutoffs["native_latest"].items():
        if s == "vix":
            continue  # VIX dates are fine, but keep every VIX-derived fact local [D-027]
        reg(
            f"data.native_latest.daily.{s}",
            d,
            "date",
            "date",
            "Latest date with a native observation in the raw snapshot",
            cj,
            notes="D-031",
        )
    reg(
        "data.analytical_cutoff.daily.core",
        b.cutoffs["analytical_cutoff"],
        "date",
        "date",
        "Minimum native latest date over brent_usd, usdinr, n50_tri and n500_tri; binding "
        "series: " + ", ".join(b.cutoffs["binding_series"]),
        cj,
        notes="D-031",
    )

    # B11 calendar.
    ca = "data/final/calendar_audit_summary.csv"
    tot = b.audit.loc[b.audit["year"] == "total"].iloc[0]
    for col, name in (
        ("union_rows", "union"),
        ("aligned_rows", "aligned"),
        ("aligned_in_sample", "aligned_in_sample"),
        ("excluded_rows", "excluded"),
    ):
        reg(
            f"data.calendar.rows.daily.{name}",
            int(tot[col]),
            "count",
            "dates",
            f"Raw union calendar: {col.replace('_', ' ')} (download_start to latest native date)",
            ca,
            notes="D-030; D-043",
        )
    for code in cal.REASON_CODES:
        reg(
            f"data.calendar.excluded.daily.{code.lower()}",
            int(tot[f"excluded_{code.lower()}"]),
            "count",
            "dates",
            f"Union-calendar dates excluded from the aligned panel with row reason {code}",
            ca,
            notes="D-043",
        )
    reg(
        "data.calendar.source_gaps.daily.explained",
        len(b.union.gaps),
        "count",
        "series-dates",
        "SOURCE_GAP absences (date x series) matched to config/gap_explanations.yaml",
        "data/final/source_gap_explanations.csv",
        notes="D-043; unexplained = 0 by construction (the build fails otherwise)",
    )
    reg(
        "data.calendar.xbom_diff.daily.nse",
        len(b.xbom),
        "count",
        "dates",
        "Dates on which native NSE sessions and exchange_calendars XBOM sessions differ "
        "(all explained)",
        "data/final/calendar_xbom_differences.csv",
        notes="D-043",
    )

    # Panel.
    dd = "data/final/dataset_daily.csv"
    reg(
        "data.panel.rows.daily.in_sample",
        int(b.daily["in_sample"].sum()),
        "count",
        "dates",
        "Aligned common dates from analysis_start to the analytical cutoff",
        dd,
        notes="D-003; D-018",
    )
    reg(
        "data.panel.identity.daily.max_abs_residual",
        b.identity_max,
        "statistic",
        "log return x100",
        "max |r_brent_inr - (r_brent_usd + r_usdinr)| over every aligned row",
        dd,
        n=int(b.daily["r_brent_inr"].notna().sum()),
        notes=f"Tolerance 1e-10. {FX_NOTE}",
    )
    reg(
        "data.panel.control_missing.daily.usd_broad",
        int(b.daily["usd_broad_missing"].sum()),
        "count",
        "dates",
        "Aligned dates with no H.10 broad dollar index value (left NaN and flagged)",
        dd,
        notes="D-046",
    )

    # Outliers.
    ol = "data/final/outlier_log.csv"
    for status, n in b.outliers.log["status"].value_counts().sort_index().items():
        reg(
            f"data.outliers.status.daily.{status}",
            int(n),
            "count",
            "flags",
            f"Outlier-log rows with status {status}",
            ol,
            notes="D-041",
        )

    # B7 exhibit.
    fe = "build/results/ffill_exhibit.csv"
    for r in b.exhibit.correlations.itertuples():
        reg(
            f"data.ffill_exhibit.{ffx.LAG_SLUG[r.lag]}.{r.pair}.{r.variant}",
            float(r.r),
            "correlation",
            "Pearson r",
            f"QUARANTINED exhibit: corr({r.x}_t, {r.y}_t+{r.lag}) of daily log returns, "
            f"{'inner-join common dates' if r.variant == 'inner' else 'forward-filled union'}"
            " calendar; 95% Fisher-z interval",
            fe,
            ci_low=float(r.ci_low),
            ci_high=float(r.ci_high),
            n=int(r.n),
            sample=f"{b.daily.loc[b.daily['in_sample'], 'date'].min().date()}..{b.cutoff}",
            notes=f"D-045; exhibit only, not an analysis result. {FX_NOTE}",
        )
    for z in b.exhibit.zeros.itertuples():
        reg(
            f"data.ffill_exhibit.zeros.{z.series}.artificial",
            int(z.artificial_zero_returns),
            "count",
            "returns",
            "Zero log returns created by forward-filling a level onto a date the series "
            "has no native observation",
            "build/results/ffill_exhibit_zeros.csv",
            n=int(z.n_rows_ffill),
            notes="D-045",
        )

    # B8 KPIs.
    kp = "build/results/kpi_levels.parquet"
    for k in b.kpi.itertuples():
        note = FX_NOTE if k.series == "usdinr" else None
        reg(
            f"kpi.level.native.{k.series}",
            float(k.latest_level),
            "level",
            "level",
            f"Latest native level ({k.latest_date.date()})",
            kp,
            notes=note,
        )
        reg(
            f"kpi.level.native_date.{k.series}",
            k.latest_date.date(),
            "date",
            "date",
            "Date of the latest native level",
            kp,
        )
        reg(
            f"kpi.ytd.cy2026.{k.series}",
            float(k.ytd_cy2026_pct),
            "pct_change",
            "%",
            f"Simple % change from the last 2025 common-date level "
            f"({k.cy2026_base_date.date()}) to the latest native level",
            kp,
            notes=note,
        )
        reg(
            f"kpi.ytd.fy27.{k.series}",
            float(k.ytd_fy27_pct),
            "pct_change",
            "%",
            f"Simple % change from the last FY26 common-date level "
            f"({k.fy27_base_date.date()}) to the latest native level",
            kp,
            notes=note,
        )
    return ids


# --------------------------------------------------------------------------------
# `crn align`
# --------------------------------------------------------------------------------

ALIGN_FACT_PREFIXES = (
    "data.native_latest.",
    "data.analytical_cutoff.",
    "data.calendar.",
    "data.panel.",
    "data.outliers.",
    "data.ffill_exhibit.",
    "kpi.",
)


def clear_align_facts(staging_dir: Path | None = None) -> None:
    """Drop this stage's facts from the P02 staging file so a rerun leaves no stale IDs."""
    p = (staging_dir or paths.FACTS_STAGING_DIR) / f"{PASS_ID}.json"
    if not p.exists():
        return
    with p.open(encoding="utf-8") as fh:
        payload = json.load(fh)
    payload["facts"] = {
        k: v for k, v in payload["facts"].items() if not k.startswith(ALIGN_FACT_PREFIXES)
    }
    with p.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True, ensure_ascii=False)
        fh.write("\n")


def run_align(root: Path | None = None, staging_dir: Path | None = None) -> AlignBuild:
    """Build, write, document and register everything `crn align` owns."""
    from crn.align import dictionary as dic
    from crn.align import excel

    r = root or paths.ROOT
    b = build_align()
    write_align(b, r)

    spec = dic.load_spec()
    d = dic.build_dictionary(spec)
    dic.write_dictionary(d, r / "data/final/data_dictionary.csv", r / "docs/data_dictionary.md")
    src_raw = load_sources().raw
    sources_df = excel.sources_sheet(src_raw)
    manifest_df = pd.read_csv(paths.RAW_MANIFEST_CSV, dtype=str)
    actual = {
        rel: dic.file_columns(r / rel)
        for rel in [*final_tables(b), "data/final/data_dictionary.csv"]
    }
    actual["xlsx:sources"] = list(sources_df.columns)
    actual["xlsx:manifest"] = list(manifest_df.columns)
    problems = dic.coverage_problems(spec, actual)
    if problems:
        raise AlignError("data dictionary coverage:\n  " + "\n  ".join(problems))

    tables = {k: v for k, v in final_tables(b).items() if not k.endswith(".parquet")}
    tables["data/final/data_dictionary.csv"] = d.table
    tables["xlsx:sources"] = sources_df
    tables["xlsx:manifest"] = manifest_df
    excel.write_excel(
        tables, spec, src_raw, b.cutoffs, r / "data/final/crude_rupee_nifty_dataset.xlsx"
    )

    clear_align_facts(staging_dir)
    register_align_facts(b, staging_dir)
    return b
