"""Pure table builders for the decision report [D-101].

Inputs in, frames out: no file access and no global state. Each function either
re-presents a confirmatory output of :mod:`crn.decision` or computes a
descriptive breakdown (per-year rates, paths, coefficient intervals, cost rows).
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

import numpy as np
import pandas as pd

from crn.decision.downside_model import make_model
from crn.stats._base import percentile_ci
from crn.stats.bootstrap import stationary_indices

GATE_ORDER = (
    "G1_min_episodes",
    "G2_min_rd",
    "G3_ci_lower",
    "G4_quantiles",
    "G5_excl_largest",
    "G6_loyo",
)


def _finite(v: Any) -> bool:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return False
    return math.isfinite(f)


def min_or_nan(values: Sequence[Any]) -> float:
    """Minimum of ``values``; NaN when the list is empty or any entry is not finite
    (the gate treats a non-finite value as a failed condition)."""
    vals = list(values)
    if not vals or not all(_finite(v) for v in vals):
        return math.nan
    return float(min(float(v) for v in vals))


# ------------------------------------------------------------------ shock study


def gate_table(gate: Mapping[str, Any], gate_cfg: Mapping[str, Any]) -> pd.DataFrame:
    """One row per evidence-gate condition: rule, the number that decided it, pass flag."""
    v = gate["values"]
    c = gate["conditions"]
    loyo = v.get("rd_loyo", {}) or {}
    rows = [
        (
            "G1_min_episodes",
            "number of episodes >= threshold",
            "n_episodes",
            float(v["n_episodes"]),
            float(gate_cfg["min_episodes"]),
        ),
        (
            "G2_min_rd",
            "risk difference (pp) >= threshold",
            "rd_pp",
            float(v["rd_pp"]),
            float(gate_cfg["min_rd_pp"]),
        ),
        (
            "G3_ci_lower",
            "lower 95% bound of the risk difference (pp) > threshold",
            "rd_ci_lo",
            float(v["rd_ci_lo"]),
            float(gate_cfg["ci_lower_gt_pp"]),
        ),
        (
            "G4_quantiles",
            "risk difference > 0 with the trigger at P90 and at P97.5 (smaller of the two)",
            "min(rd_q90, rd_q975)",
            min_or_nan([v.get("rd_q90"), v.get("rd_q975")]),
            0.0,
        ),
        (
            "G5_excl_largest",
            "risk difference > 0 without the largest episode's trigger days",
            "rd_excl_largest",
            float(v.get("rd_excl_largest", math.nan)),
            0.0,
        ),
        (
            "G6_loyo",
            "risk difference > 0 leaving out each trigger year (smallest)",
            "min(rd_loyo)",
            min_or_nan(list(loyo.values())),
            0.0,
        ),
    ]
    out = pd.DataFrame(
        rows, columns=["condition", "rule", "deciding_statistic", "deciding_value", "threshold"]
    )
    out["passed"] = [bool(c[k]) for k in out["condition"]]
    return out


def summary_table(shock: Mapping[str, Any]) -> pd.DataFrame:
    """Every trigger x index row of the confirmatory shock JSON, plus the paired difference."""
    rows: list[dict[str, Any]] = []
    for trig, rec in shock["triggers"].items():
        for idx, r in rec["by_index"].items():
            rows.append(
                {
                    "trigger": trig,
                    "index": idx,
                    "headline_eligible": trig == "primary" and idx == "n500",
                    "n_trig_days": int(r["n_trig_days"]),
                    "n_episodes": int(r["n_episodes"]),
                    "n_base_days": int(r["n_base_days"]),
                    "trig_losses": int(r["trig_losses"]),
                    "base_losses": int(r["base_losses"]),
                    "p_trig": r["p_trig"],
                    "p_base": r["p_base"],
                    "rd_pp": r["rd_pp"]["point"],
                    "rd_ci_lo": r["rd_pp"]["ci_lo"],
                    "rd_ci_hi": r["rd_pp"]["ci_hi"],
                    "rr": r["rr"]["point"],
                    "rr_ci_lo": r["rr"]["ci_lo"],
                    "rr_ci_hi": r["rr"]["ci_hi"],
                    "mean_outcome_trig_pct": r["mean_outcome_trig"],
                    "mean_outcome_base_pct": r["mean_outcome_base"],
                    "rd_pp_q10_loss": r["rd_pp_q10_loss"]["point"],
                    "rd_pp_tri_variant": r["rd_pp_tri_variant"]["point"],
                    "rd_pp_tri_variant_ci_lo": r["rd_pp_tri_variant"]["ci_lo"],
                    "rd_pp_tri_variant_ci_hi": r["rd_pp_tri_variant"]["ci_hi"],
                }
            )
        p = rec["paired_rd_diff"]
        rows.append(
            {
                "trigger": trig,
                "index": "n500_minus_n50",
                "headline_eligible": False,
                "rd_pp": p["point"],
                "rd_ci_lo": p["ci_lo"],
                "rd_ci_hi": p["ci_hi"],
            }
        )
    return pd.DataFrame(rows)


def robustness_table(shock: Mapping[str, Any], primary_index: str = "n500") -> pd.DataFrame:
    """Point risk differences behind G4-G6 and the two pre-declared variants."""
    v = shock["gate"]["values"]
    r = shock["triggers"]["primary"]["by_index"][primary_index]
    rows: list[tuple[str, str, float]] = [
        ("threshold_p90", "Brent-INR trigger at the development P90", v.get("rd_q90", math.nan)),
        ("threshold_p95", "Brent-INR trigger at the development P95 (primary)", v["rd_pp"]),
        (
            "threshold_p975",
            "Brent-INR trigger at the development P97.5",
            v.get("rd_q975", math.nan),
        ),
        (
            "excl_largest_episode",
            "primary trigger without the largest episode",
            v.get("rd_excl_largest", math.nan),
        ),
        (
            "loss_dev_p10",
            "loss event at the development 10th percentile",
            r["rd_pp_q10_loss"]["point"],
        ),
        (
            "tri_close_to_close",
            "TRI close(t) to close(t+5) outcome",
            r["rd_pp_tri_variant"]["point"],
        ),
    ]
    for year, val in sorted((v.get("rd_loyo") or {}).items()):
        rows.append((f"loyo_{year}", f"leave calendar year {year} out", val))
    return pd.DataFrame(rows, columns=["variant", "description", "rd_pp"])


def episode_ids(trigger_dates: pd.DatetimeIndex, episodes: pd.DataFrame) -> pd.Series:
    """Episode number of each trigger date, from the episode table's start/end ranges."""
    out = pd.Series(-1, index=trigger_dates, dtype=int)
    for _, e in episodes.iterrows():
        m = (trigger_dates >= e["start"]) & (trigger_dates <= e["end"])
        out[m] = int(e["episode"])
    if (out < 0).any():
        raise ValueError("a trigger date falls outside every episode")
    return out


