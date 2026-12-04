from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from crn.analysis import controls, regimes
from crn.analysis.common import Analysis
from crn.config import load_config


def test_regime_flags_use_prior_rows_and_keep_shock_indicators_local() -> None:
    dates = pd.date_range("2022-01-01", periods=70)
    frame = pd.DataFrame(
        {"r_brent_usd": 2.0, "r_usdinr": -1.0, "r_n50_tri": np.arange(70.0)}, index=dates
    )
    vix = pd.Series(-3.0, index=dates, name="r_vix")
    flags, local = regimes.build_flags(frame, vix, load_config())

    assert flags.columns.tolist() == ["oil_trend", "fx_trend", "vol"]
    assert flags.loc[dates[60], "oil_trend"] == 1
    assert flags.loc[dates[60], "fx_trend"] == -1
    assert pd.isna(flags.loc[dates[59], "oil_trend"])
    assert local.loc[dates[60], "demand_regime"] == 1
    assert local.loc[dates[60], "shock_type"] == "demand"

    frame.loc[dates[60] :, :] = -200.0
    vix.loc[dates[60] :] = -300.0
    perturbed, perturbed_local = regimes.build_flags(frame, vix, load_config())
    pd.testing.assert_frame_equal(flags.loc[: dates[60]], perturbed.loc[: dates[60]])
    assert perturbed_local.loc[dates[60], "shock_type"] == "supply"
    assert perturbed_local.loc[dates[60], "demand_regime"] == 1


def test_forbes_rigobon_applies_source_variance_ratio_to_high_state() -> None:
    dates = pd.date_range("2022-01-01", periods=16)
    source = pd.Series(np.tile([-2.0, -1.0, 1.0, 2.0], 4), index=dates)
    source.iloc[8:] *= 2
    equity = pd.Series(np.tile([-2.0, 0.0, 1.0, 1.0], 4), index=dates)
    high = pd.Series([False] * 8 + [True] * 8, index=dates)
    cfg = load_config()
    cfg = replace(cfg, bootstrap=replace(cfg.bootstrap, reps=48))

    result = regimes.volatility_adjusted_corr(source, equity, high, cfg)

    # dot(x, y)=7, squared norms=10 and 6. Source variance doubles twice.
    rho = 7.0 / np.sqrt(60)
    assert result.point == pytest.approx(rho / np.sqrt(1 + 3 * (1 - rho**2)))
    assert result.n == 8
    assert result.ci_lo < result.ci_hi


def test_h6_abs_beta_contrast_conditions_on_rupee_and_uses_calendar_bounds() -> None:
    rng = np.random.default_rng(6)
    dates = pd.bdate_range("2021-12-01", "2026-11-30")
    oil = rng.normal(size=len(dates))
    fx = oil / 2 + rng.normal(size=len(dates))
    beta = np.where(dates.year == 2022, -5.0, np.where(dates.year == 2026, 2.0, 100.0))
    frame = pd.DataFrame(
        {"r_brent_usd": oil, "r_usdinr": fx, "r_n500_tri": beta * oil + 8 * fx}, index=dates
    )
    cfg = load_config()
    cfg = replace(cfg, bootstrap=replace(cfg.bootstrap, reps=12))

    old, current, diff = regimes.yearly_crude_beta_contrast(frame, "n500_tri", cfg)

    assert old.point == pytest.approx(-5.0)
    assert current.point == pytest.approx(2.0)
    assert (diff.point, diff.ci_lo, diff.ci_hi) == pytest.approx((3.0, 3.0, 3.0))
    assert old.n == 260
    assert current.n == 238


