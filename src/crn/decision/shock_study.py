"""Confirmatory experiment 1: the shock study (methodology.md §h.1) [D-060, D-061, D-062].

Trigger day t: an aligned in-sample session whose one-day log return of the
trigger series is >= its development-sample quantile (primary: Brent-INR,
q = 0.95). Day t's Brent close is set after the NSE close, so the committee can
act no earlier than the NSE open of the next native session [D-015].

Outcome: simple % return of the PRICE index from open(t+1) to close(t+5),
counted on native NSE sessions (TRI has no open). Robustness: TRI close(t) ->
close(t+5). Loss event: outcome <= -2.0 % (secondary: <= the development 10th
percentile of the outcome). Baseline: every eligible non-trigger day.

Triggers whose outcome windows overlap (native start positions within
``episode_max_gap_sessions``) are chained into one episode. Intervals resample
EPISODES for trigger days and blocks of ``baseline_block_sessions`` consecutive
baseline days, independently, with the same draws for both indices so the
Nifty 500 - Nifty 50 difference is paired on identical dates [D-061].
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from crn.stats._base import Estimate, percentile_ci

INDICES = ("n500", "n50")


def native_outcomes(native: pd.DataFrame, index: str, horizon: int = 5) -> pd.DataFrame:
    """Per native session t: outcome open(t+1)->close(t+h) and the TRI robustness variant.

    Columns: pos, outcome (simple %, PRI), outcome_tri (simple %, TRI close(t)->close(t+h)),
    drip_pp (TRI minus PRI log return over close(t)->close(t+h), x100), end_date.
    """
    o = native[f"{index}_open"].to_numpy(float)
    c = native[f"{index}_pri"].to_numpy(float)
    tri = native[f"{index}_tri"].to_numpy(float)
    ok = native[f"{index}_open_valid"].to_numpy(bool)
    n, h = len(native), horizon
    out = np.full(n, np.nan)
    out_tri = np.full(n, np.nan)
    drip = np.full(n, np.nan)
    end = np.full(n, np.datetime64("NaT", "ns"), dtype="datetime64[ns]")
    if n > h:
        p = np.arange(n - h)
        valid = ok[p + 1] & np.isfinite(o[p + 1]) & np.isfinite(c[p + h])
        out[p] = np.where(valid, (c[p + h] / o[p + 1] - 1.0) * 100.0, np.nan)
        out_tri[p] = (tri[p + h] / tri[p] - 1.0) * 100.0
        drip[p] = 100.0 * (np.log(tri[p + h] / tri[p]) - np.log(c[p + h] / c[p]))
        end[p] = native.index.to_numpy()[p + h]
    return pd.DataFrame(
        {
            "pos": np.arange(n),
            "outcome": out,
            "outcome_tri": out_tri,
            "drip_pp": drip,
            "end_date": pd.to_datetime(end),
        },
        index=native.index,
    )


def eligible_days(
    aligned: pd.DataFrame,
    native: pd.DataFrame,
    eval_start: pd.Timestamp,
    eval_end: pd.Timestamp,
    *,
    horizon: int = 5,
    indices: Sequence[str] = INDICES,
    trigger_series: Sequence[str] = ("r_brent_inr", "r_brent_usd", "r_usdinr"),
) -> pd.DataFrame:
    """Aligned in-sample sessions in [eval_start, eval_end] whose outcome window
    ends on or before eval_end for EVERY index (identical dates for pairing) [D-073]."""
    a = aligned[(aligned.index >= eval_start) & (aligned.index <= eval_end)]
    if "in_sample" in a.columns:
        a = a[a["in_sample"].astype(bool)]
    frame = pd.DataFrame(index=a.index)
    frame[list(trigger_series)] = a[list(trigger_series)]
    keep = pd.Series(True, index=a.index)
    for idx in indices:
        no = native_outcomes(native, idx, horizon).reindex(a.index)
        frame["pos"] = no["pos"]
        frame[f"outcome_{idx}"] = no["outcome"]
        frame[f"outcome_tri_{idx}"] = no["outcome_tri"]
        frame[f"drip_{idx}"] = no["drip_pp"]
        keep &= no["outcome"].notna() & (no["end_date"] <= eval_end)
    frame = frame[keep & frame["pos"].notna()].copy()
    frame["pos"] = frame["pos"].astype(int)
    return frame


def cluster_episodes(positions: np.ndarray, max_gap: int) -> np.ndarray:
    """Chain sorted native positions into episodes: a new episode starts when the
    gap to the previous trigger exceeds ``max_gap`` sessions (windows no longer overlap)."""
    p = np.asarray(positions, dtype=int)
    if p.size == 0:
        return np.zeros(0, dtype=int)
    if np.any(np.diff(p) < 0):
        raise ValueError("positions must be sorted")
    return np.concatenate([[0], np.cumsum(np.diff(p) > max_gap)]).astype(int)


@dataclass(frozen=True)
class IndexEffect:
    index: str
    p_trig: float
    p_base: float
    rd_pp: Estimate
    rr: Estimate
    n_trig_days: int
    n_episodes: int
    n_base_days: int
    trig_losses: int
    base_losses: int
    mean_outcome_trig: float
    mean_outcome_base: float


@dataclass(frozen=True)
class ShockEffect:
    by_index: Mapping[str, IndexEffect]
    paired_rd_diff: Estimate  # rd(first index) - rd(second index), same draws
    episodes: pd.DataFrame
    trigger_dates: pd.DatetimeIndex


def _rate(losses: np.ndarray, days: np.ndarray, draw: np.ndarray) -> np.ndarray:
    num = losses[draw].sum(axis=1)
    den = days[draw].sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        return num / den


def shock_effect(
    elig: pd.DataFrame,
    trig: pd.Series,
    losses: Mapping[str, pd.Series],
    *,
    magnitude: pd.Series | None = None,
    max_gap: int = 4,
    base_block: int = 5,
    reps: int = 5000,
    seed: int = 0,
    level: float = 0.95,
) -> ShockEffect:
    """Risk difference (pp) and risk ratio of loss on trigger vs baseline days.

    ``elig`` must carry ``pos``; ``trig`` and each ``losses[idx]`` are boolean
    Series on ``elig.index``. ``magnitude`` (default: all zeros) is the trigger
    statistic used to describe episodes.
    """
    elig = elig.sort_values("pos")
    t_mask = trig.reindex(elig.index).fillna(False).astype(bool).to_numpy()
    pos = elig["pos"].to_numpy(int)
    mag = (
        magnitude.reindex(elig.index) if magnitude is not None else pd.Series(0.0, index=elig.index)
    ).to_numpy(float)
    ep = cluster_episodes(pos[t_mask], max_gap)
    n_ep = int(ep.max() + 1) if ep.size else 0
    nb = int((~t_mask).sum())
    blk = np.arange(nb) // max(base_block, 1)
    n_blk = int(blk.max() + 1) if nb else 0
    rng = np.random.default_rng(seed)
    ep_draw = rng.integers(0, max(n_ep, 1), size=(reps, max(n_ep, 1)))
    bl_draw = rng.integers(0, max(n_blk, 1), size=(reps, max(n_blk, 1)))
    a = (1.0 - level) / 2.0
    by: dict[str, IndexEffect] = {}
    rd_draws: dict[str, np.ndarray] = {}
    tdates = elig.index[t_mask]
    for idx, ls in losses.items():
        lv = ls.reindex(elig.index).fillna(False).astype(bool).to_numpy()
        lt, lb = lv[t_mask], lv[~t_mask]
        p_t = float(lt.mean()) if lt.size else float("nan")
        p_b = float(lb.mean()) if lb.size else float("nan")
        rd = 100.0 * (p_t - p_b)
        rr = p_t / p_b if p_b > 0 else float("nan")
        if n_ep and n_blk:
            e_days = np.bincount(ep, minlength=n_ep).astype(float)
            e_loss = np.bincount(ep, weights=lt.astype(float), minlength=n_ep)
            b_days = np.bincount(blk, minlength=n_blk).astype(float)
            b_loss = np.bincount(blk, weights=lb.astype(float), minlength=n_blk)
            pt_s, pb_s = _rate(e_loss, e_days, ep_draw), _rate(b_loss, b_days, bl_draw)
            rd_s = 100.0 * (pt_s - pb_s)
            with np.errstate(invalid="ignore", divide="ignore"):
                rr_s = np.where(pb_s > 0, pt_s / pb_s, np.nan)
            rd_lo, rd_hi = percentile_ci(rd_s, level)
            rr_lo, rr_hi = percentile_ci(rr_s, level)
        else:
            rd_s = np.full(reps, np.nan)
            rd_lo = rd_hi = rr_lo = rr_hi = float("nan")
        rd_draws[idx] = rd_s
        outc = (
            elig[f"outcome_{idx}"].to_numpy(float)
            if f"outcome_{idx}" in elig
            else np.full(len(elig), np.nan)
        )
        meth = "risk_difference/episode_cluster_bootstrap"
        by[idx] = IndexEffect(
            index=idx,
            p_trig=p_t,
            p_base=p_b,
            rd_pp=Estimate(
                rd,
                rd_lo,
                rd_hi,
                int(t_mask.sum()),
                meth,
                {"reps": reps, "seed": seed, "quantiles": (a, 1 - a)},
            ),
            rr=Estimate(
                rr, rr_lo, rr_hi, int(t_mask.sum()), "risk_ratio/episode_cluster_bootstrap"
            ),
            n_trig_days=int(t_mask.sum()),
            n_episodes=n_ep,
            n_base_days=nb,
            trig_losses=int(lt.sum()),
            base_losses=int(lb.sum()),
            mean_outcome_trig=float(np.nanmean(outc[t_mask])) if t_mask.any() else float("nan"),
            mean_outcome_base=float(np.nanmean(outc[~t_mask])) if (~t_mask).any() else float("nan"),
        )
    keys = list(losses)
    if len(keys) >= 2:
        d0 = by[keys[0]].rd_pp.point - by[keys[1]].rd_pp.point
        lo, hi = percentile_ci(rd_draws[keys[0]] - rd_draws[keys[1]], level)
        paired = Estimate(
            d0, lo, hi, int(t_mask.sum()), f"paired_rd_diff/{keys[0]}_minus_{keys[1]}"
        )
    else:
        paired = Estimate(float("nan"), float("nan"), float("nan"), 0, "paired_rd_diff/na")
    episodes = _episode_table(elig.index[t_mask], pos[t_mask], ep, mag[t_mask], losses, elig)
    return ShockEffect(by, paired, episodes, tdates)


def _episode_table(
    dates: pd.DatetimeIndex,
    pos: np.ndarray,
    ep: np.ndarray,
    mag: np.ndarray,
    losses: Mapping[str, pd.Series],
    elig: pd.DataFrame,
) -> pd.DataFrame:
    if ep.size == 0:
        return pd.DataFrame(columns=["episode", "start", "end", "n_days", "max_magnitude", "year"])
    rows = []
    for e in np.unique(ep):
        m = ep == e
        d = dates[m]
        row: dict[str, Any] = {
            "episode": int(e),
            "start": d.min(),
            "end": d.max(),
            "n_days": int(m.sum()),
            "max_magnitude": float(np.max(mag[m])),
            "max_magnitude_date": d[int(np.argmax(mag[m]))],
            "year": int(d.min().year),
        }
        for idx, ls in losses.items():
            row[f"losses_{idx}"] = int(ls.reindex(d).fillna(False).astype(bool).sum())
            row[f"mean_outcome_{idx}"] = (
                float(elig.loc[d, f"outcome_{idx}"].mean())
                if f"outcome_{idx}" in elig
                else float("nan")
            )
        rows.append(row)
    return pd.DataFrame(rows)


def rd_point(elig: pd.DataFrame, trig: pd.Series, loss: pd.Series) -> float:
    """Point risk difference (pp) only; NaN if either group is empty."""
    t = trig.reindex(elig.index).fillna(False).astype(bool)
    lv = loss.reindex(elig.index).fillna(False).astype(bool)
    if not t.any() or t.all():
        return float("nan")
    return 100.0 * (float(lv[t].mean()) - float(lv[~t].mean()))


def largest_episode_dates(effect: ShockEffect) -> pd.DatetimeIndex:
    """Trigger dates of the largest episode: most trigger days, then larger magnitude,
    then earlier."""
    ep = effect.episodes
    if ep.empty:
        return pd.DatetimeIndex([])
    top = ep.sort_values(["n_days", "max_magnitude", "start"], ascending=[False, False, True]).iloc[
        0
    ]
    d = effect.trigger_dates
    return d[(d >= top["start"]) & (d <= top["end"])]


def robustness_points(
    elig: pd.DataFrame,
    series: str,
    thresholds: Mapping[str, float],
    loss: pd.Series,
    effect: ShockEffect,
    main_q: str = "q95",
) -> dict[str, Any]:
    """Point RDs for the gate: other quantiles, excluding the largest episode,
    leaving one calendar year out."""
    out: dict[str, Any] = {}
    for qk, thr in thresholds.items():
        out[f"rd_{qk}"] = rd_point(elig, elig[series] >= thr, loss)
    trig = elig[series] >= thresholds[main_q]
    drop = largest_episode_dates(effect)
    keep = ~elig.index.isin(drop)
    out["rd_excl_largest"] = rd_point(elig[keep], trig[keep], loss[keep])
    loyo: dict[int, float] = {}
    for y in sorted(set(elig.index[trig.to_numpy()].year)):
        k = elig.index.year != y
        loyo[int(y)] = rd_point(elig[k], trig[k], loss[k])
    out["rd_loyo"] = loyo
    return out


def trigger_mask(
    elig: pd.DataFrame, spec: Mapping[str, Any], thr: Mapping[str, float], q: str
) -> pd.Series:
    """Boolean trigger series for one trigger spec at quantile key ``q`` (e.g. 'q95')."""
    s = spec["series"]
    if isinstance(s, str):
        return elig[s] >= thr[f"{s}_{q}"]
    m = pd.Series(True, index=elig.index)
    for name in s:
        m &= elig[name] >= thr[f"{name}_{q}"]
    return m


def power_summary(
    *,
    n_dev_days: int,
    n_dev_trig_days: int,
    n_dev_episodes: int,
    dev_years: float,
    holdout_years: float,
    p0: float,
    min_episodes: int,
    min_rd_pp: float,
) -> dict[str, float]:
    """Expected holdout counts under stationarity and the 80%-power MDE [D-062].

    Normal approximation for a difference in proportions with one-sided
    alpha = 0.025 (the gate's "CI lower bound > 0"), treating each episode as
    one independent observation and each 5-day baseline block as one.
    """
    from scipy import stats as sps

    days_per_year = n_dev_days / dev_years
    exp_days = days_per_year * holdout_years
    rate = n_dev_trig_days / n_dev_days if n_dev_days else float("nan")
    exp_trig = rate * exp_days
    size = n_dev_trig_days / n_dev_episodes if n_dev_episodes else float("nan")
    exp_ep = exp_trig / size if size else float("nan")
    n1 = exp_ep
    n0 = (exp_days - exp_trig) / 5.0
    z = float(sps.norm.ppf(0.975) + sps.norm.ppf(0.80))
    se = float(np.sqrt(p0 * (1 - p0) * (1.0 / n1 + 1.0 / n0)))
    mde = 100.0 * z * se
    # power to detect the gate's minimum effect
    p1 = p0 + min_rd_pp / 100.0
    se1 = float(np.sqrt(p1 * (1 - p1) / n1 + p0 * (1 - p0) / n0))
    power_gate = float(sps.norm.cdf((min_rd_pp / 100.0) / se1 - sps.norm.ppf(0.975)))
    p_enough = float(1.0 - sps.poisson.cdf(min_episodes - 1, exp_ep))
    return {
        "dev_days_per_year": days_per_year,
        "expected_holdout_days": exp_days,
        "dev_trigger_rate": rate,
        "expected_holdout_trigger_days": exp_trig,
        "dev_mean_episode_size": size,
        "expected_holdout_episodes": exp_ep,
        "p_at_least_min_episodes": p_enough,
        "baseline_loss_rate": p0,
        "mde_pp_80pct_power": mde,
        "power_at_min_rd": power_gate,
    }
