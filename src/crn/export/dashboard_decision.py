"""Read-only dashboard adapters for the separately produced decision layer."""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Any

import pandas as pd

from crn.analysis.common import FX_SIGN

if TYPE_CHECKING:
    from crn.export.dashboard_data import DashboardData

Record = dict[str, Any]
HOLDOUT = "decision/holdout"
BASE = "decision.holdout"


def _estimate(data: DashboardData, fid: str, raw: Any = None) -> Record:
    if isinstance(raw, dict):
        return data.optional_est(
            fid,
            value=raw.get("point"),
            ci_lo=raw.get("ci_lo"),
            ci_hi=raw.get("ci_hi"),
            n=raw.get("n"),
        )
    return data.optional_est(fid, value=raw)


def _value(data: DashboardData, fid: str) -> str | None:
    return fid if fid in data.store else None


def _load(data: DashboardData, relative: str) -> tuple[str, Any]:
    rel = f"{HOLDOUT}/{relative}"
    path = data.ctx.results_dir / rel
    return rel, data.read_json(path) if path.exists() else None


def _csv(data: DashboardData, relative: str) -> tuple[str, list[Record]]:
    rel = f"{HOLDOUT}/local/{relative}"
    path = data.ctx.results_dir / rel
    return rel, pd.read_csv(path).to_dict("records") if path.exists() else []


def _parquet(data: DashboardData, relative: str) -> pd.DataFrame | None:
    """A decision-report table, or None before it is produced [D-101]."""
    path = data.ctx.results_dir / HOLDOUT / relative
    return pd.read_parquet(path) if path.exists() else None


def _dates(values: Any) -> list[str]:
    return [pd.Timestamp(v).date().isoformat() for v in values]


def _floats(values: Any) -> list[float | None]:
    return [None if pd.isna(v) else float(v) for v in values]


def _shock(data: DashboardData) -> Record:
    rel, raw = _load(data, "shock_study.json")
    ep_rel, episodes = _csv(data, "episodes_primary.csv")
    groups, gate, events, years, robust = [], [], [], [], []
    outcome = "PENDING"
    end, start = data.cutoff.isoformat(), data.ctx.cfg.split.holdout_start.isoformat()
    if raw is not None:
        for trigger, result in raw["triggers"].items():
            for index, row in result["by_index"].items():
                keys = {
                    "n_trigger_days": ("shock_trig_days", "n_trig_days"),
                    "n_episodes": ("shock_episodes", "n_episodes"),
                    "p_loss_trigger": ("shock_p_trig", "p_trig"),
                    "p_loss_baseline": ("shock_p_base", "p_base"),
                    "rd_pp": ("shock_rd", "rd_pp"),
                    "rr": ("shock_rr", "rr"),
                }
                groups.append(
                    {
                        "trigger": trigger,
                        "index": index,
                        "headline_eligible": trigger == "primary" and index == "n500",
                    }
                    | {
                        name: _estimate(data, f"{BASE}.{fact}.{index}.{trigger}", row[key])
                        for name, (fact, key) in keys.items()
                    }
                )
            blank = {
                key: data.est()
                for key in (
                    "n_trigger_days",
                    "n_episodes",
                    "p_loss_trigger",
                    "p_loss_baseline",
                    "rr",
                )
            }
            groups.append(
                {
                    "trigger": trigger,
                    "index": "n500_minus_n50",
                    "headline_eligible": False,
                    **blank,
                    "rd_pp": _estimate(
                        data,
                        f"{BASE}.shock_rd_diff.n500_minus_n50.{trigger}",
                        result["paired_rd_diff"],
                    ),
                }
            )
        g = raw["gate"]
        outcome = g["outcome"]
        vals = g["values"]
        checks = {
            "G1_min_episodes": (
                "Independent episodes",
                "Minimum episode count",
                vals["n_episodes"],
            ),
            "G2_min_rd": (
                "Risk difference",
                "At least the pre-specified difference",
                vals["rd_pp"],
            ),
            "G3_ci_lower": ("Lower confidence bound", "Above zero", vals["rd_ci_lo"]),
            "G4_quantiles": (
                "Trigger quantile checks",
                "Both risk differences above zero",
                min(vals["rd_q90"], vals["rd_q975"]),
            ),
            "G5_excl_largest": (
                "Excluding the largest episode",
                "Above zero",
                vals["rd_excl_largest"],
            ),
            "G6_loyo": (
                "Leave-one-year-out check",
                "All differences above zero",
                min(vals["rd_loyo"].values(), default=None),
            ),
        }
        gate_facts = {
            "G1_min_episodes": "shock_episodes.n500.primary",
            "G2_min_rd": "shock_rd.n500.primary",
            "G3_ci_lower": "shock_rd_ci_lo.n500.primary",
            "G5_excl_largest": "shock_rd_excl_largest.n500.primary",
        }
        gate_details = {
            "G4_quantiles": [
                ("P90", "shock_rd_q90.n500.primary"),
                ("P97.5", "shock_rd_q975.n500.primary"),
            ],
            "G6_loyo": [(year, f"shock_rd_loyo.n500.y{year}") for year in sorted(vals["rd_loyo"])],
        }
        for key, (label, threshold, val) in checks.items():
            fid = BASE + "." + gate_facts[key] if key in gate_facts else None
            details = gate_details.get(key, [])
            gate.append(
                {
                    "condition_id": key,
                    "label": label,
                    "threshold_text": threshold,
                    "value": data.est(fid, value=val),
                    **(
                        {
                            "detail_values": [
                                {"label": label, "value": data.est(BASE + "." + suffix)}
                                for label, suffix in details
                            ]
                        }
                        if details
                        else {}
                    ),
                    "passed": g["conditions"].get(key),
                }
            )
        events = [
            {
                "trigger_date": row["start"],
                "episode_id": f"E{int(row['episode']):02d}",
                "magnitude": row["max_magnitude"],
                "outcome_n50": row["mean_outcome_n50"],
                "outcome_n500": row["mean_outcome_n500"],
                "loss_n50": bool(row["losses_n50"]),
                "loss_n500": bool(row["losses_n500"]),
            }
            for row in episodes
        ]
        years = [
            {
                "year": int(year),
                "n_episodes": sum(row["year"] != int(year) for row in episodes),
                "rd_pp": val,
            }
            for year, val in vals["rd_loyo"].items()
        ]
        robust = [
            {"quantile": q, "rd_pp": data.est(value=vals[k])}
            for q, k in ((0.90, "rd_q90"), (0.975, "rd_q975"))
        ]
    return data.blob(
        "decision_shock",
        f"{rel} {ep_rel}",
        notes=FX_SIGN,
        placeholder=raw is None,
        status="complete" if raw is not None else "pending",
        holdout={"start": start, "end": end},
        summary=groups,
        gate=gate,
        events=events,
        per_year=years,
        robustness=robust,
        gate_status={"value": outcome, "fact_id": _value(data, f"{BASE}.gate_code.n500.primary")},
    )