def test_control_variants_share_complete_support_without_skipping_vix_gaps() -> None:
    rng = np.random.default_rng(75)
    dates = pd.date_range("2022-01-01", periods=72)
    vix = pd.Series(rng.normal(size=72), index=dates, name="r_vix")
    usd = pd.Series(rng.normal(size=72), index=dates, name="r_usd_broad")
    oil = rng.normal(size=72)
    fx = vix.shift(1) / 2 + vix / 3 + rng.normal(size=72)
    equity = 3 * oil - 2 * fx + 5 * vix.shift(1) + 7 * usd
    frame = pd.DataFrame(
        {"r_brent_usd": oil, "r_usdinr": fx, "r_usd_broad": usd, "r_n500_tri": equity},
        index=dates,
    )
    vix.iloc[20] = np.nan
    frame.loc[dates[40], "r_usd_broad"] = np.nan
    cfg = load_config()
    cfg = replace(cfg, bootstrap=replace(cfg.bootstrap, reps=12))

    results = controls.control_estimates(frame, vix, "n500_tri", cfg)

    same_day, prior = results["vix_t"]["usdinr"], results["vix_tm1"]["usdinr"]
    for row in (same_day, prior):
        assert {value.n for value in row.values()} == {68}
        assert row["survival_ratio"].ci_lo < row["survival_ratio"].ci_hi
    assert same_day["raw"] == prior["raw"]
    assert same_day["beta_raw"] == prior["beta_raw"]
    assert prior["beta_controlled"].point == pytest.approx(-2.0)
    assert same_day["beta_controlled"].point != pytest.approx(-2.0)
    assert prior["survival_ratio"].point == pytest.approx(-2.0 / prior["beta_raw"].point)


def test_regime_run_keeps_daily_vix_derivatives_outside_public_tables(tmp_path: Path) -> None:
    rng = np.random.default_rng(88)
    dates = pd.bdate_range("2022-01-03", "2026-04-30")
    oil = rng.normal(0, 2, len(dates))
    fx = rng.normal(size=len(dates))
    old = np.where(dates.year == 2022, -0.6, 0.3)
    frame = pd.DataFrame(
        {
            "date": dates,
            "in_sample": dates >= "2022-04-01",
            "r_brent_usd": oil,
            "r_usdinr": fx,
            "r_brent_inr": oil + fx,
            "r_n50_tri": 0.2 * oil + rng.normal(size=len(dates)),
            "r_n500_tri": old * oil + 0.5 * fx + rng.normal(size=len(dates)),
        }
    )
    cfg = load_config()
    cfg = replace(cfg, bootstrap=replace(cfg.bootstrap, reps=120))
    local = tmp_path / "local"
    local.mkdir()
    ctx = Analysis(cfg, final_dir=tmp_path, local_dir=local, results_dir=tmp_path / "results")
    frame.to_parquet(tmp_path / "dataset_daily.parquet", index=False)
    pd.DataFrame({"date": dates, "r_vix": rng.normal(0, 3, len(dates))}).to_csv(
        local / "dataset_daily_vix.csv",
        index=False,
    )

    regimes.run(ctx)

    public = pd.read_parquet(ctx.results_dir / "regimes" / "flags.parquet")
    private = pd.read_parquet(local / "regime_shock_type.parquet")
    assert public.columns.tolist() == ["date", "oil_trend", "fx_trend", "vol"]
    assert private.columns.tolist() == ["date", "shock_type", "demand_share", "demand_regime"]
    assert public["date"].tolist() == private["date"].tolist()
    assert public.iloc[0]["oil_trend"] in (-1, 1)  # prior warm-up dates are available
    assert not (ctx.results_dir / "regimes" / "regime_shock_type.parquet").exists()
    h3 = pd.read_parquet(ctx.results_dir / "regimes" / "h3.parquet").set_index("pair")
    assert h3.loc["brent_usd__n500", "n_demand"] == (private["shock_type"] == "demand").sum()
    assert h3.loc["brent_usd__n500", "n_supply"] == (private["shock_type"] == "supply").sum()
    h6 = pd.read_parquet(ctx.results_dir / "regimes" / "h6.parquet").set_index("y")
    assert h6.loc["n500", "window_2022_end"] == "2022-12-31"
    assert h6.loc["n500", "window_2026_end"] == "2026-04-30"
    assert h6.loc["n500", "anchor_2022_date"] == "2022-02-24"
