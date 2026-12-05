"""Unit tests for the decision-report table builders [D-101].

Each expected value is hand-computed or follows from an identity with a frozen
function of crn.decision.
"""

from __future__ import annotations

import math

import numpy as np
import pandas as pd
import pytest

from crn.decision import downside_model as DM
from crn.decision_report import tables as T


def test_min_or_nan() -> None:
    assert T.min_or_nan([3.0, -1.5, 2]) == -1.5
    assert math.isnan(T.min_or_nan([]))
    assert math.isnan(T.min_or_nan([1.0, float("nan")]))
    assert math.isnan(T.min_or_nan([1.0, None]))


def test_round_trip_bps() -> None:
    # 0.05% STT on one sell leg = 5 bp; 2.5 bp per side on two legs = 5 bp
    assert T.round_trip_bps(0.0005, 2.5) == pytest.approx(10.0, abs=1e-12)
    assert T.round_trip_bps(0.0002, 1.0) == pytest.approx(4.0, abs=1e-12)


def _gate(**over: object) -> dict[str, object]:
    values = {
        "n_episodes": 20,
        "rd_pp": 12.0,
        "rd_ci_lo": 1.0,
        "rd_ci_hi": 25.0,
        "rd_q90": 4.0,
        "rd_q975": 3.0,
        "rd_excl_largest": 2.0,
        "rd_loyo": {"2024": 5.0, "2025": -1.0},
    }
    values.update(over)
    conds = {k: True for k in T.GATE_ORDER}
    conds["G6_loyo"] = False
    return {"values": values, "conditions": conds, "outcome": "REVIEW"}


def test_gate_table_deciding_values() -> None:
    cfg = {"min_episodes": 15, "min_rd_pp": 10.0, "ci_lower_gt_pp": 0.0}
    tbl = T.gate_table(_gate(), cfg)
    assert list(tbl["condition"]) == list(T.GATE_ORDER)
    dv = dict(zip(tbl["condition"], tbl["deciding_value"], strict=True))
    assert dv["G1_min_episodes"] == 20
    assert dv["G4_quantiles"] == 3.0  # min(4, 3)
    assert dv["G6_loyo"] == -1.0  # smallest leave-one-year-out difference
    assert list(tbl["passed"]) == [True, True, True, True, True, False]
    assert dict(zip(tbl["condition"], tbl["threshold"], strict=True))["G2_min_rd"] == 10.0


def test_gate_table_nan_quantile_is_nan() -> None:
    tbl = T.gate_table(
        _gate(rd_q975=float("nan")), {"min_episodes": 15, "min_rd_pp": 10, "ci_lower_gt_pp": 0}
    )
    assert math.isnan(float(tbl.loc[tbl["condition"] == "G4_quantiles", "deciding_value"].iloc[0]))


def _elig() -> tuple[pd.DataFrame, pd.Series, dict[str, pd.Series]]:
    idx = pd.to_datetime(
        ["2024-01-02", "2024-01-03", "2024-06-03", "2024-06-04", "2025-02-03", "2025-02-04"]
    )
    elig = pd.DataFrame(index=idx)
    trig = pd.Series([True, False, False, False, True, False], index=idx)
    loss = pd.Series([True, False, True, False, False, False], index=idx)
    return elig, trig, {"n500": loss}


def test_per_year_table_hand_computed() -> None:
    elig, trig, losses = _elig()
    episodes = pd.DataFrame({"year": [2024, 2025]})
    t = T.per_year_table(elig, trig, losses, episodes, {2024: -3.0})
    r24 = t.loc[t["year"] == 2024].iloc[0]
    # 2024: one trigger day (a loss) -> 1.0; baseline 3 days, one loss -> 1/3
    assert r24["n_trig_days"] == 1 and r24["n_eligible"] == 4
    assert r24["p_trig_n500"] == 1.0
    assert r24["p_base_n500"] == pytest.approx(1 / 3)
    assert r24["rd_within_year_pp_n500"] == pytest.approx(100 * (1 - 1 / 3))
    assert r24["rd_loyo_pp"] == -3.0
    r25 = t.loc[t["year"] == 2025].iloc[0]
    assert r25["rd_within_year_pp_n500"] == 0.0
    assert math.isnan(r25["rd_loyo_pp"])
    assert r25["n_episodes_started"] == 1