def _hedge(data: DashboardData) -> Record:
    rel, raw = _load(data, "hedge.json")
    portfolio = "n500_tri"
    metrics, diffs, costs = [], [], []
    verdict = "pending"
    paths: Record = {"dates": [], "U": [], "S": [], "B": [], "C": []}
    proportions: Record = {"months": [], "S": [], "B": [], "C": [], "stress_on": []}
    if raw is not None:
        model = raw["portfolios"][portfolio]
        for strategy in ("U", "S", "B", "C"):
            base = model["metrics"]["base"][strategy]
            fields = {
                "ann_vol": ("vol", "ann_vol_pct"),
                "cvar5": ("cvar", "cvar5_5d_pct"),
                "max_dd": ("max_dd", "max_drawdown_pct"),
                "cost_drag": ("cost_drag", "cost_drag_pct_pa"),
                "turnover": ("turnover", "turnover_pa"),
                "avg_notional": ("notional", "avg_notional"),
            }
            metrics.append(
                {"strategy": strategy}
                | {
                    k: _estimate(
                        data, f"{BASE}.hedge_{fact}.{portfolio}.{strategy.lower()}", base[val]
                    )
                    for k, (fact, val) in fields.items()
                }
            )
        for key, val in model["diffs"].items():
            stat, lhs, _, rhs = key.split("_")
            if (lhs, rhs) not in (("C", "S"), ("C", "U")):
                continue  # B-versus-U remains in the decision source table.
            diffs.append(
                {
                    "comparison": f"{lhs}-{rhs}",
                    "metric": {"cvar": "cvar5", "vol": "ann_vol"}[stat],
                    "diff": _estimate(data, f"{BASE}.hedge_{key.lower()}.{portfolio}.base", val),
                }
            )
        verdict = {"supported": "yes", "not_supported": "no"}.get(
            model["verdict_c_vs_s"], "inconclusive"
        )
        for scenario, summaries in model["metrics"].items():
            if scenario == "base":
                diff = _estimate(
                    data,
                    f"{BASE}.hedge_cvar_c_minus_s.{portfolio}.base",
                    model["diffs"]["cvar_C_minus_S"],
                )
            else:
                diff = data.est(
                    value=summaries["C"]["cvar5_5d_pct"] - summaries["S"]["cvar5_5d_pct"]
                )
            costs.append({"scenario": scenario, "cvar5_diff_c_s": diff})
        paths = model.get("paths", paths)
        proportions = model.get("hedge_ratio", proportions)
        wealth = _parquet(data, "local/hedge_paths.parquet")
        if not paths["dates"] and wealth is not None:
            w = wealth[wealth["portfolio"] == portfolio]
            paths = {"dates": _dates(w["date"])} | {k: _floats(w[k]) for k in ("U", "S", "B", "C")}
        ratio = _parquet(data, "hedge_ratio_monthly.parquet")
        if not proportions["months"] and ratio is not None:
            r = ratio[ratio["portfolio"] == portfolio]
            proportions = {
                "months": _dates(r["month_end"]),
                **{k: _floats(r[f"h_{k}"]) for k in ("S", "B", "C")},
                "stress_on": [bool(v) for v in r["stress_on"]],
            }
    return data.blob(
        "decision_hedge",
        rel,
        placeholder=not paths["dates"] or not proportions["months"],
        notes=f"{FX_SIGN} Hedge paths are unavailable." if not paths["dates"] else FX_SIGN,
        status="complete" if raw is not None else "pending",
        portfolio=portfolio,
        metrics=metrics,
        diffs=diffs,
        cost_sensitivity=costs,
        paths=paths,
        hedge_ratio=proportions,
        confirmatory={
            "answer": verdict,
            "fact_id": _value(data, f"{BASE}.hedge_cvar_c_minus_s.{portfolio}.base"),
        },
    )


