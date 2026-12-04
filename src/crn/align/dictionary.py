"""B9 data dictionary: expand ``config/dictionary.yaml`` into CSV and Markdown.

The YAML is the single spec. Every (file, column) pair resolves to exactly one
definition (see the header of the YAML for the lookup order); an unresolvable
column is an error, so a new column cannot ship undocumented.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from crn import paths

DERIVED = "derived (this project)"


class DictionaryError(ValueError):
    """A column has no definition, or the spec and the files disagree."""


@dataclass
class Dictionary:
    spec: dict[str, Any]
    table: pd.DataFrame


def load_spec(path: Path | None = None) -> dict[str, Any]:
    with (path or paths.DICTIONARY_YAML).open(encoding="utf-8") as fh:
        spec: dict[str, Any] = yaml.safe_load(fh)
    return spec


def _fmt(text: str, **kw: str) -> str:
    out = str(text)
    for k, v in kw.items():
        out = out.replace("{" + k + "}", v)
    return " ".join(out.split())


def _series_entry(spec: dict[str, Any], col: str, kind: str) -> dict[str, str] | None:
    series = spec["series"]
    tmpl = spec["series_templates"]
    role, sid = None, None
    if col in series:
        role, sid = "level", col
    elif col.startswith("r_") and col[2:] in series:
        role, sid = "return", col[2:]
    elif col.startswith("src_") and col[4:] in series:
        role, sid = "source", col[4:]
    if role is None or sid is None:
        return None
    s = series[sid]
    kw = dict(id=sid, name=s["name"])
    if role == "source":
        t = tmpl["source"]
        unit = t["unit"]
    else:
        key = "vix_local" if kind == "vix_local" else kind
        if key not in tmpl[role]:
            return None
        t = tmpl[role][key]
        unit = s["unit"] if role == "level" else "log return x 100"
    sign = s["sign"] if role != "source" else ""
    if sid == "usdinr" and role != "source":
        sign = spec["fx_sign"]
    return dict(
        description=_fmt(t["description"], **kw),
        unit=unit,
        publisher=s["publisher"],
        series_id=s["series_id"],
        raw_file_pattern=s["raw"],
        derivation=_fmt(t["derivation"], **kw),
        timestamp=s["timestamp"],
        sign_convention=sign,
        missing_policy=_fmt(t["missing"], **kw),
        decisions=s["decisions"],
    )


def _calendar_entry(spec: dict[str, Any], col: str) -> dict[str, str] | None:
    for sid in spec["calendar_series"]:
        for suffix in ("present", "absence"):
            if col == f"{sid}_{suffix}":
                t = spec["calendar_templates"][suffix]
                s = spec["series"].get(sid)
                pub = s["publisher"] if s else "Board of Governors of the Federal Reserve System"
                return dict(
                    description=_fmt(t["description"], id=sid),
                    unit=t["unit"],
                    publisher=pub,
                    series_id=s["series_id"] if s else "RXI_N.B.IN (DEXINUS)",
                    raw_file_pattern=s["raw"] if s else "data/raw/controls/H10_*.zip",
                    derivation=_fmt(t["derivation"], id=sid),
                    timestamp="",
                    sign_convention="",
                    missing_policy="never missing" if suffix == "present" else "Empty when present",
                    decisions="D-030, D-043",
                )
    return None


def _reason_entry(spec: dict[str, Any], col: str) -> dict[str, str] | None:
    for code in spec["reason_codes"]:
        if col == f"excluded_{code.lower()}":
            t = spec["reason_template"]
            return dict(
                description=_fmt(t["description"], code=code),
                unit=t["unit"],
                publisher=DERIVED,
                series_id="",
                raw_file_pattern="",
                derivation=_fmt(t["derivation"], code=code),
                timestamp="",
                sign_convention="",
                missing_policy="never missing",
                decisions="D-043",
            )
    return None


def _column_entry(spec: dict[str, Any], col: str, kind: str) -> dict[str, str] | None:
    c = spec["columns"].get(col)
    if c is None:
        return None
    merged = {k: v for k, v in c.items() if k != "by_kind"}
    merged.update((c.get("by_kind") or {}).get(kind, {}))
    return dict(
        description=_fmt(merged["description"]),
        unit=str(merged.get("unit", "")),
        publisher=str(merged.get("publisher", DERIVED)),
        series_id=str(merged.get("series_id", "")),
        raw_file_pattern=str(merged.get("raw", "")),
        derivation=_fmt(merged.get("derivation", "")),
        timestamp=str(merged.get("timestamp", "")),
        sign_convention=str(merged.get("sign", "")),
        missing_policy=_fmt(merged.get("missing", "")),
        decisions=str(merged.get("decisions", "")),
    )


def resolve(spec: dict[str, Any], file: str, col: str) -> dict[str, str]:
    f = spec["files"][file]
    kind = f["kind"]
    over = (f.get("overrides") or {}).get(col)
    entry = (
        (dict(over) if over else None)
        or _series_entry(spec, col, kind)
        or _calendar_entry(spec, col)
        or _reason_entry(spec, col)
        or _column_entry(spec, col, kind)
    )
    if entry is None:
        raise DictionaryError(f"{file}: column {col!r} has no definition in dictionary.yaml")
    if not entry["description"]:
        raise DictionaryError(f"{file}: column {col!r} has an empty description")
    return entry


def build_dictionary(spec: dict[str, Any] | None = None) -> Dictionary:
    sp = spec or load_spec()
    rows = []
    for file, f in sp["files"].items():
        cols = f["columns"]
        if len(set(cols)) != len(cols):
            raise DictionaryError(f"{file}: duplicate column in the spec")
        for col in cols:
            e = resolve(sp, file, col)
            rows.append(dict(file=file, field=col, frequency=f["frequency"], **e))
    table = pd.DataFrame(rows)[sp["fields"]]
    return Dictionary(spec=sp, table=table)


def file_columns(path: Path) -> list[str]:
    """Column names of a written CSV or Parquet file."""
    if path.suffix == ".parquet":
        import pyarrow.parquet as pq

        return list(pq.read_schema(path).names)
    with path.open(encoding="utf-8") as fh:
        header = fh.readline().rstrip("\n")
    return header.split(",")


def coverage_problems(spec: dict[str, Any], actual: dict[str, list[str]]) -> list[str]:
    """Compare the spec's per-file columns with the columns actually written."""
    problems = []
    files = spec["files"]
    for file in sorted(set(files) | set(actual)):
        if file not in files:
            problems.append(f"{file}: final file missing from dictionary.yaml")
            continue
        if file not in actual:
            if not files[file].get("optional", False):
                problems.append(f"{file}: listed in dictionary.yaml but not produced")
            continue
        want, got = files[file]["columns"], actual[file]
        if want != got:
            missing = [c for c in got if c not in want]
            extra = [c for c in want if c not in got]
            problems.append(
                f"{file}: columns differ (undocumented {missing}, not in file {extra}, "
                "or order differs)"
            )
    return problems


