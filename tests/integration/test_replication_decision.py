"""Cross-family checks of the frozen vintage using licensed local inputs."""

from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd
import pytest

from crn import paths
from crn.config import load_config, resolve_cutoff
from crn.facts import FactStore
from crn.guard import UNSEAL_ENV_VALUE, UNSEAL_ENV_VAR, load_for_decision
from crn.verify import replicate_decision as audit

FINAL = paths.FINAL_DIR
HOLDOUT = paths.RESULTS_DIR / "decision" / "holdout"


@pytest.fixture(scope="module")
def inputs() -> audit.ReplicationInputs:
    if os.getenv(UNSEAL_ENV_VAR) != UNSEAL_ENV_VALUE:
        pytest.skip("P09 holdout comparisons require the H2 sign-off environment")
    for path in (
        FINAL / "dataset_daily.csv",
        FINAL / "dataset_daily_native_nse.parquet",
        HOLDOUT / "local" / "downside_path.parquet",
    ):
        if not path.is_file():
            pytest.skip(f"frozen local input unavailable: {path.name}")
    return audit.load_inputs(FINAL, HOLDOUT)


def test_shock_primary(inputs: audit.ReplicationInputs) -> None:
    expected = json.loads((HOLDOUT / "shock_study.json").read_text(encoding="utf-8"))
    primary = expected["triggers"]["primary"]["by_index"]["n500"]
    days = audit.shock_days(inputs)
    trigger = days.loc[days["trigger"]]
    assert len(days) == expected["n_eligible"]
    assert len(trigger) == primary["n_trig_days"]
    assert audit.episode_count(trigger["native_position"], inputs.cfg) == primary["n_episodes"]
    risk_trigger = trigger["loss"].mean()
    risk_baseline = days.loc[~days["trigger"], "loss"].mean()
    assert risk_trigger == pytest.approx(primary["p_trig"], abs=0.005)
    assert risk_baseline == pytest.approx(primary["p_base"], abs=0.005)
    assert 100 * (risk_trigger - risk_baseline) == pytest.approx(primary["rd_pp"]["point"], abs=0.5)


def test_hedge_cvar_points(inputs: audit.ReplicationInputs) -> None:
    points = audit.hedge_points(inputs)
    stored = json.loads((HOLDOUT / "hedge.json").read_text(encoding="utf-8"))
    hedge = stored["portfolios"]["n500_tri"]
    for strategy in ("C", "S"):
        assert points[strategy] == pytest.approx(
            hedge["metrics"]["base"][strategy]["cvar5_5d_pct"], abs=1e-9
        )
    assert points["C"] - points["S"] == pytest.approx(
        hedge["diffs"]["cvar_C_minus_S"]["point"], abs=1e-9
    )
    assert points["development_notional"] == pytest.approx(hedge["s_bar"], abs=1e-9)


def test_model_predictions_on_identical_targets(inputs: audit.ReplicationInputs) -> None:
    days = audit.shock_days(inputs)
    predictions = inputs.predictions.loc[inputs.predictions["index"].eq("n500")]
    pd.testing.assert_index_equal(predictions.index.as_unit("ns"), days.index.as_unit("ns"))
    np.testing.assert_array_equal(predictions["loss"], days["loss"])
    stored = json.loads((HOLDOUT / "downside_model.json").read_text(encoding="utf-8"))
    metrics = stored["n500"]["evaluations"]["holdout"]
    scores = audit.brier_scores(predictions)
    assert len(predictions) == metrics["n"]
    assert int(days["loss"].sum()) == metrics["events"]
    assert set(scores) == {"brier", "brier_clim", "brier_vol", "bss_vs_clim", "bss_vs_vol"}
    for name, score in scores.items():
        assert score == pytest.approx(metrics["estimates"][name]["point"], abs=1e-12)


def test_raw_union_calendar() -> None:
    cfg = load_config()
    union = pd.read_csv(FINAL / "raw_union_calendar.csv", parse_dates=["date"])
    expected = pd.read_csv(FINAL / "calendar_audit_summary.csv").set_index("year")
    actual = audit.calendar_totals(union, cfg, resolve_cutoff(cfg))
    pd.testing.assert_frame_equal(actual[expected.columns], expected)


def test_brent_inr_log_identity(inputs: audit.ReplicationInputs) -> None:
    residual = audit.brent_identity_error(inputs.aligned)
    store = FactStore.load(paths.FACTS_STAGING_DIR / "P02.json")
    assert residual <= 1e-10
    assert residual == pytest.approx(
        store.get("data.panel.identity.daily.max_abs_residual"), abs=1e-15
    )


@pytest.mark.parametrize("frequency", ["weekly", "monthly"])
def test_period_end_returns(inputs: audit.ReplicationInputs, frequency: str) -> None:
    actual = audit.period_end_returns(inputs.aligned, frequency, inputs.cfg)
    expected = pd.read_csv(
        FINAL / f"dataset_{frequency}.csv",
        index_col="period",
        parse_dates=["period_end_date", "base_date"],
    )
    expected = load_for_decision(expected.rename(columns={"period_end_date": "date"}), "holdout")
    expected = expected.rename(columns={"date": "period_end_date"})
    samples = ["2018-07-10", "2020-04-21", "2026-11-27"]
    requested = pd.DatetimeIndex(samples)
    pattern = "%G-W%V" if frequency == "weekly" else "%Y-%m"
    labels = requested.strftime(pattern)
    pd.testing.assert_frame_equal(
        actual.loc[labels], expected.loc[labels, actual.columns], rtol=0, atol=1e-10
    )


def test_headline_beta_and_crude_correlation(inputs: audit.ReplicationInputs) -> None:
    # Check the point estimates behind headline branches A and B with a QR/SVD solve
    # and a paired correlation on the common-date return panel.
    store = FactStore.load(paths.FACTS_STAGING_DIR / "P05.json")
    returns = inputs.aligned.loc[inputs.aligned["in_sample"]]
    features = returns[["r_brent_usd", "r_usdinr"]].to_numpy()
    y = returns["r_n500_tri"].to_numpy()
    regressors = np.column_stack((np.ones(len(y)), features))
    _, _, fx_beta = np.linalg.lstsq(regressors, y, rcond=None)[0]
    correlation = np.corrcoef(features[:, 0], y)[0, 1]
    assert fx_beta == pytest.approx(store.get("q5.beta.daily.n500_tri.usdinr_two_factor"), rel=0.02)
    assert correlation == pytest.approx(
        store.get("q1.corr.daily.brent_usd__n500_tri.pearson"), abs=0.005
    )


def test_closed_form_brier() -> None:
    rows = pd.DataFrame(
        {
            "loss": [0, 1],
            "p_model": [0.25, 0.75],
            "p_climatology": [0.5, 0.5],
            "p_vol_only": [0.0, 0.5],
        }
    )
    assert audit.brier_scores(rows) == {
        "brier": 1 / 16,
        "brier_clim": 1 / 4,
        "brier_vol": 1 / 8,
        "bss_vs_clim": 3 / 4,
        "bss_vs_vol": 1 / 2,
    }