def _model(data: DashboardData) -> Record:
    rel, raw = _load(data, "downside_model.json")
    metrics, bss, calibration, coefficients = [], [], [], []
    path: Record = {"dates": [], "p": [], "outcome": []}
    verdict = "pending"
    if raw is not None:
        model = raw["n500"]
        hold = model["evaluations"]["holdout"]
        est = hold["estimates"]
        for label, suffix in (("logit", ""), ("vol_only", "_vol"), ("climatology", "_clim")):
            metrics.append(
                {"model": label}
                | {
                    key: _estimate(
                        data, f"{BASE}.downside_{key}{suffix}.n500.holdout", est.get(key + suffix)
                    )
                    for key in ("brier", "log_loss", "auc")
                }
            )
        bss = [
            {
                "vs": label,
                "value": _estimate(
                    data, f"{BASE}.downside_bss_vs_{s}.n500.holdout", est.get(f"bss_vs_{s}")
                ),
            }
            for label, s in (("vol_only", "vol"), ("climatology", "clim"))
        ]
        verdict = "skill" if hold["verdict"] == "incremental_skill" else "no_incremental_skill"
        calibration = [
            {
                "bin": row["bin"],
                "p_mean": row["mean_pred"],
                "obs_rate": row["obs_rate"],
                "n": row["n"],
            }
            for row in hold["calibration"]
        ]
        coef_ci = _parquet(data, "downside_coefficients.parquet")
        ci = (
            {}
            if coef_ci is None
            else {
                r["feature"]: (r["ci_lo"], r["ci_hi"])
                for r in coef_ci[coef_ci["index"] == "n500"].to_dict("records")
            }
        )
        coefficients = [
            {
                "feature": key,
                "coef": val,
                "ci_lo": _floats([ci[key][0]])[0] if key in ci else None,
                "ci_hi": _floats([ci[key][1]])[0] if key in ci else None,
            }
            for key, val in model["coefficients"].items()
        ]
        path = hold.get("path", path)
        prob = _parquet(data, "local/downside_path.parquet")
        if not path["dates"] and prob is not None:
            pr = prob[prob["index"] == "n500"]
            path = {
                "dates": _dates(pr["date"]),
                "p": _floats(pr["p_model"]),
                "outcome": [int(v) for v in pr["loss"]],
            }
    return data.blob(
        "decision_model",
        rel,
        placeholder=not path["dates"],
        index="n500",
        notes=f"{FX_SIGN} Probability path is unavailable." if not path["dates"] else FX_SIGN,
        status="complete" if raw is not None else "pending",
        metrics=metrics,
        bss=bss,
        calibration=calibration,
        coefficients=coefficients,
        path=path,
        verdict={
            "value": verdict,
            "fact_id": _value(data, f"{BASE}.downside_bss_vs_vol.n500.holdout"),
        },
    )


