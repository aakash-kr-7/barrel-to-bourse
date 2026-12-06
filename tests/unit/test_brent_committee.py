"""Unit checks for the Brent increment committee facts and the timing-aware replay."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

from crn import paths
from crn.analysis import brent_replay as br
from crn.analysis.brent_increment import load_contract
from crn.facts import FactStore, build_fact
from crn.report import brent_facts as bf


def _cmp(rd: float, a_ep: int = 14) -> dict[str, Any]:
    side = {"rd_pp": rd, "ci_low": rd - 20.0, "ci_high": rd + 20.0}
    return {
        "a_days": a_ep + 2,
        "a_episodes": a_ep,
        "b_days": 104,
        "b_episodes": 72,
        "n500": dict(side),
        "n50": {**side, "rd_pp": rd + 10.0, "ci_low": rd - 10.0, "ci_high": rd + 30.0},
        "paired_n500_minus_n50": {"point": -10.0, "ci_low": -25.0, "ci_high": -1.0},
    }


def _record() -> dict[str, Any]:
    cell = {
        "days": 16,
        "resampling_units": 14,
        "unit": "episodes (gap <= 4)",
        "loss_rate_n500": 0.1875,
        "loss_rate_n50": 0.25,
        "losses_n500": 3,
        "losses_n50": 4,
    }
    beta = {"value": 0.0172, "ci_low": -0.0263, "ci_high": 0.0606, "n": 2524}
    return {
        "primary_dual_vs_fx_only": _cmp(0.5),
        "context": {
            k: _cmp(1.0, 77)
            for k in (
                "dual_vs_fx_only_vol_matched",
                "oil_only_vs_neither_vol_matched",
                "oil_only_vs_neither",
                "fx_only_vs_neither",
                "dual_vs_neither",
            )
        },
        "sensitivity": {
            k: _cmp(2.0, 10)
            for k in ("excl_both_crises", "development_rows", "seen_period_2024_26")
        },
        "timing": {
            "weekly_release_sensitivity": {
                "dual_vs_fx_only": _cmp(-5.8, 15),
                "delay_sessions_median": 4.0,
                "delay_sessions_p90": 6.0,
                "delay_sessions_max": 11,
            }
        },
        "coverage": {
            "eligible_days": 2519,
            "cells": {c: dict(cell) for c in ("dual", "fx_only", "oil_only", "neither")},
        },
        "decision": {"ci_half_width_pp": 20.3},
        "thresholds": {"frozen": {"r_brent_usd": 3.85}},
        "fallback": {
            "facts": {"q5.beta.daily.n500_tri.brent_usd_two_factor": beta},
            "reading": {"brent_term_n500": {"implied_move_pct_at_p95_jump": [-0.101, 0.2334]}},
        },
    }


def test_evidence_facts_trace_values_intervals_and_sources() -> None:
    facts = bf.evidence_facts(_record(), None)
    f = facts["brent.rd.h5.n500.dual_vs_fx_only"]
    assert (f.value, f.ci_low, f.ci_high, f.n) == (0.5, -19.5, 20.5, 14)
    assert f.display == "+0.5 pp"
    assert f.source_table.endswith("#primary_dual_vs_fx_only.n500.rd_pp")
    assert facts["brent.rd_hi.h5.n500.dual_vs_fx_only"].display == "+20.5 pp"
    assert facts["brent.loss_rate.h5.n500.dual"].display == "18.8%"
    assert facts["brent.release_delay.daily.sessions.median"].value == 4
    jump = facts["brent.implied_move.daily.n500_tri.p95_jump"]
    assert jump.value == pytest.approx(0.0172 * 3.85)
    assert not any(k.startswith("brent.replay") for k in facts)


def test_contract_facts_come_from_the_hashed_contract() -> None:
    contract, _ = load_contract(paths.ROOT)
    facts = bf.contract_facts(contract)
    assert facts["brent.contract.h5.n500.min_episodes"].value == 15
    assert facts["brent.contract.h5.n500.precision_pp"].value == 10
    assert facts["brent.contract.h5.n500.useful_pp"].value == 10


def test_layer_is_a_no_op_without_evidence(tmp_path: Path) -> None:
    store = FactStore({})
    assert bf.with_brent_facts(store, tmp_path) is store


def test_layer_refuses_an_unpinned_record(tmp_path: Path) -> None:
    target = tmp_path / bf.EVIDENCE_REL
    target.parent.mkdir(parents=True)
    target.write_text(json.dumps(_record()), encoding="utf-8")
    with pytest.raises(bf.EvidenceHashError):
        bf.with_brent_facts(FactStore({}), tmp_path)


@pytest.mark.skipif(
    not (paths.ROOT / bf.EVIDENCE_REL).is_file(), reason="private evidence record absent"
)
def test_pinned_record_renders_the_reviewed_headline() -> None:
    raw = (paths.ROOT / bf.EVIDENCE_REL).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == bf.EVIDENCE_SHA256
    frozen = FactStore.load()
    store = bf.with_brent_facts(frozen)
    assert set(frozen.ids()) < set(store.ids())
    assert store.display("brent.rd.h5.n500.dual_vs_fx_only") == "+0.5 pp"
    assert store.display("brent.rd.h5.n50.dual_vs_fx_only") == "+10.6 pp"
    assert store.fact("brent.rd.h5.n500.dual_vs_fx_only").n == 14


def test_layer_never_shadows_a_frozen_fact(tmp_path: Path) -> None:
    if not (paths.ROOT / bf.EVIDENCE_REL).is_file():
        pytest.skip("private evidence record absent")
    clash = build_fact(
        "brent.rd.h5.n500.dual_vs_fx_only",
        1.0,
        unit="pp",
        kind="pp_difference",
        method="test",
        source_table="test",
        pass_id="P13",
    )
    with pytest.raises(ValueError, match="shadow"):
        bf.with_brent_facts(FactStore({clash.id: clash}))


def test_replay_selects_the_latest_dual_day_by_date_only() -> None:
    cells = pd.Series(
        ["dual", "fx_only", "dual", "neither"],
        index=pd.to_datetime(["2020-01-02", "2021-01-04", "2022-01-03", "2023-01-02"]),
    )
    assert br.select_day(cells) == pd.Timestamp("2022-01-03")
    with pytest.raises(ValueError):
        br.select_day(cells.replace("dual", "neither"))


def test_monitor_state_reads_both_signed_legs() -> None:
    idx = pd.bdate_range("2024-01-01", periods=25)
    aligned = pd.DataFrame({"in_sample": True, "r_usdinr": 0.1, "r_brent_inr": 0.0}, index=idx)
    aligned.loc[idx[-1], "r_brent_inr"] = 4.0
    state = br.monitor_state(aligned, idx[-1], fx20=2.15, brent_inr=3.88)
    assert state["usdinr_20_session_sum"] == pytest.approx(2.0)
    assert not state["fx_leg_fires"] and state["brent_inr_leg_fires"] and state["alert_fires"]


def test_replay_day_puts_both_clocks_side_by_side() -> None:
    nat_idx = pd.bdate_range("2024-01-01", "2024-01-31")
    n = len(nat_idx)
    native = pd.DataFrame(
        {
            **{f"{i}_open": np.full(n, 100.0) for i in ("n500", "n50")},
            **{f"{i}_pri": np.full(n, 97.0) for i in ("n500", "n50")},
            **{f"{i}_open_valid": np.ones(n, bool) for i in ("n500", "n50")},
        },
        index=nat_idx,
    )
    t = pd.Timestamp("2024-01-05")  # Friday; native position 4
    elig = pd.DataFrame(
        {
            "pos": [4],
            "r_brent_usd": [5.0],
            "r_usdinr": [0.6],
            "outcome_n500": [-3.0],
            "outcome_n50": [-3.0],
        },
        index=[t],
    )
    vint = pd.DatetimeIndex(["2024-01-03", "2024-01-10"])
    out = br.replay_day(t, elig, native, vint, {"r_brent_usd": 3.85, "r_usdinr": 0.51})
    assert out["first_alfred_vintage_after_t"] == "2024-01-10"
    assert out["next_open"]["entry_date"] == "2024-01-08"
    assert out["next_open"]["delay_sessions"] == 1
    assert out["weekly_release"]["entry_date"] == "2024-01-11"
    assert out["weekly_release"]["delay_sessions"] == 4
    assert out["weekly_release"]["loss_n500"] is True
