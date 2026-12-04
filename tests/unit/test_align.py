"""P02 Part B on hand-built fixtures: panel, identity, calendar, resampling, outliers,
forward-fill exhibit, KPIs, dictionary and the cutoff resolver. No real data, no
writes outside tmp_path."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from crn.align import calendar as cal
from crn.align import dictionary as dic
from crn.align import ffill_exhibit as ffx
from crn.align import kpi as kpimod
from crn.align import outliers as outl
from crn.align import panel as pnl
from crn.align import resample as rs
from crn.config import ConfigError, load_config, resolve_cutoff

D = pd.Timestamp


def _series(sid: str, dates: list[str], values: list[float]) -> pd.DataFrame:
    df = pd.DataFrame({"date": pd.to_datetime(dates), "value": values})
    df["series"] = sid
    df["source_file"] = f"x/{sid}.csv"
    df["source_row"] = range(2, 2 + len(df))
    df["source_sha256"] = "0" * 64
    if sid == "usdinr":
        df["administrator"] = "FBIL"
    return df


def _pri(sid: str, dates: list[str], close: list[float], opens: list[float]) -> pd.DataFrame:
    df = pd.DataFrame(
        {
            "date": pd.to_datetime(dates),
            "open": opens,
            "high": [max(o, c) + 1 for o, c in zip(opens, close, strict=True)],
            "low": [min(o, c) - 1 for o, c in zip(opens, close, strict=True)],
            "close": close,
        }
    )
    df["series"] = sid
    df["source_file"] = f"x/{sid}.csv"
    df["source_row"] = range(2, 2 + len(df))
    df["source_sha256"] = "0" * 64
    df["ohlc_ok"] = True
    return df


# Mon 2016-03-28 .. Wed 2016-04-06; Brent misses 2016-03-30, NSE misses 2016-04-01,
# NSE has an extra session on 2016-04-02 (Sat).
DATES = ["2016-03-28", "2016-03-29", "2016-03-30", "2016-03-31", "2016-04-01",
         "2016-04-04", "2016-04-05", "2016-04-06"]  # fmt: skip


def fixture_series() -> dict[str, pd.DataFrame]:
    brent_d = [d for d in DATES if d != "2016-03-30"]
    nse_d = [d for d in DATES if d != "2016-04-01"] + ["2016-04-02"]
    nse_d = sorted(nse_d)
    k = len(nse_d)
    s = {
        "brent_usd": _series("brent_usd", brent_d, [40.0 + i for i in range(len(brent_d))]),
        "usdinr": _series("usdinr", DATES, [66.0 + 0.1 * i for i in range(len(DATES))]),
        "n50_tri": _series("n50_tri", nse_d, [10000.0 + 10 * i for i in range(k)]),
        "n500_tri": _series("n500_tri", nse_d, [9000.0 + 9 * i for i in range(k)]),
        "n50_pri": _pri(
            "n50_pri",
            nse_d,
            [7000.0 + 7 * i for i in range(k)],
            [7000.0 + 7 * i - 3 for i in range(k)],
        ),  # fmt: skip
        "n500_pri": _pri(
            "n500_pri",
            nse_d,
            [6000.0 + 6 * i for i in range(k)],
            [6000.0 + 6 * i - 2 for i in range(k)],
        ),  # fmt: skip
        "usd_broad": _series(
            "usd_broad",
            [d for d in DATES if d != "2016-04-04"],
            [120.0 + 0.1 * i for i in range(len(DATES) - 1)],
        ),  # fmt: skip
    }
    return s


def aligned_fixture() -> pd.DataFrame:
    return pnl.build_aligned(
        fixture_series(), dt.date(2016, 4, 1), dt.date(2016, 4, 6), dt.date(2016, 3, 28)
    )


# --------------------------------------------------------------------------------
# panel and identity
# --------------------------------------------------------------------------------


def test_inner_join_drops_absent_dates_and_never_fills() -> None:
    p = aligned_fixture()
    got = p["date"].dt.strftime("%Y-%m-%d").tolist()
    assert got == ["2016-03-28", "2016-03-29", "2016-03-31", "2016-04-04", "2016-04-05",
                   "2016-04-06"]  # fmt: skip
    assert p[list(pnl.LEVELS)].notna().all().all()
    # The return across the Brent gap spans it; gap_days says so.
    row = p.loc[p["date"] == D("2016-03-31")].iloc[0]
    assert row["gap_days"] == 2
    assert row["r_brent_usd"] == pytest.approx(100 * np.log(42.0 / 41.0), abs=1e-12)
    # usd_broad is NaN and flagged, not filled, on its holiday; the row stays.
    hol = p.loc[p["date"] == D("2016-04-04")].iloc[0]
    assert hol["usd_broad_missing"] and np.isnan(hol["usd_broad"])
    assert np.isnan(hol["r_usd_broad"])
    assert hol["src_usd_broad"] == ""
    assert (p["r_brent_usd"].dropna() != 0).all()


def test_in_sample_window() -> None:
    p = aligned_fixture()
    assert p.loc[p["in_sample"], "date"].min() == D("2016-04-04")
    assert not p.loc[p["date"] <= D("2016-03-31"), "in_sample"].any()


def test_identity_holds_and_detects_a_break() -> None:
    p = aligned_fixture()
    assert pnl.check_identity(p) < 1e-10
    bad = p.copy()
    bad.loc[3, "r_brent_inr"] += 1e-6
    with pytest.raises(pnl.IdentityError):
        pnl.check_identity(bad)


def test_overnight_requires_previous_native_session() -> None:
    p = aligned_fixture()
    # 2016-04-04: previous aligned row is 03-31, but the previous NSE session is
    # 04-02 (special Saturday session) -> no overnight return.
    r = p.loc[p["date"] == D("2016-04-04")].iloc[0]
    assert not r["n50_gap_valid"] and np.isnan(r["r_n50_overnight"])
    assert r["r_n50_intraday"] == pytest.approx(100 * np.log(r["n50_pri"] / r["n50_open"]))
    r2 = p.loc[p["date"] == D("2016-04-05")].iloc[0]
    assert r2["n50_gap_valid"]
    prev_close = p.loc[p["date"] == D("2016-04-04"), "n50_pri"].item()
    assert r2["r_n50_overnight"] == pytest.approx(100 * np.log(r2["n50_open"] / prev_close))


def test_invalid_ohlc_blanks_only_open_components() -> None:
    s = fixture_series()
    s["n50_pri"].loc[s["n50_pri"]["date"] == D("2016-04-05"), "ohlc_ok"] = False
    p = pnl.build_aligned(s, dt.date(2016, 4, 1), dt.date(2016, 4, 6), dt.date(2016, 3, 28))
    r = p.loc[p["date"] == D("2016-04-05")].iloc[0]
    assert not r["n50_open_valid"]
    assert np.isnan(r["r_n50_intraday"]) and np.isnan(r["r_n50_overnight"])
    assert np.isfinite(r["r_n50_pri"])


def test_native_nse_keeps_every_session() -> None:
    s = fixture_series()
    p = aligned_fixture()
    n = pnl.build_native_nse(s, set(p["date"]), dt.date(2016, 4, 1), dt.date(2016, 4, 6))
    assert D("2016-04-02") in set(n["date"])
    assert not n.loc[n["date"] == D("2016-04-02"), "in_aligned_panel"].item()


# --------------------------------------------------------------------------------
# calendar
# --------------------------------------------------------------------------------


def _holidays() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": pd.to_datetime(["2016-04-01", "2016-04-02"]),
            "calendar": ["NSE", "NSE_SPECIAL"],
            "name": ["Annual closing", "Special session"],
            "source_url": ["u", "u"],
        }
    )


def _present() -> dict[str, set[pd.Timestamp]]:
    s = fixture_series()
    pres = {k: set(v["date"]) for k, v in s.items()}
    pres["usdinr_fred"] = set(pres["usdinr"])
    pres["vix"] = set(pres["usdinr"])
    return pres


EXPL = {
    "rules": [],
    "dates": [
        {
            "date": "2016-03-30",
            "series": ["brent_usd"],
            "status": "candidate",
            "explanation": "test gap",
        },  # fmt: skip
        {
            "date": "2016-04-04",
            "series": ["usd_broad"],
            "status": "candidate",
            "explanation": "test gap",
        },  # fmt: skip
    ],
}
NO_MARKERS = pd.DataFrame(columns=["series", "date"])


def test_union_calendar_classifies_and_reconciles() -> None:
    u = cal.build_union_calendar(_present(), _holidays(), dt.date(2016, 3, 28), EXPL, NO_MARKERS)
    t = u.table.set_index("date")
    assert t.loc[D("2016-04-01"), "n50_tri_absence"] == "NSE_HOLIDAY"
    assert t.loc[D("2016-04-01"), "exclusion_reason"] == "NSE_HOLIDAY"
    assert t.loc[D("2016-04-02"), "exclusion_reason"] == "SPECIAL_SESSION"
    assert t.loc[D("2016-04-03"), "exclusion_reason"] == "WEEKEND"
    assert t.loc[D("2016-03-30"), "brent_usd_absence"] == "SOURCE_GAP"
    assert "brent_usd [date:2016-03-30]" in t.loc[D("2016-03-30"), "source_gap_explanations"]
    assert set(u.gaps["series"]) == {"brent_usd", "usd_broad"}
    a = cal.audit_summary(u.table, dt.date(2016, 4, 1), dt.date(2016, 4, 6))
    tot = a.loc[a["year"] == "total"].iloc[0]
    assert tot["union_rows"] == tot["aligned_rows"] + tot["excluded_rows"] == 10
    assert tot["aligned_rows"] == 6 and tot["aligned_in_sample"] == 3
    assert a["reconciles"].all()


def test_unexplained_source_gap_fails() -> None:
    with pytest.raises(cal.CalendarError, match="2016-03-30 brent_usd"):
        cal.build_union_calendar(
            _present(), _holidays(), dt.date(2016, 3, 28), {"rules": [], "dates": []}, NO_MARKERS
        )


def test_publisher_marker_rule_explains_a_gap() -> None:
    expl = {
        "rules": [
            {
                "id": "h10_nd",
                "series": ["usd_broad"],
                "when": "publisher_missing_marker",
                "status": "publisher_record",
                "explanation": "ND",
            }
        ],  # fmt: skip
        "dates": [EXPL["dates"][0]],
    }
    markers = pd.DataFrame({"series": ["usd_broad"], "date": [D("2016-04-04")]})
    u = cal.build_union_calendar(_present(), _holidays(), dt.date(2016, 3, 28), expl, markers)
    assert u.gaps.set_index("series").loc["usd_broad", "explanation_id"] == "h10_nd"


# --------------------------------------------------------------------------------
# resampling
# --------------------------------------------------------------------------------


def _panel(dates: list[str], values: list[float]) -> pd.DataFrame:
    return pd.DataFrame({"date": pd.to_datetime(dates), "x": values})


def test_resample_endpoints_hand_fixture() -> None:
    dates = ["2016-03-30", "2016-03-31", "2016-04-04", "2016-04-08", "2016-04-11",
             "2016-04-29", "2016-05-02", "2016-05-31"]  # fmt: skip
    vals = [9.0, 10.0, 11.0, 12.0, 13.0, 14.0, 15.0, 16.0]
    p = _panel(dates, vals)
    w = rs.resample(p, "weekly", dt.date(2016, 4, 1), dt.date(2016, 5, 31), ("x",)).table
    assert w["period"].tolist()[:2] == ["2016-W14", "2016-W15"]
    first = w.iloc[0]
    assert first["period_end_date"] == D("2016-04-08") and first["base_date"] == D("2016-03-31")
    assert first["n_daily_obs"] == 2
    assert first["r_x"] == pytest.approx(100 * np.log(12.0 / 10.0))
    m = rs.resample(p, "monthly", dt.date(2016, 4, 1), dt.date(2016, 5, 31), ("x",)).table
    assert m["period"].tolist() == ["2016-04", "2016-05"]
    assert m.iloc[0]["period_end_date"] == D("2016-04-29")
    assert m.iloc[0]["r_x"] == pytest.approx(100 * np.log(14.0 / 10.0))  # seed 03-31
    assert m.iloc[1]["r_x"] == pytest.approx(100 * np.log(16.0 / 14.0))
    assert m["period_complete"].all() and m["in_sample"].all()


def test_incomplete_month_is_out_of_sample() -> None:
    p = _panel(["2016-03-31", "2016-04-29", "2016-05-10"], [1.0, 2.0, 3.0])
    m = rs.resample(p, "monthly", dt.date(2016, 4, 1), dt.date(2016, 5, 10), ("x",)).table
    assert m.set_index("period").loc["2016-05", "in_sample"] == False  # noqa: E712


def test_fy_boundary_and_ytd_split() -> None:
    dates = ["2016-03-31", "2017-03-31", "2017-04-03", "2018-03-28", "2018-04-02"]
    p = _panel(dates, [100.0, 110.0, 111.0, 121.0, 122.0])
    r = rs.resample(p, "annual_fy", dt.date(2016, 4, 1), dt.date(2018, 4, 2), ("x",))
    assert r.table["period"].tolist() == ["FY17", "FY18"]
    fy17 = r.table.iloc[0]
    assert fy17["period_end_date"] == D("2017-03-31") and fy17["base_date"] == D("2016-03-31")
    assert r.table.iloc[1]["period_end_date"] == D("2018-03-28")
    assert r.table.iloc[1]["r_x"] == pytest.approx(100 * np.log(121.0 / 110.0))
    assert r.ytd["period"].tolist() == ["FY19"]
    keys = rs.period_keys(pd.Series(pd.to_datetime(["2017-03-31", "2017-04-01"])), "annual_fy")
    assert keys["period"].tolist() == ["FY17", "FY18"]


def test_cy_excludes_partial_first_year() -> None:
    p = _panel(["2016-03-31", "2016-12-30", "2017-12-29", "2018-06-01"], [1.0, 2.0, 3.0, 4.0])
    r = rs.resample(p, "annual_cy", dt.date(2016, 4, 1), dt.date(2018, 6, 1), ("x",))
    assert r.table["period"].tolist() == ["2017"]
    assert r.table.iloc[0]["base_date"] == D("2016-12-30")
    assert r.ytd["period"].tolist() == ["2018"]


# --------------------------------------------------------------------------------
# outliers
# --------------------------------------------------------------------------------


class _EchoChecker:
    """Stands in for RawRowChecker: returns the level the panel used."""

    def __init__(self, panel: pd.DataFrame) -> None:
        self.lookup: dict[str, float] = {}
        for s in ("brent_usd", "usdinr", "n50_tri", "n500_tri", "n50_pri", "n500_pri",
                  "usd_broad"):  # fmt: skip
            for src, v in zip(panel[f"src_{s}"], panel[s], strict=True):
                self.lookup[src] = float(v)

    def level(self, series: str, src: str) -> tuple[float | None, str]:
        return self.lookup.get(src), "ok"


def test_outlier_log_schema_and_flags() -> None:
    n = 60
    dates = pd.bdate_range("2016-04-01", periods=n)
    rng = np.random.default_rng(0)
    p = pd.DataFrame({"date": dates, "in_sample": True, "gap_days": 1})
    for s in ("brent_usd", "usdinr", "n50_tri", "n500_tri", "n50_pri", "n500_pri",
              "usd_broad"):  # fmt: skip
        lv = 100 * np.exp(np.cumsum(rng.normal(0, 0.005, n)))
        p[s] = lv
        p[f"src_{s}"] = [f"f/{s}#{i}" for i in range(n)]
    p.loc[30:, "brent_usd"] *= 1.3  # a 26% jump on row 30
    p["brent_inr"] = p["brent_usd"] * p["usdinr"]
    for s in outl.OUTLIER_SERIES:
        p[f"r_{s}"] = pnl.log_ret(p[s], p[s].shift(1))
    native = {"brent_usd": pd.DataFrame({
        "date": pd.bdate_range("2016-01-01", periods=4), "value": [5.0, 5.0, 5.0, 6.0],
        "source_file": "f", "source_row": [1, 2, 3, 4]})}  # fmt: skip
    chk = _EchoChecker(p)
    chk.lookup.update({"f#1": 5.0, "f#2": 5.0, "f#3": 5.0})
    a = outl.audit(p, native, pd.DataFrame(columns=["date", "value"]),
                   pd.DataFrame(columns=["date", "title"]), 4.0, 10.0, 3, chk)  # type: ignore[arg-type]  # fmt: skip
    log = a.log
    assert list(log.columns) == outl.OUTLIER_COLUMNS
    assert set(log["status"]) <= set(outl.STATUSES)
    jump = log.loc[(log["series"] == "brent_usd") & (log["date"] == dates[30])].iloc[0]
    assert jump["raw_row_check"] == "confirmed" and jump["action"] == "kept"
    assert "|r|>10" in jump["rule"]
    stale = log.loc[log["rule"] == "stale_run>=3"].iloc[0]
    assert stale["run_length"] == 3 and stale["status"] == "stale_run_raw_confirmed"


# --------------------------------------------------------------------------------
# forward-fill exhibit, KPIs
# --------------------------------------------------------------------------------


def test_ffill_creates_artificial_zero_returns() -> None:
    s = fixture_series()
    ff = ffx.ffill_panel(s, dt.date(2016, 3, 28), dt.date(2016, 4, 6))
    # Brent is forward-filled onto 03-30 and the 04-02 special session, NSE onto
    # 04-01, USD/INR onto 04-02.
    row = ff.loc[ff["date"] == D("2016-03-30")].iloc[0]
    assert row["r_brent_usd"] == 0 and not row["brent_usd_native"]
    ex = ffx.build_exhibit(
        aligned_fixture(), s, dt.date(2016, 3, 28), dt.date(2016, 3, 28), dt.date(2016, 4, 6)
    )
    z = ex.zeros.set_index("series")
    assert z.loc["brent_usd", "artificial_zero_returns"] == 2
    assert z.loc["n50_tri", "artificial_zero_returns"] == 1
    assert z.loc["usdinr", "artificial_zero_returns"] == 1
    assert z.loc["usdinr", "zero_returns_inner"] == 0


def test_fisher_ci_contains_r() -> None:
    lo, hi = ffx.fisher_ci(0.3, 100)
    assert lo < 0.3 < hi
    assert np.isnan(ffx.fisher_ci(0.3, 3)[0])


def test_kpi_bases_and_changes() -> None:
    dates = ["2025-12-30", "2025-12-31", "2026-03-30", "2026-04-02"]
    aligned = pd.DataFrame({"date": pd.to_datetime(dates)})
    native = {}
    for s in kpimod.KPI_SERIES:
        aligned[s] = [100.0, 110.0, 121.0, 125.0]
        if s != "brent_inr":
            col = kpimod.VALUE_COL.get(s, "value")
            native[s] = pd.DataFrame({"date": pd.to_datetime([*dates, "2026-04-03"]),
                                      col: [100.0, 110.0, 121.0, 125.0, 132.0]})  # fmt: skip
    k = kpimod.kpi_levels(aligned, native).set_index("series")
    assert k.loc["brent_usd", "latest_date"] == D("2026-04-03")
    assert k.loc["brent_usd", "ytd_cy2026_pct"] == pytest.approx(20.0)
    assert k.loc["brent_usd", "ytd_fy27_pct"] == pytest.approx(100 * (132 / 121 - 1))
    assert k.loc["brent_inr", "latest_date"] == D("2026-04-02")


# --------------------------------------------------------------------------------
# dictionary, cutoff resolver
# --------------------------------------------------------------------------------


def test_every_spec_column_resolves_once() -> None:
    d = dic.build_dictionary()
    assert not d.table.duplicated(["file", "field"]).any()
    assert (d.table["description"].str.len() > 0).all()
    fx = d.table.loc[d.table["field"] == "r_usdinr", "sign_convention"]
    assert (fx == "USD/INR is INR per 1 USD; a positive return means the rupee weakens.").all()


def test_coverage_detects_undocumented_and_phantom_columns() -> None:
    spec = dic.load_spec()
    actual = {f: list(v["columns"]) for f, v in spec["files"].items()}
    assert dic.coverage_problems(spec, actual) == []
    actual["data/final/dataset_weekly.csv"] = [*actual["data/final/dataset_weekly.csv"], "new"]
    del actual["data/final/outlier_log.csv"]
    actual["data/final/extra.csv"] = ["a"]
    probs = dic.coverage_problems(spec, actual)
    assert len(probs) == 3


def test_unknown_column_fails() -> None:
    spec = dic.load_spec()
    with pytest.raises(dic.DictionaryError):
        dic.resolve(spec, "data/final/dataset_daily.csv", "mystery_column")


def test_resolve_cutoff_reads_generated_json(tmp_path: Path) -> None:
    cfg = load_config()
    p = tmp_path / "cutoffs.json"
    with pytest.raises(ConfigError):
        resolve_cutoff(cfg, p)
    p.write_text(json.dumps({"analytical_cutoff": "2026-11-27"}), encoding="utf-8")
    assert resolve_cutoff(cfg, p) == dt.date(2026, 11, 27)
    p.write_text(json.dumps({"analytical_cutoff": "2020-01-01"}), encoding="utf-8")
    with pytest.raises(ConfigError):
        resolve_cutoff(cfg, p)