def _replay_clocks(
    rows: list[Record], trigger: str, horizon: int, magnitude: Record
) -> list[Record]:
    """Map existing native-session dates to the decision clocks [D-015, D-067]."""
    at = next((i for i, row in enumerate(rows) if row["date"] == trigger), None)
    if at is None:
        return []
    blank = {"value": None, "ci_lo": None, "ci_hi": None, "n": None, "fact_id": None}
    clocks = [
        (
            "brent_close",
            "Brent closes",
            f"{trigger} · European close",
            "The rupee-priced crude trigger uses the observation-date close, after the NSE close.",
            magnitude,
        ),
    ]
    following = rows[at + 1 : at + 1 + horizon]
    if following:
        next_date = following[0]["date"]
        clocks.extend(
            [
                (
                    "nse_open",
                    "NSE opens",
                    f"{next_date} · 09:15 IST",
                    "First native session of the modelled outcome window. The study has no "
                    "timestamped evidence that the Brent print was public before this open.",
                    blank,
                ),
                (
                    "fbil_fix",
                    "FBIL publishes the fixing",
                    f"{next_date} · around 13:00 IST",
                    "The same-date fixing is available after the open.",
                    blank,
                ),
            ]
        )
        clocks.extend(
            (
                "session",
                "NSE closes",
                f"{row['date']} · 15:30 IST",
                "Native-session close in the outcome window.",
                blank,
            )
            for row in following
        )
    return [
        {"step": i, "clock": clock, "label": label, "ts_ist": when, "known": known, "value": value}
        for i, (clock, label, when, known, value) in enumerate(clocks)
    ]


def _replay(data: DashboardData) -> Record:
    rel, raw = _load(data, "replay.json")
    timeline_rel, calendar = _csv(data, "replay_timeline.csv")
    shape = [
        "sessions",
        "realised_n50",
        "realised_n500",
        "baseline_p05",
        "baseline_p25",
        "baseline_p50",
        "baseline_p75",
        "baseline_p95",
    ]
    episode: Record = {
        "trigger_date": None,
        "episode_id": None,
        "magnitude": data.est(),
        "selection_rule": "Largest primary-trigger magnitude under the frozen protocol.",
    }
    timeline: list[Record] = []
    path: Record = {key: [] for key in shape}
    if raw is not None and raw.get("selected"):
        selected = raw["selected"]
        episode.update(
            trigger_date=selected["max_magnitude_date"],
            episode_id=f"E{int(selected['episode']):02d}",
            magnitude=_estimate(
                data, f"{BASE}.replay_magnitude.primary.episode", selected["max_magnitude"]
            ),
        )
        timeline = raw.get("timeline") or _replay_clocks(
            calendar,
            selected["max_magnitude_date"],
            int(data.ctx.cfg.shock_study["horizon_sessions"]),
            episode["magnitude"],
        )
        path = raw.get("path", path)
        replay_path = _parquet(data, "local/replay_path.parquet")
        if not path["sessions"] and replay_path is not None:
            path = {
                "sessions": [int(v) for v in replay_path["session"]],
                "realised_n50": _floats(replay_path["realised_n50"]),
                "realised_n500": _floats(replay_path["realised_n500"]),
                **{
                    f"baseline_{q}": _floats(replay_path[f"baseline_{q}_n500"])
                    for q in ("p05", "p25", "p50", "p75", "p95")
                },
            }
        prob_id = f"{BASE}.replay_prob.n500.t"
        for step in timeline:
            if step["clock"] == "nse_open" and prob_id in data.store:
                step["value"] = data.est(prob_id)
    return data.blob(
        "decision_replay",
        f"{rel} {timeline_rel}",
        placeholder=not bool(path["sessions"]),
        notes=f"{FX_SIGN} The cumulative replay and benchmark paths are unavailable."
        if not path["sessions"]
        else FX_SIGN,
        status="complete" if raw is not None else "pending",
        episode=episode,
        timeline=timeline,
        path=path,
    )


def _costs(data: DashboardData) -> Record:
    rel = "decision/cost_table.parquet"
    file: Path = data.ctx.results_dir / rel
    rows = []
    if file.exists():
        for row in data.table(rel).to_dict("records"):
            text = {
                key: row[key] for key in ("instrument", "constraint", "domestic", "fpi", "source")
            }
            rows.append(text | {"cost_round_trip_bps": data.est(row["fact_id"])})
    return data.blob("decision_costs", rel, placeholder=not file.exists(), rows=rows)


def build(data: DashboardData) -> dict[str, Record]:
    """Prepare each decision panel and signal inputs that are still unavailable."""
    return {
        "decision_shock": _shock(data),
        "decision_hedge": _hedge(data),
        "decision_model": _model(data),
        "decision_replay": _replay(data),
        "decision_costs": _costs(data),
    }
