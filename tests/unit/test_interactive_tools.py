"""Focused checks of the shared interactive entry points and compiled-data parity."""

from __future__ import annotations

import json
import runpy

import pandas as pd
import pytest
from google.genai import types

from crn import paths
from crn.align.panel import log_ret
from crn.align.resample import period_keys
from crn.interactive import tools
from crn.interactive.data_access import data_frame, get_data, load_daily_panel, study_config
from crn.interactive.registry import GEMINI_TOOLS, OPENAI_TOOLS, TOOL_MAP, execute_tool
from crn.stats.corr import corr_ci
from crn.stats.partial import partial_corr
from crn.stats.regress import ols_hac


@pytest.fixture(scope="module")
def panel() -> pd.DataFrame:
    if not any((paths.FINAL_DIR / f"dataset_daily.{ext}").exists() for ext in ("csv", "parquet")):
        pytest.skip("Local compiled daily data is unavailable")
    return load_daily_panel()


def test_dispatch_headline_parity(panel: pd.DataFrame) -> None:
    sample = panel.loc[panel["in_sample"]]
    start, end = (value.date().isoformat() for value in (sample.date.min(), sample.date.max()))
    predictors = ["r_brent_usd", "r_usdinr"]
    result = execute_tool(
        "run_regression",
        dict(target="n500_tri", predictors=predictors, start_date=start, end_date=end),
    )
    assert result["status"] == "ok"
    fitted = ols_hac(sample["r_n500_tri"], sample[predictors]).beta("r_usdinr")
    beta = result["stats"]["model"]["betas"]["r_usdinr"]
    observed = tuple(beta[k] for k in ("point", "ci_lo", "ci_hi"))
    assert observed == pytest.approx((fitted.point, fitted.ci_lo, fitted.ci_hi), abs=1e-12)
    assert beta["n"] == 2524
    assert [round(value, 2) for value in observed] == [-1.14, -1.44, -0.84]
    verifier = runpy.run_path(str(paths.ROOT / "reproduce_headline.py"))
    csv = paths.FINAL_DIR / "dataset_daily.csv"
    if csv.is_file():
        returns, _ = verifier["read_returns"](csv)
        assert verifier["fit_fx"](returns) == pytest.approx(observed, abs=1e-10)
    assert result["metadata"]["sample_split"] == "full_sample"
    assert result["stats"]["brent_inr_anatomy"]["intervals"]["share_fx"]["status"] == "ok"
    json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("freq", ["weekly", "monthly", "annual_fy", "annual_cy"])
def test_resampling_uses_last_aligned_level(panel: pd.DataFrame, freq: str) -> None:
    start, end = "2018-07-10", "2021-02-15"
    daily = panel.loc[panel.date.between(start, end)]
    keys = period_keys(daily["date"], freq)["period"]
    expected = daily.groupby(keys, sort=False).tail(1)
    frame, meta = data_frame(start, end, freq, include_provenance=True)
    assert frame["date"].tolist() == expected["date"].tolist()
    assert frame["src_brent_usd"].tolist() == expected["src_brent_usd"].tolist()
    assert frame["brent_usd"].tolist() == expected["brent_usd"].tolist()
    assert pd.isna(frame["r_brent_usd"].iloc[0])
    assert frame["r_brent_usd"].iloc[1:].tolist() == pytest.approx(
        log_ret(expected["brent_usd"], expected["brent_usd"].shift()).iloc[1:].tolist()
    )
    assert meta["n_obs"] == len(expected)
    assert bool(meta["small_sample_warning"]) == freq.startswith("annual")
    assert not frame["period_complete"].iloc[0]
    assert not frame["period_complete"].iloc[-1]