def per_year_table(
    elig: pd.DataFrame,
    trig: pd.Series,
    losses: Mapping[str, pd.Series],
    episodes: pd.DataFrame,
    loyo: Mapping[Any, float],
) -> pd.DataFrame:
    """Descriptive per-calendar-year breakdown of the primary trigger.

    For each year: eligible days, trigger days, episodes starting that year,
    and per index the loss share on trigger and baseline days and their
    within-year difference (pp). ``rd_loyo_pp`` is the gate's G6 number: the
    risk difference on every OTHER year (NaN for years without a trigger).
    """
    t = trig.reindex(elig.index).fillna(False).astype(bool)
    years = elig.index.year
    loyo_int = {int(k): float(v) for k, v in loyo.items()}
    rows = []
    for y in sorted(set(years)):
        in_y = np.asarray(years == y)
        ty = t.to_numpy() & in_y
        by = ~t.to_numpy() & in_y
        row: dict[str, Any] = {
            "year": int(y),
            "n_eligible": int(in_y.sum()),
            "n_trig_days": int(ty.sum()),
            "n_episodes_started": int((episodes["year"] == y).sum()) if len(episodes) else 0,
            "rd_loyo_pp": loyo_int.get(int(y), math.nan),
        }
        for idx, ls in losses.items():
            lv = ls.reindex(elig.index).fillna(False).astype(bool).to_numpy()
            pt = float(lv[ty].mean()) if ty.any() else math.nan
            pb = float(lv[by].mean()) if by.any() else math.nan
            row[f"trig_losses_{idx}"] = int(lv[ty].sum())
            row[f"p_trig_{idx}"] = pt
            row[f"p_base_{idx}"] = pb
            row[f"rd_within_year_pp_{idx}"] = 100.0 * (pt - pb)
        rows.append(row)
    return pd.DataFrame(rows)