def render_markdown(d: Dictionary) -> str:
    sp = d.spec
    lines = [
        "# Data dictionary",
        "",
        "Generated by `crn align` from `config/dictionary.yaml`; do not edit by hand.",
        "",
        sp["fx_sign"],
        "",
        "Every column of every final file is listed once per file. Values are never",
        "forward-filled, interpolated or smoothed; a missing value stays empty and is",
        "flagged where the missing-value policy says so.",
        "",
        "## Files",
        "",
        "| File | Contents | Frequency | Columns |",
        "|---|---|---|---|",
    ]
    for file, f in sp["files"].items():
        lines.append(f"| `{file}` | {f['title']} | {f['frequency']} | {len(f['columns'])} |")
    for file, f in sp["files"].items():
        lines += ["", f"## `{file}`", "", f"{f['title']}. Frequency: {f['frequency']}.", ""]
        lines += [
            "| Field | Description | Unit | Source | Derivation | Missing values | Decisions |",
            "|---|---|---|---|---|---|---|",
        ]
        sub = d.table.loc[d.table["file"] == file]
        for r in sub.itertuples():
            src = r.publisher
            if r.series_id:
                src += f"; {r.series_id}"
            if r.raw_file_pattern:
                src += f"; `{r.raw_file_pattern}`"
            extra = []
            if r.timestamp:
                extra.append(f"Clock: {r.timestamp}.")
            if r.sign_convention:
                extra.append(f"Sign: {r.sign_convention}")
            desc = " ".join([r.description, *extra]).replace("|", "\\|")
            lines.append(
                f"| `{r.field}` | {desc} | {r.unit} | {src.replace('|', '/')} | "
                f"{r.derivation.replace('|', '/')} | {r.missing_policy} | {r.decisions} |"
            )
    return "\n".join(lines) + "\n"


def write_dictionary(
    d: Dictionary, csv_path: Path | None = None, md_path: Path | None = None
) -> list[Path]:
    from crn.align.pipeline import write_csv

    c = write_csv(d.table, csv_path or paths.FINAL_DIR / "data_dictionary.csv")
    m = md_path or paths.DATA_DICTIONARY_MD
    m.parent.mkdir(parents=True, exist_ok=True)
    with m.open("w", encoding="utf-8", newline="\n") as fh:
        fh.write(render_markdown(d))
    return [c, m]
