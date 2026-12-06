"""Brent increment to Indian equity downside risk (contract brent-increment-v1).

Question: does a Brent jump add downside information once the rupee move and recent
equity volatility are known, and does the answer differ between Nifty 50 and Nifty 500?

The contract (docs/analysis_contracts/brent_increment_v1.yaml) was hashed and committed
before any new outcome table was computed; :func:`run` refuses a different contract.
Everything here is exploratory: no data exist after the cutoff, 2016-23 built the frozen
protocol and 2024-26 has been seen. The frozen holdout guard is not used and CRN_UNSEAL is
never read; this study does not feed the frozen decision layer.

Outcomes reuse the frozen shock-study primitives (D-060, D-061, D-073): simple % PRICE
return open(t+1)->close(t+5) on native NSE sessions, loss at <= -2 %, identical dates for
both indices. Statistics are pure functions; I/O lives in :func:`load_inputs` and :func:`run`.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import yaml

from crn.decision.shock_study import cluster_episodes, eligible_days

CONTRACT_REL = "docs/analysis_contracts/brent_increment_v1.yaml"
CONTRACT_SHA256 = "5d072757e8a2e409dcc3dc84421bad2b022d9e5e1229acbf015ae8ff98d68277"
INDICES = ("n500", "n50")
CELLS = ("dual", "fx_only", "oil_only", "neither")
CORE = ("brent_usd", "usdinr", "n50_tri", "n500_tri")
EXPECTED_CUTOFF = pd.Timestamp("2026-11-27")


# --------------------------------------------------------------------------- I/O


def load_contract(root: Path) -> tuple[dict[str, Any], str]:
    """Contract dict and its SHA-256; raises if the file differs from the committed one."""
    raw = (root / CONTRACT_REL).read_bytes()
    sha = hashlib.sha256(raw).hexdigest()
    if sha != CONTRACT_SHA256:
        raise ValueError(f"analysis contract changed: {sha} != {CONTRACT_SHA256}")
    return yaml.safe_load(raw.decode("utf-8")), sha


def _dated(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    out["date"] = pd.to_datetime(out["date"])
    return out.set_index("date").sort_index()


def load_inputs(root: Path) -> dict[str, Any]:
    """Aligned panel, native NSE panel, native latest dates and ALFRED vintage dates."""
    fin = root / "data" / "final"
    aligned = _dated(pd.read_parquet(fin / "dataset_daily.parquet"))
    native = _dated(pd.read_parquet(fin / "dataset_daily_native_nse.parquet"))
    manifest = pd.read_csv(root / "data/raw/manifest.csv")
    manifest_latest = manifest.groupby("series_id")["last_date"].max()

    def latest_date(series: str) -> pd.Timestamp:
        parsed = root / "data" / "interim" / f"{series}.parquet"
        if parsed.is_file():
            return pd.Timestamp(pd.read_parquet(parsed, columns=["date"])["date"].max())
        return pd.Timestamp(manifest_latest[series])

    latest = {s: latest_date(s) for s in CORE}
    vintage_record = "data/interim/local/clock_evidence/alfred_dcoilbrenteu_vintages.csv"
    vint_path = root / vintage_record
    if not vint_path.is_file():
        vint_path = root / "docs/analysis_contracts/alfred_dcoilbrenteu_vintages.csv"
    vintages = (
        pd.DatetimeIndex(pd.read_csv(vint_path)["vintage_date"]) if vint_path.is_file() else None
    )
    hashes = {
        p: hashlib.sha256((root / p).read_bytes()).hexdigest()
        for p in (
            "data/final/dataset_daily.parquet",
            "data/final/dataset_daily_native_nse.parquet",
            "data/raw/manifest.csv",
            "build/facts/facts.json",
        )
    }
    if vintages is not None:
        hashes[vintage_record] = hashlib.sha256(vint_path.read_bytes()).hexdigest()
    return {
        "aligned": aligned,
        "native": native,
        "latest": latest,
        "vintages": vintages,
        "hashes": hashes,
    }


# ------------------------------------------------------------------ pure statistics


def common_cutoff(latest: Mapping[str, pd.Timestamp]) -> pd.Timestamp:
    """Analytical cutoff = min native latest date over the four core series [D-031]."""
    return min(pd.Timestamp(v) for v in latest.values())


def dev_thresholds(
    aligned: pd.DataFrame, start: str, end: str, q: float = 0.95
) -> dict[str, float]:
    """Development quantiles of the two trigger returns, as the frozen calibration does."""
    a = aligned[(aligned.index >= start) & (aligned.index <= end)]
    if "in_sample" in a.columns:
        a = a[a["in_sample"].astype(bool)]
    return {
        s: float(np.quantile(a[s].dropna().to_numpy(float), q)) for s in ("r_brent_usd", "r_usdinr")
    }


def assign_cells(frame: pd.DataFrame, thr: Mapping[str, float]) -> pd.Series:
    """Label each day dual / fx_only / oil_only / neither from same-day returns."""
    b = frame["r_brent_usd"].to_numpy(float) >= thr["r_brent_usd"]
    f = frame["r_usdinr"].to_numpy(float) >= thr["r_usdinr"]
    lab = np.select([b & f, f & ~b, b & ~f], ["dual", "fx_only", "oil_only"], default="neither")
    return pd.Series(lab, index=frame.index, name="cell")


def rvol20(native: pd.DataFrame, index: str = "n500") -> pd.Series:
    """Frozen D-065 feature: std of native TRI log returns over 20 sessions to t."""
    return native[f"r_{index}_tri"].rolling(20, min_periods=20).std(ddof=1)


def tercile_state(values: pd.Series, cuts: Sequence[float]) -> pd.Series:
    """0 / 1 / 2 by fixed cut points; NaN stays NaN."""
    v = values.to_numpy(float)
    s = np.where(np.isfinite(v), np.searchsorted(np.asarray(cuts, float), v, side="right"), np.nan)
    return pd.Series(s, index=values.index, name="vol_state")


def _episode_ids(pos: np.ndarray, max_gap: int) -> np.ndarray:
    order = np.argsort(pos, kind="stable")
    ids = np.empty(len(pos), dtype=int)
    ids[order] = cluster_episodes(pos[order], max_gap)
    return ids


def _ci(draws: np.ndarray, level: float) -> tuple[float, float]:
    d = draws[np.isfinite(draws)]
    if d.size < 0.5 * draws.size:
        return float("nan"), float("nan")
    a = (1.0 - level) / 2.0
    return float(np.quantile(d, a)), float(np.quantile(d, 1.0 - a))


def _cell_draws(
    loss: Mapping[str, np.ndarray],
    ep: np.ndarray,
    weight_key: np.ndarray | None,
    weights: np.ndarray | None,
    draw: np.ndarray,
) -> dict[str, np.ndarray]:
    """Bootstrap loss rates of one cell per index from episode draws (rows = reps).

    With ``weight_key`` (stratum per day) and ``weights`` (target stratum mix), the rate
    is directly standardised: sum_k w_k * rate_k; a missing stratum gives NaN.
    """
    n_ep = int(ep.max() + 1)
    out: dict[str, np.ndarray] = {}
    counts = np.apply_along_axis(np.bincount, 1, draw, minlength=n_ep).astype(float)
    for idx, lv in loss.items():
        if weight_key is None or weights is None:
            days = np.bincount(ep, minlength=n_ep).astype(float)
            ls = np.bincount(ep, weights=lv.astype(float), minlength=n_ep)
            with np.errstate(invalid="ignore", divide="ignore"):
                out[idx] = (counts @ ls) / (counts @ days)
            continue
        acc = np.zeros(draw.shape[0])
        for k, w in enumerate(weights):
            m = weight_key == k
            days = np.bincount(ep[m], minlength=n_ep).astype(float)
            ls = np.bincount(ep[m], weights=lv[m].astype(float), minlength=n_ep)
            with np.errstate(invalid="ignore", divide="ignore"):
                acc = acc + w * ((counts @ ls) / (counts @ days))
        out[idx] = acc
    return out


def compare_cells(
    frame: pd.DataFrame,
    a_mask: pd.Series,
    b_mask: pd.Series,
    *,
    max_gap: int = 4,
    reps: int = 5000,
    seed: int = 20261204,
    level: float = 0.95,
    strata: pd.Series | None = None,
    indices: Sequence[str] = INDICES,
    b_baseline_block: int | None = None,
) -> dict[str, Any]:
    """Loss risk in cell A minus cell B (pp) per index, plus the paired index difference.

    ``frame`` carries ``pos`` and ``loss_<idx>`` (bool). Episodes are chained within each
    cell on native positions and resampled independently per cell; both indices share
    the draws. With ``strata``, B is standardised to A's stratum mix (volatility matching).
    With ``b_baseline_block``, B is a non-trigger baseline: its days are resampled in
    consecutive blocks of that many days, as the frozen design does for baseline days [D-061].
    """
    out: dict[str, Any] = {}
    rng = np.random.default_rng(seed)
    parts = {}
    for name, mask in (("a", a_mask), ("b", b_mask)):
        sub = frame[mask.reindex(frame.index).fillna(False).astype(bool)]
        pos = sub["pos"].to_numpy(int)
        if name == "b" and b_baseline_block:
            ep = np.arange(len(sub)) // b_baseline_block  # sub is in date order
        else:
            ep = _episode_ids(pos, max_gap) if len(sub) else np.zeros(0, int)
        parts[name] = (sub, ep)
        out[f"{name}_days"] = len(sub)
        out[f"{name}_episodes"] = int(ep.max() + 1) if ep.size else 0
    sa, ea = parts["a"]
    sb, eb = parts["b"]
    if not len(sa) or not len(sb):
        for idx in indices:
            out[idx] = {"rd_pp": float("nan"), "ci_low": float("nan"), "ci_high": float("nan")}
        out["paired_n500_minus_n50"] = {
            "point": float("nan"),
            "ci_low": float("nan"),
            "ci_high": float("nan"),
        }
        return out
    la = {i: sa[f"loss_{i}"].to_numpy(bool) for i in indices}
    lb = {i: sb[f"loss_{i}"].to_numpy(bool) for i in indices}
    wkey_b: np.ndarray | None = None
    weights: np.ndarray | None = None
    if strata is not None:
        ka = strata.reindex(sa.index).to_numpy(float)
        kb = strata.reindex(sb.index).to_numpy(float)
        k_all = np.unique(ka[np.isfinite(ka)]).astype(int)
        weights = np.array([(ka == k).mean() for k in range(int(k_all.max()) + 1)])
        wkey_b = np.where(np.isfinite(kb), kb, -1).astype(int)
        out["a_strata_mix"] = [float(w) for w in weights]
    draw_a = rng.integers(0, int(ea.max() + 1), size=(reps, int(ea.max() + 1)))
    draw_b = rng.integers(0, int(eb.max() + 1), size=(reps, int(eb.max() + 1)))
    ra = _cell_draws(la, ea, None, None, draw_a)
    rb = _cell_draws(lb, eb, wkey_b, weights, draw_b)
    rd_draws = {}
    for idx in indices:
        pa = float(la[idx].mean())
        if weights is None or wkey_b is None:
            pb = float(lb[idx].mean())
        else:
            key = wkey_b
            pb = float(
                sum(
                    w * (lb[idx][key == k].mean() if bool(np.any(key == k)) else np.nan)
                    for k, w in enumerate(weights)
                )
            )
        rd_draws[idx] = 100.0 * (ra[idx] - rb[idx])
        lo, hi = _ci(rd_draws[idx], level)
        out[idx] = {
            "p_a": pa,
            "p_b": pb,
            "rd_pp": 100.0 * (pa - pb),
            "ci_low": lo,
            "ci_high": hi,
            "a_losses": int(la[idx].sum()),
            "b_losses": int(lb[idx].sum()),
        }
    if len(indices) >= 2:
        i0, i1 = indices[0], indices[1]
        lo, hi = _ci(rd_draws[i0] - rd_draws[i1], level)
        out["paired_n500_minus_n50"] = {
            "point": out[i0]["rd_pp"] - out[i1]["rd_pp"],
            "ci_low": lo,
            "ci_high": hi,
        }
    out["method"] = "episode-cluster bootstrap within cell; shared draws across indices"
    out["reps"], out["seed"] = reps, seed
    return out


def release_entry_positions(
    dates: pd.DatetimeIndex, vintages: pd.DatetimeIndex, native_index: pd.DatetimeIndex
) -> np.ndarray:
    """Native position of the first NSE session dated after the first vintage later than t.

    The vintage date bounds public availability from below; FRED posts in US hours, so
    the first usable Indian open is the next native session after that date. -1 if none.
    """
    v = np.sort(vintages.to_numpy("datetime64[ns]"))
    nat = native_index.to_numpy("datetime64[ns]")
    out = np.full(len(dates), -1, dtype=int)
    for i, t in enumerate(dates.to_numpy("datetime64[ns]")):
        j = np.searchsorted(v, t, side="right")
        if j >= len(v):
            continue
        k = np.searchsorted(nat, v[j], side="right")
        out[i] = k if k < len(nat) else -1
    return out


def window_outcome(
    native: pd.DataFrame, index: str, entry: np.ndarray, horizon: int = 5
) -> np.ndarray:
    """Simple % PRI return open(entry) -> close(entry + horizon - 1); NaN when incomplete."""
    o = native[f"{index}_open"].to_numpy(float)
    c = native[f"{index}_pri"].to_numpy(float)
    ok = native[f"{index}_open_valid"].to_numpy(bool)
    out = np.full(len(entry), np.nan)
    for i, e in enumerate(entry):
        end = e + horizon - 1
        if e >= 0 and end < len(native) and ok[e] and np.isfinite(o[e]) and np.isfinite(c[end]):
            out[i] = (c[end] / o[e] - 1.0) * 100.0
    return out


def classify(primary: Mapping[str, Any], rules: Mapping[str, Any]) -> dict[str, Any]:
    """Apply the contract's acceptance rules to the Nifty 500 primary comparison."""
    mud = float(rules["minimum_useful_difference_pp"])
    k = int(rules["minimum_episodes_per_cell"])
    hw_max = float(rules["precision_max_ci_half_width_pp"])
    e = primary["n500"]
    a1 = primary["a_episodes"] >= k and primary["b_episodes"] >= k
    hw = (e["ci_high"] - e["ci_low"]) / 2.0 if np.isfinite(e["ci_low"]) else float("inf")
    a2 = hw <= hw_max
    if not (a1 and a2):
        verdict = "exploratory_fallback"
    elif e["rd_pp"] >= mud and e["ci_low"] > 0:
        verdict = "supported_increment"
    elif e["ci_high"] < mud:
        verdict = "precise_little_increment"
    else:
        verdict = "no_demonstrated_increment"
    return {
        "A1_coverage": bool(a1),
        "A2_precision": bool(a2),
        "ci_half_width_pp": hw,
        "verdict": verdict,
    }


