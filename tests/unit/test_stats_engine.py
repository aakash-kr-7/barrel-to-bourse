"""Unit tests for crn.stats: closed forms, hand-computed fixtures and planted effects."""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest
from scipy import stats as sps

from crn.stats import corr, leadlag, oos, partial, regimes, regress, rolling, shocktype, spread
from crn.stats import variance as var_mod
from crn.stats.bootstrap import pw_block_length, stationary_indices

RNG = np.random.default_rng(20261204)


def _bvn(n: int, rho: float, rng: np.random.Generator) -> tuple[np.ndarray, np.ndarray]:
    z = rng.standard_normal((n, 2))
    x = z[:, 0]
    y = rho * x + math.sqrt(1 - rho * rho) * z[:, 1]
    return x, y


# ---------------------------------------------------------------- bootstrap


def test_stationary_indices_mean_block_length() -> None:
    idx = stationary_indices(2000, 8.0, 50, np.random.default_rng(1))
    breaks = (np.diff(idx, axis=1) != 1) & ~((idx[:, :-1] == 1999) & (idx[:, 1:] == 0))
    mean_block = idx.shape[1] / (1 + breaks.sum(axis=1).mean())
    assert 7.0 < mean_block < 9.0
    assert idx.min() >= 0 and idx.max() < 2000


def test_pw_block_length_iid_small_ar_large() -> None:
    rng = np.random.default_rng(2)
    e = rng.standard_normal(2000)
    ar = np.zeros(2000)
    for t in range(1, 2000):
        ar[t] = 0.9 * ar[t - 1] + e[t]
    assert pw_block_length(e) <= 3
    assert pw_block_length(ar) > pw_block_length(e)


# ---------------------------------------------------------------- corr


def test_pearson_spearman_match_reference() -> None:
    x, y = _bvn(300, 0.3, RNG)
    assert abs(corr.pearson(x, y) - np.corrcoef(x, y)[0, 1]) < 1e-12
    assert abs(corr.spearman(x, y) - sps.spearmanr(x, y).statistic) < 1e-12


def test_fisher_ci_closed_form() -> None:
    lo, hi = corr.fisher_ci(0.5, 103, 0.95)
    z, half = math.atanh(0.5), 1.959963984540054 / 10.0
    assert abs(lo - math.tanh(z - half)) < 1e-12
    assert abs(hi - math.tanh(z + half)) < 1e-12
    lo_k, _ = corr.fisher_ci(0.5, 104, 0.95, k=1)  # one control: same dof as n=103
    assert abs(lo_k - lo) < 1e-12


def test_winsorized_and_nan_handling() -> None:
    x = np.array([1.0, 2, 3, 4, 100, np.nan])
    y = np.array([1.0, 2, 3, 4, 5, 6])
    e = corr.corr_ci(x, y, method="winsorized", winsor=(0.0, 0.75))
    assert e.n == 5
    assert e.point == pytest.approx(corr.pearson(np.clip(x[:5], 1, 4), np.clip(y[:5], 1, 4)))


def test_bootstrap_ci_deterministic_and_contains_point() -> None:
    x, y = _bvn(250, 0.4, np.random.default_rng(3))
    a = corr.corr_ci(x, y, ci="bootstrap", reps=300, seed=7)
    b = corr.corr_ci(x, y, ci="bootstrap", reps=300, seed=7)
    assert (a.ci_lo, a.ci_hi) == (b.ci_lo, b.ci_hi)
    assert a.ci_lo < a.point < a.ci_hi
    assert a.extras["block"] >= 1


@pytest.mark.slow
def test_ci_coverage_bivariate_normal() -> None:
    rng = np.random.default_rng(20261204)
    rho, sims = 0.4, 500
    cover_f = cover_b = 0
    for i in range(sims):
        x, y = _bvn(300, rho, rng)
        f = corr.corr_ci(x, y, ci="fisher")
        b = corr.corr_ci(x, y, ci="bootstrap", reps=399, seed=i, block=1)
        cover_f += f.ci_lo <= rho <= f.ci_hi
        cover_b += b.ci_lo <= rho <= b.ci_hi
    assert 0.93 <= cover_f / sims <= 0.97
    assert 0.93 <= cover_b / sims <= 0.97


# ---------------------------------------------------------------- regress


