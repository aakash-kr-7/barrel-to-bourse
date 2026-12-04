"""B10 Excel bundle: data/final/crude_rupee_nifty_dataset.xlsx.

Values only (no formulas), one header row frozen with an autofilter, number
formats per column type, fixed workbook timestamps. The README sheet is
generated from the dictionary spec and config/sources.yaml. VIX values are not
included (local only, D-027).
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from typing import Any

import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from crn import paths

SHEETS = (
    ("daily", "data/final/dataset_daily.csv"),
    ("weekly", "data/final/dataset_weekly.csv"),
    ("monthly", "data/final/dataset_monthly.csv"),
    ("annual_fy", "data/final/dataset_annual_fy.csv"),
    ("annual_cy", "data/final/dataset_annual_cy.csv"),
    ("raw_union_calendar", "data/final/raw_union_calendar.csv"),
    ("calendar_audit_summary", "data/final/calendar_audit_summary.csv"),
    ("outlier_log", "data/final/outlier_log.csv"),
    ("data_dictionary", "data/final/data_dictionary.csv"),
    ("sources", "xlsx:sources"),
    ("manifest", "xlsx:manifest"),
)
SOURCES_COLUMNS = [
    "series_id",
    "name",
    "publisher",
    "native_id",
    "series_page",
    "download_route",
    "raw_glob",
    "unit",
    "observation_clock",
    "cadence",
    "role",
    "licence",
]
HEADER_FILL = PatternFill("solid", fgColor="1F3A5F")
HEADER_FONT = Font(bold=True, color="FFFFFF")
FIXED_TIME = dt.datetime(2000, 1, 1)


def sources_sheet(sources_raw: dict[str, Any]) -> pd.DataFrame:
    rows = []
    for sid, s in sources_raw["series"].items():
        rows.append({c: ("" if c != "series_id" else sid) for c in SOURCES_COLUMNS})
        for c in SOURCES_COLUMNS[1:]:
            rows[-1][c] = " ".join(str(s.get(c, "") or "").split())
    return pd.DataFrame(rows, columns=SOURCES_COLUMNS)


def number_format(col: str, series: pd.Series) -> str | None:
    if (
        pd.api.types.is_datetime64_any_dtype(series)
        or col.endswith("date")
        or col
        in (
            "date",
            "period_start",
            "period_end_calendar",
            "run_start",
        )
    ):
        return "yyyy-mm-dd"
    if pd.api.types.is_bool_dtype(series):
        return None
    if pd.api.types.is_integer_dtype(series):
        return "0"
    if pd.api.types.is_float_dtype(series):
        if col.startswith("r_") or col in ("return_pct", "z"):
            return "0.0000"
        if "usdinr" in col or col == "usd_broad":
            return "0.0000"
        return "#,##0.00"
    return None


def _write_frame(ws: Any, df: pd.DataFrame) -> None:
    ws.append(list(df.columns))
    for cell in ws[1]:
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = Alignment(wrap_text=False, vertical="center")
    fmts = [number_format(c, df[c]) for c in df.columns]
    for row in df.itertuples(index=False):
        out: list[Any] = []
        for v in row:
            if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NaT:
                out.append(None)
            elif isinstance(v, pd.Timestamp):
                out.append(v.to_pydatetime().date())
            elif hasattr(v, "item"):
                out.append(v.item())
            elif v is pd.NA:
                out.append(None)
            else:
                out.append(v)
        ws.append(out)
    for j, (col, fmt) in enumerate(zip(df.columns, fmts, strict=True), start=1):
        letter = get_column_letter(j)
        width = max(len(str(col)), 10)
        if df[col].dtype == object and len(df):
            width = max(width, min(60, int(df[col].astype(str).str.len().quantile(0.9))))
        ws.column_dimensions[letter].width = width + 2
        if fmt:
            for (cell,) in ws.iter_rows(min_row=2, min_col=j, max_col=j):
                cell.number_format = fmt
    ws.freeze_panes = "A2"
    if len(df.columns):
        ws.auto_filter.ref = f"A1:{get_column_letter(len(df.columns))}{max(len(df) + 1, 1)}"


def readme_rows(
    spec: dict[str, Any], sources_raw: dict[str, Any], cutoffs: dict[str, Any]
) -> list[list[str]]:
    rows: list[list[str]] = [
        ["Crude-Rupee-Nifty compiled dataset"],
        [""],
        ["Snapshot date", str(cutoffs["snapshot_date"])],
        ["Analytical cutoff", f"{cutoffs['analytical_cutoff']} ({cutoffs['rule']})"],
        ["Sample", "Download from 2015-01-01 (warm-up); reported statistics from 2016-04-01"],
        ["FX sign", spec["fx_sign"]],
        ["Returns", "Log returns x 100 on consecutive aligned rows; gap_days shows spans"],
        [
            "Alignment",
            "Inner join of brent_usd, usdinr, n50_tri, n500_tri on dates all four have "
            "native values; nothing is forward-filled, interpolated or smoothed",
        ],
        [
            "Resampling",
            "Weekly, monthly and annual rows use the level on the last aligned date of the "
            "period (never period averages)",
        ],
        [
            "Provenance",
            "Every level carries src_<series> = raw file#row; the file's SHA-256 is in the "
            "manifest sheet",
        ],
        [
            "Licences",
            "NSE, RBI, FBIL and EIA values keep their publishers' terms; this workbook is for "
            "evaluation only. VIX is excluded (local only).",
        ],
        ["Generated by", "crn align from config/dictionary.yaml and config/sources.yaml"],
        [""],
        ["Sheet", "Contents", "Frequency"],
    ]
    for sheet, file in SHEETS:
        f = spec["files"][file]
        rows.append([sheet, f"{f['title']} ({file})", f["frequency"]])
    rows += [[""], ["Series", "Publisher", "Unit"]]
    for sid, s in sources_raw["series"].items():
        rows.append([sid, " ".join(str(s.get("publisher", "")).split()), str(s.get("unit", ""))])
    return rows


def write_excel(
    tables: dict[str, pd.DataFrame],
    spec: dict[str, Any],
    sources_raw: dict[str, Any],
    cutoffs: dict[str, Any],
    path: Path | None = None,
) -> Path:
    """``tables`` maps the dictionary file keys of SHEETS to frames."""
    p = path or paths.FINAL_DIR / "crude_rupee_nifty_dataset.xlsx"
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "README"
    for r in readme_rows(spec, sources_raw, cutoffs):
        ws.append(r)
    ws["A1"].font = Font(bold=True, size=14)
    ws.column_dimensions["A"].width = 24
    ws.column_dimensions["B"].width = 110
    ws.column_dimensions["C"].width = 60
    for sheet, key in SHEETS:
        _write_frame(wb.create_sheet(sheet), tables[key])
    wb.properties.created = FIXED_TIME
    wb.properties.modified = FIXED_TIME
    wb.properties.creator = "crn align"
    p.parent.mkdir(parents=True, exist_ok=True)
    wb.save(p)
    return p
