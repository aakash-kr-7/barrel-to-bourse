"""A3 schemas, A4 dedupe and A5 stitch continuity."""

from __future__ import annotations

import datetime as dt

import numpy as np
import pandas as pd
import pandera.errors as pae
import pytest

from crn import paths
from crn.ingest.stitch import (
    DedupeError,
    dedupe,
    log_returns,
    splice_return_evidence,
    stitch_usdinr,
)
from crn.ingest.validate import ohlc_flags, row_checks, schema_validate, tri_pri_checks

SHA = "b" * 64
START, END = dt.date(2015, 1, 1), dt.date(2026, 12, 4)


def _series(dates, values, file="f.csv", rows=None) -> pd.DataFrame:
    n = len(dates)
    return pd.DataFrame(
        {
            "date": pd.to_datetime(dates),
            "value": np.asarray(values, dtype="float64"),
            "source_file": file,
            "source_row": np.arange(2, n + 2) if rows is None else rows,
            "source_sha256": SHA,
        }
    ).astype({"source_row": "int64"})


def test_row_checks_reasons_and_no_clipping() -> None:
    df = _series(
        ["2015-01-01", "2015-01-02", "2015-01-05", "2015-01-06"], [65.0, 0.0, 250.0, np.inf]
    )
    v = row_checks("usdinr", df, (60, 110), START, END)
    assert list(v.frame["value"]) == [65.0]
    reasons = list(v.rejects["reason"])
    assert reasons[0] == "value not positive"
    assert "outside plausibility bounds" in reasons[1]
    assert reasons[2] == "value not finite"
    assert list(v.rejects["source_row"]) == [3, 4, 5]


def test_schema_rejects_duplicates_order_and_range() -> None:
    ok = _series(["2015-01-01", "2015-01-02"], [65.0, 66.0])
    schema_validate(ok, (60, 110), START, END)
    for bad in (
        _series(["2015-01-02", "2015-01-02"], [65.0, 66.0]),  # duplicate date
        _series(["2015-01-02", "2015-01-01"], [65.0, 66.0]),  # decreasing
        _series(["2014-12-31", "2015-01-02"], [65.0, 66.0]),  # before start
        _series(["2015-01-01", "2015-01-02"], [65.0, 120.0]),  # out of bounds
    ):
        with pytest.raises(pae.SchemaErrors):
            schema_validate(bad, (60, 110), START, END)


def test_ohlc_flags() -> None:
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(["2015-01-01", "2015-01-02", "2015-01-05", "2015-01-06"]),
            "open": [100.0, 100.0, np.nan, 103.0],
            "high": [105.0, 99.0, 105.0, 104.0],
            "low": [95.0, 95.0, 95.0, 101.0],
            "close": [101.0, 98.0, 101.0, 100.0],
        }
    )
    f = ohlc_flags(df)
    assert list(f["ohlc_ok"]) == [True, False, False, False]
    assert list(f["ohlc_issue"]) == [
        "",
        "high below max(open, close)",
        "missing or non-finite OHLC",
        "low above min(open, close)",
    ]


def test_tri_pri_ratio_exceptions() -> None:
    d = pd.to_datetime(["2015-01-01", "2015-01-02", "2015-01-05"])
    tri = pd.DataFrame({"date": d, "value": [1300.00, 1313.00, 1300.00]})
    pri = pd.DataFrame({"date": d, "close": [1000.00, 1010.00, 1000.50]})
    m = tri_pri_checks(tri, pri, 0.005, 1e-5)
    assert m["tri_ge_pri"].all()
    assert list(m["ratio_fall_material"]) == [False, False, True]


def test_dedupe_identical_and_conflicting() -> None:
    a = _series(["2018-07-02", "2018-07-03"], [68.6227, 68.6935], file="a.xls")
    b = _series(["2018-07-03", "2018-07-04"], [68.6935, 68.8], file="b.xls")
    out, dups = dedupe(pd.concat([a, b]), 4)
    assert list(out["value"]) == [68.6227, 68.6935, 68.8]
    assert out.loc[1, "source_file"] == "a.xls" and out.loc[1, "alt_sources"] == "b.xls#2"
    assert len(dups) == 2
    b.loc[0, "value"] = 68.6936
    with pytest.raises(DedupeError, match="2018-07-03"):
        dedupe(pd.concat([a, b]), 4)


def _fx_fixture(jump: float = 0.0):
    rng = np.random.default_rng(20261204)
    days = pd.bdate_range("2018-01-01", "2018-12-31")
    r = rng.normal(0, 0.3, len(days)) / 100
    lvl = 68 * np.exp(np.cumsum(r))
    hand = days.get_loc(pd.Timestamp("2018-07-10"))
    lvl[hand:] *= np.exp(jump / 100)
    full = _series(days, np.round(lvl, 4))
    full["alt_sources"] = ""
    rbi = full.iloc[:hand].copy()
    fbil = full.iloc[hand:].copy()
    extra = full.iloc[[hand + 10]].copy()  # RBI archive repeats a post-handover date
    rbi = pd.concat([rbi, extra], ignore_index=True)
    return rbi, fbil


def test_stitch_continuity_and_overlap_audit() -> None:
    rbi, fbil = _fx_fixture()
    res = stitch_usdinr(rbi, fbil, dt.date(2018, 7, 9), dt.date(2018, 7, 10))
    assert res.n_overlap == 1 and res.n_mismatch == 0
    u = res.usdinr
    assert u["date"].is_monotonic_increasing and not u["date"].duplicated().any()
    assert set(u.loc[u["date"] <= "2018-07-09", "administrator"]) == {"RBI"}
    assert set(u.loc[u["date"] >= "2018-07-10", "administrator"]) == {"FBIL"}
    assert (u["alt_sources"] != "").sum() == 1  # the overlap date keeps both rows
    ev = splice_return_evidence(u, res.first_fbil_date, 120)
    assert abs(ev.z) < 3


def test_stitch_detects_a_level_break() -> None:
    rbi, fbil = _fx_fixture(jump=3.0)  # a 3% break at the handover
    rbi = rbi.iloc[:-1]  # drop the overlap date so the stitch itself succeeds
    res = stitch_usdinr(rbi, fbil, dt.date(2018, 7, 9), dt.date(2018, 7, 10))
    ev = splice_return_evidence(res.usdinr, res.first_fbil_date, 120)
    assert abs(ev.z) > 3


def test_stitch_overlap_mismatch_is_hard_failure() -> None:
    rbi, fbil = _fx_fixture()
    rbi.loc[rbi.index[-1], "value"] += 0.01
    with pytest.raises(DedupeError, match="disagree"):
        stitch_usdinr(rbi, fbil, dt.date(2018, 7, 9), dt.date(2018, 7, 10))


def test_log_returns_closed_form() -> None:
    r = log_returns(pd.Series([100.0, 110.0, 99.0]))
    assert np.isnan(r.iloc[0])
    assert r.iloc[1] == pytest.approx(100 * np.log(1.1), abs=1e-12)


@pytest.mark.skipif(
    not (paths.INTERIM_DIR / "usdinr.parquet").exists(), reason="run `crn data` first"
)
def test_real_stitch_continuity() -> None:
    u = pd.read_parquet(paths.INTERIM_DIR / "usdinr.parquet")
    ev = splice_return_evidence(u, dt.date(2018, 7, 10), 250)
    assert abs(ev.z) < 3
    assert u.loc[u["date"] == "2018-07-09", "administrator"].item() == "RBI"
    assert u.loc[u["date"] == "2018-07-10", "administrator"].item() == "FBIL"