def _fixture_q5() -> pd.DataFrame:
    oil = np.array([1.0, -2.0, 0.5, 3.0, -1.0, 2.0, -0.5, 1.5, -2.5, 0.0])
    fx = np.array([0.2, 0.1, -0.3, 0.0, 0.4, -0.2, 0.3, -0.1, 0.2, -0.4])
    y = np.array([0.1, -0.4, 0.5, 0.2, -0.6, 0.6, -0.3, 0.3, -0.5, 0.7])
    return pd.DataFrame({"y": y, "r_brent_usd": oil, "r_usdinr": fx, "r_brent_inr": oil + fx})


def test_nw_lags_rule() -> None:
    assert regress.nw_lags(2500) == math.floor(4 * 25 ** (2 / 9))
    assert regress.nw_lags(100) == 4
    assert regress.nw_lags(1) == 0


def test_wald_equals_hand_ssr_f_on_fixture() -> None:
    d = _fixture_q5()
    n = len(d)
    Xu = np.column_stack([np.ones(n), d["r_brent_usd"], d["r_usdinr"]])
    Xr = np.column_stack([np.ones(n), d["r_brent_inr"]])
    ssr_u = float(np.sum((d["y"] - Xu @ np.linalg.lstsq(Xu, d["y"], rcond=None)[0]) ** 2))
    ssr_r = float(np.sum((d["y"] - Xr @ np.linalg.lstsq(Xr, d["y"], rcond=None)[0]) ** 2))
    f_hand = (ssr_r - ssr_u) / (ssr_u / (n - 3))
    two = regress.ols_hac(d["y"], d[["r_brent_usd", "r_usdinr"]], cov="classical")
    w = regress.wald_equal(two, "r_brent_usd", "r_usdinr")
    assert abs(w.extras["chi2"] - f_hand) < 1e-9
    restricted = regress.ols_hac(d["y"], d[["r_brent_inr"]], cov="classical")
    assert abs(regress.nested_f_lr(restricted, two)["f"] - f_hand) < 1e-9
    assert abs(two.ssr - ssr_u) < 1e-12


def test_q5_planted_fx_effect_detected() -> None:
    rng = np.random.default_rng(5)
    n = 2000
    oil, fx = rng.standard_normal(n) * 2.4, rng.standard_normal(n) * 0.35
    y = 0.02 * oil - 0.9 * fx + rng.standard_normal(n)
    d = pd.DataFrame({"y": y, "r_brent_usd": oil, "r_usdinr": fx, "r_brent_inr": oil + fx})
    q = regress.q5_specs(d, "y")
    assert q.wald.extras["p"] < 1e-6
    assert q.two_factor.aic < q.inr_only.aic
    b = q.two_factor.beta("r_usdinr")
    assert b.ci_lo < -0.9 < b.ci_hi
    assert set(q.table()["spec"]) == {
        "brent_usd_only",
        "brent_inr_only",
        "usdinr_only",
        "two_factor",
    }


def test_rolling_betas_point_in_time() -> None:
    rng = np.random.default_rng(6)
    x = pd.Series(rng.standard_normal(80))
    y = 0.5 * x + pd.Series(rng.standard_normal(80))
    rb = regress.rolling_betas(y, x.to_frame("x"), window=30, lags=2)
    direct = regress.ols_hac(y.iloc[10:40], x.iloc[10:40].to_frame("x"), lags=2)
    assert abs(rb["x"].iloc[39] - direct.params["x"]) < 1e-12
    y2 = y.copy()
    y2.iloc[50:] += 100.0
    rb2 = regress.rolling_betas(y2, x.to_frame("x"), window=30, lags=2)
    pd.testing.assert_series_equal(rb["x"].iloc[:50], rb2["x"].iloc[:50])


# ---------------------------------------------------------------- lead-lag


def test_cross_corr_definition() -> None:
    x, y = _bvn(200, 0.0, np.random.default_rng(8))
    cc = leadlag.cross_corr(x, y, 3)
    assert abs(cc.loc[1] - np.corrcoef(x[:-1], y[1:])[0, 1]) < 1e-12
    assert abs(cc.loc[-2] - np.corrcoef(x[2:], y[:-2])[0, 1]) < 1e-12


