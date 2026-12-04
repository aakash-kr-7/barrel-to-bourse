"""Exercise the analysis entry points with small in-memory aligned panels."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

import numpy as np
import pandas as pd
import pytest

from crn.analysis import q1
from crn.config import load_config
from crn.stats._base import Estimate


class AnalysisSink:
    def __init__(self) -> None:
        cfg = load_config()
        self.cfg = replace(cfg, bootstrap=replace(cfg.bootstrap, reps=20))
        self.frames: dict[str, pd.DataFrame] = {}
        self.tables: dict[str, pd.DataFrame] = {}
        self.payloads: dict[str, Any] = {}
        self.facts: dict[str, Estimate | float | int | str] = {}

    def frame(self, freq: str = "daily", *, warmup: bool = False) -> pd.DataFrame:
        assert not warmup
        return self.frames[freq]

    def write(self, rel: str, frame: pd.DataFrame) -> None:
        self.tables[rel] = frame

    def json(self, rel: str, payload: Any) -> None:
        self.payloads[rel] = payload

    def fact(self, fid: str, estimate: Estimate | float | int | str, **_: Any) -> str:
        self.facts[fid] = estimate
        return fid


def _panel(n: int) -> pd.DataFrame:
    rng = np.random.default_rng(401)
    oil, fx, n50, n500 = rng.normal(size=(4, n))
    return pd.DataFrame(
        {
            "r_brent_usd": oil,
            "r_brent_inr": oil + fx,
            "r_usdinr": fx,
            "r_n50_tri": n50,
            "r_n500_tri": n500,
        },
        index=pd.bdate_range("2020-01-02", periods=n, name="date"),
    )


def test_q1_writes_both_five_series_views_and_actual_annual_cutoffs() -> None:
    ctx = AnalysisSink()
    for freq, n in zip(ctx.cfg.frequencies, (41, 31, 24, 10, 9), strict=True):
        ctx.frames[freq] = _panel(n)
    q1.run(ctx)  # type: ignore[arg-type]

    table = ctx.tables["q1/corr_long.parquet"]
    assert table.groupby("frequency").size().to_dict() == {
        "daily": 30,
        "weekly": 30,
        "monthly": 30,
        "annual_fy": 20,
        "annual_cy": 20,
    }
    assert table.query("frequency == 'annual_fy'")["r_crit"].unique() == pytest.approx([0.63189686])
    assert table.query("frequency == 'annual_cy'")["r_crit"].unique() == pytest.approx([0.66638361])
    assert table.query("frequency.str.startswith('annual')", engine="python")["low_power"].all()
    assert "q1.corr.daily.brent_usd__n500_tri.pearson" in ctx.facts

    daily = ctx.payloads["q1/corr_matrix_daily.json"]
    assert set(daily["views"]) == {"USD", "INR"}
    assert daily["series"] == ["brent_usd", "brent_inr", "usdinr", "n50", "n500"]
    assert daily["matrix"][0][0]["r"] == 1
    assert daily["matrix"][0][4]["r"] == daily["matrix"][4][0]["r"]
    assert daily["matrix"][0][4]["boot_lo"] is not None
    assert daily["matrix"][0][4]["n"] == 41


def test_q2_rolling_windows_and_anomaly_runs_use_past_sessions() -> None:
    from crn.analysis import q2

    ctx = AnalysisSink()
    panel = _panel(600)
    # An abrupt change from unrelated moves to almost identical returns.
    panel.loc[panel.index[470:], "r_n500_tri"] += 4 * panel["r_brent_usd"].iloc[470:]
    ctx.frames["daily"] = panel
    q2.run(ctx)  # type: ignore[arg-type]

    rolling = ctx.tables["q2/rolling.parquet"]
    assert len(rolling) == 7 * 2 * 600
    oil_broad_market = "pair == 'brent_usd__n500'"
    trace = rolling.query(f"{oil_broad_market} and window == 60").set_index("date")["rho"]
    assert trace.iloc[:59].isna().all()
    assert trace.iloc[59] == pytest.approx(
        np.corrcoef(panel[["r_brent_usd", "r_n500_tri"]].iloc[:60].T)[0, 1]
    )
    history = ctx.tables["q2/kpi_corr60.parquet"].query(oil_broad_market).set_index("metric")
    assert history.loc["latest", "n"] == 60
    assert history.loc["hist_mean", "n"] == 541
    assert history.loc["share_positive", "value"] + history.loc["share_negative", "value"] == 1
    assert history.loc["n_sign_regimes_ge60", "value"] >= 1
    assert "q2.rolling60_min.daily.brent_usd__n500_tri.full" in ctx.facts

    anomalies = ctx.tables["q2/anomalies.parquet"]
    flagged = anomalies.query(oil_broad_market)
    assert len(flagged) == 1
    assert flagged.iloc[0]["start"] > panel.index[470]
    assert flagged.iloc[0]["peak_date"] >= flagged.iloc[0]["start"]
    assert flagged.iloc[0]["peak_date"] <= flagged.iloc[0]["end"]
    assert flagged.iloc[0]["z_score"] > 3.6776
    assert "brent_usd__usdinr" not in set(anomalies["pair"])

    after_peak = panel.index.get_loc(flagged.iloc[0]["peak_date"]) + 1
    perturbed = AnalysisSink()
    perturbed.frames["daily"] = panel.copy()
    perturbed.frames["daily"].iloc[after_peak:, :] *= -10
    q2.run(perturbed)  # type: ignore[arg-type]
    changed = perturbed.tables["q2/rolling.parquet"].query(f"{oil_broad_market} and window == 60")
    np.testing.assert_array_equal(changed["rho"].iloc[:after_peak], trace.iloc[:after_peak])

    truncated = AnalysisSink()
    truncated.frames["daily"] = panel.iloc[:after_peak].copy()
    q2.run(truncated)  # type: ignore[arg-type]
    peak_without_future = truncated.tables["q2/anomalies.parquet"].query(oil_broad_market).iloc[0]
    assert peak_without_future["peak_date"] == flagged.iloc[0]["peak_date"]
    assert peak_without_future["z_score"] == pytest.approx(flagged.iloc[0]["z_score"])


def _timing_panel() -> pd.DataFrame:
    panel = _panel(141)
    oil = panel["r_brent_usd"].to_numpy()
    fx = panel["r_usdinr"].to_numpy()
    panel["r_n500_tri"] = np.r_[1, 2 * oil[:-1]]
    panel["r_n50_tri"] = np.r_[3 * fx[1:], 1]
    panel["usdinr_administrator"] = ["RBI"] * 12 + ["FBIL"] * 129
    for index in ("n50", "n500"):
        panel[f"{index}_open_valid"] = True
        panel[f"r_{index}_intraday"] = np.r_[1, 3 * oil[:-1]]
        panel[f"r_{index}_overnight"] = np.r_[1, 4 * oil[:-1]]
        panel.loc[panel.index[5], f"r_{index}_overnight"] = np.nan
    return panel


def test_q3_lag_sign_null_band_and_pre_shifted_regression_samples() -> None:
    from crn.analysis import q3

    ctx = AnalysisSink()
    ctx.frames = {"daily": _timing_panel(), "weekly": _panel(39)}
    q3.run(ctx)  # type: ignore[arg-type]

    curves = ctx.tables["q3/leadlag.parquet"]
    assert len(curves) == (12 * 41) + (6 * 17)
    close = curves.query(
        "x == 'brent_usd' and y == 'n500' and freq == 'daily' and y_return == 'close_to_close'"
    )
    at_one = close.set_index("k").loc[1]
    assert at_one["rho"] == pytest.approx(1)
    assert at_one["n"] == 140
    assert at_one["band_pointwise_hi"] < at_one["band_maxstat"] < at_one["rho"]
    assert at_one["fact_id"] == "q3.leadlag.daily.brent_usd__n500_tri.lag1"
    assert "q3.leadlag_maxabs.daily.usdinr__n500_tri.lags_2_20" in ctx.facts
    assert "q3.leadlag_band.daily.brent_usd__n500_tri.max_stat" in ctx.facts

    split = ctx.tables["q3/tz_split.parquet"]
    assert len(split) == 10
    oil = split.query("y == 'n500' and x == 'brent_usd'").set_index("component")
    assert oil.loc["overnight", "beta"] == pytest.approx(4)
    assert oil.loc["overnight", "n"] == 139
    assert oil.loc["intraday", "beta"] == pytest.approx(3)
    assert oil.loc["intraday", "n"] == 140
    reverse = split.query("test == 'fx_lag_minus1' and y == 'n50'").iloc[0]
    assert reverse["beta"] == pytest.approx(1 / 3)
    assert reverse["n"] == 128


def test_q3_refuses_intraday_gap_before_lag_estimation() -> None:
    from crn.analysis import q3

    ctx = AnalysisSink()
    daily = _timing_panel()
    daily.loc[daily.index[15], "r_n500_intraday"] = np.nan
    ctx.frames = {"daily": daily, "weekly": _panel(39)}
    with pytest.raises(ValueError, match="gap-free.*r_n500_intraday"):
        q3.run(ctx)  # type: ignore[arg-type]