def test_correlation_and_controls_match_engine(panel: pd.DataFrame) -> None:
    start, end = "2021-01-01", "2022-12-31"
    frame = panel.loc[panel.date.between(start, end)]
    a, b = "r_brent_usd", "r_n500_tri"
    for method in ("pearson", "spearman", "winsorized"):
        got = tools.run_correlation(a, b, start, end, method=method)["stats"]["correlation"]
        expected = corr_ci(frame[a], frame[b], method=method)
        assert (got["point"], got["ci_lo"], got["ci_hi"], got["n"]) == pytest.approx(
            (expected.point, expected.ci_lo, expected.ci_hi, expected.n)
        )
    controls = ["r_usd_broad"]
    result = tools.run_correlation(a, b, start, end, controls=controls)
    assert result["stats"]["correlation"]["point"] == pytest.approx(
        partial_corr(frame[a], frame[b], frame[controls]).point
    )
    matrix = tools.run_correlation_matrix([a, b], start, end)["data"]
    assert matrix["point"][0][1] == matrix["point"][1][0]
    assert matrix["point"][0][0] == pytest.approx(1.0)
    assert matrix["n"][0][1] == len(frame)


def test_small_samples_and_empty_periods(panel: pd.DataFrame) -> None:
    start, end = "2026-11-26", "2026-11-27"
    args = ("brent_usd", "n500_tri")
    for result in (
        tools.run_correlation(*args, start, end, method="winsorized"),
        tools.run_correlation_matrix(list(args), start, end),
        tools.run_rolling_correlation(*args, start_date=start, end_date=end),
        tools.run_lead_lag(*args, start_date=start, end_date=end),
        tools.run_regression(args[1], [args[0]], start, end),
        tools.run_regime_comparison(*args, start_date=start, end_date=end),
        get_data("2040-01-01", "2040-02-29", "annual_fy"),
    ):
        assert result["status"] == "insufficient_data"
        json.dumps(result, allow_nan=False)


@pytest.mark.parametrize("kind", ["volatility", "crude", "rupee"])
def test_regime_intervals_and_p_values(panel: pd.DataFrame, kind: str) -> None:
    result = tools.run_regime_comparison("brent_usd", "n500_tri", kind, "2021-01-01", "2022-12-31")
    assert result["status"] == "ok"
    stats = result["stats"]
    assert sum(group["n"] for group in stats["regimes"].values()) == stats["n"]
    for group in stats["regimes"].values():
        for key in ("correlation", "beta"):
            assert group[key]["n"] == group["n"]
            assert group[key]["ci_lo"] < group[key]["point"] < group[key]["ci_hi"]
    for diff in stats["differences"].values():
        assert diff["ci_lo"] <= diff["ci_hi"]
        assert 0 <= diff["p_two_sided"] <= 1
        assert diff["n"] == stats["n"]


def test_rolling_and_lead_lag(panel: pd.DataFrame) -> None:
    rolling = tools.run_rolling_correlation("brent_usd", "n500_tri", 20, "2025-01-01", "2025-06-30")
    assert rolling["data"][0]["n"] == 20
    assert rolling["data"][0]["ci_lo"] < rolling["data"][0]["rho"]
    lag = tools.run_lead_lag("brent_usd", "n500_tri", 2, "2025-01-01", "2025-03-31")
    assert [row["lag"] for row in lag["data"]] == [-2, -1, 0, 1, 2]
    assert lag["data"][0]["n"] + 2 == lag["stats"]["n"]
    assert lag["stats"]["familywise_95_null_band"][1] > 0
    json.dumps(lag, allow_nan=False)


def test_snapshot_and_rolling_regression(panel: pd.DataFrame) -> None:
    start, end = "2025-01-01", "2025-04-30"
    selected = panel.loc[panel.date.between(start, end)]
    snapshot = tools.get_market_snapshot(start, end)
    assert snapshot["data"]["brent_inr"]["latest_level"] == selected["brent_inr"].iloc[-1]
    assert snapshot["stats"]["stress_signal"]["as_of"] == end
    assert isinstance(snapshot["stats"]["stress_signal"]["active"], bool)
    result = tools.run_regression("n500_tri", ["brent_usd"], start, end, rolling_window=20)
    latest = result["data"]["rows"][-1]
    sample = selected.tail(20)
    beta = ols_hac(sample["r_n500_tri"], sample[["r_brent_usd"]]).beta("r_brent_usd")
    assert latest["n"] == beta.n
    assert latest["r_brent_usd"] == pytest.approx(beta.point)
    assert latest["r_brent_usd_lo"] == pytest.approx(beta.ci_lo)
    assert latest["r_brent_usd_hi"] == pytest.approx(beta.ci_hi)
    json.dumps(snapshot, allow_nan=False)
    json.dumps(result, allow_nan=False)