def test_planted_lag_one_detected() -> None:
    rng = np.random.default_rng(9)
    n = 1500
    x = rng.standard_normal(n)
    y = np.r_[0.0, 0.4 * x[:-1]] + rng.standard_normal(n)
    res = leadlag.leadlag_band(x, y, max_lag=20, reps=300, seed=1)
    sig = res.significant
    assert bool(sig.loc[1])
    assert int(sig.sum()) == 1


@pytest.mark.slow
def test_max_band_null_exceedance_rate() -> None:
    rng = np.random.default_rng(10)
    sims, hits = 80, 0
    for i in range(sims):
        e1, e2 = rng.standard_normal(600), rng.standard_normal(600)
        x, y = np.zeros(600), np.zeros(600)
        for t in range(1, 600):
            x[t] = 0.5 * x[t - 1] + e1[t]
            y[t] = 0.5 * y[t - 1] + e2[t]
        res = leadlag.leadlag_band(x, y, max_lag=20, reps=200, seed=i)
        hits += bool(res.significant.any())
    assert hits / sims <= 0.15  # nominal 0.05; generous Monte Carlo tolerance


# ---------------------------------------------------------------- rolling


def test_anomaly_score_hand_value_and_no_lookahead() -> None:
    rng = np.random.default_rng(11)
    x = pd.Series(rng.standard_normal(500))
    y = pd.Series(0.3 * x + rng.standard_normal(500))
    r = rolling.rolling_corr(x, y, 60)
    s = rolling.anomaly_scores(r, 60, min_ref=100)
    t = 400
    z = np.arctanh(r.to_numpy())
    ref = z[: t - 60 + 1]
    ref = ref[np.isfinite(ref)]
    assert abs(s.iloc[t] - (z[t] - ref.mean()) / ref.std(ddof=1)) < 1e-10
    x2, y2 = x.copy(), y.copy()
    x2.iloc[t + 1 :] = 50.0 * rng.standard_normal(500 - t - 1)
    s2 = rolling.anomaly_scores(rolling.rolling_corr(x2, y2, 60), 60, min_ref=100)
    pd.testing.assert_series_equal(s.iloc[: t + 1], s2.iloc[: t + 1])
    flags = rolling.anomaly_flags(s, 2.0)
    flags2 = rolling.anomaly_flags(s2, 2.0)
    assert flags.iloc[: t + 1].equals(flags2.iloc[: t + 1])


def test_fisher_band_and_calibration_rate() -> None:
    fb = rolling.fisher_band(pd.Series([0.2]), 60)
    half = 1.959963984540054 / math.sqrt(57)
    assert abs(fb["lo"].iloc[0] - math.tanh(math.atanh(0.2) - half)) < 1e-12
    x, y = _bvn(900, 0.3, np.random.default_rng(12))
    cal = rolling.calibrate_threshold(
        x, y, window=60, min_ref=250, target_rate=0.05, sims=20, seed=3
    )
    assert abs(cal.achieved_rate - 0.05) < 0.01
    assert cal.threshold > 1.0


# ---------------------------------------------------------------- regimes


def test_regimes_use_t_minus_one() -> None:
    r = pd.Series(np.r_[np.ones(10), -np.ones(10)])
    tr = regimes.trend_regime(r, 5)
    assert np.isnan(tr.iloc[4]) and tr.iloc[5] == 1.0
    assert tr.iloc[10] == 1.0  # uses rows 5..9 only
    r2 = r.copy()
    r2.iloc[12] = 1e6
    pd.testing.assert_series_equal(tr.iloc[:13], regimes.trend_regime(r2, 5).iloc[:13])
    v = pd.Series(np.random.default_rng(1).standard_normal(100))
    vr = regimes.vol_regime(v, 20)
    v2 = v.copy()
    v2.iloc[60:] *= 100
    pd.testing.assert_series_equal(vr.iloc[:61], regimes.vol_regime(v2, 20).iloc[:61])


def test_forbes_rigobon_closed_form() -> None:
    assert abs(regimes.forbes_rigobon(0.5, 2.0, 1.0) - 0.5 / math.sqrt(1.75)) < 1e-12
    assert regimes.forbes_rigobon(0.3, 1.0, 1.0) == pytest.approx(0.3)


