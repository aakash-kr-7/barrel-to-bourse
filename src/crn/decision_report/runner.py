"""`crn decision-report --phase development|holdout`: tables, artefacts and facts
around the confirmatory decision run [D-101].

Order of work, for the holdout phase:

1. ``crn decision --phase holdout`` runs the three confirmatory experiments once
   (frozen code in src/crn/decision) and writes build/results/decision/holdout/*.json.
2. This command reads those JSON files, loads the same data through the same
   guard (the guard records only the first unseal event, so no second event is
   written), recomputes the confirmatory numbers it needs with the frozen
   functions and STOPS if any differs from the confirmatory output. Only then
   does it write the descriptive tables, the model artefact, the replay
   timeline, the cost table and the supplementary facts.

Aggregate tables go to build/results/decision/<phase>/ (tracked). Row-level
tables that carry index outcomes or daily returns go to .../<phase>/local/
(git-ignored, licence posture D-039).
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from crn import paths
from crn.config import StudyConfig, load_config
from crn.decision import calibrate as CAL
from crn.decision import downside_model as DM
from crn.decision import gate as G
from crn.decision import hedge_oos as HO
from crn.decision import replay as RP
from crn.decision import shock_study as SS
from crn.decision.common import FactSink, seed_for
from crn.decision.costs import SttSchedule, non_stt_rate
from crn.decision.data import (
    DecisionData,
    Phase,
    load,
    load_local_vix,
    phase_tag,
    results_dir,
    write_json,
)
from crn.decision_report import tables as T
from crn.stats import shocktype
from crn.stats._base import Estimate
from crn.stats.regimes import conditional_corr, regime_difference

SRC = "build/results/decision"
# Seed offsets for the descriptive resamples added here, on top of study.yaml `seed`.
# The confirmatory offsets (1..5) live in crn.decision.common and are not reused. [D-101]
REPORT_SEED_OFFSETS = {"coef": 11, "calibration": 12}
EQUITIES = ("n50_tri", "n500_tri")
REL_TOL = 1e-12


class ReportMismatch(RuntimeError):
    """A recomputed number differs from the confirmatory output: nothing is written."""


# ------------------------------------------------------------------ helpers


def _read(rdir: Path, name: str) -> Any:
    p = rdir / f"{name}.json"
    if not p.exists():
        raise FileNotFoundError(f"{p} is missing: run `crn decision --phase ...` first")
    with p.open(encoding="utf-8") as fh:
        return json.load(fh)


def _same(a: Any, b: Any) -> bool:
    try:
        fa, fb = float(a), float(b)
    except (TypeError, ValueError):
        return bool(a == b)
    if math.isnan(fa) and math.isnan(fb):
        return True
    return fa == fb or math.isclose(fa, fb, rel_tol=REL_TOL, abs_tol=0.0)


class Checks:
    """Recomputed-versus-confirmatory comparisons; any failure stops the report."""

    def __init__(self) -> None:
        self.rows: list[dict[str, Any]] = []
        self.dropped_cis: list[str] = []

    def ci(self, fid: str, point: float, lo: float, hi: float) -> tuple[float, float] | None:
        """The interval for a fact, or None when a percentile interval does not contain
        its point (the registry refuses such a fact); each drop is listed in the report."""
        if all(map(math.isfinite, (point, lo, hi))) and not lo <= point <= hi:
            self.dropped_cis.append(fid)
            return None
        return (lo, hi)

    def eq(self, name: str, confirmatory: Any, recomputed: Any) -> None:
        self.rows.append(
            {
                "check": name,
                "confirmatory": confirmatory,
                "recomputed": recomputed,
                "equal": _same(confirmatory, recomputed),
            }
        )

    def failed(self) -> list[dict[str, Any]]:
        return [r for r in self.rows if not r["equal"]]


def _write_parquet(path: Path, frame: pd.DataFrame) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".parquet.tmp")
    frame.to_parquet(tmp, index=False)
    tmp.replace(path)


def _year_key(y: Any) -> str:
    return f"y{int(y)}"


# ------------------------------------------------------------------ shock study


def report_shock(
    data: DecisionData,
    cfg: StudyConfig,
    cal: Mapping[str, Any],
    conf: Mapping[str, Any],
    sink: FactSink,
    checks: Checks,
) -> dict[str, Any]:
    ss = cfg.shock_study
    tag = phase_tag(data.phase)
    thr = cal["shock_study"]["thresholds"]
    q_main = CAL.qkey(float(ss["quantile"]))
    pidx = ss["primary_index"]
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
    flags = {n: SS.trigger_mask(elig, s, thr, q_main) for n, s in ss["triggers"].items()}
    trig = flags["primary"]
    eff = SS.shock_effect(
        elig,
        trig,
        losses,
        magnitude=elig["r_brent_inr"],
        max_gap=int(ss["episode_max_gap_sessions"]),
        base_block=int(ss["baseline_block_sessions"]),
        reps=cfg.bootstrap.reps,
        seed=seed_for(cfg.seed, "shock"),
        level=cfg.bootstrap.ci,
    )
    cp = conf["triggers"]["primary"]["by_index"]
    for idx in ss["indices"]:
        ie = eff.by_index[idx]
        checks.eq(f"shock.rd.{idx}", cp[idx]["rd_pp"]["point"], ie.rd_pp.point)
        checks.eq(f"shock.rd_ci_lo.{idx}", cp[idx]["rd_pp"]["ci_lo"], ie.rd_pp.ci_lo)
        checks.eq(f"shock.rd_ci_hi.{idx}", cp[idx]["rd_pp"]["ci_hi"], ie.rd_pp.ci_hi)
        checks.eq(f"shock.episodes.{idx}", cp[idx]["n_episodes"], ie.n_episodes)
        checks.eq(f"shock.trig_days.{idx}", cp[idx]["n_trig_days"], ie.n_trig_days)
    checks.eq("shock.n_eligible", conf["n_eligible"], len(elig))

    gate = conf["gate"]
    gate_tbl = T.gate_table(gate, ss["gate"])
    summary = T.summary_table(conf)
    robust = T.robustness_table(conf, pidx)
    by_year = T.per_year_table(elig, trig, losses, eff.episodes, gate["values"].get("rd_loyo", {}))
    events = T.event_table(elig, trig, flags, eff.episodes, losses, losses_q10)
    # the confirmatory gate is re-derived from the JSON values by the frozen function
    v = gate["values"]
    regate = G.evaluate_shock_gate(
        Estimate(v["rd_pp"], v["rd_ci_lo"], v["rd_ci_hi"], int(v["n_episodes"]), "json"),
        int(v["n_episodes"]),
        {k: val for k, val in v.items() if k.startswith("rd_q") or k in ("rd_excl_largest",)}
        | {"rd_loyo": v.get("rd_loyo", {})},
        ss["gate"],
    )
    checks.eq("shock.gate_outcome", gate["outcome"], regate.outcome)

    out = {
        "summary": summary,
        "gate": gate_tbl,
        "robustness": robust,
        "by_year": by_year,
        "events": events,
        "elig": elig,
        "trig": trig,
        "flags": flags,
    }

    # facts: the number that decided each gate condition and its pass flag
    for i, row in enumerate(gate_tbl.itertuples(index=False), start=1):
        sink.add(
            f"decision.{tag}.gate_pass.{pidx}.g{i}",
            int(bool(row.passed)),
            kind="count",
            unit="1 = pass, 0 = fail",
            method=f"evidence-gate condition {row.condition}: {row.rule}",
            source=f"{SRC}/{data.phase}/shock_gate.parquet",
            notes="D-062 D-101",
        )
    sink.add(
        f"decision.{tag}.shock_rd_ci_lo.{pidx}.primary",
        float(v["rd_ci_lo"]),
        kind="pp_difference",
        unit="pp",
        method="lower 95% bound of the primary risk difference (deciding value, CI condition)",
        source=f"{SRC}/{data.phase}/shock_study.json",
        notes="D-061 D-062",
    )
    for key, fid in (
        ("rd_q90", "shock_rd_q90"),
        ("rd_q975", "shock_rd_q975"),
        ("rd_excl_largest", "shock_rd_excl_largest"),
    ):
        sink.add(
            f"decision.{tag}.{fid}.{pidx}.primary",
            v.get(key, math.nan),
            kind="pp_difference",
            unit="pp",
            method=f"point risk difference, {key} (gate robustness)",
            source=f"{SRC}/{data.phase}/shock_robustness.parquet",
            notes="D-062",
        )
    for y, val in (v.get("rd_loyo") or {}).items():
        sink.add(
            f"decision.{tag}.shock_rd_loyo.{pidx}.{_year_key(y)}",
            val,
            kind="pp_difference",
            unit="pp",
            method=f"point risk difference leaving calendar year {y} out (gate robustness)",
            source=f"{SRC}/{data.phase}/shock_by_year.parquet",
            notes="D-062",
        )
    for r in by_year.itertuples(index=False):
        sink.add(
            f"decision.{tag}.shock_trig_days_year.{pidx}.{_year_key(r.year)}",
            int(r.n_trig_days),
            kind="count",
            unit="days",
            method="primary-trigger days in the calendar year (descriptive)",
            source=f"{SRC}/{data.phase}/shock_by_year.parquet",
            notes="D-101",
        )
        sink.add(
            f"decision.{tag}.shock_rd_year.{pidx}.{_year_key(r.year)}",
            getattr(r, f"rd_within_year_pp_{pidx}"),
            kind="pp_difference",
            unit="pp",
            method="within-year risk difference, trigger vs baseline days (descriptive)",
            source=f"{SRC}/{data.phase}/shock_by_year.parquet",
            notes="D-101",
        )
    largest = events.loc[events["largest_episode"]]
    sink.add(
        f"decision.{tag}.shock_largest_episode_days.{pidx}.primary",
        len(largest),
        kind="count",
        unit="days",
        method="trigger days in the largest episode (removed for the robustness condition)",
        source=f"{SRC}/{data.phase}/local/shock_events.parquet",
        notes="D-062",
    )
    return out


# ------------------------------------------------------------------ hedge


def report_hedge(
    data: DecisionData,
    cfg: StudyConfig,
    cal: Mapping[str, Any],
    conf: Mapping[str, Any],
    sink: FactSink,
    checks: Checks,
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
    alpha, hor = float(hp["cvar_alpha"]), int(hp["cvar_horizon_sessions"])
    scen = hp["costs"].get("scenario", "base")
    metrics_rows, diff_rows, ratio_frames, path_frames, positions = [], [], [], [], {}
    for pf in hp["portfolios"]:
        cj = conf["portfolios"][pf]
        lg = HO.legs(nat, pf)
        betas = HO.monthly_betas(lg, int(hp["beta_window"]))
        sst = HO.state_at_sessions(lg.dates, state)
        tp = HO.target_positions(
            lg, betas, sst, float(hp["h_on"]), float(cal["hedge"]["s_bar"][pf])
        )
        sims = {
            k: HO.simulate(lg, tp[k], stt, non_stt_rate(hp["costs"], scen)) for k in HO.STRATEGIES
        }
        for k, sim in sims.items():
            m = HO.metrics(sim, mask, alpha, hor)
            for mk, mv in m.items():
                checks.eq(f"hedge.{pf}.{scen}.{k}.{mk}", cj["metrics"][scen][k][mk], mv)
        checks.eq(f"hedge.{pf}.stress_share", cj["stress_share"], float(sst[mask].mean()))
        for sc, by_s in cj["metrics"].items():
            for k, mtr in by_s.items():
                metrics_rows.append({"portfolio": pf, "scenario": sc, "strategy": k, **mtr})
        for key, e in cj["diffs"].items():
            stat, a, _, b = key.split("_")
            diff_rows.append(
                {
                    "portfolio": pf,
                    "comparison": f"{a}-{b}",
                    "metric": stat,
                    "point": e["point"],
                    "ci_lo": e["ci_lo"],
                    "ci_hi": e["ci_hi"],
                    "n_sessions": e["n"],
                }
            )
        d = lg.dates[mask]
        ratio = T.monthly_hedge_ratio(
            d, {k: sims[k].h[mask] for k in ("S", "B", "C")}, sst[mask], betas
        )
        ratio.insert(0, "portfolio", pf)
        ratio_frames.append(ratio)
        wp = T.wealth_paths(d, {k: sims[k].net[mask] for k in HO.STRATEGIES})
        wp.insert(0, "portfolio", pf)
        path_frames.append(wp)
        positions[pf] = {
            "dates": lg.dates,
            "h": {k: sims[k].h for k in HO.STRATEGIES},
            "state": sst,
        }

        verdict = cj["verdict_c_vs_s"]
        checks.eq(
            f"hedge.{pf}.verdict",
            verdict,
            G.hedge_verdict(
                Estimate(
                    cj["diffs"]["cvar_C_minus_S"]["point"],
                    cj["diffs"]["cvar_C_minus_S"]["ci_lo"],
                    cj["diffs"]["cvar_C_minus_S"]["ci_hi"],
                    int(cj["diffs"]["cvar_C_minus_S"]["n"]),
                    "json",
                )
            ),
        )
        sink.add(
            f"decision.{tag}.hedge_verdict_code.{pf}.c_vs_s",
            G.VERDICT_CODES[verdict],
            kind="statistic",
            unit="1 supported, 0 inconclusive, -1 not supported",
            method="frozen verdict rule on the 95% interval of CVaR(C) - CVaR(S), base costs",
            source=f"{SRC}/{data.phase}/hedge.json",
            notes="D-063 D-066",
        )
        cs = cj["diffs"]["cvar_C_minus_S"]
        sink.add(
            f"decision.{tag}.hedge_cvar_c_minus_s_ci_hi.{pf}.base",
            cs["ci_hi"],
            kind="statistic",
            unit="pp",
            method="upper 95% bound of CVaR(C) - CVaR(S) (deciding value of the verdict)",
            source=f"{SRC}/{data.phase}/hedge.json",
            notes="D-063 D-066",
        )
        for sc in ("low", "high"):
            sink.add(
                f"decision.{tag}.hedge_cvar_c_minus_s_point.{pf}.{sc}",
                cj["metrics"][sc]["C"]["cvar5_5d_pct"] - cj["metrics"][sc]["S"]["cvar5_5d_pct"],
                kind="statistic",
                unit="pp",
                method=f"CVaR(C) - CVaR(S), point only, {sc} non-STT cost assumption",
                source=f"{SRC}/{data.phase}/hedge_metrics.parquet",
                notes="D-064",
            )
        sink.add(
            f"decision.{tag}.hedge_stress_share.{pf}.eval",
            cj["stress_share"],
            kind="probability",
            unit="share of sessions",
            method="share of evaluated sessions with the stress state ON",
            source=f"{SRC}/{data.phase}/hedge.json",
            notes="D-063",
        )

    # cost assumption block: STT in force over the evaluation window + scenarios
    cost_rows = T.stt_rows_in_window(stt.table, data.eval_start, data.eval_end)
    cost_rows["non_stt_bps_per_side_low"] = float(hp["costs"]["non_stt_bps_per_side"]["low"])
    cost_rows["non_stt_bps_per_side_base"] = float(hp["costs"]["non_stt_bps_per_side"]["base"])
    cost_rows["non_stt_bps_per_side_high"] = float(hp["costs"]["non_stt_bps_per_side"]["high"])
    return {
        "metrics": pd.DataFrame(metrics_rows),
        "diffs": pd.DataFrame(diff_rows),
        "ratio": pd.concat(ratio_frames, ignore_index=True),
        "paths": pd.concat(path_frames, ignore_index=True),
        "costs": cost_rows,
        "positions": positions,
        "state": state,
    }


# ------------------------------------------------------------------ downside model


def report_model(
    data: DecisionData,
    cfg: StudyConfig,
    cal: Mapping[str, Any],
    conf: Mapping[str, Any],
    sink: FactSink,
    checks: Checks,
    dev_conf: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    dm, ss = cfg.downside_model, cfg.shock_study
    tag = phase_tag(data.phase)
    feats = list(dm["features"])
    base_feat = dm["baseline_feature"]
    cv = dm["cv"]
    loss = float(ss["loss_threshold_pct"])
    block = int(dm["bootstrap_block_sessions"])
    reps = cfg.bootstrap.reps
    ev_name = "holdout" if data.phase == "holdout" else "in_sample"
    artefacts: dict[str, Any] = {}
    coef_frames, fold_frames, cal_frames, path_frames, metric_rows = [], [], [], [], []
    models: dict[str, Any] = {}
    for idx in dm["target_indices"]:
        c = cal["downside_model"][idx]
        cj = conf[idx]
        dev = DM.model_frame(
            data.aligned, data.native, idx, feats, data.analysis_start, data.dev_end, loss
        )
        Xd, yd = dev[feats].to_numpy(float), dev["y"].to_numpy(float)
        full = DM.make_model(float(c["c_full"])).fit(Xd, yd)
        vol = DM.make_model(float(c["c_vol"])).fit(dev[[base_feat]].to_numpy(float), yd)
        for f, coef in zip(feats, full.named_steps["logit"].coef_[0], strict=True):
            checks.eq(f"model.{idx}.coef.{f}", cj["coefficients"][f], float(coef))
        art = {
            "index": idx,
            "target": f"1{{{idx} PRI open(t+1) -> close(t+5) simple return <= {loss}%}}",
            "trained_on": [data.analysis_start.date().isoformat(), data.dev_end.date().isoformat()],
            "n_train": int(len(yd)),
            "events_train": int(yd.sum()),
            "climatology": float(yd.mean()),
            "full": T.model_artefact(full, feats, float(c["c_full"])),
            "vol_only": T.model_artefact(vol, [base_feat], float(c["c_vol"])),
        }
        p_chk = T.predict_from_artefact(art["full"], Xd)
        checks.eq(
            f"model.{idx}.artefact_max_abs_diff",
            0.0,
            float(np.max(np.abs(p_chk - full.predict_proba(Xd)[:, 1]))) if len(yd) else 0.0,
        )
        artefacts[idx] = art
        models[idx] = full
        cb = T.coef_bootstrap(
            Xd,
            yd,
            float(c["c_full"]),
            feats,
            block=block,
            reps=reps,
            seed=int(cfg.seed) + REPORT_SEED_OFFSETS["coef"],
            level=cfg.bootstrap.ci,
        )
        cb.insert(0, "index", idx)
        coef_frames.append(cb)
        folds = DM.ts_folds(
            len(yd), int(cv["n_splits"]), int(cv["gap_sessions"]), float(cv["min_train_fraction"])
        )
        fc = T.fold_coefficients(Xd, yd, float(c["c_full"]), feats, folds)
        fc.insert(0, "index", idx)
        fold_frames.append(fc)

        if data.phase == "holdout":
            ev = DM.model_frame(
                data.aligned, data.native, idx, feats, data.eval_start, data.eval_end, loss
            )
        else:
            ev = dev
        ye = ev["y"].to_numpy(float)
        pm = full.predict_proba(ev[feats].to_numpy(float))[:, 1]
        pv = vol.predict_proba(ev[[base_feat]].to_numpy(float))[:, 1]
        pc = np.full(len(ye), yd.mean())
        ej = cj["evaluations"][ev_name]
        checks.eq(f"model.{idx}.{ev_name}.n", ej["n"], len(ye))
        checks.eq(
            f"model.{idx}.{ev_name}.brier", ej["estimates"]["brier"]["point"], DM.brier(ye, pm)
        )
        checks.eq(
            f"model.{idx}.{ev_name}.brier_vol",
            ej["estimates"]["brier_vol"]["point"],
            DM.brier(ye, pv),
        )
        path_frames.append(
            pd.DataFrame(
                {
                    "index": idx,
                    "date": ev.index,
                    "p_model": pm,
                    "p_vol_only": pv,
                    "p_climatology": pc,
                    "outcome_pct": ev["outcome"].to_numpy(float),
                    "loss": ye.astype(int),
                }
            )
        )
        cwc = T.calibration_with_ci(
            ye,
            pm,
            bins=int(dm["calibration_bins"]),
            block=block,
            reps=reps,
            seed=int(cfg.seed) + REPORT_SEED_OFFSETS["calibration"],
            level=cfg.bootstrap.ci,
        )
        for a, b in zip(cwc.to_dict("records"), ej["calibration"], strict=True):
            checks.eq(
                f"model.{idx}.calibration.bin{a['bin']}.obs_rate", b["obs_rate"], a["obs_rate"]
            )
        cwc.insert(0, "index", idx)
        cal_frames.append(cwc)
        for k, e in ej["estimates"].items():
            metric_rows.append(
                {
                    "index": idx,
                    "evaluation": ev_name,
                    "metric": k,
                    "n": ej["n"],
                    "events": ej["events"],
                }
                | {kk: e[kk] for kk in ("point", "ci_lo", "ci_hi")}
            )

        verdict = ej["verdict"]
        sink.add(
            f"decision.{tag}.downside_verdict_code.{idx}.{ev_name}",
            G.VERDICT_CODES[verdict],
            kind="count",
            unit="1 incremental skill, 0 no incremental skill",
            method="frozen rule: BSS vs the vol-only model > 0 with its lower 95% bound > 0",
            source=f"{SRC}/{data.phase}/downside_model.json",
            notes="D-065",
        )
        sink.add(
            f"decision.{tag}.downside_bss_vs_vol_ci_lo.{idx}.{ev_name}",
            ej["estimates"]["bss_vs_vol"]["ci_lo"],
            kind="statistic",
            unit="score",
            method="lower 95% bound of BSS vs the vol-only model (deciding value of the verdict)",
            source=f"{SRC}/{data.phase}/downside_model.json",
            notes="D-065 D-066",
        )
        for k in ("bss_vs_vol", "bss_vs_clim"):
            e = ej["estimates"][k]
            pct = [100.0 * float(x) for x in (e["point"], e["ci_lo"], e["ci_hi"])]
            sink.add(
                f"decision.{tag}.downside_{k}_pct.{idx}.{ev_name}",
                pct[0],
                kind="pct_change",
                unit="% (Brier skill score x 100)",
                method=f"{k} expressed in percent for reading; same estimate and interval",
                source=f"{SRC}/{data.phase}/downside_model.json",
                notes="D-065 D-066",
                ci=checks.ci(f"downside_{k}_pct.{idx}", pct[0], pct[1], pct[2]),
                n=int(ej["n"]),
            )
        lo_pct = 100.0 * float(ej["estimates"]["bss_vs_vol"]["ci_lo"])
        sink.add(
            f"decision.{tag}.downside_bss_vs_vol_ci_lo_pct.{idx}.{ev_name}",
            lo_pct,
            kind="pct_change",
            unit="% (Brier skill score x 100)",
            method="lower 95% bound of BSS vs the vol-only model, in percent (deciding value)",
            source=f"{SRC}/{data.phase}/downside_model.json",
            notes="D-065 D-066",
        )
        if dev_conf is not None and idx in dev_conf:
            cvb = dev_conf[idx]["evaluations"]["cv"]["estimates"]["bss_vs_vol"]
            sink.add(
                f"decision.dev.downside_bss_vs_vol_pct.{idx}.cv",
                100.0 * float(cvb["point"]),
                kind="pct_change",
                unit="% (Brier skill score x 100)",
                method="development out-of-fold BSS vs the vol-only model, in percent",
                source=f"{SRC}/development/downside_model.json",
                notes="D-065",
                ci=checks.ci(
                    f"dev.downside_bss_vs_vol_pct.{idx}",
                    100.0 * float(cvb["point"]),
                    100.0 * float(cvb["ci_lo"]),
                    100.0 * float(cvb["ci_hi"]),
                ),
            )
        for r in cb.itertuples(index=False):
            sink.add(
                f"decision.{tag}.downside_coef.{idx}.{r.feature}",
                r.coef,
                kind="statistic",
                unit="log-odds per SD",
                method="standardised L2-logistic coefficient fitted on development rows; "
                "stationary block bootstrap 95% interval (block 10)",
                source=f"{SRC}/{data.phase}/downside_coefficients.parquet",
                notes="D-065 D-101",
                ci=checks.ci(f"downside_coef.{idx}.{r.feature}", r.coef, r.ci_lo, r.ci_hi),
                n=int(len(yd)),
            )
        agree = fc.groupby("feature")["same_sign_as_full"].mean()
        sink.add(
            f"decision.{tag}.downside_fold_sign_agree_min.{idx}.cv",
            float(agree.min()),
            kind="probability",
            unit="share of CV folds",
            method="smallest, across features, share of CV training windows whose "
            "coefficient sign matches the full development fit",
            source=f"{SRC}/{data.phase}/downside_cv_coefficients.parquet",
            notes="D-065 D-101",
        )
    return {
        "artefacts": artefacts,
        "coefficients": pd.concat(coef_frames, ignore_index=True),
        "folds": pd.concat(fold_frames, ignore_index=True),
        "calibration": pd.concat(cal_frames, ignore_index=True),
        "path": pd.concat(path_frames, ignore_index=True),
        "metrics": pd.DataFrame(metric_rows),
        "models": models,
    }


# ------------------------------------------------------------------ shock-type out of sample


def report_shocktype(
    data: DecisionData,
    cfg: StudyConfig,
    sink: FactSink,
    checks: Checks,
    p05_facts: Mapping[str, Any] | None,
) -> pd.DataFrame | None:
    """H3 (demand-minus-supply crude-Nifty correlation) on the full sample, the
    development rows and the holdout rows, with the frozen dead-bands [D-058]."""
    vix = load_local_vix(data.phase)
    if vix is None:
        return None
    tag = phase_tag(data.phase)
    sh = cfg.shock_type
    bands = shocktype.DeadBands(
        float(sh["calibrated"]["oil_deadband"]),
        float(sh["calibrated"]["vix_deadband"]),
        float(sh["deadband_quantile"]),
        0,
    )
    a = data.aligned
    a = a[a["in_sample"].astype(bool)] if "in_sample" in a.columns else a
    labels = shocktype.classify(a[sh["oil_series"]], vix[sh["vix_series"]].reindex(a.index), bands)
    bs = cfg.bootstrap
    block = bs.block_length if isinstance(bs.block_length, int) else None
    samples = {
        "full": (data.analysis_start, data.eval_end),
        "dev": (data.analysis_start, data.dev_end),
    }
    if data.phase == "holdout":
        samples["holdout"] = (data.eval_start, data.eval_end)
    rows = []
    for name, (s0, s1) in samples.items():
        sel = (a.index >= s0) & (a.index <= s1)
        lab = labels[sel]
        x = a.loc[sel, "r_brent_usd"]
        for eq in EQUITIES:
            y = a.loc[sel, f"r_{eq}"]
            dem = conditional_corr(x, y, lab.eq(shocktype.DEMAND), bs.ci)
            sup = conditional_corr(x, y, lab.eq(shocktype.SUPPLY), bs.ci)
            mask = lab.map({shocktype.DEMAND: True, shocktype.SUPPLY: False})
            rd = regime_difference(
                x, y, mask, reps=bs.reps, seed=cfg.seed, level=bs.ci, block=block
            )
            verdict = T.shocktype_verdict(rd.diff.point, rd.diff.ci_lo, dem.point, sup.point)
            rows.append(
                {
                    "sample": name,
                    "equity": eq,
                    "start": s0,
                    "end": s1,
                    "n_demand": dem.n,
                    "n_supply": sup.n,
                    "corr_demand": dem.point,
                    "corr_demand_ci_lo": dem.ci_lo,
                    "corr_demand_ci_hi": dem.ci_hi,
                    "corr_supply": sup.point,
                    "corr_supply_ci_lo": sup.ci_lo,
                    "corr_supply_ci_hi": sup.ci_hi,
                    "diff": rd.diff.point,
                    "diff_ci_lo": rd.diff.ci_lo,
                    "diff_ci_hi": rd.diff.ci_hi,
                    "block": (rd.diff.extras or {}).get("block"),
                    "verdict": verdict,
                }
            )
            pid = f"brent_usd__{eq}"
            if name == "full" and data.phase == "holdout" and p05_facts:
                for fid, val in (
                    (f"h3.corr.daily.{pid}.demand", dem.point),
                    (f"h3.corr.daily.{pid}.supply", sup.point),
                    (f"h3.corr_diff.daily.{pid}.demand_minus_supply", rd.diff.point),
                ):
                    if fid in p05_facts:
                        checks.eq(f"shocktype.full_matches_{fid}", p05_facts[fid]["value"], val)
                lo_id = f"h3.corr_diff.daily.{pid}.demand_minus_supply"
                if lo_id in p05_facts:
                    checks.eq(
                        f"shocktype.full_ci_lo_{eq}", p05_facts[lo_id]["ci_low"], rd.diff.ci_lo
                    )
            if name == "full":
                continue
            src = f"{SRC}/{data.phase}/shocktype_oos.parquet"
            for b, est in (("demand", dem), ("supply", sup)):
                sink.add(
                    f"decision.{tag}.shocktype_corr_{b}.{eq}.{name}",
                    est.point,
                    kind="correlation",
                    unit="Pearson r",
                    method=f"Brent-USD vs {eq}, {b}-classified days, {name} rows; Fisher CI",
                    source=src,
                    notes="D-058 D-101",
                    ci=checks.ci(
                        f"shocktype_corr_{b}.{eq}.{name}", est.point, est.ci_lo, est.ci_hi
                    ),
                    n=int(est.n),
                )
            sink.add(
                f"decision.{tag}.shocktype_corr_diff.{eq}.{name}",
                rd.diff.point,
                kind="statistic",
                unit="difference in r",
                method=f"demand minus supply correlation, {name} rows; stationary bootstrap",
                source=src,
                notes="D-058 D-101",
                ci=checks.ci(
                    f"shocktype_corr_diff.{eq}.{name}", rd.diff.point, rd.diff.ci_lo, rd.diff.ci_hi
                ),
                n=int(rd.diff.n),
            )
            sink.add(
                f"decision.{tag}.shocktype_code.{eq}.{name}",
                T.SHOCKTYPE_CODES[verdict],
                kind="statistic",
                unit="1 holds, 0 direction only, -1 does not hold",
                method="pre-stated rule: difference > 0, interval above 0, demand > 0 > supply",
                source=src,
                notes="D-101",
            )
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ replay


def report_replay(
    data: DecisionData,
    cfg: StudyConfig,
    cal: Mapping[str, Any],
    conf: Mapping[str, Any],
    shock: Mapping[str, Any],
    hedge: Mapping[str, Any],
    model: Mapping[str, Any],
    sink: FactSink,
    checks: Checks,
) -> dict[str, Any] | None:
    sel = conf.get("selected")
    if not sel:
        return None
    tag = phase_tag(data.phase)
    ss = cfg.shock_study
    hor = int(ss["horizon_sessions"])
    elig, trig, flags = shock["elig"], shock["trig"], shock["flags"]
    eff_eps = shock["events"]
    # the frozen selection rule, re-applied to the episode table
    ep_tbl = (
        eff_eps.groupby("episode_id")
        .agg(start=("trigger_date", "min"), max_magnitude=("magnitude", "max"))
        .reset_index()
        .rename(columns={"episode_id": "episode"})
    )
    pick = RP.select_episode(ep_tbl)
    assert pick is not None
    checks.eq("replay.episode", sel["episode"], int(pick["episode"]))
    t = pd.Timestamp(sel["max_magnitude_date"])
    nat = data.native
    pos = int(nat.index.get_loc(t))
    sessions = nat.index[pos : pos + hor + 1]
    base_dates = elig.index[~trig.to_numpy()]
    q = (0.05, 0.25, 0.5, 0.75, 0.95)
    bq = {i: T.baseline_quantile_paths(nat, base_dates, i, hor, q) for i in ("n500", "n50")}
    real = {i: T.cumulative_path(nat, t, i, hor) for i in ("n500", "n50")}
    for i in ("n500", "n50"):
        checks.eq(f"replay.outcome.{i}", float(elig.loc[t, f"outcome_{i}"]), real[i][-1])
    path = pd.DataFrame(
        {
            "session": list(range(hor + 1)),
            "date": sessions,
            "realised_n50": real["n50"],
            "realised_n500": real["n500"],
        }
    )
    for i in ("n500", "n50"):
        for col in ("p05", "p25", "p50", "p75", "p95"):
            path[f"baseline_{col}_{i}"] = bq[i][col].to_numpy(float)
    path["baseline_n"] = bq["n500"]["n"].to_numpy(int)

    # what was known when: model probability at t, stress state and hedge at t+1
    feats = list(cfg.downside_model["features"])
    fx = DM.build_features(data.aligned, nat, "n500").loc[[t], feats].to_numpy(float)
    p_t = float(model["models"]["n500"].predict_proba(fx)[:, 1][0])
    pos_n500 = hedge["positions"]["n500_tri"]
    hi = int(pos_n500["dates"].get_loc(sessions[1]))
    stress_t1 = bool(pos_n500["state"][hi])
    h_c, h_b, h_s = (float(pos_n500["h"][k][hi]) for k in ("C", "B", "S"))
    fired = [n for n, f in flags.items() if bool(f.get(t, False))]
    a = data.aligned
    nxt = sessions[1]
    fx_next = float(a["r_usdinr"].get(nxt, math.nan)) if nxt in a.index else math.nan
    rows: list[dict[str, Any]] = [
        {
            "step": 0,
            "clock": "brent_close",
            "date": t,
            "ts_ist": "t, European close (after the NSE close)",
            "known": "Brent-USD and Brent-INR returns for t; trigger classification",
            "r_brent_inr": float(a.loc[t, "r_brent_inr"]),
            "r_brent_usd": float(a.loc[t, "r_brent_usd"]),
            "r_usdinr": float(a.loc[t, "r_usdinr"]),
            "triggers_fired": ",".join(fired),
        },
        {
            "step": 1,
            "clock": "nse_open",
            "date": nxt,
            "ts_ist": "t+1, 09:15 IST",
            "known": "model probability for t; stress state and hedge positions at the open",
            "p_model_n500": p_t,
            "stress_on": stress_t1,
            "h_C": h_c,
            "h_B": h_b,
            "h_S": h_s,
        },
        {
            "step": 2,
            "clock": "fbil_fix",
            "date": nxt,
            "ts_ist": "t+1, around 13:00 IST",
            "known": "FBIL USD/INR fixing for t+1 (after the open; not used for the t+1 action)",
            "r_usdinr": fx_next,
        },
    ]
    for k in range(1, hor + 1):
        rows.append(
            {
                "step": 2 + k,
                "clock": "session",
                "date": sessions[k],
                "ts_ist": f"t+{k}, 15:30 IST",
                "known": "cumulative return from the t+1 open vs the baseline distribution",
                "cum_n500": real["n500"][k],
                "cum_n50": real["n50"][k],
                "baseline_p05_n500": float(bq["n500"].loc[k, "p05"]),
                "baseline_p50_n500": float(bq["n500"].loc[k, "p50"]),
                "baseline_p95_n500": float(bq["n500"].loc[k, "p95"]),
            }
        )
    timeline = pd.DataFrame(rows)

    src = f"{SRC}/{data.phase}/local/replay.parquet"
    sink.add(
        f"decision.{tag}.replay_trigger_date.primary.max_day",
        t.date().isoformat(),
        kind="date",
        unit="date",
        method="day of the largest r_brent_inr in the replay episode",
        source=f"{SRC}/{data.phase}/replay.json",
        notes="D-067",
    )
    sink.add(
        f"decision.{tag}.replay_prob.n500.t",
        p_t,
        kind="probability",
        unit="probability",
        method="downside model P(loss) at t (fitted on development rows only)",
        source=src,
        notes="D-065 D-067",
    )
    sink.add(
        f"decision.{tag}.replay_stress_on.n500_tri.t1",
        int(stress_t1),
        kind="count",
        unit="1 ON, 0 OFF",
        method="hedge stress state for the t+1 session",
        source=src,
        notes="D-063 D-067",
    )
    sink.add(
        f"decision.{tag}.replay_h_c.n500_tri.t1",
        h_c,
        kind="ratio",
        unit="x NAV",
        method="strategy C short futures notional at the t+1 open",
        source=src,
        notes="D-063 D-067",
    )
    for i in ("n500", "n50"):
        sink.add(
            f"decision.{tag}.replay_outcome.{i}.t5",
            real[i][-1],
            kind="pct_change",
            unit="%",
            method="realised open(t+1) -> close(t+5) simple return of the price index",
            source=src,
            notes="D-060 D-067",
        )
    for col in ("p05", "p50", "p95"):
        sink.add(
            f"decision.{tag}.replay_baseline_{col}.n500.t5",
            float(bq["n500"].loc[hor, col]),
            kind="pct_change",
            unit="%",
            method=f"{col} of the same-timing outcome over baseline (non-trigger) days",
            source=src,
            notes="D-060 D-067",
            n=int(bq["n500"].loc[hor, "n"]),
        )
    return {"timeline": timeline, "path": path, "t": t}


# ------------------------------------------------------------------ cost and regulatory table


COST_ROWS: tuple[dict[str, str], ...] = (
    {
        "key": "index_future",
        "instrument": "Nifty 50 index futures (the tested hedge)",
        "constraint": "STT on the sell leg at the rate in force on the trade date; "
        "non-STT costs are a labelled assumption",
        "domestic": "Tested instrument for a domestic INR equity portfolio",
        "fpi": "Not assessed in the cited sources",
        "source": "NSE STT circulars [R-033] [R-034] [R-035] [R-036] [R-037]; "
        "non-STT assumption [D-064]",
    },
    {
        "key": "index_option",
        "instrument": "Nifty index options (bought puts)",
        "constraint": "STT on the seller's premium and on the buyer's exercise value; "
        "cost depends on the premium, so no round-trip figure is computed",
        "domestic": "Alternative instrument; not tested",
        "fpi": "Not assessed in the cited sources",
        "source": "NSE STT circulars [R-033] [R-034] [R-035] [R-036] [R-037]",
    },
    {
        "key": "usdinr_exchange",
        "instrument": "Exchange-traded USD/INR derivatives",
        "constraint": "One USD threshold across INR pairs and recognised exchanges; "
        "above it, an underlying exposure is required",
        "domestic": "Above the threshold, RBI conditions apply",
        "fpi": "Shorts capped; larger longs need underlying Indian debt or equity exposure",
        "source": "SEBI circular on currency-derivative exposure limits [R-040]",
    },
    {
        "key": "usdinr_otc",
        "instrument": "OTC USD/INR forwards (contracted exposure)",
        "constraint": "Lower documentation threshold for contracted exposures; a cash FX "
        "risk reserve applies to specified dealer hedges",
        "domestic": "Needs an underlying exposure; the threshold does not permit speculation",
        "fpi": "Not assessed in the cited sources",
        "source": "RBI FX circulars and FERR clarification [R-039]",
    },
)


def report_costs(
    cfg: StudyConfig,
    cutoff: pd.Timestamp,
    holdout: tuple[pd.Timestamp, pd.Timestamp],
    tag: str,
    sink: FactSink,
) -> pd.DataFrame:
    """Instrument rows with base round-trip cost, constraint and applicability [D-064]."""
    stt = SttSchedule.load()
    tbl = stt.table
    src_csv = "config/stt_schedule.csv"
    fut = T.stt_rows_in_window(tbl, holdout[0], holdout[1], "index_future", "sell")
    for r in fut.itertuples(index=False):
        rid = tbl.loc[
            (tbl["instrument"] == "index_future")
            & (tbl["leg"] == "sell")
            & (tbl["effective_from"] == r.effective_from),
            "source_id",
        ].iloc[0]
        sink.add(
            f"context.cost.stt_sell_pct.index_future.from_{r.effective_from:%Y_%m_%d}",
            float(r.rate_pct),
            kind="statistic",
            unit="% of traded value",
            method="statutory STT on the sale of an index future, by effective date",
            source=src_csv,
            notes=f"{rid} D-033",
        )
    cur = {}
    for inst, leg in (
        ("index_future", "sell"),
        ("index_option", "sell_premium"),
        ("index_option", "exercise_purchase"),
    ):
        rate = float(stt.rate(pd.DatetimeIndex([cutoff]), inst, leg)[0])
        row = tbl[
            (tbl["instrument"] == inst) & (tbl["leg"] == leg) & (tbl["effective_from"] <= cutoff)
        ].iloc[-1]
        cur[(inst, leg)] = (rate, row["source_id"], row["effective_from"])
    rate_f, rid_f, eff_f = cur[("index_future", "sell")]
    for (inst, leg), (rate, rid, eff) in cur.items():
        if inst == "index_option":
            sink.add(
                f"context.cost.stt_{leg}_pct.{inst}.from_{eff:%Y_%m_%d}",
                rate * 100.0,
                kind="statistic",
                unit="% of premium" if leg == "sell_premium" else "% of intrinsic value",
                method="statutory STT on index options in force at the analytical cutoff",
                source=src_csv,
                notes=f"{rid} D-033",
            )
    sink.add(
        "context.cost.roundtrip_stt_bps.index_future.current",
        rate_f * 1e4,
        kind="statistic",
        unit="bp of notional",
        method="STT on one sell leg of an index future at the rate in force at the cutoff",
        source=src_csv,
        notes=f"{rid_f} D-033",
    )
    bps = cfg.hedge["costs"]["non_stt_bps_per_side"]
    fact_ids: dict[str, str] = {}
    for sc in ("low", "base", "high"):
        fid = f"decision.{tag}.cost_roundtrip_bps.index_future.{sc}"
        sink.add(
            fid,
            T.round_trip_bps(rate_f, float(bps[sc])),
            kind="statistic",
            unit="bp of notional",
            method=f"STT at the cutoff on one sell leg + {sc} non-STT assumption on both legs",
            source=f"{SRC}/cost_table.parquet",
            notes=f"{rid_f} D-064",
        )
        fact_ids[sc] = fid
    rows = []
    for r in COST_ROWS:
        rows.append(
            {
                "instrument": r["instrument"],
                "cost_round_trip_bps": T.round_trip_bps(rate_f, float(bps["base"]))
                if r["key"] == "index_future"
                else math.nan,
                "fact_id": fact_ids["base"] if r["key"] == "index_future" else None,
                "stt_component_fact_id": "context.cost.roundtrip_stt_bps.index_future.current"
                if r["key"] == "index_future"
                else None,
                "constraint": r["constraint"],
                "domestic": r["domestic"],
                "fpi": r["fpi"],
                "source": r["source"],
            }
        )
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ protocol constants in prose


def report_protocol(cfg: StudyConfig, sink: FactSink) -> None:
    """Frozen constants that the decision summary names in words [D-062, D-060]."""
    ss = cfg.shock_study
    src = "config/study.yaml"
    sink.add(
        "protocol.loss_threshold.h5.n500.outcome",
        float(ss["loss_threshold_pct"]),
        kind="pct_change",
        unit="%",
        method="loss event: open(t+1) -> close(t+5) simple return at or below this value",
        source=src,
        notes="D-060",
    )
    sink.add(
        "protocol.gate_min_episodes.holdout.n500.primary",
        int(ss["gate"]["min_episodes"]),
        kind="count",
        unit="episodes",
        method="evidence-gate minimum number of independent episodes",
        source=src,
        notes="D-062",
    )
    sink.add(
        "protocol.gate_min_rd.holdout.n500.primary",
        float(ss["gate"]["min_rd_pp"]),
        kind="pp_difference",
        unit="pp",
        method="evidence-gate minimum risk difference",
        source=src,
        notes="D-062",
    )


# ------------------------------------------------------------------ orchestration


def run(
    phase: Phase,
    *,
    pass_id: str = "P07",
    data: DecisionData | None = None,
    cfg: StudyConfig | None = None,
    results_base: Path | None = None,
    staging_dir: Path | None = None,
    write: bool = True,
) -> dict[str, Any]:
    """Build every report table for ``phase`` from the confirmatory outputs."""
    cfg = cfg or load_config()
    rdir = results_dir(phase, results_base)
    conf = {
        k: _read(rdir, k)
        for k in ("shock_study", "hedge", "downside_model", "replay", "calibration")
    }
    if conf["calibration"].get("problems"):
        raise ReportMismatch(
            f"confirmatory calibration has problems: {conf['calibration']['problems']}"
        )
    data = data or load(phase, cfg=cfg)
    cal = CAL.compute(data, cfg)
    probs = CAL.problems(cfg, cal)
    if probs:
        raise ReportMismatch("calibration differs from study.yaml: " + "; ".join(probs))
    tag = phase_tag(phase)
    sink = FactSink()
    checks = Checks()
    p05 = None
    p05_path = (staging_dir or paths.FACTS_STAGING_DIR) / "P05.json"
    if p05_path.exists():
        with p05_path.open(encoding="utf-8") as fh:
            p05 = json.load(fh).get("facts", {})

    shock = report_shock(data, cfg, cal, conf["shock_study"], sink, checks)
    hedge = report_hedge(data, cfg, cal, conf["hedge"], sink, checks)
    dev_dir = results_dir("development", results_base)
    dev_conf = _read(dev_dir, "downside_model") if phase == "holdout" else None
    model = report_model(data, cfg, cal, conf["downside_model"], sink, checks, dev_conf)
    stype = report_shocktype(data, cfg, sink, checks, p05)
    replay = report_replay(data, cfg, cal, conf["replay"], shock, hedge, model, sink, checks)
    costs = report_costs(cfg, data.eval_end, (data.eval_start, data.eval_end), tag, sink)
    report_protocol(cfg, sink)

    bad = checks.failed()
    report = {
        "phase": phase,
        "eval_start": data.eval_start,
        "eval_end": data.eval_end,
        "n_checks": len(checks.rows),
        "n_failed": len(bad),
        "failed": bad,
        "shocktype_available": stype is not None,
        "cis_not_registered": list(checks.dropped_cis),
        "label": "descriptive tables around the confirmatory run",
    }
    if bad:
        raise ReportMismatch(
            f"{len(bad)} recomputed numbers differ from the confirmatory output: {bad[:5]}"
        )
    sink.validate(pass_id)  # refuse before anything is written
    if write:
        loc = rdir / "local"
        _write_parquet(rdir / "shock_summary.parquet", shock["summary"])
        _write_parquet(rdir / "shock_gate.parquet", shock["gate"])
        _write_parquet(rdir / "shock_robustness.parquet", shock["robustness"])
        _write_parquet(rdir / "shock_by_year.parquet", shock["by_year"])
        _write_parquet(loc / "shock_events.parquet", shock["events"])
        _write_parquet(rdir / "hedge_metrics.parquet", hedge["metrics"])
        _write_parquet(rdir / "hedge_diffs.parquet", hedge["diffs"])
        _write_parquet(rdir / "hedge_ratio_monthly.parquet", hedge["ratio"])
        _write_parquet(rdir / "hedge_costs.parquet", hedge["costs"])
        _write_parquet(loc / "hedge_paths.parquet", hedge["paths"])
        write_json(rdir / "downside_model_artefact.json", model["artefacts"])
        _write_parquet(rdir / "downside_coefficients.parquet", model["coefficients"])
        _write_parquet(rdir / "downside_cv_coefficients.parquet", model["folds"])
        _write_parquet(rdir / "downside_calibration.parquet", model["calibration"])
        _write_parquet(rdir / "downside_metrics.parquet", model["metrics"])
        _write_parquet(loc / "downside_path.parquet", model["path"])
        if stype is not None:
            _write_parquet(rdir / "shocktype_oos.parquet", stype)
        if replay is not None:
            _write_parquet(loc / "replay.parquet", replay["timeline"])
            _write_parquet(loc / "replay_path.parquet", replay["path"])
        _write_parquet(rdir.parent / "cost_table.parquet", costs)
        write_json(rdir / "report_checks.json", report | {"checks": checks.rows})
        sink.validate(pass_id)
        report["fact_ids"] = sink.flush(pass_id, staging_dir)
    else:
        report["fact_ids"] = [it["id"] for it in sink.items]
    report["_sink"] = sink
    report["_tables"] = {
        "shock": shock,
        "hedge": hedge,
        "model": model,
        "shocktype": stype,
        "replay": replay,
        "costs": costs,
    }
    return report