def event_table(
    elig: pd.DataFrame,
    trig: pd.Series,
    trigger_flags: Mapping[str, pd.Series],
    episodes: pd.DataFrame,
    losses: Mapping[str, pd.Series],
    losses_q10: Mapping[str, pd.Series],
    magnitude_col: str = "r_brent_inr",
) -> pd.DataFrame:
    """Trigger-day rows: date, episode, magnitude, outcomes and loss flags (row level)."""
    t = trig.reindex(elig.index).fillna(False).astype(bool)
    d = elig.index[t.to_numpy()]
    ep = episode_ids(d, episodes)
    largest = _largest_episode(episodes)
    out = pd.DataFrame(
        {
            "trigger_date": d,
            "episode_id": ep.to_numpy(),
            "largest_episode": ep.to_numpy() == largest,
            "magnitude": elig.loc[d, magnitude_col].to_numpy(float),
            "r_brent_usd": elig.loc[d, "r_brent_usd"].to_numpy(float),
            "r_usdinr": elig.loc[d, "r_usdinr"].to_numpy(float),
        }
    )
    for name, flag in trigger_flags.items():
        out[f"fires_{name}"] = flag.reindex(d).fillna(False).astype(bool).to_numpy()
    for idx in losses:
        out[f"outcome_{idx}_pct"] = elig.loc[d, f"outcome_{idx}"].to_numpy(float)
        out[f"outcome_tri_{idx}_pct"] = elig.loc[d, f"outcome_tri_{idx}"].to_numpy(float)
        out[f"loss_{idx}"] = losses[idx].reindex(d).fillna(False).astype(bool).to_numpy()
        out[f"loss_q10_{idx}"] = losses_q10[idx].reindex(d).fillna(False).astype(bool).to_numpy()
    return out


def _largest_episode(episodes: pd.DataFrame) -> int:
    """The G5 episode: most trigger days, then larger magnitude, then earlier."""
    if episodes.empty:
        return -1
    top = episodes.sort_values(
        ["n_days", "max_magnitude", "start"], ascending=[False, False, True]
    ).iloc[0]
    return int(top["episode"])


# ------------------------------------------------------------------ paths around a session


def cumulative_path(
    native: pd.DataFrame, date: pd.Timestamp, index: str, horizon: int
) -> list[float]:
    """Simple % return from open(t+1) to close(t+k), k = 0..horizon (k = 0 is 0).

    At k = horizon this is the confirmatory outcome. NaN when t+1 has no valid open
    or the window runs past the panel.
    """
    pos = int(native.index.get_loc(date))
    if pos + horizon >= len(native):
        return [math.nan] * (horizon + 1)
    o = float(native[f"{index}_open"].iloc[pos + 1])
    ok = bool(native[f"{index}_open_valid"].iloc[pos + 1]) and math.isfinite(o)
    if not ok:
        return [math.nan] * (horizon + 1)
    closes = native[f"{index}_pri"].to_numpy(float)[pos + 1 : pos + horizon + 1]
    return [0.0, *[(c / o - 1.0) * 100.0 for c in closes]]


def baseline_quantile_paths(
    native: pd.DataFrame,
    dates: pd.DatetimeIndex,
    index: str,
    horizon: int,
    quantiles: Sequence[float] = (0.05, 0.25, 0.5, 0.75, 0.95),
) -> pd.DataFrame:
    """Quantiles across ``dates`` of the cumulative path at each session k = 0..horizon."""
    paths = np.array([cumulative_path(native, d, index, horizon) for d in dates], dtype=float)
    rows = []
    for k in range(horizon + 1):
        col = paths[:, k] if paths.size else np.array([])
        col = col[np.isfinite(col)]
        rows.append(
            {"session": k, "n": int(col.size)}
            | {
                f"p{round(q * 100):02d}": float(np.quantile(col, q)) if col.size else math.nan
                for q in quantiles
            }
        )
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ hedge


def wealth_paths(dates: pd.DatetimeIndex, nets: Mapping[str, np.ndarray]) -> pd.DataFrame:
    """Wealth index (start = 100) of each strategy's net daily simple returns."""
    out = pd.DataFrame({"date": dates})
    for k, v in nets.items():
        out[k] = 100.0 * np.cumprod(1.0 + np.asarray(v, float))
    return out