def _fact(facts: Mapping[str, Any], fid: str) -> dict[str, Any]:
    f = facts[fid]
    return {
        "id": fid,
        "value": f["value"],
        "ci_low": f.get("ci_low"),
        "ci_high": f.get("ci_high"),
        "n": f.get("n"),
        "unit": f.get("unit"),
    }


FALLBACK_FACTS = (
    "q5.var.daily.brent_inr.share_oil",
    "q5.var.daily.brent_inr.share_fx",
    "q5.var.daily.brent_inr__brent_usd.corr",
    "q5.var.daily.brent_usd__usdinr.ratio",
    "q5.beta.daily.n500_tri.brent_usd_two_factor",
    "q5.beta.daily.n500_tri.usdinr_two_factor",
    "q5.beta.daily.n500_tri.brent_inr_brent_inr_only",
    "q5.r2.daily.n500_tri.two_factor",
    "q5.r2.daily.n500_tri.usdinr_only",
    "q5.r2.daily.n500_tri.brent_inr_only",
    "q5.r2.daily.n500_tri.brent_usd_only",
    "q5.wald_p.daily.n500_tri.two_factor",
    "q5.beta.daily.n50_tri.brent_usd_two_factor",
    "q5.beta.daily.n50_tri.usdinr_two_factor",
    "q4.beta_diff.daily.n500_minus_n50.brent_usd",
    "q4.beta_diff.daily.n500_minus_n50.usdinr",
    "decision.holdout.shock_rd.n500.primary",
    "decision.holdout.hedge_cvar_c_minus_s.n500_tri.base",
    "decision.holdout.downside_bss_vs_vol_pct.n500.holdout",
)


