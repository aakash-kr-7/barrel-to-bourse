"""Observation-date perturbations and independent calculation checks."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from crn import paths
from crn.config import load_config
from crn.decision import downside_model, hedge_oos, shock_study
from crn.guard import (
    UNSEAL_ENV_VALUE,
    UNSEAL_ENV_VAR,
    GuardContext,
    HoldoutSealError,
    load_for_decision,
)
from crn.stats import leadlag, regimes, rolling
from crn.stats.regress import nw_lags, ols_hac, rolling_betas


@pytest.fixture(scope="module")
def market() -> tuple[pd.DataFrame, pd.DataFrame, pd.Timestamp]:
    cfg = load_config()
    rng = np.random.default_rng(cfg.seed)
    dates = pd.bdate_range("2020-01-01", periods=900)
    log_returns = 0.01 * rng.normal(size=(3, len(dates)))
    proxy = 100 * np.exp(np.cumsum(log_returns[0]))
    portfolio = 100 * np.exp(np.cumsum(0.6 * log_returns[0] + log_returns[1]))
    native = pd.DataFrame(
        {
            "n50_pri": proxy,
            "n50_open": proxy * 0.999,
            "n50_open_valid": True,
            "n500_tri": portfolio,
            "r_n500_tri": 100 * np.log(portfolio / np.r_[np.nan, portfolio[:-1]]),
        },
        index=dates,
    )
    aligned = native[["r_n500_tri"]].drop(dates[::17]).copy()
    aligned["r_n50_tri"] = 100 * log_returns[0, dates.get_indexer(aligned.index)]
    aligned["r_brent_usd"] = 100 * log_returns[2, dates.get_indexer(aligned.index)]
    aligned["r_usdinr"] = aligned["r_n50_tri"] / 3
    aligned["r_brent_inr"] = aligned["r_brent_usd"] + aligned["r_usdinr"]
    return aligned, native, dates[620]


def test_rolling_stats_and_expanding_anomaly_reference(
    market: tuple[pd.DataFrame, pd.DataFrame, pd.Timestamp],
) -> None:
    original, _, cutoff = market
    changed = original.copy()
    changed.loc[changed.index > cutoff, "r_brent_usd"] *= -40
    cfg = load_config()
    window = cfg.rolling.windows[0]
    anomaly = cfg.anomaly

    def compute(frame: pd.DataFrame) -> tuple[pd.Series, pd.Series, pd.Series, pd.DataFrame]:
        corr = rolling.rolling_corr(frame["r_brent_usd"], frame["r_n500_tri"], window)
        scores = rolling.anomaly_scores(corr, window, min_ref=int(anomaly["min_reference"]))
        flags = rolling.anomaly_flags(scores, float(anomaly["calibrated"]["threshold"]))
        betas = rolling_betas(
            frame["r_n500_tri"], frame[["r_brent_usd", "r_usdinr"]], window=window
        )
        return corr, scores, flags, betas

    expected = compute(original)
    for before, after in zip(expected, compute(changed), strict=True):
        np.testing.assert_allclose(before.loc[:cutoff], after.loc[:cutoff], equal_nan=True)
    assert expected[1].loc[:cutoff].notna().sum() > 100
    assert not expected[0].loc[cutoff:].equals(compute(changed)[0].loc[cutoff:])


def test_regimes_use_previous_row_and_expanding_volatility_threshold(
    market: tuple[pd.DataFrame, pd.DataFrame, pd.Timestamp],
) -> None:
    original, _, cutoff = market
    changed = original.copy()
    changed.loc[changed.index >= cutoff] *= -100
    demand = pd.Series(np.linspace(0, 1, len(original)), index=original.index)
    changed_demand = demand.where(demand.index < cutoff, 0)
    before = regimes.regime_frame(original, demand_share=demand)
    after = regimes.regime_frame(changed, demand_share=changed_demand)
    pd.testing.assert_frame_equal(before.loc[:cutoff], after.loc[:cutoff])
    history = original.loc[original.index < cutoff, "r_n50_tri"]
    volatility = pd.Series(
        np.lib.stride_tricks.sliding_window_view(history.to_numpy(), 20).std(axis=1, ddof=1)
    )
    assert before.loc[:cutoff, "vol_high"].iloc[-1] == (volatility.iloc[-1] > volatility.median())
    assert not before.equals(after)


def test_hedge_ratios_and_model_features(
    market: tuple[pd.DataFrame, pd.DataFrame, pd.Timestamp],
) -> None:
    aligned, native, cutoff = market
    a2, n2 = aligned.copy(), native.copy()
    a2.loc[a2.index > cutoff] *= -100
    n2.loc[n2.index > cutoff, ["n50_pri", "n500_tri", "r_n500_tri"]] *= 100
    cfg = load_config()
    stress = cfg.hedge["stress"]

    def positions(a: pd.DataFrame, n: pd.DataFrame) -> pd.DataFrame:
        legs = hedge_oos.legs(n, "n500_tri")
        betas = hedge_oos.monthly_betas(legs, window=int(cfg.hedge["beta_window"]))
        state = hedge_oos.stress_state(
            a,
            fx_window=int(stress["fx_window"]),
            fx_threshold=float(cfg.hedge["calibrated"]["fx20_threshold"]),
            trigger_series="r_brent_inr",
            trigger_threshold=float(cfg.shock_study["calibrated"]["thresholds"]["r_brent_inr_q95"]),
            lookback=int(stress["trigger_lookback_sessions"]),
        )
        state_at_open = hedge_oos.state_at_sessions(pd.DatetimeIndex(n.index), state)
        ratios = hedge_oos.target_positions(legs, betas, state_at_open, 1.0, 0.0)
        return pd.DataFrame(ratios, index=n.index).assign(stress=state_at_open)

    before = positions(aligned, native)
    after = positions(a2, n2)
    pd.testing.assert_frame_equal(before.loc[:cutoff], after.loc[:cutoff])
    assert before.loc[:cutoff, "B"].abs().max() > 0
    features = downside_model.build_features(aligned, native, "n500")
    shifted = downside_model.build_features(a2, n2, "n500")
    pd.testing.assert_frame_equal(features.loc[:cutoff], shifted.loc[:cutoff])
    assert not features.loc[cutoff:].equals(shifted.loc[cutoff:])

    # An as-of decision at the open cannot use the same day's closing signals.
    a2.loc[a2.index >= cutoff, ["r_brent_inr", "r_usdinr"]] = 1000
    pd.testing.assert_frame_equal(before.loc[:cutoff], positions(a2, n2).loc[:cutoff])


def test_guard_filters_development_and_rejects_missing_authorization(tmp_path: Path) -> None:
    data = pd.DataFrame({"date": pd.to_datetime(["2023-12-29", "2024-01-02"]), "value": [0, 1]})
    seal = json.loads(paths.HOLDOUT_SEAL_JSON.read_text(encoding="utf-8"))
    seal_path = tmp_path / "seal.json"
    ctx = GuardContext(seal_path=seal_path, pass_logs_dir=tmp_path)

    assert load_for_decision(data, "development", ctx=ctx, env={})["value"].tolist() == [0]
    seal_path.write_text(json.dumps(seal), encoding="utf-8")
    with pytest.raises(HoldoutSealError, match="environment variable CRN_UNSEAL"):
        load_for_decision(data, "holdout", ctx=ctx, env={})
    seal["status"] = "frozen_awaiting_signoff"
    seal.pop("h2_signoff", None)
    seal_path.write_text(json.dumps(seal), encoding="utf-8")
    with pytest.raises(HoldoutSealError, match="frozen_awaiting_signoff"):
        load_for_decision(data, "holdout", ctx=ctx, env={UNSEAL_ENV_VAR: UNSEAL_ENV_VALUE})


def test_independent_hac_weights_and_forbes_rigobon() -> None:
    assert [nw_lags(n) for n in (1, 100, 1600)] == [0, 4, 7]
    # Intercept-only OLS, residuals [+1,-1,+1,-1]. For a one-lag Bartlett
    # kernel: (4 + 2 * 0.5 * -3) / 4**2 = 1/16.
    y = pd.Series([1.0, -1.0, 1.0, -1.0])
    fit = ols_hac(y, pd.DataFrame(index=y.index), lags=1)
    assert fit.cov.loc["const", "const"] == pytest.approx(1 / 16)
    assert regimes.forbes_rigobon(-0.6, 4.0, 1.0) == pytest.approx(-3 / math.sqrt(73))
    assert regimes.forbes_rigobon(0.6, 1.0, 1.0) == pytest.approx(0.6)


@pytest.mark.xfail(strict=True, reason="P09-G: frozen HAC rule rounds below an exact integer")
def test_hac_exact_integer_boundary() -> None:
    # n/100 = 2**9, hence 4 * (n/100)**(2/9) = 16 exactly.
    assert nw_lags(51200) == 16


def test_episode_overlap_is_chained_by_native_position() -> None:
    # Five-session outcomes from positions 10, 14 and 18 overlap in pairs.
    positions = np.array([10, 14, 18, 23, 24])
    np.testing.assert_array_equal(shock_study.cluster_episodes(positions, 4), [0, 0, 0, 1, 1])


def test_lead_lag_band_uses_a_null_distinct_from_the_observed_profile() -> None:
    rng = np.random.default_rng(load_config().seed)
    x = rng.normal(size=300)
    y = np.r_[rng.normal(size=3), x[:-3]]
    result = leadlag.leadlag_band(x, y, max_lag=5, reps=250, seed=load_config().seed)
    assert result.rho.loc[3] == pytest.approx(1.0)
    assert result.max_band < 0.35
    assert result.max_band >= result.pointwise_hi.abs().max()
