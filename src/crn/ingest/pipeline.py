"""`crn data`: manifest -> parse -> validate -> dedupe -> stitch -> cross-check.

Outputs (no cross-series alignment happens here):

* ``data/interim/<series>.parquet``: one typed, validated long table per series
  with provenance (``source_file``, ``source_row``, ``source_sha256``);
  VIX goes to ``data/interim/local/`` only [D-027];
* ``data/interim/rejected_rows.csv`` and ``validation_report.md`` (generated);
* facts ``data.fx_splice.*``, ``data.fx_xcheck.*``, ``data.brent_xcheck.*`` and
  ``data.nifty_xcheck.*`` in ``build/facts/staging/P02.json``.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from crn import paths
from crn.config import load_config
from crn.ingest import crosscheck as xc
from crn.ingest.manifest import rebuild_manifest
from crn.ingest.parsers import REJECT_COLUMNS, Parsed, parse_file
from crn.ingest.sources import (
    LOCAL_ONLY_SERIES,
    RAW_SERIES,
    load_sources,
    load_validation,
)
from crn.ingest.stitch import dedupe, splice_return_evidence, stitch_usdinr
from crn.ingest.validate import ohlc_flags, row_checks, schema_validate, tri_pri_checks

PASS_ID = "P02"
PUBLIC_MULTI_VINTAGE = ("brent_usd", "usdinr_fred", "usd_broad", "vix")


class DataBuildError(RuntimeError):
    """A data-build gate failed; the message lists every problem."""


@dataclass
class SeriesStats:
    series: str
    files: list[str]
    rows_read: int = 0
    missing_tokens: int = 0
    outside_window: int = 0
    rejected: int = 0
    duplicates_collapsed: int = 0
    rows: int = 0
    first: dt.date | None = None
    last: dt.date | None = None
    bounds: tuple[float, float] = (0.0, 0.0)


@dataclass
class DataBuild:
    """Everything `crn data` produced, kept in memory for the report and tests."""

    series: dict[str, pd.DataFrame] = field(default_factory=dict)
    stats: dict[str, SeriesStats] = field(default_factory=dict)
    rejects: pd.DataFrame = field(default_factory=pd.DataFrame)
    missing: pd.DataFrame = field(default_factory=pd.DataFrame)
    count_checks: list[dict[str, Any]] = field(default_factory=list)
    manifest_rows: int = 0
    manifest_added: list[str] = field(default_factory=list)
    vintages: dict[str, xc.VintageCheck] = field(default_factory=dict)
    canonical_files: dict[str, list[str]] = field(default_factory=dict)
    ohlc: dict[str, pd.DataFrame] = field(default_factory=dict)
    tri_pri: dict[str, pd.DataFrame] = field(default_factory=dict)
    stitch: Any = None
    splice: Any = None
    handover: Any = None
    fx_check: Any = None
    factsheets: dict[str, xc.FactsheetCheck] = field(default_factory=dict)
    snapshot: dt.date = dt.date(2026, 12, 4)
    facts: list[dict[str, Any]] = field(default_factory=list)


def _select_files(manifest: list[dict[str, str]], sid: str) -> tuple[list[dict[str, str]], list]:
    """Canonical files for a series, plus the other vintages of public series.

    Hand-downloaded series use every listed file (yearly chunks). A publisher
    series fetched more than once uses only its latest retrieval; the earlier
    ones are kept for the vintage comparison [D-035].
    """
    rows = [r for r in manifest if r["series_id"] == sid]
    if sid in PUBLIC_MULTI_VINTAGE and len(rows) > 1:
        rows = sorted(rows, key=lambda r: (r["retrieved_at_utc"], r["source_file"]))
        return [rows[-1]], rows[:-1]
    return sorted(rows, key=lambda r: r["source_file"]), []


def build_data(
    raw_dir: Path | None = None,
    *,
    write_manifest: bool = True,
) -> DataBuild:
    cfg = load_config()
    src = load_sources()
    val = load_validation()
    raw = raw_dir or paths.RAW_DIR
    start = cfg.sample.download_start
    snapshot = dt.date.fromisoformat(str(src.raw["as_of_ist"]))
    out = DataBuild(snapshot=snapshot)
    problems: list[str] = []

    man = rebuild_manifest(raw, write=write_manifest)
    out.manifest_rows = len(man.rows)
    out.manifest_added = man.added
    rejects: list[pd.DataFrame] = []
    missing: list[dict[str, Any]] = []

    for sid in RAW_SERIES:
        canonical, others = _select_files(man.rows, sid)
        if not canonical:
            problems.append(f"{sid}: no raw file in the manifest")
            continue
        out.canonical_files[sid] = [r["source_file"] for r in canonical]
        st = SeriesStats(sid, out.canonical_files[sid], bounds=tuple(val["bounds"][sid]))
        frames = []
        vint_frames: dict[str, pd.DataFrame] = {}
        vint_sha: dict[str, str] = {}
        for r in [*canonical, *others]:
            payload = (raw / r["source_file"]).read_bytes()
            p: Parsed = parse_file(sid, payload, r["source_file"], r["sha256"])
            n = len(p.frame)
            out.count_checks.append(
                dict(
                    series=sid,
                    source_file=r["source_file"],
                    parsed=n,
                    manifest=int(r["n_rows"]),
                    ok=n == int(r["n_rows"]),
                )
            )
            if n != int(r["n_rows"]):
                problems.append(
                    f"{sid} {r['source_file']}: parsed {n} rows, manifest says {r['n_rows']}"
                )
            if sid in PUBLIC_MULTI_VINTAGE and others:
                vint_frames[r["source_file"]] = p.frame
                vint_sha[r["source_file"]] = r["sha256"]
            if r in others:
                continue
            st.rows_read += p.n_rows_read
            st.missing_tokens += p.n_missing
            missing.extend(
                dict(
                    series=sid,
                    date=pd.Timestamp(d),
                    token=tok,
                    source_file=(
                        f"{r['source_file']}!H10_data.xml" if tok == "ND" else r["source_file"]
                    ),
                    source_row=row,
                    source_sha256=r["sha256"],
                )
                for d, row, tok in p.missing
                if start <= d <= snapshot
            )
            frames.append(p.frame)
            if len(p.rejects):
                rejects.append(p.rejects)
        if vint_frames:
            out.vintages[sid] = xc.compare_vintages(vint_frames, vint_sha)
            if out.vintages[sid].n_mismatch:
                problems.append(
                    f"{sid}: retrieved vintages disagree on {out.vintages[sid].n_mismatch} dates"
                )
        df = pd.concat(frames, ignore_index=True)
        in_window = (df["date"].dt.date >= start) & (df["date"].dt.date <= snapshot)
        st.outside_window = int((~in_window).sum())
        df = df.loc[in_window].reset_index(drop=True)
        chk = row_checks(sid, df, st.bounds, start, snapshot)
        st.rejected = len(chk.rejects)
        if len(chk.rejects):
            rejects.append(chk.rejects)
        try:
            dd, dups = dedupe(chk.frame, int(val["dedupe_decimals"][sid]))
        except ValueError as e:
            problems.append(f"{sid}: {e}")
            continue
        st.duplicates_collapsed = len(chk.frame) - len(dd)
        schema_validate(dd, st.bounds, start, snapshot)
        if "close" in dd.columns:
            flags = ohlc_flags(dd)
            dd = dd.merge(flags, on="date", how="left", validate="one_to_one")
            out.ohlc[sid] = flags
        st.rows = len(dd)
        st.first, st.last = dd["date"].min().date(), dd["date"].max().date()
        out.series[sid] = dd
        out.stats[sid] = st

    if problems:
        raise DataBuildError("crn data failed:\n  " + "\n  ".join(problems))

    out.missing = pd.DataFrame(
        missing,
        columns=["series", "date", "token", "source_file", "source_row", "source_sha256"],
    )
    out.rejects = (
        pd.concat(rejects, ignore_index=True)
        if rejects
        else pd.DataFrame(columns=list(REJECT_COLUMNS))
    )

    half = float(val["tri_pri_rounding_half_unit"])
    for idx in ("n50", "n500"):
        out.tri_pri[idx] = tri_pri_checks(
            out.series[f"{idx}_tri"],
            out.series[f"{idx}_pri"],
            half,
            float(val["tri_pri_material_rel_fall"]),
        )
        bad = out.tri_pri[idx].loc[~out.tri_pri[idx]["tri_ge_pri"]]
        if len(bad):
            problems.append(f"{idx}: TRI below PRI on {len(bad)} dates")

    # --- A5 stitch -------------------------------------------------------------
    st_cfg = src.stitch()
    rbi_through = dt.date.fromisoformat(str(next(iter(st_cfg["primary_through"]))))
    fbil_from = dt.date.fromisoformat(str(next(iter(st_cfg["primary_from"]))))
    out.stitch = stitch_usdinr(
        out.series["usdinr_rbi"], out.series["usdinr_fbil"], rbi_through, fbil_from
    )
    usd = out.stitch.usdinr
    schema_validate(usd, tuple(val["bounds"]["usdinr"]), start, snapshot)
    out.series["usdinr"] = usd
    out.stats["usdinr"] = SeriesStats(
        "usdinr",
        sorted({*out.canonical_files["usdinr_rbi"], *out.canonical_files["usdinr_fbil"]}),
        rows_read=out.stats["usdinr_rbi"].rows + out.stats["usdinr_fbil"].rows,
        duplicates_collapsed=out.stats["usdinr_rbi"].rows
        + out.stats["usdinr_fbil"].rows
        - len(usd),
        rows=len(usd),
        first=usd["date"].min().date(),
        last=usd["date"].max().date(),
        bounds=tuple(val["bounds"]["usdinr"]),
    )
    fx = val["fx_splice"]
    out.splice = splice_return_evidence(usd, out.stitch.first_fbil_date, int(fx["window_days"]))
    if abs(out.splice.z) >= float(fx["z_pass"]):
        problems.append(f"FX splice return z = {out.splice.z:.2f} exceeds {fx['z_pass']}")
    fred = out.series["usdinr_fred"]
    out.handover = xc.handover_vs_dexinus(
        usd,
        fred,
        out.stitch.last_rbi_date,
        out.stitch.first_fbil_date,
        int(fx["dexinus_window_days"]),
        int(fx["window_days"]),
    )
    out.fx_check = xc.fx_vs_dexinus(usd, fred)

    # --- A6 Nifty factsheet spot check -------------------------------------------
    fs_rows = {r["series_id"]: r for r in man.rows if r["series_id"].endswith("_factsheet")}
    for idx in ("n50", "n500"):
        r = fs_rows.get(f"{idx}_factsheet")
        if r is None:
            problems.append(f"{idx}: factsheet missing from the manifest")
            continue
        import pdfplumber

        with pdfplumber.open(raw / r["source_file"]) as pdf:
            text = "\n".join(pg.extract_text() or "" for pg in pdf.pages)
        pub = xc.factsheet_returns(text)
        pri = out.series[f"{idx}_pri"].set_index("date")["close"]
        tri = out.series[f"{idx}_tri"].set_index("date")["value"]
        out.factsheets[idx] = xc.factsheet_spot_check(
            idx, pub, pri, tri, dt.date.fromisoformat(r["first_date"])
        )

    if problems:
        raise DataBuildError("crn data failed:\n  " + "\n  ".join(problems))
    return out


# ---------------------------------------------------------------------------------
# writing
# ---------------------------------------------------------------------------------


def interim_path(sid: str, interim_dir: Path | None = None) -> Path:
    base = interim_dir or paths.INTERIM_DIR
    return (base / "local" if sid in LOCAL_ONLY_SERIES else base) / f"{sid}.parquet"


def write_interim(build: DataBuild, interim_dir: Path | None = None) -> list[Path]:
    written = []
    for sid, df in build.series.items():
        p = interim_path(sid, interim_dir)
        p.parent.mkdir(parents=True, exist_ok=True)
        out = df.copy()
        out["series"] = sid
        lead = ["series", "date"]
        out = out[lead + [c for c in out.columns if c not in lead]]
        out.to_parquet(p, index=False)
        written.append(p)
    miss = (interim_dir or paths.INTERIM_DIR) / "missing_markers.csv"
    m = build.missing.sort_values(["series", "date"]).copy()
    m["date"] = m["date"].dt.strftime("%Y-%m-%d")
    m.to_csv(miss, index=False, lineterminator="\n")
    written.append(miss)
    rej = (interim_dir or paths.INTERIM_DIR) / "rejected_rows.csv"
    build.rejects.sort_values(["series", "source_file", "source_row"]).to_csv(
        rej, index=False, lineterminator="\n"
    )
    written.append(rej)
    return written


def read_interim(sid: str, interim_dir: Path | None = None) -> pd.DataFrame:
    return pd.read_parquet(interim_path(sid, interim_dir))


def register_data_facts(build: DataBuild, staging_dir: Path | None = None) -> list[str]:
    from crn import facts as F

    ids: list[str] = []
    fxsign = "USD/INR is INR per 1 USD; a positive return means the rupee weakens."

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

    s, sp, ho, fc = build.stitch, build.splice, build.handover, build.fx_check
    vr = "data/interim/validation_report.md"
    reg(
        "data.fx_splice.overlap.n_dates",
        s.n_overlap,
        "count",
        "dates",
        "Dates present in both the RBI and FBIL archives, compared value for value",
        vr,
        notes="D-028, D-037",
    )
    reg(
        "data.fx_splice.overlap.n_mismatch",
        s.n_mismatch,
        "count",
        "dates",
        "Overlap dates whose RBI and FBIL rates differ at 4 decimals",
        vr,
        notes="D-037",
    )
    reg(
        "data.fx_splice.overlap.max_abs_diff",
        s.max_abs_diff,
        "statistic",
        "INR per USD",
        "Largest |RBI - FBIL| on overlap dates",
        vr,
        notes="D-037",
    )
    reg(
        "data.fx_splice.return.log_pct",
        sp.splice_return,
        "statistic",
        "log return x100",
        "100*ln(first FBIL fixing / last RBI fixing) across the 2018-07-09/10 handover",
        vr,
        notes=f"D-037. {fxsign}",
    )
    reg(
        "data.fx_splice.return.z",
        sp.z,
        "statistic",
        "z-score",
        "Splice return standardised by the mean and SD of the surrounding native FX returns",
        vr,
        n=sp.n_window,
        notes="D-037",
    )
    reg(
        "data.fx_splice.dexinus.z_last_rbi",
        ho.z_last_rbi,
        "statistic",
        "z-score",
        "Last RBI fixing minus DEXINUS, standardised by the fixing-minus-DEXINUS spread "
        "distribution around the handover",
        vr,
        notes="D-037; R-027",
    )
    reg(
        "data.fx_splice.dexinus.z_first_fbil",
        ho.z_first_fbil,
        "statistic",
        "z-score",
        "First FBIL fixing minus DEXINUS, standardised as above",
        vr,
        notes="D-037; R-027",
    )
    reg(
        "data.fx_xcheck.corr.daily.usdinr__usdinr_fred",
        fc.corr_returns,
        "correlation",
        "Pearson r",
        "Correlation of daily log returns of the Mumbai fixing and the H.10 noon "
        "rate on consecutive common dates (data-sanity check, not an analysis result)",
        vr,
        n=fc.n_return_pairs,
        sample=f"{fc.first_date}..{fc.last_date}",
        notes=f"D-003; R-027. {fxsign}",
    )
    reg(
        "data.fx_xcheck.mad.daily.usdinr__usdinr_fred",
        fc.mean_abs_diff,
        "statistic",
        "INR per USD",
        "Mean |Mumbai fixing - H.10 noon rate| on common dates",
        vr,
        n=fc.n_common,
        sample=f"{fc.first_date}..{fc.last_date}",
        notes="R-027",
    )
    reg(
        "data.fx_xcheck.mean_diff.daily.usdinr__usdinr_fred",
        fc.mean_diff,
        "statistic",
        "INR per USD",
        "Mean (Mumbai fixing - H.10 noon rate) on common dates",
        vr,
        n=fc.n_common,
        notes="R-027",
    )
    reg(
        "data.fx_xcheck.n.daily.usdinr__usdinr_fred",
        fc.n_common,
        "count",
        "dates",
        "Common dates of the Mumbai fixing and the H.10 noon rate",
        vr,
        notes="R-027",
    )
    v = build.vintages.get("brent_usd")
    if v is not None:
        reg(
            "data.brent_xcheck.mismatch.daily.eia_vintages",
            v.n_mismatch,
            "count",
            "dates",
            "Dates whose value differs between the two EIA RBRTEd.xls retrievals",
            vr,
            n=v.n_common_dates,
            notes="D-027, D-038",
        )
    for idx, chk in build.factsheets.items():
        reg(
            f"data.nifty_xcheck.match.factsheet.{idx}",
            chk.n_match,
            "count",
            "checks",
            "Factsheet returns (QTD, YTD, 1Y, 5Y CAGR; price and total return) reproduced "
            "to 0.01 pp from our levels",
            vr,
            n=chk.n_checks,
            notes="R-030",
        )
    return ids