def monthly_hedge_ratio(
    dates: pd.DatetimeIndex,
    h: Mapping[str, np.ndarray],
    state: np.ndarray,
    betas: pd.Series,
) -> pd.DataFrame:
    """Per calendar month: the beta in force, each strategy's notional at the month's
    last session and its monthly mean, the stress state at the last session and the
    share of sessions with the state ON."""
    months = dates.to_period("M")
    st = np.asarray(state, bool)
    rows = []
    for m in months.unique():
        sel = np.flatnonzero(months == m)
        last = int(sel[-1])
        b = betas.get(m - 1, math.nan)
        row: dict[str, Any] = {
            "month": str(m),
            "month_end": dates[last],
            "beta_in_force": float(b) if _finite(b) else math.nan,
            "stress_on": bool(st[last]),
            "stress_share": float(st[sel].mean()),
            "n_sessions": int(sel.size),
        }
        for k, v in h.items():
            arr = np.asarray(v, float)
            row[f"h_{k}"] = float(arr[last])
            row[f"h_{k}_mean"] = float(arr[sel].mean())
        rows.append(row)
    return pd.DataFrame(rows)


def round_trip_bps(stt_sell: float, non_stt_bps_per_side: float) -> float:
    """Cost of opening and closing one short futures position, in bp of notional:
    STT on the single sell leg plus the assumed non-STT cost on both legs."""
    return float(stt_sell) * 1e4 + 2.0 * float(non_stt_bps_per_side)


def stt_rows_in_window(
    table: pd.DataFrame,
    start: pd.Timestamp,
    end: pd.Timestamp,
    instrument: str = "index_future",
    leg: str = "sell",
) -> pd.DataFrame:
    """STT rows in force at any time in [start, end], with the dates they apply in it."""
    t = table[(table["instrument"] == instrument) & (table["leg"] == leg)].sort_values(
        "effective_from"
    )
    eff = list(pd.to_datetime(t["effective_from"]))
    rates = list(t["rate"].astype(float))
    rows = []
    for i, (e, r) in enumerate(zip(eff, rates, strict=True)):
        nxt = eff[i + 1] if i + 1 < len(eff) else None
        lo = max(e, start)
        hi = min(nxt - pd.Timedelta(days=1), end) if nxt is not None else end
        if lo <= hi:
            rows.append(
                {
                    "effective_from": e,
                    "applies_from": lo,
                    "applies_to": hi,
                    "rate_decimal": r,
                    "rate_pct": r * 100.0,
                }
            )
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ downside model


def model_artefact(pipe: Any, features: Sequence[str], c: float) -> dict[str, Any]:
    """A fitted scaler + logistic pipeline as plain numbers (portable, auditable)."""
    sc, lg = pipe.named_steps["scale"], pipe.named_steps["logit"]
    return {
        "features": list(features),
        "C": float(c),
        "scaler_mean": [float(x) for x in sc.mean_],
        "scaler_scale": [float(x) for x in sc.scale_],
        "coef_standardised": [float(x) for x in lg.coef_[0]],
        "intercept": float(lg.intercept_[0]),
        "classes": [float(x) for x in lg.classes_],
    }


def predict_from_artefact(art: Mapping[str, Any], X: np.ndarray) -> np.ndarray:
    """P(loss) from a stored artefact: logistic of the standardised linear score."""
    z = (np.asarray(X, float) - np.asarray(art["scaler_mean"])) / np.asarray(art["scaler_scale"])
    s = z @ np.asarray(art["coef_standardised"]) + float(art["intercept"])
    return 1.0 / (1.0 + np.exp(-s))


