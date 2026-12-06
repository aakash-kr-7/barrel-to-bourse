"""Unit checks for the Brent increment study (contract brent-increment-v1)."""

from __future__ import annotations

import hashlib

import numpy as np
import pandas as pd
import pytest

from crn import paths
from crn.analysis import brent_increment as bi

THR = {"r_brent_usd": 3.0, "r_usdinr": 0.5}


def test_contract_hash_is_pinned() -> None:
    raw = (paths.ROOT / bi.CONTRACT_REL).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == bi.CONTRACT_SHA256
    contract, _ = bi.load_contract(paths.ROOT)
    assert contract["thresholds"]["r_brent_usd"] == pytest.approx(3.8529169205137896, abs=1e-12)


def test_cells_partition_every_day() -> None:
    f = pd.DataFrame(
        {"r_brent_usd": [4.0, 0.0, 4.0, 0.0, 3.0], "r_usdinr": [0.6, 0.6, 0.0, 0.0, 0.5]}
    )
    assert bi.assign_cells(f, THR).tolist() == ["dual", "fx_only", "oil_only", "neither", "dual"]


def test_common_cutoff_is_min_native_latest() -> None:
    latest = {
        "brent_usd": pd.Timestamp("2026-12-01"),
        "usdinr": pd.Timestamp("2026-11-27"),
        "n50_tri": pd.Timestamp("2026-12-03"),
        "n500_tri": pd.Timestamp("2026-12-03"),
    }
    assert bi.common_cutoff(latest) == pd.Timestamp("2026-11-27")


def test_tercile_state_uses_fixed_cuts() -> None:
    s = pd.Series([0.1, 0.5, 0.9, np.nan])
    assert bi.tercile_state(s, [0.3, 0.6]).tolist()[:3] == [0, 1, 2]
    assert np.isnan(bi.tercile_state(s, [0.3, 0.6]).iloc[3])


def test_release_entry_waits_for_vintage_then_next_session() -> None:
    nat = pd.DatetimeIndex(pd.bdate_range("2024-01-01", "2024-01-31"))
    vint = pd.DatetimeIndex(["2024-01-03", "2024-01-10", "2024-01-17"])
    # Fri 5 Jan -> vintage Wed 10 Jan -> first session after = Thu 11 Jan
    pos = bi.release_entry_positions(pd.DatetimeIndex(["2024-01-05", "2024-01-02"]), vint, nat)
    assert nat[pos[0]] == pd.Timestamp("2024-01-11")
    assert nat[pos[1]] == pd.Timestamp("2024-01-04")
    assert bi.release_entry_positions(pd.DatetimeIndex(["2024-01-18"]), vint, nat)[0] == -1


def test_window_outcome_simple_price_return() -> None:
    nat = pd.DataFrame(
        {
            "n500_open": [100.0, 100.0, 1, 1, 1, 1],
            "n500_pri": [1, 1, 1, 1, 98.0, 1],
            "n500_open_valid": [True] * 6,
        }
    )
    out = bi.window_outcome(nat, "n500", np.array([1, 3]), horizon=4)
    assert out[0] == pytest.approx(-2.0)
    assert np.isnan(out[1])


def _frame() -> pd.DataFrame:
    # A: 4 isolated days, 2 losses in both indices; B: 8 isolated days, 1 loss
    pos = list(range(0, 40, 10)) + list(range(100, 180, 10))
    cell = ["dual"] * 4 + ["fx_only"] * 8
    loss = [True, True, False, False] + [True] + [False] * 7
    return pd.DataFrame(
        {"pos": pos, "cell": cell, "loss_n500": loss, "loss_n50": loss},
        index=pd.bdate_range("2020-01-01", periods=12),
    )


def test_compare_cells_point_counts_and_determinism() -> None:
    f = _frame()
    r1 = bi.compare_cells(f, f["cell"] == "dual", f["cell"] == "fx_only", reps=400, seed=7)
    r2 = bi.compare_cells(f, f["cell"] == "dual", f["cell"] == "fx_only", reps=400, seed=7)
    assert r1["n500"]["rd_pp"] == pytest.approx(100 * (0.5 - 1 / 8))
    assert (r1["a_episodes"], r1["b_episodes"]) == (4, 8)
    assert r1 == r2
    assert r1["paired_n500_minus_n50"]["point"] == 0.0
    assert r1["paired_n500_minus_n50"]["ci_low"] == 0.0  # identical outcomes, shared draws


def test_episodes_chain_within_cell() -> None:
    f = _frame()
    f.loc[f.index[1], "pos"] = 2  # within 4 sessions of pos 0 -> same episode
    r = bi.compare_cells(f, f["cell"] == "dual", f["cell"] == "fx_only", reps=50, seed=1)
    assert r["a_episodes"] == 3


def test_vol_matching_reweights_comparison_cell() -> None:
    f = _frame()
    strata = pd.Series([0, 0, 1, 1] + [0] * 4 + [1] * 4, index=f.index)
    f["loss_n500"] = [True, True, False, False] + [True, True, False, False] + [False] * 4
    f["loss_n50"] = f["loss_n500"]
    r = bi.compare_cells(
        f, f["cell"] == "dual", f["cell"] == "fx_only", strata=strata, reps=50, seed=1
    )
    # B rates: stratum 0 = 0.5, stratum 1 = 0; A mix 0.5 / 0.5 -> standardised 0.25
    assert r["n500"]["p_b"] == pytest.approx(0.25)


@pytest.mark.parametrize(
    ("rd", "lo", "hi", "eps", "verdict"),
    [
        (12.0, 5.0, 19.0, 20, "supported_increment"),
        (1.0, -6.0, 8.0, 20, "precise_little_increment"),
        (6.0, -3.0, 15.0, 20, "no_demonstrated_increment"),
        (12.0, 5.0, 19.0, 10, "exploratory_fallback"),
        (12.0, -20.0, 40.0, 20, "exploratory_fallback"),
    ],
)
def test_classify_follows_contract_rules(
    rd: float, lo: float, hi: float, eps: int, verdict: str
) -> None:
    rules = {
        "minimum_useful_difference_pp": 10.0,
        "minimum_episodes_per_cell": 15,
        "precision_max_ci_half_width_pp": 10.0,
    }
    p = {"a_episodes": eps, "b_episodes": 30, "n500": {"rd_pp": rd, "ci_low": lo, "ci_high": hi}}
    assert bi.classify(p, rules)["verdict"] == verdict


def test_baseline_cell_uses_five_day_blocks() -> None:
    f = _frame()
    f["pos"] = list(range(12))  # contiguous days would chain into one episode
    r = bi.compare_cells(
        f, f["cell"] == "dual", f["cell"] == "fx_only", b_baseline_block=5, reps=50, seed=1
    )
    assert r["b_episodes"] == 2  # 8 baseline days -> blocks of 5 and 3