def fallback_record(facts: Mapping[str, Any], mud_pp: float, brent_jump: float) -> dict[str, Any]:
    """What the INR oil blend hides, from registered facts only (no new estimation)."""
    got = {fid: _fact(facts, fid) for fid in FALLBACK_FACTS if fid in facts}
    missing = [fid for fid in FALLBACK_FACTS if fid not in facts]

    def zero_in(f: dict[str, Any]) -> bool | None:
        lo, hi = f.get("ci_low"), f.get("ci_high")
        return None if lo is None or hi is None else bool(lo <= 0 <= hi)

    reading: dict[str, Any] = {}
    b = got.get("q5.beta.daily.n500_tri.brent_usd_two_factor")
    if b:
        # Scale the term by a threshold-sized jump: implied same-date Nifty 500 TRI move.
        # The contract sets no minimum useful beta, so no "precise little" label here.
        reading["brent_term_n500"] = {
            "label": "no demonstrated increment" if zero_in(b) else "nonzero Brent term",
            "implied_move_pct_at_p95_jump": [b["ci_low"] * brent_jump, b["ci_high"] * brent_jump],
            "loss_threshold_pct": -2.0,
        }
    s = got.get("decision.holdout.shock_rd.n500.primary")
    if s:
        reading["frozen_shock_gate"] = (
            "precise little increment"
            if s["ci_high"] is not None and s["ci_high"] < mud_pp
            else "no demonstrated increment (interval reaches the useful difference)"
        )
    return {"facts": got, "missing": missing, "reading": reading}


