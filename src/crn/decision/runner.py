"""`crn decision --phase development|holdout`: run every decision module once.

Each module exposes ``run(phase)`` through this file; all of them read data
only through :func:`crn.decision.data.load` (which wraps the guard). Results go
to build/results/decision/<phase>/ (aggregates, tracked) and
build/results/decision/<phase>/local/ (row-level tables, git-ignored), and the
facts to build/facts/staging/<pass_id>.json as decision.<dev|holdout>.*.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from crn.config import StudyConfig, load_config
from crn.decision import calibrate as CAL
from crn.decision import downside_model as DM
from crn.decision import gate as G
from crn.decision import hedge_oos as HO
from crn.decision import replay as RP
from crn.decision import shock_study as SS
from crn.decision.common import FactSink, seed_for
from crn.decision.costs import SttSchedule
from crn.decision.data import DecisionData, Phase, load, phase_tag, results_dir, write_json
from crn.stats._base import Estimate

SRC = "build/results/decision"


class CalibrationMismatch(RuntimeError):
    """Recomputed development calibration differs from the frozen study.yaml values."""


def _est(e: Estimate) -> dict[str, Any]:
    return {"point": e.point, "ci_lo": e.ci_lo, "ci_hi": e.ci_hi, "n": e.n, "method": e.method}


# ------------------------------------------------------------------ shock study


def run_shock(
    data: DecisionData, cfg: StudyConfig, cal: Mapping[str, Any], sink: FactSink
) -> dict[str, Any]:
    ss = cfg.shock_study
    tag = phase_tag(data.phase)
    thr = cal["shock_study"]["thresholds"]
    q_main = CAL.qkey(float(ss["quantile"]))
    elig = SS.eligible_days(
        data.aligned,
        data.native,
        data.eval_start,
        data.eval_end,
        horizon=int(ss["horizon_sessions"]),
    )
    loss_thr = float(ss["loss_threshold_pct"])
    losses = {i: elig[f"outcome_{i}"] <= loss_thr for i in ss["indices"]}
    losses_q10 = {
        i: elig[f"outcome_{i}"] <= cal["shock_study"]["loss_q10"][i] for i in ss["indices"]
    }
    losses_tri = {i: elig[f"outcome_tri_{i}"] <= loss_thr for i in ss["indices"]}
    seed = seed_for(cfg.seed, "shock")
    reps = cfg.bootstrap.reps
    kw: dict[str, Any] = {
        "max_gap": int(ss["episode_max_gap_sessions"]),
        "base_block": int(ss["baseline_block_sessions"]),
        "reps": reps,
        "seed": seed,
        "level": cfg.bootstrap.ci,
    }
    out: dict[str, Any] = {
        "n_eligible": len(elig),
        "eval_start": data.eval_start,
        "eval_end": data.eval_end,
        "triggers": {},
    }
    primary_effect = None
    for name, spec in ss["triggers"].items():
        trig = SS.trigger_mask(elig, spec, thr, q_main)
        mag_col = spec["series"] if isinstance(spec["series"], str) else spec["series"][0]
        eff = SS.shock_effect(elig, trig, losses, magnitude=elig[mag_col], **kw)
        eff_q10 = SS.shock_effect(elig, trig, losses_q10, magnitude=elig[mag_col], **kw)
        eff_tri = SS.shock_effect(elig, trig, losses_tri, magnitude=elig[mag_col], **kw)
        rec: dict[str, Any] = {"by_index": {}, "paired_rd_diff": _est(eff.paired_rd_diff)}
        for idx, ie in eff.by_index.items():
            rec["by_index"][idx] = {
                "rd_pp": _est(ie.rd_pp),
                "rr": _est(ie.rr),
                "p_trig": ie.p_trig,
                "p_base": ie.p_base,
                "n_trig_days": ie.n_trig_days,
                "n_episodes": ie.n_episodes,
                "n_base_days": ie.n_base_days,
                "trig_losses": ie.trig_losses,
                "base_losses": ie.base_losses,
                "mean_outcome_trig": ie.mean_outcome_trig,
                "mean_outcome_base": ie.mean_outcome_base,
                "rd_pp_q10_loss": _est(eff_q10.by_index[idx].rd_pp),
                "rd_pp_tri_variant": _est(eff_tri.by_index[idx].rd_pp),
            }
            v = f"{name}"
            sink.add(
                f"decision.{tag}.shock_rd.{idx}.{v}",
                ie.rd_pp.point,
                kind="pp_difference",
                unit="pp",
                method="P(loss|trigger)-P(loss|baseline), episode-cluster bootstrap 95% CI",
                source=SRC,
                notes="D-060 D-061",
                ci=(ie.rd_pp.ci_lo, ie.rd_pp.ci_hi),
                n=ie.n_trig_days,
            )
            sink.add(
                f"decision.{tag}.shock_rr.{idx}.{v}",
                ie.rr.point,
                kind="ratio",
                unit="ratio",
                method="risk ratio, episode-cluster bootstrap 95% CI",
                source=SRC,
                notes="D-060 D-061",
                ci=(ie.rr.ci_lo, ie.rr.ci_hi),
                n=ie.n_trig_days,
            )
            sink.add(
                f"decision.{tag}.shock_p_trig.{idx}.{v}",
                ie.p_trig,
                kind="probability",
                unit="share",
                method="loss share on trigger days",
                source=SRC,
                notes="D-060",
                n=ie.n_trig_days,
            )
            sink.add(
                f"decision.{tag}.shock_p_base.{idx}.{v}",
                ie.p_base,
                kind="probability",
                unit="share",
                method="loss share on baseline days",
                source=SRC,
                notes="D-060",
                n=ie.n_base_days,
            )
            sink.add(
                f"decision.{tag}.shock_episodes.{idx}.{v}",
                ie.n_episodes,
                kind="count",
                unit="episodes",
                method="overlapping outcome windows chained",
                source=SRC,
                notes="D-061",
            )
            sink.add(
                f"decision.{tag}.shock_trig_days.{idx}.{v}",
                ie.n_trig_days,
                kind="count",
                unit="days",
                method="eligible trigger days",
                source=SRC,
                notes="D-060",
            )
            sink.add(
                f"decision.{tag}.shock_rd_q10loss.{idx}.{v}",
                eff_q10.by_index[idx].rd_pp.point,
                kind="pp_difference",
                unit="pp",
                method="secondary loss event (dev P10)",
                source=SRC,
                notes="D-060",
                ci=(eff_q10.by_index[idx].rd_pp.ci_lo, eff_q10.by_index[idx].rd_pp.ci_hi),
            )
            sink.add(
                f"decision.{tag}.shock_rd_tri.{idx}.{v}",
                eff_tri.by_index[idx].rd_pp.point,
                kind="pp_difference",
                unit="pp",
                method="robustness: TRI close(t)->close(t+5)",
                source=SRC,
                notes="D-071",
                ci=(eff_tri.by_index[idx].rd_pp.ci_lo, eff_tri.by_index[idx].rd_pp.ci_hi),
            )
        sink.add(
            f"decision.{tag}.shock_rd_diff.n500_minus_n50.{name}",
            eff.paired_rd_diff.point,
            kind="pp_difference",
            unit="pp",
            method="paired difference on identical dates, same draws",
            source=SRC,
            notes="D-061",
            ci=(eff.paired_rd_diff.ci_lo, eff.paired_rd_diff.ci_hi),
        )
        out["triggers"][name] = rec
        if name == "primary":
            primary_effect = (eff, trig)
    assert primary_effect is not None
    eff, trig = primary_effect
    pidx = ss["primary_index"]
    qthr = {k: thr[f"r_brent_inr_{k}"] for k in ("q90", "q95", "q975")}
    rob = SS.robustness_points(elig, "r_brent_inr", qthr, losses[pidx], eff, main_q=q_main)
    gr = G.evaluate_shock_gate(
        eff.by_index[pidx].rd_pp, eff.by_index[pidx].n_episodes, rob, ss["gate"]
    )
    out["gate"] = {
        "outcome": gr.outcome,
        "code": gr.code,
        "language": gr.language,
        "conditions": dict(gr.conditions),
        "values": dict(gr.values),
    }
    sink.add(
        f"decision.{tag}.gate_code.{pidx}.primary",
        gr.code,
        kind="count",
        unit="code",
        method="0 NO-ACTION, 1 MONITOR, 2 REVIEW, 3 ACT",
        source=SRC,
        notes="D-062",
    )
    out["n_episodes_primary"] = len(eff.episodes)  # per-episode rows go to local/ only
    out["_episodes"] = eff.episodes
    for idx in ss["indices"]:
        out.setdefault("drip_pp_mean", {})[idx] = float(elig[f"drip_{idx}"].mean())
        sink.add(
            f"decision.{tag}.drip_mean_pp.{idx}.h5",
            float(elig[f"drip_{idx}"].mean()),
            kind="statistic",
            unit="pp (log x100)",
            method="mean TRI-PRI log return over close(t)->close(t+5)",
            source=SRC,
            notes="D-060",
            n=len(elig),
        )
    out["_elig"] = elig
    out["_effect"] = eff
    return out


# ------------------------------------------------------------------ hedge


def run_hedge(
    data: DecisionData, cfg: StudyConfig, cal: Mapping[str, Any], sink: FactSink
) -> dict[str, Any]:
    hp, ss = cfg.hedge, cfg.shock_study
    tag = phase_tag(data.phase)
    st = hp["stress"]
    thr = cal["shock_study"]["thresholds"][f"r_brent_inr_{CAL.qkey(float(ss['quantile']))}"]
    state = HO.stress_state(
        data.aligned,
        fx_window=int(st["fx_window"]),
        fx_threshold=float(cal["hedge"]["fx20_threshold"]),
        trigger_series="r_brent_inr",
        trigger_threshold=thr,
        lookback=int(st["trigger_lookback_sessions"]),
    )
    stt = SttSchedule.load()
    nat = data.native
    mask = np.asarray((nat.index >= data.eval_start) & (nat.index <= data.eval_end))
    if "in_sample" in nat.columns:
        mask &= nat["in_sample"].to_numpy(bool)
    out: dict[str, Any] = {"portfolios": {}}
    for pf in hp["portfolios"]:
        res = HO.run_portfolio(
            nat,
            state,
            portfolio=pf,
            params=hp,
            s_bar=float(cal["hedge"]["s_bar"][pf]),
            eval_mask=mask,
            stt=stt,
            reps=cfg.bootstrap.reps,
            seed=seed_for(cfg.seed, "hedge"),
        )
        diffs = res.pop("diffs")
        res["diffs"] = {k: _est(v) for k, v in diffs.items()}
        cs = diffs["cvar_C_minus_S"]
        res["verdict_c_vs_s"] = G.hedge_verdict(cs)
        out["portfolios"][pf] = res
        for k, e in diffs.items():
            metric, a, _, b = k.split("_")  # e.g. cvar_C_minus_S
            sink.add(
                f"decision.{tag}.hedge_{metric}_{a.lower()}_minus_{b.lower()}.{pf}.base",
                e.point,
                kind="statistic",
                unit="pp",
                method=f"difference in {metric} (net, base costs), stationary bootstrap",
                source=SRC,
                notes="D-063 D-066",
                ci=(e.ci_lo, e.ci_hi),
                n=e.n,
            )
        base = res["metrics"][hp["costs"].get("scenario", "base")]
        for s, mtr in base.items():
            sink.add(
                f"decision.{tag}.hedge_cvar.{pf}.{s.lower()}",
                mtr["cvar5_5d_pct"],
                kind="statistic",
                unit="% of NAV",
                method="5% CVaR of 5-session returns, net of base costs",
                source=SRC,
                notes="D-063",
                n=int(mtr["n_sessions"]),
            )
            sink.add(
                f"decision.{tag}.hedge_vol.{pf}.{s.lower()}",
                mtr["ann_vol_pct"],
                kind="statistic",
                unit="% p.a.",
                method="annualised volatility, net",
                source=SRC,
                notes="D-063",
            )
            sink.add(
                f"decision.{tag}.hedge_cost_drag.{pf}.{s.lower()}",
                mtr["cost_drag_pct_pa"],
                kind="statistic",
                unit="% NAV p.a.",
                method="STT + assumed non-STT costs",
                source=SRC,
                notes="D-064",
            )
            sink.add(
                f"decision.{tag}.hedge_notional.{pf}.{s.lower()}",
                mtr["avg_notional"],
                kind="ratio",
                unit="x NAV",
                method="average short futures notional",
                source=SRC,
                notes="D-063",
            )
        sink.add(
            f"decision.{tag}.hedge_var_reduction.{pf}.b_vs_u",
            res["var_reduction_b_vs_u_pct"],
            kind="statistic",
            unit="%",
            method="1 - (vol_B/vol_U)^2, net base costs",
            source=SRC,
            notes="D-063",
        )
    return out


# ------------------------------------------------------------------ downside model


def run_downside(
    data: DecisionData, cfg: StudyConfig, cal: Mapping[str, Any], sink: FactSink
) -> dict[str, Any]:
    dm, ss = cfg.downside_model, cfg.shock_study
    tag = phase_tag(data.phase)
    feats = list(dm["features"])
    cv = dm["cv"]
    loss = float(ss["loss_threshold_pct"])
    block = int(dm["bootstrap_block_sessions"])
    seed = seed_for(cfg.seed, "downside")
    out: dict[str, Any] = {}
    for idx in dm["target_indices"]:
        c = cal["downside_model"][idx]
        dev = DM.model_frame(
            data.aligned, data.native, idx, feats, data.analysis_start, data.dev_end, loss
        )
        Xd, yd = dev[feats].to_numpy(float), dev["y"].to_numpy(float)
        full = DM.make_model(float(c["c_full"])).fit(Xd, yd)
        vol = DM.make_model(float(c["c_vol"])).fit(
            dev[[dm["baseline_feature"]]].to_numpy(float), yd
        )
        rec: dict[str, Any] = {
            "c_full": c["c_full"],
            "c_vol": c["c_vol"],
            "dev_base_rate": float(yd.mean()),
            "coefficients": dict(
                zip(feats, map(float, full.named_steps["logit"].coef_[0]), strict=True)
            ),
        }
        if data.phase == "development":
            # out-of-fold reference (honest) and in-sample reference (optimistic)
            folds = DM.ts_folds(
                len(yd),
                int(cv["n_splits"]),
                int(cv["gap_sessions"]),
                float(cv["min_train_fraction"]),
            )
            pm, pv, pc = (np.full(len(yd), np.nan) for _ in range(3))
            for tr, te in folds:
                pm[te] = (
                    DM.make_model(float(c["c_full"]))
                    .fit(Xd[tr], yd[tr])
                    .predict_proba(Xd[te])[:, 1]
                )
                pv[te] = (
                    DM.make_model(float(c["c_vol"]))
                    .fit(Xd[tr][:, [feats.index(dm["baseline_feature"])]], yd[tr])
                    .predict_proba(Xd[te][:, [feats.index(dm["baseline_feature"])]])[:, 1]
                )
                pc[te] = yd[tr].mean()
            ok = np.isfinite(pm)
            ev = {
                "cv": DM.evaluate(
                    yd[ok],
                    pm[ok],
                    pv[ok],
                    pc[ok],
                    block=block,
                    reps=cfg.bootstrap.reps,
                    seed=seed,
                    bins=int(dm["calibration_bins"]),
                ),
                "in_sample": DM.evaluate(
                    yd,
                    full.predict_proba(Xd)[:, 1],
                    vol.predict_proba(dev[[dm["baseline_feature"]]].to_numpy(float))[:, 1],
                    np.full(len(yd), yd.mean()),
                    block=block,
                    reps=cfg.bootstrap.reps,
                    seed=seed,
                    bins=int(dm["calibration_bins"]),
                ),
            }
        else:
            ho = DM.model_frame(
                data.aligned, data.native, idx, feats, data.eval_start, data.eval_end, loss
            )
            yh = ho["y"].to_numpy(float)
            ev = {
                "holdout": DM.evaluate(
                    yh,
                    full.predict_proba(ho[feats].to_numpy(float))[:, 1],
                    vol.predict_proba(ho[[dm["baseline_feature"]]].to_numpy(float))[:, 1],
                    np.full(len(yh), yd.mean()),
                    block=block,
                    reps=cfg.bootstrap.reps,
                    seed=seed,
                    bins=int(dm["calibration_bins"]),
                )
            }
        rec["evaluations"] = {}
        for name, e in ev.items():
            est = e["estimates"]
            rec["evaluations"][name] = {
                "n": e["n"],
                "events": e["events"],
                "base_rate": e["base_rate"],
                "estimates": {k: _est(v) for k, v in est.items()},
                "calibration": e["calibration"].to_dict(orient="records"),
                "verdict": G.downside_verdict(est["bss_vs_vol"]),
            }
            for k in ("bss_vs_vol", "bss_vs_clim", "brier", "auc", "log_loss"):
                v = est[k]
                sink.add(
                    f"decision.{tag}.downside_{k}.{idx}.{name}",
                    v.point,
                    kind="statistic",
                    unit="score",
                    method=f"{k}, stationary bootstrap (block {block})",
                    source=SRC,
                    notes="D-065 D-066",
                    ci=(v.ci_lo, v.ci_hi),
                    n=v.n,
                )
            sink.add(
                f"decision.{tag}.downside_events.{idx}.{name}",
                e["events"],
                kind="count",
                unit="events",
                method="loss events in the evaluated rows",
                source=SRC,
                notes="D-065",
                n=e["n"],
            )
        out[idx] = rec
    return out


# ------------------------------------------------------------------ replay


def run_replay(
    data: DecisionData, shock: Mapping[str, Any], sink: FactSink, local_dir: Path
) -> dict[str, Any]:
    tag = phase_tag(data.phase)
    eff = shock["_effect"]
    ep = RP.select_episode(eff.episodes)
    if ep is None:
        return {"selected": None}
    win = RP.replay_window(data.native, ep["start"], ep["end"])
    elig = shock["_elig"]
    tl = pd.DataFrame(index=win)
    for c in ("r_brent_inr", "r_brent_usd", "r_usdinr"):
        tl[c] = data.aligned[c].reindex(win)
    tl["trigger"] = tl.index.isin(eff.trigger_dates)
    for idx in ("n500", "n50"):
        tl[f"outcome_{idx}"] = elig[f"outcome_{idx}"].reindex(win)
        tl[f"r_{idx}_tri"] = data.native[f"r_{idx}_tri"].reindex(win)
    local_dir.mkdir(parents=True, exist_ok=True)
    tl.to_csv(local_dir / "replay_timeline.csv", float_format="%.6f", lineterminator="\n")
    rec = {
        k: (v.isoformat()[:10] if isinstance(v, pd.Timestamp) else v)
        for k, v in ep.to_dict().items()
    }
    sink.add(
        f"decision.{tag}.replay_start.primary.episode",
        ep["start"].date().isoformat(),
        kind="date",
        unit="date",
        method="largest single-day primary trigger magnitude",
        source=SRC,
        notes="D-067",
    )
    sink.add(
        f"decision.{tag}.replay_magnitude.primary.episode",
        float(ep["max_magnitude"]),
        kind="statistic",
        unit="% log return x100",
        method="max r_brent_inr in the episode",
        source=SRC,
        notes="D-067",
    )
    return {"selected": rec, "window": [win[0].date().isoformat(), win[-1].date().isoformat()]}


# ------------------------------------------------------------------ development-only protocol facts


def run_dev_protocol(
    data: DecisionData,
    cfg: StudyConfig,
    cal: Mapping[str, Any],
    shock: Mapping[str, Any],
    sink: FactSink,
) -> dict[str, Any]:
    """Register protocol.* facts (frozen thresholds), the power analysis and the
    descriptive calibration (anomaly threshold, shock-type dead-bands)."""
    from crn.config import resolve_cutoff
    from crn.decision.common import seed_for as _seed
    from crn.decision.data import load_local_vix

    src = "config/study.yaml"
    for key, val in cal["shock_study"]["thresholds"].items():
        series, q = key.rsplit("_", 1)
        sink.add(
            f"protocol.threshold.daily.{series.removeprefix('r_')}.{q}",
            val,
            kind="statistic",
            unit="% log return x100",
            method="development-sample quantile (2016-04-01..2023-12-31)",
            source=src,
            notes="D-060",
        )
    for idx, val in cal["shock_study"]["loss_q10"].items():
        sink.add(
            f"protocol.loss_q10.h5.{idx}.outcome",
            val,
            kind="pct_change",
            unit="%",
            method="development 10th percentile of open(t+1)->close(t+5)",
            source=src,
            notes="D-060",
        )
    sink.add(
        "protocol.stress_fx20.daily.usdinr.q90",
        cal["hedge"]["fx20_threshold"],
        kind="statistic",
        unit="% log return x100",
        method="development P90 of the trailing 20-session USD/INR return",
        source=src,
        notes="D-063",
    )
    for pf, val in cal["hedge"]["s_bar"].items():
        sink.add(
            f"protocol.hedge_s_bar.monthly.{pf}.equal_notional",
            val,
            kind="ratio",
            unit="x NAV",
            method="development mean notional of strategy C",
            source=src,
            notes="D-063",
        )
    for idx, d in cal["downside_model"].items():
        sink.add(
            f"protocol.downside_c.cv.{idx}.full",
            d["c_full"],
            kind="statistic",
            unit="inverse penalty",
            method="expanding-window CV, gap 5, log loss",
            source=src,
            notes="D-065",
        )
        sink.add(
            f"protocol.downside_c.cv.{idx}.vol_only",
            d["c_vol"],
            kind="statistic",
            unit="inverse penalty",
            method="expanding-window CV, gap 5, log loss",
            source=src,
            notes="D-065",
        )
    pw = CAL.power(shock, data, cfg, pd.Timestamp(resolve_cutoff(cfg)))
    pidx = cfg.shock_study["primary_index"]
    for k, kind, unit in (
        ("expected_holdout_trigger_days", "statistic", "days"),
        ("expected_holdout_episodes", "statistic", "episodes"),
        ("p_at_least_min_episodes", "probability", "share"),
        ("mde_pp_80pct_power", "statistic", "pp"),
        ("power_at_min_rd", "probability", "share"),
    ):
        sink.add(
            f"decision.dev.{k}.{pidx}.primary",
            pw[k],
            kind=kind,
            unit=unit,
            method="stationarity projection from development; normal approximation",
            source=SRC,
            notes="D-062",
        )
    vix = load_local_vix("development")
    desc = CAL.descriptive(data.dev_aligned(), vix, cfg, _seed(cfg.seed, "anomaly"))
    sink.add(
        "protocol.anomaly_threshold.daily.rolling60.pooled",
        desc["anomaly"]["threshold"],
        kind="statistic",
        unit="|score|",
        method="max over pairs of the null (1 - 1%) quantile; joint stationary bootstrap",
        source=src,
        notes="D-055",
    )
    if "shock_type" in desc:
        sink.add(
            "protocol.shock_type_deadband.daily.brent_usd.q20",
            desc["shock_type"]["oil_deadband"],
            kind="statistic",
            unit="% log return x100",
            method="development 20th percentile of |r_brent_usd|",
            source=src,
            notes="D-058",
        )
    return {"power": pw, "descriptive_calibration": desc}


# ------------------------------------------------------------------ orchestration


def run_phase(
    phase: Phase,
    *,
    pass_id: str | None = None,
    data: DecisionData | None = None,
    cfg: StudyConfig | None = None,
    write: bool = True,
    results_base: Path | None = None,
    staging_dir: Path | None = None,
    require_frozen_calibration: bool = True,
) -> dict[str, Any]:
    """Run shock study, hedge test, downside model and replay for ``phase``."""
    cfg = cfg or load_config()
    data = data or load(phase, cfg=cfg)
    cal = CAL.compute(data, cfg)
    probs = CAL.problems(cfg, cal)
    if probs and require_frozen_calibration:
        raise CalibrationMismatch(
            "calibration differs from study.yaml:\n  - " + "\n  - ".join(probs)
        )
    sink = FactSink()
    shock = run_shock(data, cfg, cal, sink)
    hedge = run_hedge(data, cfg, cal, sink)
    down = run_downside(data, cfg, cal, sink)
    rdir = results_dir(phase, results_base)
    rep = run_replay(data, shock, sink, rdir / "local")
    extra: dict[str, Any] = {}
    if phase == "development":
        extra = run_dev_protocol(data, cfg, cal, shock, sink)
    summary = {
        "phase": phase,
        "eval_start": data.eval_start,
        "eval_end": data.eval_end,
        "calibration": cal,
        "calibration_problems": probs,
        "shock_study": {k: v for k, v in shock.items() if not k.startswith("_")},
        "hedge": hedge,
        "downside_model": down,
        "replay": rep,
        **extra,
    }
    if write:
        loc = rdir / "local"
        loc.mkdir(parents=True, exist_ok=True)
        shock["_episodes"].to_csv(loc / "episodes_primary.csv", index=False, lineterminator="\n")
        for k in (
            "shock_study",
            "hedge",
            "downside_model",
            "replay",
            "power",
            "descriptive_calibration",
        ):
            if k in summary:
                write_json(rdir / f"{k}.json", summary[k])
        write_json(rdir / "calibration.json", {"calibration": cal, "problems": probs})
        pid = pass_id or ("P03" if phase == "development" else "P07")
        sink.validate(pid)
        summary["fact_ids"] = sink.flush(pid, staging_dir)
    else:
        summary["fact_ids"] = [it["id"] for it in sink.items]
    summary["_sink"] = sink
    return summary


def to_jsonable(obj: Any) -> Any:  # pragma: no cover - convenience for notebooks
    if isinstance(obj, Estimate):
        return _est(obj)
    try:
        return asdict(obj)
    except TypeError:
        return obj