def test_hedge_and_event_audits() -> None:
    hedge = tools.run_hedge_comparison()
    tactical, standing = (hedge["stats"][key] for key in ("tactical_c_vs_s", "standing_b_vs_u"))
    assert not tactical["switch"]
    assert tactical["cvar_difference_pp"]["point"] > 0
    assert standing["strategy"]["cvar5_5d_pct"] == pytest.approx(1.36, abs=0.005)
    assert standing["comparator"]["cvar5_5d_pct"] == pytest.approx(4.09, abs=0.005)
    assert standing["cvar_difference_pp"]["point"] == pytest.approx(-2.72, abs=0.005)
    assert standing["cvar_difference_pp"]["ci_lo"] == pytest.approx(-3.31, abs=0.005)
    assert standing["cvar_difference_pp"]["ci_hi"] == pytest.approx(-2.21, abs=0.005)
    assert standing["variance_change_pct"] == pytest.approx(-90.94, abs=0.005)
    assert tools.run_hedge_comparison("2019-01-01", "2020-05-01")["status"] == "insufficient_data"
    events = tools.search_events()
    assert events["stats"]["audit_counts"] == {
        "proposed": 34,
        "verified_against_primary_records": 33,
        "timeline_displayed": 16,
    }
    assert sum(row["shown_on_timeline"] for row in events["data"]) == 16
    assert (
        tools.search_events(keyword="EV032")["data"][0]["review"]
        == "independent_recheck_unresolved"
    )
    assert tools.search_events(keyword="EV019")["data"][0]["review"] == "independently_rechecked"


def test_registry_validation_and_full_output(panel: pd.DataFrame) -> None:
    assert {item["function"]["name"] for item in OPENAI_TOOLS} == TOOL_MAP.keys()
    assert len(types.Tool.model_validate(GEMINI_TOOLS[0]).function_declarations) == len(TOOL_MAP)
    assert execute_tool("missing", {})["error"]["code"] == "unknown_tool"
    assert execute_tool("get_data", {})["error"]["code"] == "invalid_arguments"
    assert execute_tool("get_data", [])["error"]["code"] == "invalid_arguments"
    assert execute_tool("get_data", "{invalid")["error"]["code"] == "invalid_arguments"
    assert (
        execute_tool("get_data", {"start_date": "2025-02-29", "end_date": None})["status"]
        == "error"
    )
    assert execute_tool("search_events", {"kw": "opec"})["status"] == "error"
    assert (
        execute_tool("run_lead_lag", {"x": "brent_usd", "y": "n500_tri", "max_lag": True})["status"]
        == "error"
    )
    args = {"start_date": "2025-01-01", "end_date": "2025-07-01", "columns": ["brent_usd"]}
    small = execute_tool("get_data", args, max_items=2)
    full = execute_tool("get_data", args, max_items=None)
    assert execute_tool("get_data", json.dumps(args), max_items=None) == full
    assert small["data"] == [full["data"][0], full["data"][-1]]
    assert small["truncation"]["omitted_items"]["$.data"] == full["stats"]["n"] - 2
    assert "Available columns" in execute_tool("get_data", args | {"columns": ["typo"]})["summary"]
    assert full["metadata"]["sample_split"] == "post_2023"
    cutoff = study_config().split.dev_end.isoformat()
    assert get_data(None, cutoff)["metadata"]["sample_split"] == "in_sample"