def coef_bootstrap(
    X: np.ndarray,
    y: np.ndarray,
    c: float,
    features: Sequence[str],
    *,
    block: int,
    reps: int,
    seed: int,
    level: float = 0.95,
) -> pd.DataFrame:
    """Standardised coefficients with stationary-bootstrap percentile intervals.

    Each draw resamples development rows in blocks (mean length ``block``) and
    refits the same pipeline (scaler inside) at the frozen C. A draw whose
    resample holds one class only is skipped and counted.
    """
    full = make_model(c).fit(X, y)
    point = full.named_steps["logit"].coef_[0]
    idx = stationary_indices(len(y), block, reps, np.random.default_rng(seed))
    draws = np.full((reps, X.shape[1]), np.nan)
    for i in range(reps):
        j = idx[i]
        if len(np.unique(y[j])) < 2:
            continue
        draws[i] = make_model(c).fit(X[j], y[j]).named_steps["logit"].coef_[0]
    ok = np.isfinite(draws).all(axis=1)
    rows = []
    for k, f in enumerate(features):
        lo, hi = percentile_ci(draws[ok, k], level)
        rows.append(
            {
                "feature": f,
                "coef": float(point[k]),
                "sign": "+" if point[k] > 0 else ("-" if point[k] < 0 else "0"),
                "ci_lo": lo,
                "ci_hi": hi,
                "share_draws_positive": float(np.mean(draws[ok, k] > 0)),
                "draws_used": int(ok.sum()),
            }
        )
    return pd.DataFrame(rows)


def fold_coefficients(
    X: np.ndarray,
    y: np.ndarray,
    c: float,
    features: Sequence[str],
    folds: Sequence[tuple[np.ndarray, np.ndarray]],
) -> pd.DataFrame:
    """Coefficients refitted on each CV training window, against the full-sample signs."""
    full = make_model(c).fit(X, y).named_steps["logit"].coef_[0]
    rows = []
    for i, (tr, _) in enumerate(folds, start=1):
        coef = make_model(c).fit(X[tr], y[tr]).named_steps["logit"].coef_[0]
        for k, f in enumerate(features):
            rows.append(
                {
                    "fold": i,
                    "n_train": int(tr.size),
                    "feature": f,
                    "coef": float(coef[k]),
                    "full_coef": float(full[k]),
                    "same_sign_as_full": bool(np.sign(coef[k]) == np.sign(full[k])),
                }
            )
    return pd.DataFrame(rows)


def calibration_with_ci(
    y: np.ndarray,
    p: np.ndarray,
    *,
    bins: int,
    block: int,
    reps: int,
    seed: int,
    level: float = 0.95,
) -> pd.DataFrame:
    """Equal-count calibration bins (same rank rule as the confirmatory table) with a
    stationary-bootstrap interval for each bin's observed loss rate."""
    y = np.asarray(y, float)
    p = np.asarray(p, float)
    order = np.argsort(p, kind="mergesort")
    label = np.empty(len(p), dtype=int)
    groups = [g for g in np.array_split(order, bins) if g.size]
    for b, g in enumerate(groups):
        label[g] = b
    nb = len(groups)
    idx = stationary_indices(len(y), block, reps, np.random.default_rng(seed))
    draws = np.full((reps, nb), np.nan)
    for i in range(reps):
        j = idx[i]
        cnt = np.bincount(label[j], minlength=nb).astype(float)
        hit = np.bincount(label[j], weights=y[j], minlength=nb)
        with np.errstate(invalid="ignore", divide="ignore"):
            draws[i] = np.where(cnt > 0, hit / cnt, np.nan)
    rows = []
    for b, g in enumerate(groups):
        lo, hi = percentile_ci(draws[:, b], level)
        rows.append(
            {
                "bin": b + 1,
                "n": int(g.size),
                "mean_pred": float(p[g].mean()),
                "obs_rate": float(y[g].mean()),
                "obs_ci_lo": lo,
                "obs_ci_hi": hi,
            }
        )
    return pd.DataFrame(rows)


# ------------------------------------------------------------------ shock-type out of sample


def shocktype_verdict(diff: float, lo: float, demand: float, supply: float) -> str:
    """Pre-stated rule for the out-of-sample H3 check [D-101]: the sign difference
    'holds' when demand - supply > 0 with the interval above 0 AND the two regime
    correlations have opposite signs (demand > 0 > supply); 'direction_only' when
    the difference is > 0 but either condition fails; 'does_not_hold' otherwise."""
    if not _finite(diff) or diff <= 0:
        return "does_not_hold"
    if _finite(lo) and lo > 0 and _finite(demand) and _finite(supply) and demand > 0 > supply:
        return "holds"
    return "direction_only"


SHOCKTYPE_CODES = {"does_not_hold": -1, "direction_only": 0, "holds": 1}