def test_episode_ids_and_out_of_range() -> None:
    d = pd.to_datetime(["2024-01-02", "2024-01-05", "2024-03-01"])
    eps = pd.DataFrame(
        {
            "episode": [0, 1],
            "start": pd.to_datetime(["2024-01-02", "2024-03-01"]),
            "end": pd.to_datetime(["2024-01-05", "2024-03-01"]),
        }
    )
    assert list(T.episode_ids(d, eps)) == [0, 0, 1]
    with pytest.raises(ValueError):
        T.episode_ids(pd.to_datetime(["2024-02-01"]), eps)


def _native() -> pd.DataFrame:
    idx = pd.bdate_range("2024-01-01", periods=8)
    return pd.DataFrame(
        {
            "n500_open": [100, 100, 100, 110, 100, 100, 100, 100],
            "n500_pri": [100, 101, 99, 121, 90, 100, 100, 100],
            "n500_tri": [100, 101, 99, 121, 90, 100, 100, 100],
            "n500_open_valid": [True, True, True, True, True, True, True, False],
        },
        index=idx,
    ).astype({"n500_open": float, "n500_pri": float, "n500_tri": float})


def test_cumulative_path_hand_computed() -> None:
    nat = _native()
    # t = day 2 (index 2); open(t+1) = 110; closes t+1..t+3 = 121, 90, 100
    p = T.cumulative_path(nat, nat.index[2], "n500", 3)
    assert p[0] == 0.0
    assert p[1] == pytest.approx(10.0)
    assert p[2] == pytest.approx((90 / 110 - 1) * 100)
    assert p[3] == pytest.approx((100 / 110 - 1) * 100)
    # invalid open at t+1 -> NaN path; window past the panel -> NaN path
    assert all(math.isnan(x) for x in T.cumulative_path(nat, nat.index[6], "n500", 1))
    assert all(math.isnan(x) for x in T.cumulative_path(nat, nat.index[5], "n500", 3))


def test_cumulative_path_end_equals_frozen_outcome() -> None:
    from crn.decision.shock_study import native_outcomes

    nat = _native()
    out = native_outcomes(nat, "n500", horizon=3)
    p = T.cumulative_path(nat, nat.index[2], "n500", 3)
    assert p[-1] == pytest.approx(float(out["outcome"].iloc[2]), abs=1e-12)


def test_baseline_quantile_paths_median() -> None:
    nat = _native()
    q = T.baseline_quantile_paths(nat, nat.index[[0, 1, 2]], "n500", 1, quantiles=(0.5,))
    # session 1 returns: 101/100-1, 99/100-1, 121/110-1 -> 1%, -1%, 10% -> median 1%
    assert q.loc[1, "p50"] == pytest.approx(1.0)
    assert q.loc[0, "p50"] == 0.0 and q.loc[1, "n"] == 3


def test_wealth_paths() -> None:
    d = pd.bdate_range("2024-01-01", periods=2)
    w = T.wealth_paths(d, {"U": np.array([0.10, -0.10])})
    assert w["U"].tolist() == pytest.approx([110.0, 99.0])


def test_monthly_hedge_ratio() -> None:
    d = pd.DatetimeIndex(["2024-01-30", "2024-01-31", "2024-02-01", "2024-02-02"])
    h = {"C": np.array([0.0, 1.0, 1.0, 0.0]), "S": np.full(4, 0.25)}
    state = np.array([False, True, True, False])
    betas = pd.Series({pd.Period("2023-12", "M"): 0.9, pd.Period("2024-01", "M"): 0.8})
    t = T.monthly_hedge_ratio(d, h, state, betas)
    jan, feb = t.iloc[0], t.iloc[1]
    assert jan["beta_in_force"] == 0.9 and feb["beta_in_force"] == 0.8
    assert jan["h_C"] == 1.0 and jan["h_C_mean"] == 0.5 and bool(jan["stress_on"]) is True
    assert feb["h_C"] == 0.0 and feb["stress_share"] == 0.5 and bool(feb["stress_on"]) is False


