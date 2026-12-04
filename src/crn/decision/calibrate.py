"""Everything the protocol calibrates on the development sample [D-060..D-065, D-072].

``compute(data, cfg)`` uses ONLY rows dated analysis_start..dev_end, whatever
the phase, so the holdout run can recompute every value and compare it with
the frozen numbers in study.yaml (``*.calibrated``). ``problems(cfg, computed)``
lists any difference larger than a relative 1e-9.
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from typing import Any

import numpy as np
import pandas as pd

from crn.config import StudyConfig
from crn.decision import downside_model as DM
from crn.decision import hedge_oos as HO
from crn.decision import shock_study as SS
from crn.decision.data import DecisionData

TRIGGER_SERIES = ("r_brent_inr", "r_brent_usd", "r_usdinr")
QKEYS = {"q90": 0.90, "q95": 0.95, "q975": 0.975}


def qkey(q: float) -> str:
    return {0.90: "q90", 0.95: "q95", 0.975: "q975"}[round(q, 3)]


def shock_thresholds(dev: pd.DataFrame) -> dict[str, float]:
    """Development quantiles of each trigger series (all in-sample dev rows)."""
    d = dev[dev["in_sample"].astype(bool)] if "in_sample" in dev else dev
    out = {}
    for s in TRIGGER_SERIES:
        v = d[s].dropna().to_numpy(float)
        for k, q in QKEYS.items():
            out[f"{s}_{k}"] = float(np.quantile(v, q))
    return out


def compute(data: DecisionData, cfg: StudyConfig) -> dict[str, Any]:
    """All development-calibrated protocol values (see module docstring)."""
    ss, hp, dm = cfg.shock_study, cfg.hedge, cfg.downside_model
    dev = data.dev_aligned()
    start, end = data.analysis_start, data.dev_end
    native_dev = data.native[data.native.index <= end]
    aligned_dev = data.aligned[data.aligned.index <= end]
    thr = shock_thresholds(dev)
    elig = SS.eligible_days(
        aligned_dev, native_dev, start, end, horizon=int(ss["horizon_sessions"])
    )
    loss_q = {
        idx: float(
            np.quantile(
                elig[f"outcome_{idx}"].to_numpy(float), float(ss["secondary_loss_quantile"])
            )
        )
        for idx in SS.INDICES
    }
    shock = {"thresholds": thr, "loss_q10": loss_q}

    st = hp["stress"]
    # the trailing window may reach into warm-up rows (D-018); the quantile is over dev dates
    fx_full = (
        aligned_dev["r_usdinr"]
        .rolling(int(st["fx_window"]), min_periods=int(st["fx_window"]))
        .sum()
    )
    fx_roll = fx_full.reindex(dev.index)
    fx_thr = float(np.quantile(fx_roll.dropna().to_numpy(float), float(st["fx_quantile"])))
    state = HO.stress_state(
        aligned_dev,
        fx_window=int(st["fx_window"]),
        fx_threshold=fx_thr,
        trigger_series="r_brent_inr",
        trigger_threshold=thr[f"r_brent_inr_{qkey(float(ss['quantile']))}"],
        lookback=int(st["trigger_lookback_sessions"]),
    )
    s_bar = {}
    for pf in hp["portfolios"]:
        lg = HO.legs(native_dev, pf)
        betas = HO.monthly_betas(lg, int(hp["beta_window"]))
        stv = HO.state_at_sessions(lg.dates, state)
        mask = (lg.dates >= start) & (lg.dates <= end)
        s_bar[pf] = HO.s_bar_from_dev(lg, betas, stv, float(hp["h_on"]), np.asarray(mask))
    hedge = {"fx20_threshold": fx_thr, "s_bar": s_bar}

    cv = dm["cv"]
    chosen: dict[str, dict[str, float]] = {}
    for idx in dm["target_indices"]:
        mf = DM.model_frame(
            aligned_dev,
            native_dev,
            idx,
            dm["features"],
            start,
            end,
            float(ss["loss_threshold_pct"]),
        )
        y = mf["y"].to_numpy(float)
        full = DM.select_c(
            mf[list(dm["features"])].to_numpy(float),
            y,
            dm["c_grid"],
            n_splits=int(cv["n_splits"]),
            gap=int(cv["gap_sessions"]),
            min_train_fraction=float(cv["min_train_fraction"]),
        )
        vol = DM.select_c(
            mf[[dm["baseline_feature"]]].to_numpy(float),
            y,
            dm["c_grid"],
            n_splits=int(cv["n_splits"]),
            gap=int(cv["gap_sessions"]),
            min_train_fraction=float(cv["min_train_fraction"]),
        )
        chosen[idx] = {"c_full": full.best_c, "c_vol": vol.best_c, "base_rate": float(y.mean())}
    return {"shock_study": shock, "hedge": hedge, "downside_model": chosen}


def _walk(a: Any, b: Any, path: str, out: list[str]) -> None:
    if isinstance(a, Mapping):
        if not isinstance(b, Mapping):
            out.append(f"{path}: frozen value missing")
            return
        for k in a:
            _walk(a[k], b.get(k), f"{path}.{k}", out)
        return
    if b is None:
        out.append(f"{path}: frozen value missing")
        return
    fa, fb = float(a), float(b)
    if not (math.isclose(fa, fb, rel_tol=1e-9, abs_tol=1e-12)):
        out.append(f"{path}: recomputed {fa!r} != frozen {fb!r}")


def problems(cfg: StudyConfig, computed: Mapping[str, Any]) -> list[str]:
    """Differences between recomputed and frozen (study.yaml) calibration values."""
    out: list[str] = []
    for section in ("shock_study", "hedge", "downside_model"):
        frozen = getattr(cfg, section).get("calibrated", {})
        _walk(computed[section], frozen, f"{section}.calibrated", out)
    return out


def descriptive(
    dev: pd.DataFrame, vix: pd.DataFrame | None, cfg: StudyConfig, seed: int
) -> dict[str, Any]:
    """Development calibration of the descriptive protocol: anomaly threshold and
    shock-type dead-bands [D-055, D-058]. ``dev`` = development aligned rows."""
    from crn.stats import rolling as RL
    from crn.stats import shocktype as ST

    an = cfg.anomaly
    per_pair: dict[str, float] = {}
    for i, (xa, ya) in enumerate(an["pairs"]):
        c = RL.calibrate_threshold(
            dev[xa],
            dev[ya],
            window=int(an["window"]),
            min_ref=int(an["min_reference"]),
            target_rate=float(an["target_false_alarm_rate"]),
            sims=int(an["sims"]),
            seed=seed + i,
        )
        per_pair[f"{xa}__{ya}"] = c.threshold
    out: dict[str, Any] = {"anomaly": {"threshold": max(per_pair.values()), "per_pair": per_pair}}
    if vix is not None:
        st = cfg.shock_type
        v = vix[st["vix_series"]].reindex(dev.index)
        db = ST.deadbands(dev[st["oil_series"]], v, float(st["deadband_quantile"]))
        out["shock_type"] = {"oil_deadband": db.oil, "vix_deadband": db.vix, "n": db.n}
    return out


def power(
    shock: Mapping[str, Any], data: DecisionData, cfg: StudyConfig, holdout_end: pd.Timestamp
) -> dict[str, Any]:
    """Expected holdout counts and the minimum detectable effect, from development only."""
    ss = cfg.shock_study
    idx = ss["primary_index"]
    b = shock["triggers"]["primary"]["by_index"][idx]
    dev_years = (data.dev_end - data.analysis_start).days / 365.25
    ho_years = (holdout_end - pd.Timestamp(cfg.split.holdout_start)).days / 365.25
    return SS.power_summary(
        n_dev_days=int(shock["n_eligible"]),
        n_dev_trig_days=int(b["n_trig_days"]),
        n_dev_episodes=int(b["n_episodes"]),
        dev_years=dev_years,
        holdout_years=ho_years,
        p0=float(b["p_base"]),
        min_episodes=int(ss["gate"]["min_episodes"]),
        min_rd_pp=float(ss["gate"]["min_rd_pp"]),
    )