def test_regime_difference_planted() -> None:
    rng = np.random.default_rng(13)
    xa, ya = _bvn(400, 0.8, rng)
    xb, yb = _bvn(400, 0.0, rng)
    x = pd.Series(np.r_[xa, xb])
    y = pd.Series(np.r_[ya, yb])
    a = pd.Series(np.r_[np.ones(400), np.zeros(400)])
    d = regimes.regime_difference(x, y, a, stat="corr", reps=300, seed=2)
    assert d.diff.ci_lo > 0.5 and d.p_two_sided < 0.01
    b = regimes.regime_difference(x, y, a, stat="beta", reps=300, seed=2)
    assert b.diff.excludes_zero


# ---------------------------------------------------------------- shock type


def test_shocktype_rule_and_share() -> None:
    oil = pd.Series([2.0, 2.0, -2.0, -2.0, 0.01, 2.0, np.nan])
    vix = pd.Series([-3.0, 3.0, 3.0, -3.0, 3.0, 0.01, 3.0])
    bands = shocktype.DeadBands(oil=0.1, vix=0.1, quantile=0.2, n=7)
    lab = shocktype.classify(oil, vix, bands)
    assert list(lab) == ["demand", "supply", "demand", "supply", "flat", "flat", "flat"]
    share = shocktype.demand_share(lab, window=4, min_classified=2)
    assert share.iloc[3] == 0.5
    assert share.iloc[6] == pytest.approx(0.0 / 1.0) or np.isnan(share.iloc[6])
    db = shocktype.deadbands(pd.Series(np.arange(1.0, 11.0)), pd.Series(-np.arange(1.0, 11.0)), 0.2)
    assert db.oil == pytest.approx(np.quantile(np.arange(1.0, 11.0), 0.2))


# ---------------------------------------------------------------- simple estimators


def test_variance_anatomy_identity() -> None:
    rng = np.random.default_rng(14)
    o, f = (
        rng.standard_normal(500) * 2.4,
        rng.standard_normal(500) * 0.4 + 0.05 * rng.standard_normal(500),
    )
    a = var_mod.brent_inr_anatomy(o, f, o + f)
    inr = o + f
    assert a.share_fx == pytest.approx(np.cov(f, inr)[0, 1] / np.var(inr, ddof=1), abs=1e-12)
    assert a.share_fx + a.share_oil == pytest.approx(1.0)
    assert a.identity_max_abs < 1e-12
    assert a.corr_inr_oil == pytest.approx(np.corrcoef(inr, o)[0, 1], abs=1e-12)


def test_partial_corr_closed_form_one_control() -> None:
    rng = np.random.default_rng(15)
    z = rng.standard_normal(400)
    x = z + rng.standard_normal(400)
    y = 0.5 * z + rng.standard_normal(400) + 0.2 * x
    rxy, rxz, ryz = np.corrcoef(x, y)[0, 1], np.corrcoef(x, z)[0, 1], np.corrcoef(y, z)[0, 1]
    hand = (rxy - rxz * ryz) / math.sqrt((1 - rxz**2) * (1 - ryz**2))
    e = partial.partial_corr(pd.Series(x), pd.Series(y), pd.DataFrame({"z": z}))
    assert abs(e.point - hand) < 1e-12
    assert e.ci_lo < e.point < e.ci_hi


def test_spread_beta_diff_equals_spread_regression() -> None:
    rng = np.random.default_rng(16)
    n = 800
    f = pd.DataFrame({"oil": rng.standard_normal(n), "fx": rng.standard_normal(n)})
    r50 = 0.1 * f["oil"] - 0.5 * f["fx"] + rng.standard_normal(n)
    r500 = 0.1 * f["oil"] - 0.9 * f["fx"] + rng.standard_normal(n)
    res = spread.spread_regression(r500, r50, f, reps=300, seed=1)
    assert abs(res.diff["fx"].point - res.hac.params["fx"]) < 1e-10
    assert res.diff["fx"].ci_hi < 0
    assert res.diff["oil"].ci_lo < 0 < res.diff["oil"].ci_hi


def test_oos_r2_perfect_and_noise() -> None:
    idx = pd.bdate_range("2018-01-01", periods=900)
    rng = np.random.default_rng(17)
    x = pd.Series(rng.standard_normal(900), index=idx)
    perfect = oos.oos_r2_expanding(2.0 * x + 1.0, x.to_frame("x"), min_train=252)
    assert perfect.point == pytest.approx(1.0, abs=1e-12)
    noise = oos.oos_r2_expanding(pd.Series(rng.standard_normal(900), index=idx), x.to_frame("x"))
    assert noise.point < 0.02
