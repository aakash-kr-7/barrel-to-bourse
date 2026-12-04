"""Decision layer: planted effects, clustering, equal notional, costs, no-lookahead,
gates, hypotheses and every headline branch. Synthetic data only."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from crn.decision import downside_model as DM
from crn.decision import gate as G
from crn.decision import headline as HL
from crn.decision import hedge_oos as HO
from crn.decision import hypotheses as H
from crn.decision import replay as RP
from crn.decision import shock_study as SS
from crn.decision.costs import SttSchedule, non_stt_rate, trade_costs
from crn.decision.hypotheses import FactView
from crn.stats._base import Estimate


def _native(n: int = 600, seed: int = 0, crash_at: list[int] | None = None) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    dates = pd.bdate_range("2016-01-04", periods=n)
    r = rng.normal(0.03, 1.0, n)
    for c in crash_at or []:
        r[c : c + 5] -= 2.0
    close = 10000 * np.exp(np.cumsum(r) / 100)
    prev = np.r_[10000.0, close[:-1]]
    gap = rng.normal(0, 0.3, n) / 100
    opn = prev * np.exp(gap)
    df = pd.DataFrame(index=dates)
    for idx in ("n50", "n500"):
        df[f"{idx}_pri"] = close
        df[f"{idx}_open"] = opn
        df[f"{idx}_open_valid"] = True
        df[f"{idx}_tri"] = close * np.exp(np.arange(n) * 0.00005)
        df[f"r_{idx}_tri"] = 100 * np.log(df[f"{idx}_tri"] / df[f"{idx}_tri"].shift(1))
    df["in_sample"] = True
    return df


# ---------------------------------------------------------------- shock study


def test_native_outcome_hand_values() -> None:
    nat = _native(20)
    out = SS.native_outcomes(nat, "n500", 5)
    c, o = nat["n500_pri"].to_numpy(), nat["n500_open"].to_numpy()
    assert out["outcome"].iloc[3] == pytest.approx((c[8] / o[4] - 1) * 100, abs=1e-12)
    assert out["end_date"].iloc[3] == nat.index[8]
    assert out["outcome"].iloc[-5:].isna().all()
    nat.loc[nat.index[4], "n500_open_valid"] = False
    assert np.isnan(SS.native_outcomes(nat, "n500", 5)["outcome"].iloc[3])


def test_episode_clustering_overlapping_triggers() -> None:
    ep = SS.cluster_episodes(np.array([0, 2, 4, 10, 11, 20, 24, 29]), 4)
    assert list(ep) == [0, 0, 0, 1, 1, 2, 2, 3]
    assert SS.cluster_episodes(np.array([], dtype=int), 4).size == 0
    with pytest.raises(ValueError):
        SS.cluster_episodes(np.array([3, 1]), 4)


def _elig(
    n: int, seed: int, p_t: float, p_b: float
) -> tuple[pd.DataFrame, pd.Series, dict[str, pd.Series]]:
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range("2016-01-04", periods=n)
    pos = np.arange(n) * 7  # far apart: every trigger is its own episode
    trig = pd.Series(rng.random(n) < 0.08, index=idx)
    p = np.where(trig, p_t, p_b)
    l500 = pd.Series(rng.random(n) < p, index=idx)
    l50 = pd.Series(rng.random(n) < np.where(trig, p_b, p_b), index=idx)
    elig = pd.DataFrame(
        {
            "pos": pos,
            "outcome_n500": np.where(l500, -3.0, 0.5),
            "outcome_n50": np.where(l50, -3.0, 0.5),
            "r_brent_inr": rng.normal(0, 2, n),
        },
        index=idx,
    )
    return elig, trig, {"n500": l500, "n50": l50}


def test_shock_effect_recovers_planted_effect_and_pairs() -> None:
    elig, trig, losses = _elig(3000, 1, 0.45, 0.10)
    eff = SS.shock_effect(elig, trig, losses, magnitude=elig["r_brent_inr"], reps=800, seed=3)
    e5 = eff.by_index["n500"]
    assert 25 < e5.rd_pp.point < 45 and e5.rd_pp.ci_lo > 15
    assert e5.rr.point > 2.5
    assert e5.n_episodes == e5.n_trig_days  # spaced out, no clustering
    e50 = eff.by_index["n50"]
    assert e50.rd_pp.ci_lo < 0 < e50.rd_pp.ci_hi
    assert eff.paired_rd_diff.point == pytest.approx(e5.rd_pp.point - e50.rd_pp.point)
    assert eff.paired_rd_diff.ci_lo > 0
    null_elig, null_trig, null_loss = _elig(3000, 2, 0.10, 0.10)
    null = SS.shock_effect(null_elig, null_trig, null_loss, reps=800, seed=3).by_index["n500"]
    assert null.rd_pp.ci_lo < 0 < null.rd_pp.ci_hi


def test_eligible_days_window_must_end_inside_phase() -> None:
    nat = _native(60)
    aligned = pd.DataFrame(
        {"r_brent_inr": 1.0, "r_brent_usd": 1.0, "r_usdinr": 0.1, "in_sample": True},
        index=nat.index,
    )
    end = nat.index[40]
    el = SS.eligible_days(aligned, nat, nat.index[0], end, horizon=5)
    assert el.index.max() == nat.index[35]
    assert (el["pos"].diff().dropna() == 1).all()


def test_robustness_and_largest_episode() -> None:
    elig, trig, losses = _elig(1500, 4, 0.5, 0.1)
    elig["r_brent_inr"] = np.where(trig, 5.0, 0.0)
    eff = SS.shock_effect(elig, trig, losses, magnitude=elig["r_brent_inr"], reps=200, seed=1)
    rob = SS.robustness_points(
        elig, "r_brent_inr", {"q90": 4.0, "q95": 4.5, "q975": 4.9}, losses["n500"], eff
    )
    assert rob["rd_q90"] == pytest.approx(rob["rd_q95"])
    assert rob["rd_excl_largest"] > 0 and all(v > 0 for v in rob["rd_loyo"].values())
    assert len(SS.largest_episode_dates(eff)) == 1


def test_power_summary_monotone() -> None:
    a = SS.power_summary(
        n_dev_days=1800,
        n_dev_trig_days=90,
        n_dev_episodes=60,
        dev_years=7.75,
        holdout_years=2.9,
        p0=0.13,
        min_episodes=15,
        min_rd_pp=10,
    )
    b = SS.power_summary(
        n_dev_days=1800,
        n_dev_trig_days=90,
        n_dev_episodes=60,
        dev_years=7.75,
        holdout_years=10.0,
        p0=0.13,
        min_episodes=15,
        min_rd_pp=10,
    )
    assert a["expected_holdout_episodes"] == pytest.approx(90 / 1800 * 1800 / 7.75 * 2.9 / 1.5)
    assert b["mde_pp_80pct_power"] < a["mde_pp_80pct_power"]
    assert 0 < a["power_at_min_rd"] < b["power_at_min_rd"] < 1


# ---------------------------------------------------------------- gate


def _rd(p: float, lo: float, hi: float) -> Estimate:
    return Estimate(p, lo, hi, 30, "t")


CFG = {"min_episodes": 15, "min_rd_pp": 10.0, "ci_lower_gt_pp": 0.0}
ROB_OK = {"rd_q90": 5.0, "rd_q975": 8.0, "rd_excl_largest": 6.0, "rd_loyo": {2024: 9.0, 2025: 7.0}}


@pytest.mark.parametrize(
    ("rd", "eps", "rob", "expected"),
    [
        (_rd(15, 2, 30), 20, ROB_OK, "ACT"),
        (_rd(15, -2, 30), 20, ROB_OK, "REVIEW"),
        (_rd(15, 2, 30), 10, ROB_OK, "REVIEW"),
        (_rd(15, 2, 30), 20, {**ROB_OK, "rd_loyo": {2024: 9.0, 2026: -1.0}}, "REVIEW"),
        (_rd(15, 2, 30), 20, {**ROB_OK, "rd_q975": -1.0}, "MONITOR"),
        (_rd(4, -5, 12), 20, ROB_OK, "MONITOR"),
        (_rd(-3, -10, 5), 20, ROB_OK, "NO-ACTION"),
        (_rd(float("nan"), float("nan"), float("nan")), 0, {}, "NO-ACTION"),
    ],
)
def test_gate_mapping(rd: Estimate, eps: int, rob: dict, expected: str) -> None:
    g = G.evaluate_shock_gate(rd, eps, rob, CFG)
    assert g.outcome == expected
    assert g.code == G.OUTCOME_CODES[expected]
    assert g.language == G.LANGUAGE[expected]


def test_hedge_and_downside_verdicts() -> None:
    assert G.hedge_verdict(_rd(-1, -2, -0.1)) == "supported"
    assert G.hedge_verdict(_rd(-1, -2, 0.5)) == "inconclusive"
    assert G.hedge_verdict(_rd(0.2, -1, 2)) == "not_supported"
    assert G.downside_verdict(_rd(0.05, 0.01, 0.1)) == "incremental_skill"
    assert G.downside_verdict(_rd(0.05, -0.01, 0.1)) == "no_incremental_skill"


# ---------------------------------------------------------------- costs


def test_stt_dated_schedule_and_costs() -> None:
    stt = SttSchedule.load()
    d = pd.DatetimeIndex(
        ["2015-12-31", "2016-01-01", "2023-03-31", "2023-04-01", "2024-10-01", "2026-04-01"]
    )
    r = stt.rate(d)
    assert np.isnan(r[0])
    assert list(r[1:]) == [0.0001, 0.0001, 0.000125, 0.0002, 0.0005]
    c = trade_costs(d[1:3], np.array([1.0, 0.0]), np.array([0.0, 0.5]), stt, 0.00025)
    assert c[0] == pytest.approx(0.0001 + 0.00025) and c[1] == pytest.approx(0.5 * 0.00025)
    assert (
        non_stt_rate(
            {"non_stt_bps_per_side": {"low": 1.0, "base": 2.5, "high": 5.0}, "scenario": "base"}
        )
        == 0.00025
    )


# ---------------------------------------------------------------- hedge


def _aligned_from(nat: pd.DataFrame, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    a = pd.DataFrame(index=nat.index)
    a["r_usdinr"] = rng.normal(0, 0.3, len(nat))
    a["r_brent_usd"] = rng.normal(0, 2, len(nat))
    a["r_brent_inr"] = a["r_brent_usd"] + a["r_usdinr"]
    a["in_sample"] = True
    return a


def test_hedge_no_lookahead() -> None:
    nat = _native(700, 5)
    al = _aligned_from(nat, 5)
    st = HO.stress_state(
        al,
        fx_window=20,
        fx_threshold=1.0,
        trigger_series="r_brent_inr",
        trigger_threshold=3.5,
        lookback=5,
    )
    lg = HO.legs(nat, "n500_tri")
    betas = HO.monthly_betas(lg, 252)
    s_state = HO.state_at_sessions(lg.dates, st)
    t = 500
    al2, nat2 = al.copy(), nat.copy()
    num = ["r_usdinr", "r_brent_usd", "r_brent_inr"]
    al2.loc[al2.index[t:], num] = al2.loc[al2.index[t:], num] * 50 + 10
    nat2.iloc[t:, nat2.columns.get_loc("n500_pri")] *= 1.7
    nat2["r_n500_tri"] = nat2["r_n500_tri"].where(nat2.index < nat.index[t], 9.0)
    st2 = HO.stress_state(
        al2,
        fx_window=20,
        fx_threshold=1.0,
        trigger_series="r_brent_inr",
        trigger_threshold=3.5,
        lookback=5,
    )
    s2 = HO.state_at_sessions(lg.dates, st2)
    assert (s_state[: t + 1] == s2[: t + 1]).all()  # session t uses aligned rows < t only
    lg2 = HO.legs(nat2, "n500_tri")
    b2 = HO.monthly_betas(lg2, 252)
    m_t = lg.dates[t].to_period("M")
    pd.testing.assert_series_equal(betas[betas.index < m_t - 1], b2[b2.index < m_t - 1])
    tp = HO.target_positions(lg, betas, s_state, 1.0, 0.25)
    tp2 = HO.target_positions(lg2, b2, s2, 1.0, 0.25)
    first_month_t = int(np.flatnonzero(lg.dates.to_period("M") == m_t)[0])
    for k in ("B", "C", "S"):
        assert np.allclose(tp[k][:first_month_t], tp2[k][:first_month_t])


def test_equal_notional_calibration() -> None:
    nat = _native(900, 6)
    al = _aligned_from(nat, 6)
    st = HO.stress_state(
        al,
        fx_window=20,
        fx_threshold=0.8,
        trigger_series="r_brent_inr",
        trigger_threshold=3.0,
        lookback=5,
    )
    lg = HO.legs(nat, "n500_tri")
    betas = HO.monthly_betas(lg, 252)
    state = HO.state_at_sessions(lg.dates, st)
    mask = np.asarray(lg.dates >= lg.dates[300])
    s_bar = HO.s_bar_from_dev(lg, betas, state, 1.0, mask)
    tp = HO.target_positions(lg, betas, state, 1.0, s_bar)
    stt = SttSchedule.load()
    mc = HO.metrics(HO.simulate(lg, tp["C"], stt, 0.00025), mask)
    ms = HO.metrics(HO.simulate(lg, tp["S"], stt, 0.00025), mask)
    assert mc["avg_notional"] == pytest.approx(ms["avg_notional"], abs=1e-12)
    assert 0 < s_bar < 1.2


def test_signal_hedge_planted_effect() -> None:
    crashes = list(range(320, 880, 40))
    nat = _native(900, 7, crash_at=crashes)
    al = _aligned_from(nat, 7)
    al["r_brent_inr"] = 0.0
    for c in crashes:  # the trigger fires the evening before each 5-session crash
        al.iloc[c - 1, al.columns.get_loc("r_brent_inr")] = 10.0
    st = HO.stress_state(
        al,
        fx_window=20,
        fx_threshold=1e9,
        trigger_series="r_brent_inr",
        trigger_threshold=5.0,
        lookback=5,
    )
    lg = HO.legs(nat, "n500_tri")
    betas = HO.monthly_betas(lg, 252)
    state = HO.state_at_sessions(lg.dates, st)
    mask = np.asarray(lg.dates >= lg.dates[300])
    s_bar = HO.s_bar_from_dev(lg, betas, state, 1.0, mask)
    tp = HO.target_positions(lg, betas, state, 1.0, s_bar)
    stt = SttSchedule.load()
    nets = {k: HO.simulate(lg, tp[k], stt, 0.00025).net[mask] for k in ("U", "S", "B", "C")}
    d = HO.bootstrap_diffs(nets, block=10, reps=300, seed=1)
    assert d["cvar_C_minus_S"].ci_hi < 0
    assert d["cvar_C_minus_U"].point < 0


def test_cvar_definition() -> None:
    daily = np.array([[0.0] * 10 + [-0.01] * 5 + [0.0] * 10])
    cv = HO._cvar_rows(daily, 0.05, 5)
    r5 = np.expm1(np.convolve(np.log1p(daily[0]), np.ones(5), "valid"))
    k = math.ceil(0.05 * r5.size)
    assert cv[0] == pytest.approx(-100 * np.sort(r5)[:k].mean())


# ---------------------------------------------------------------- downside model


def test_calibration_table_hand_fixture() -> None:
    y = np.array([0, 0, 1, 0, 1, 1, 0, 1, 1, 1], float)
    p = np.array([0.1, 0.2, 0.3, 0.15, 0.6, 0.7, 0.05, 0.8, 0.9, 0.95])
    t = DM.calibration_table(y, p, bins=5)
    assert list(t["n"]) == [2, 2, 2, 2, 2]
    assert t["mean_pred"].iloc[0] == pytest.approx((0.05 + 0.1) / 2)
    assert t["obs_rate"].iloc[0] == 0.0 and t["obs_rate"].iloc[-1] == 1.0
    assert DM.brier(y, p) == pytest.approx(np.mean((p - y) ** 2))


def test_ts_folds_have_gap_and_expand() -> None:
    folds = DM.ts_folds(100, 5, 5, 0.4)
    assert len(folds) == 5
    for tr, te in folds:
        assert tr.max() + 5 < te.min() + 1
        assert tr.min() == 0
    assert folds[-1][1].max() == 99


def test_downside_planted_effect_and_no_lookahead() -> None:
    nat = _native(1400, 8)
    al = _aligned_from(nat, 8)
    out = SS.native_outcomes(nat, "n500", 5)
    # plant: yesterday's FX move foreshadows the next week's loss
    signal = (out["outcome"] <= -2.0).astype(float).fillna(0.0)
    al["r_usdinr"] = 0.6 * signal.to_numpy() + np.random.default_rng(1).normal(0, 0.15, len(al))
    feats = ["usdinr_ret_1", "equity_rvol_20"]
    d = DM.model_frame(al, nat, "n500", feats, nat.index[30], nat.index[-1])
    tr, te = d.iloc[:800], d.iloc[805:]
    X, y = tr[feats].to_numpy(), tr["y"].to_numpy()
    cv = DM.select_c(X, y, [0.01, 1.0], n_splits=3, gap=5, min_train_fraction=0.4)
    full = DM.make_model(cv.best_c).fit(X, y)
    vol = DM.make_model(1.0).fit(tr[["equity_rvol_20"]].to_numpy(), y)
    ev = DM.evaluate(
        te["y"].to_numpy(),
        full.predict_proba(te[feats].to_numpy())[:, 1],
        vol.predict_proba(te[["equity_rvol_20"]].to_numpy())[:, 1],
        np.full(len(te), y.mean()),
        reps=300,
        seed=2,
    )
    assert ev["estimates"]["bss_vs_vol"].ci_lo > 0
    assert G.downside_verdict(ev["estimates"]["bss_vs_vol"]) == "incremental_skill"
    f1 = DM.build_features(al, nat, "n500")
    al2, nat2 = al.copy(), nat.copy()
    t = 700
    al2.loc[al2.index[t + 1 :], ["r_usdinr", "r_brent_usd", "r_brent_inr"]] = 99.0
    nat2.iloc[t + 1 :, nat2.columns.get_loc("r_n500_tri")] = 99.0
    f2 = DM.build_features(al2, nat2, "n500")
    pd.testing.assert_frame_equal(f1.iloc[: t + 1], f2.iloc[: t + 1])


# ---------------------------------------------------------------- replay


def test_replay_selects_by_magnitude_not_outcome() -> None:
    eps = pd.DataFrame(
        {
            "start": pd.to_datetime(["2024-03-01", "2025-06-02", "2026-04-07"]),
            "end": pd.to_datetime(["2024-03-01", "2025-06-03", "2026-04-08"]),
            "max_magnitude": [6.0, 9.5, 9.5],
            "losses_n500": [3, 0, 2],
        }
    )
    sel = RP.select_episode(eps)
    assert sel is not None and sel["start"] == pd.Timestamp("2025-06-02")
    assert RP.select_episode(eps.iloc[0:0]) is None


# ---------------------------------------------------------------- hypotheses and headline


def _facts(
    h1: float = 0.05,
    h2_p: float = 0.01,
    h3: tuple[float, float, float] = (0.3, -0.3, 0.6),
    gate: int = 1,
    hedge: tuple[float, float, float] = (0.1, -0.5, 0.7),
) -> dict[str, FactView]:
    f: dict[str, FactView] = {
        "h1.r2_diff.daily.n500_tri.fx_minus_oil": FactView(h1, h1 - 0.02, h1 + 0.02),
        "h3.corr.daily.brent_usd__n500_tri.demand": FactView(h3[0], h3[0] - 0.1, h3[0] + 0.1),
        "h3.corr.daily.brent_usd__n500_tri.supply": FactView(h3[1], h3[1] - 0.1, h3[1] + 0.1),
        "h3.corr_diff.daily.brent_usd__n500_tri.demand_minus_supply": FactView(
            h3[2], h3[2] - 0.2, h3[2] + 0.2
        ),
        HL.GATE_CODE_ID: FactView(gate),
        HL.HEDGE_CVAR_ID: FactView(*hedge),
    }
    for fr in H.FREQS:
        f[f"q5.wald_p.{fr}.n500_tri.two_factor"] = FactView(h2_p)
        f[f"q5.aic.{fr}.n500_tri.two_factor"] = FactView(100.0)
        f[f"q5.aic.{fr}.n500_tri.brent_inr_only"] = FactView(110.0)
    return f


def test_hypothesis_templates() -> None:
    assert H.directional(FactView(0.1, 0.05, 0.2), +1) == "supported"
    assert H.directional(FactView(0.1, -0.05, 0.2), +1) == "inconclusive"
    assert H.directional(FactView(-0.1, -0.2, 0.05), +1) == "not_supported"
    assert H.directional(None, +1) == "inconclusive"
    f = _facts()
    v = H.score_all(f)
    assert (
        v["H1"].verdict == "supported"
        and v["H2"].verdict == "supported"
        and v["H3"].verdict == "supported"
    )
    assert v["H4"].verdict == "inconclusive" and v["H4"].missing
    f["q3.leadlag_maxabs.daily.brent_usd__n500_tri.lags_2_20"] = FactView(0.06)
    f["q3.leadlag_band.daily.brent_usd__n500_tri.max_stat"] = FactView(0.08)
    f["q3.leadlag_maxabs.daily.usdinr__n500_tri.lags_2_20"] = FactView(0.09)
    f["q3.leadlag_band.daily.usdinr__n500_tri.max_stat"] = FactView(0.08)
    assert H.h4(f).verdict == "not_supported"
    f["q5.wald_p.monthly.n500_tri.two_factor"] = FactView(0.3)
    assert H.h2(f).verdict == "inconclusive"


@pytest.mark.parametrize(
    ("kw", "branch", "action"),
    [
        ({}, "rupee_not_crude", "monitor"),
        ({"gate": 3}, "rupee_not_crude", "hedge"),
        ({"gate": 2}, "rupee_not_crude", "review"),
        ({"h1": -0.05}, "classify_shock", "monitor"),
        ({"h1": -0.05, "hedge": (-1.0, -2.0, -0.2)}, "classify_shock", "hedge"),
        ({"h1": -0.05, "h3": (0.3, 0.2, 0.1), "gate": 3}, "signal_passed", "hedge"),
        (
            {"h1": -0.05, "h3": (0.3, 0.2, 0.1), "hedge": (-1.0, -2.0, -0.2)},
            "signal_passed",
            "hedge",
        ),
        ({"h1": -0.05, "h3": (0.3, 0.2, 0.1), "gate": 2}, "monitor", "monitor"),
        ({"h2_p": 0.5, "h3": (-0.1, -0.2, 0.1)}, "monitor", "monitor"),
    ],
)
def test_headline_branches(kw: dict, branch: str, action: str) -> None:
    h = HL.choose(_facts(**kw))
    assert h.branch == branch
    assert h.action_key == action
    assert set(h.fact_ids) == set(HL.BRANCH_FACTS[branch])
    assert "{action}" not in h.template


def test_headline_reads_facts_json(tmp_path: Path) -> None:
    from crn import facts as F

    staging = tmp_path / "staging"
    for fid, fv in _facts(gate=3).items():
        F.register(
            fid,
            fv.value,
            unit="u",
            kind="statistic",
            method="m",
            source_table="t",
            pass_id="P05",
            ci_low=fv.ci_low,
            ci_high=fv.ci_high,
            staging_dir=staging,
        )
    out = tmp_path / "facts.json"
    F.merge(staging, out)
    assert HL.run(out).branch == "rupee_not_crude"
    assert json.loads(out.read_text(encoding="utf-8"))
