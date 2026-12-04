"""P02 Part B gates on the real snapshot. Skipped when the git-ignored interim or
final tables are absent (fresh checkout without data/raw). Writes only into
tmp_path."""

from __future__ import annotations

import hashlib
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from crn import paths
from crn.align import dictionary as dic
from crn.align import outliers as outl
from crn.align import panel as pnl

FINAL = paths.FINAL_DIR
HAVE_INTERIM = (paths.INTERIM_DIR / "usdinr.parquet").exists()
HAVE_FINAL = (FINAL / "dataset_daily.parquet").exists() and (
    FINAL / "raw_union_calendar.csv"
).exists()
need_final = pytest.mark.skipif(not HAVE_FINAL, reason="run `crn data` and `crn align` first")
need_interim = pytest.mark.skipif(not HAVE_INTERIM, reason="run `crn data` first")


@pytest.fixture(scope="module")
def daily() -> pd.DataFrame:
    return pd.read_parquet(FINAL / "dataset_daily.parquet")


@pytest.fixture(scope="module")
def union() -> pd.DataFrame:
    return pd.read_csv(
        FINAL / "raw_union_calendar.csv", parse_dates=["date"], keep_default_na=False
    )


@need_final
def test_identity_every_row(daily: pd.DataFrame) -> None:
    assert pnl.check_identity(daily) <= pnl.IDENTITY_TOL
    assert daily["r_brent_inr"].notna().sum() == len(daily) - 1


@need_final
def test_no_nan_in_aligned_core_columns(daily: pd.DataFrame) -> None:
    core = [*pnl.LEVELS, "n50_open", "n500_open"]
    assert daily[core].notna().all().all()
    rets = [f"r_{c}" for c in pnl.LEVELS]
    assert daily[rets].iloc[1:].notna().all().all()


@need_final
def test_no_forward_filled_values(daily: pd.DataFrame, union: pd.DataFrame) -> None:
    """Every aligned level is a native observation; no zero return sits on an absence."""
    u = union.set_index("date")
    for s in pnl.CORE_LEVELS:
        present = u[f"{s}_present"].astype(str) == "True"
        assert present.reindex(daily["date"]).all(), s
        native = pd.read_parquet(paths.INTERIM_DIR / f"{s}.parquet").set_index("date")["value"]
        assert np.array_equal(daily[s].to_numpy(), native.reindex(daily["date"]).to_numpy()), s
        zero = daily.loc[daily[f"r_{s}"] == 0]
        prev = daily["date"].shift(1)[zero.index]
        assert present.reindex(zero["date"]).all() and present.reindex(prev).all(), s
    ub = daily.loc[daily["usd_broad_missing"]]
    assert ub["usd_broad"].isna().all() and ub["r_usd_broad"].isna().all()


@need_final
def test_calendar_reconciles_and_every_gap_explained(union: pd.DataFrame) -> None:
    a = pd.read_csv(FINAL / "calendar_audit_summary.csv")
    assert a["reconciles"].all()
    tot = a.loc[a["year"] == "total"].iloc[0]
    assert tot["union_rows"] == len(union)
    assert tot["aligned_rows"] == (union["aligned"].astype(str) == "True").sum()
    absences = union.filter(like="_absence")
    n_gaps = int((absences == "SOURCE_GAP").sum().sum())
    gaps = pd.read_csv(FINAL / "source_gap_explanations.csv")
    assert n_gaps == len(gaps) and gaps["explanation"].str.len().gt(0).all()
    x = pd.read_csv(FINAL / "calendar_xbom_differences.csv")
    assert not (x["explanation"] == "UNEXPLAINED").any()


@need_final
def test_outlier_log_schema_real() -> None:
    log = pd.read_csv(FINAL / "outlier_log.csv")
    assert list(log.columns) == outl.OUTLIER_COLUMNS
    assert set(log["status"]) <= set(outl.STATUSES)
    assert (log["raw_row_check"] == "confirmed").all()
    # April 2020 Brent and March 2020 equities are real shocks and stay.
    kept = log.loc[log["action"].str.startswith("kept")]
    assert ((kept["series"] == "brent_usd") & kept["date"].str.startswith("2020-04")).any()
    assert ((kept["series"] == "n50_tri") & kept["date"].str.startswith("2020-03")).any()


@need_final
def test_dictionary_covers_every_final_file() -> None:
    spec = dic.load_spec()
    actual: dict[str, list[str]] = {}
    for p in sorted(FINAL.rglob("*")):
        if p.suffix in (".csv", ".parquet"):
            actual[p.relative_to(paths.ROOT).as_posix()] = dic.file_columns(p)
    kpi = paths.KPI_LEVELS_PARQUET
    if kpi.exists():
        actual["build/results/kpi_levels.parquet"] = dic.file_columns(kpi)
    from crn.align.excel import SOURCES_COLUMNS

    actual["xlsx:sources"] = SOURCES_COLUMNS
    actual["xlsx:manifest"] = pd.read_csv(paths.RAW_MANIFEST_CSV, nrows=0).columns.tolist()
    assert dic.coverage_problems(spec, actual) == []


@need_interim
def test_align_outputs_are_deterministic(tmp_path: Path) -> None:
    import warnings

    from crn.align.pipeline import build_align, write_align

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        b = build_align()

    def digests(root: Path) -> dict[str, str]:
        write_align(b, root)
        return {
            p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(root.rglob("*"))
            if p.suffix in (".csv", ".json")
        }

    first = digests(tmp_path / "a")
    second = digests(tmp_path / "b")
    assert first == second and len(first) >= 14
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)
        b2 = build_align()
    write_align(b2, tmp_path / "c")
    third = {
        p.relative_to(tmp_path / "c").as_posix(): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in sorted((tmp_path / "c").rglob("*"))
        if p.suffix in (".csv", ".json")
    }
    assert third == first