def test_stt_rows_in_window() -> None:
    tbl = pd.DataFrame(
        {
            "effective_from": pd.to_datetime(["2023-04-01", "2024-10-01", "2026-04-01"]),
            "instrument": "index_future",
            "leg": "sell",
            "rate": [0.000125, 0.0002, 0.0005],
        }
    )
    r = T.stt_rows_in_window(tbl, pd.Timestamp("2024-01-01"), pd.Timestamp("2026-11-27"))
    assert len(r) == 3
    assert r["applies_from"].iloc[0] == pd.Timestamp("2024-01-01")
    assert r["applies_to"].iloc[0] == pd.Timestamp("2024-09-30")
    assert r["applies_to"].iloc[2] == pd.Timestamp("2026-11-27")
    assert r["rate_pct"].tolist() == pytest.approx([0.0125, 0.02, 0.05])
    r2 = T.stt_rows_in_window(tbl, pd.Timestamp("2025-01-01"), pd.Timestamp("2025-12-31"))
    assert r2["rate_pct"].tolist() == pytest.approx([0.02])


def _xy(n: int = 400, seed: int = 0) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, 3))
    y = (rng.random(n) < 1 / (1 + np.exp(-(X[:, 0] - 1.5)))).astype(float)
    return X, y


def test_model_artefact_reproduces_pipeline() -> None:
    X, y = _xy()
    pipe = DM.make_model(1.0).fit(X, y)
    art = T.model_artefact(pipe, ["a", "b", "c"], 1.0)
    p = T.predict_from_artefact(art, X)
    assert np.max(np.abs(p - pipe.predict_proba(X)[:, 1])) < 1e-12
    assert art["features"] == ["a", "b", "c"] and art["C"] == 1.0


def test_coef_bootstrap_point_and_interval() -> None:
    X, y = _xy()
    cb = T.coef_bootstrap(X, y, 1.0, ["a", "b", "c"], block=5, reps=60, seed=1)
    full = DM.make_model(1.0).fit(X, y).named_steps["logit"].coef_[0]
    assert cb["coef"].tolist() == pytest.approx(list(full), abs=1e-12)
    assert (cb["ci_lo"] <= cb["coef"]).all() and (cb["coef"] <= cb["ci_hi"]).all()
    assert cb.loc[0, "sign"] == "+" and cb.loc[0, "ci_lo"] > 0  # the true signal
    assert int(cb["draws_used"].iloc[0]) == 60


def test_fold_coefficients_shape() -> None:
    X, y = _xy()
    folds = DM.ts_folds(len(y), 3, 5, 0.4)
    fc = T.fold_coefficients(X, y, 1.0, ["a", "b", "c"], folds)
    assert len(fc) == 3 * len(folds)
    assert fc.loc[fc["feature"] == "a", "same_sign_as_full"].all()


def test_calibration_with_ci_matches_frozen_table() -> None:
    X, y = _xy()
    p = DM.make_model(1.0).fit(X, y).predict_proba(X)[:, 1]
    mine = T.calibration_with_ci(y, p, bins=10, block=5, reps=50, seed=2)
    frozen = DM.calibration_table(y, p, 10)
    assert mine["obs_rate"].tolist() == pytest.approx(frozen["obs_rate"].tolist(), abs=1e-15)
    assert mine["mean_pred"].tolist() == pytest.approx(frozen["mean_pred"].tolist(), abs=1e-15)
    assert (mine["obs_ci_lo"] <= mine["obs_ci_hi"]).all()


@pytest.mark.parametrize(
    ("diff", "lo", "dem", "sup", "expected"),
    [
        (0.25, 0.10, 0.17, -0.08, "holds"),
        (0.25, -0.01, 0.17, -0.08, "direction_only"),
        (0.25, 0.10, 0.30, 0.05, "direction_only"),
        (-0.05, -0.20, 0.10, 0.15, "does_not_hold"),
        (0.0, -0.10, 0.10, 0.10, "does_not_hold"),
        (float("nan"), 0.0, 0.1, -0.1, "does_not_hold"),
    ],
)
def test_shocktype_verdict(diff: float, lo: float, dem: float, sup: float, expected: str) -> None:
    assert T.shocktype_verdict(diff, lo, dem, sup) == expected