# ------------------------------------------------------------------------ assembly


def analyse(
    inputs: Mapping[str, Any],
    contract: Mapping[str, Any],
    facts: Mapping[str, Any],
    *,
    reps: int = 5000,
    seed: int = 20261204,
) -> dict[str, Any]:
    """All contract estimates as one JSON-serialisable record (aggregates only)."""
    aligned, native = inputs["aligned"], inputs["native"]
    cutoff = common_cutoff(inputs["latest"])
    if cutoff != EXPECTED_CUTOFF:  # contract: common_cutoff must equal 2026-11-27
        raise ValueError(f"common cutoff {cutoff.date()} != {EXPECTED_CUTOFF.date()}")
    dev = contract["data"]["development_rows"]
    thr_frozen = {k: float(contract["thresholds"][k]) for k in ("r_brent_usd", "r_usdinr")}
    thr_re = dev_thresholds(aligned, str(dev["start"]), str(dev["end"]))
    thr_ok = all(abs(thr_re[k] - thr_frozen[k]) < 1e-9 for k in thr_frozen)
    if not thr_ok:
        raise ValueError(f"development thresholds drifted: {thr_re} vs {thr_frozen}")

    start = pd.Timestamp(str(contract["data"]["sample"]["start"]))
    elig = eligible_days(aligned, native, start, cutoff, trigger_series=("r_brent_usd", "r_usdinr"))
    loss_thr = -2.0
    for idx in INDICES:
        elig[f"loss_{idx}"] = elig[f"outcome_{idx}"] <= loss_thr
        elig[f"loss_tri_{idx}"] = elig[f"outcome_tri_{idx}"] <= loss_thr
    elig["cell"] = assign_cells(elig, thr_frozen)
    rv = rvol20(native, "n500").reindex(elig.index)
    dev_mask = (elig.index >= str(dev["start"])) & (elig.index <= str(dev["end"]))
    cuts = [float(x) for x in np.quantile(rv[dev_mask].dropna().to_numpy(float), [1 / 3, 2 / 3])]
    state = tercile_state(rv, cuts)
    cell = elig["cell"]
    kw: dict[str, Any] = {"reps": reps, "seed": seed}

    def cmp(
        a: str, b: str, frame: pd.DataFrame = elig, strata: pd.Series | None = None
    ) -> dict[str, Any]:
        c = frame["cell"]
        block = 5 if b == "neither" else None  # frozen baseline_block_sessions [D-061]
        return compare_cells(frame, c == a, c == b, strata=strata, b_baseline_block=block, **kw)

    primary = cmp("dual", "fx_only")
    rules = contract["decision_rules"]
    decision = classify(primary, rules)

    counts = {}
    for c in CELLS:
        sub = elig[cell == c]
        ep = _episode_ids(sub["pos"].to_numpy(int), 4) if len(sub) else np.zeros(0, int)
        n_units = -(-len(sub) // 5) if c == "neither" else (int(ep.max() + 1) if ep.size else 0)
        counts[c] = {
            "days": len(sub),
            "resampling_units": n_units,
            "unit": "5-day baseline blocks [D-061]" if c == "neither" else "episodes (gap <= 4)",
            **{
                f"loss_rate_{i}": float(sub[f"loss_{i}"].mean()) if len(sub) else None
                for i in INDICES
            },
            **{f"losses_{i}": int(sub[f"loss_{i}"].sum()) for i in INDICES},
            **{
                f"tri_close_loss_rate_{i}": float(sub[f"loss_tri_{i}"].mean()) if len(sub) else None
                for i in INDICES
            },
            "vol_tercile_mix": [
                float((state[cell == c] == k).mean()) if len(sub) else None for k in range(3)
            ],
        }

    context = {
        "dual_vs_neither": cmp("dual", "neither"),
        "oil_only_vs_neither": cmp("oil_only", "neither"),
        "fx_only_vs_neither": cmp("fx_only", "neither"),
        "dual_vs_fx_only_vol_matched": cmp("dual", "fx_only", strata=state),
        "dual_vs_neither_vol_matched": cmp("dual", "neither", strata=state),
        "oil_only_vs_neither_vol_matched": cmp("oil_only", "neither", strata=state),
    }

    sens: dict[str, Any] = {}
    keep_all = np.ones(len(elig), dtype=bool)
    for name, (s0, s1) in contract["sensitivity"]["crisis_exclusions"].items():
        keep = ~((elig.index >= str(s0)) & (elig.index <= str(s1)))
        keep_all &= keep
        sens[f"excl_{name}"] = cmp("dual", "fx_only", frame=elig[keep])
    sens["excl_both_crises"] = cmp("dual", "fx_only", frame=elig[keep_all])
    loyo = {}
    for y in sorted(set(elig.index[(cell == "dual").to_numpy()].year)):
        sub = elig[elig.index.year != y]
        c = sub["cell"]
        loyo[int(y)] = {
            i: 100.0
            * (
                float(sub.loc[c == "dual", f"loss_{i}"].mean())
                - float(sub.loc[c == "fx_only", f"loss_{i}"].mean())
            )
            for i in INDICES
        }
    sens["leave_one_year_out_point_rd_pp"] = loyo
    sens["development_rows"] = cmp("dual", "fx_only", frame=elig[dev_mask])
    sens["seen_period_2024_26"] = cmp("dual", "fx_only", frame=elig[~dev_mask])

    timing: dict[str, Any] = {
        "daily_next_open": "retrospective timing scenario (first availability unproven)"
    }
    if inputs.get("vintages") is not None:
        entry = release_entry_positions(elig.index, inputs["vintages"], native.index)
        lag_frame = elig[["pos", "cell"]].copy()
        lag_frame["entry"] = entry
        lag_frame["delay_sessions"] = np.where(
            entry >= 0, entry - lag_frame["pos"].to_numpy(int), -1
        )
        for idx in INDICES:
            lag_frame[f"loss_{idx}"] = window_outcome(native, idx, entry) <= loss_thr
            lag_frame[f"ok_{idx}"] = np.isfinite(window_outcome(native, idx, entry))
        lag_frame = lag_frame[lag_frame["ok_n500"] & lag_frame["ok_n50"]].copy()
        lag_frame["pos"] = lag_frame["entry"]
        d = lag_frame["delay_sessions"]
        timing["weekly_release_sensitivity"] = {
            "eligible_days": len(lag_frame),
            "delay_sessions_median": float(d.median()),
            "delay_sessions_p90": float(d.quantile(0.9)),
            "delay_sessions_max": int(d.max()),
            "dual_vs_fx_only": compare_cells(
                lag_frame, lag_frame["cell"] == "dual", lag_frame["cell"] == "fx_only", **kw
            ),
        }

    return {
        "contract": {"version": contract["version"], "sha256": CONTRACT_SHA256},
        "status": "exploratory",
        "cutoff": {
            "common_cutoff": str(cutoff.date()),
            "native_latest": {k: str(v.date()) for k, v in inputs["latest"].items()},
            "binding_series": min(inputs["latest"], key=lambda k: inputs["latest"][k]),
            "aligned_panel_last": str(aligned.index.max().date()),
            "native_nse_panel_last": str(native.index.max().date()),
            "last_eligible_day": str(elig.index.max().date()),
        },
        "thresholds": {
            "frozen": thr_frozen,
            "recomputed": thr_re,
            "match_1e-9": thr_ok,
            "vol_tercile_cuts_n500_rvol20": cuts,
        },
        "coverage": {
            "eligible_days": len(elig),
            "first": str(elig.index.min().date()),
            "cells": counts,
        },
        "outcome_label": (
            "simple % PRICE return open(t+1)->close(t+5), native NSE sessions; loss <= -2 %"
        ),
        "primary_dual_vs_fx_only": primary,
        "decision": decision,
        "context": context,
        "sensitivity": sens,
        "timing": timing,
        "fallback": fallback_record(
            facts, float(rules["minimum_useful_difference_pp"]), thr_frozen["r_brent_usd"]
        ),
        "inputs_sha256": inputs["hashes"],
    }


def chart_rows(rec: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Flat rows for the forest-plot specification (one per comparison and index)."""
    ctx, sens = rec["context"], rec["sensitivity"]
    weekly = rec["timing"].get("weekly_release_sensitivity", {}).get("dual_vs_fx_only")
    items = [
        ("Primary: dual vs FX-only", rec["primary_dual_vs_fx_only"]),
        ("Dual vs FX-only, volatility-matched", ctx["dual_vs_fx_only_vol_matched"]),
        ("Dual vs FX-only, both crises excluded", sens["excl_both_crises"]),
        ("Dual vs FX-only, weekly-release entry", weekly),
        ("Context: oil-only vs neither, vol-matched", ctx["oil_only_vs_neither_vol_matched"]),
        ("Context: FX-only vs neither", ctx["fx_only_vs_neither"]),
    ]
    rows = []
    for order, (label, r) in enumerate(items):
        if r is None:
            continue
        for idx, name in (("n500", "Nifty 500 PRI"), ("n50", "Nifty 50 PRI")):
            rows.append(
                {
                    "order": order,
                    "comparison": label,
                    "index": name,
                    "rd_pp": r[idx]["rd_pp"],
                    "ci_low": r[idx]["ci_low"],
                    "ci_high": r[idx]["ci_high"],
                    "a_episodes": r["a_episodes"],
                }
            )
    return rows


def _clean(o: Any) -> Any:
    if isinstance(o, dict):
        return {str(k): _clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_clean(v) for v in o]
    if isinstance(o, (np.floating, float)):
        f = float(o)
        return None if not np.isfinite(f) else float(f"{f:.12g}")
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    return o


def run(root: Path, out_dir: Path, *, reps: int = 5000, seed: int = 20261204) -> Path:
    """Compute the evidence record and write it (sorted keys, LF) to ``out_dir/evidence.json``."""
    contract, _ = load_contract(root)
    inputs = load_inputs(root)
    facts = json.loads((root / "build/facts/facts.json").read_text(encoding="utf-8"))["facts"]
    raw = analyse(inputs, contract, facts, reps=reps, seed=seed)
    raw["chart_rows"] = chart_rows(raw)
    rec = _clean(raw)
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "evidence.json"
    path.write_text(
        json.dumps(rec, indent=2, sort_keys=True, ensure_ascii=False) + "\n",
        encoding="utf-8",
        newline="\n",
    )
    return path


if __name__ == "__main__":  # pragma: no cover
    import sys

    from crn import paths

    out = Path(sys.argv[1]) if len(sys.argv) > 1 else paths.ROOT / "build/results/brent_increment"
    print(run(paths.ROOT, out))
