"""Confirmatory experiment 2: the walk-forward hedge test (methodology.md §h.2) [D-063, D-064].

Portfolio: Nifty 500 TRI (primary) or Nifty 50 TRI, NAV 1. Hedge instrument:
Nifty 50 futures, proxied by the Nifty 50 price index (no basis, no carry).
All P&L is on native NSE sessions.

Strategies (h = short futures notional as a fraction of NAV):
  U  unhedged, h = 0.
  B  rolling-beta hedge: at each month-end m, beta = cov(R_port, R_fut) / var(R_fut)
     over the 252 sessions ending the session BEFORE m's last session; held
     through month m+1 from its first open.
  C  signal-conditioned: h = h_on x beta_m while the stress state is ON, else 0.
     Stress ON for session t if, at the last aligned date before t, the trailing
     20-session USD/INR log return >= its development P90, OR the primary shock
     trigger fired on any of the last 5 aligned sessions. Position changes at
     the NSE open of t (information through the previous evening) [D-015].
  S  static: constant h = s_bar = the development-sample mean of C's h, so C
     and S have the same average hedge notional on development (equal-notional
     fairness condition, checked by test).

Daily hedged return: R_port(t) - [h(t-1) x R_fut_overnight(t) + h(t) x R_fut_intraday(t)];
the cross term is ignored. Costs: futures are rolled at the first session of
every month (expiry approximation): the whole new short is a sell leg; other
changes trade only the difference. STT on sold notional by date + an assumed
non-STT cost per side (low/base/high). Confirmatory question: is
CVaR_5%(5-day, C) < CVaR_5%(5-day, S) on the holdout, net of base costs?
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd

from crn.decision.costs import SttSchedule, trade_costs
from crn.stats._base import Estimate, percentile_ci
from crn.stats.bootstrap import stationary_indices

STRATEGIES = ("U", "S", "B", "C")


def stress_state(
    aligned: pd.DataFrame,
    *,
    fx_window: int,
    fx_threshold: float,
    trigger_series: str,
    trigger_threshold: float,
    lookback: int,
) -> pd.Series:
    """Stress state on each aligned date d, using rows <= d only."""
    fx = aligned["r_usdinr"].rolling(fx_window, min_periods=fx_window).sum()
    trig = (aligned[trigger_series] >= trigger_threshold).astype(float)
    recent = trig.rolling(lookback, min_periods=1).max() > 0
    return ((fx >= fx_threshold) | recent).rename("stress")


def state_at_sessions(sessions: pd.DatetimeIndex, aligned_state: pd.Series) -> np.ndarray:
    """For each session date s: the state at the last aligned date strictly before s."""
    ad = aligned_state.index.to_numpy()
    pos = np.searchsorted(ad, sessions.to_numpy(), side="left") - 1
    vals = aligned_state.to_numpy(dtype=bool)
    out = np.zeros(len(sessions), dtype=bool)
    ok = pos >= 0
    out[ok] = vals[pos[ok]]
    return out


@dataclass(frozen=True)
class Legs:
    dates: pd.DatetimeIndex
    port: np.ndarray  # simple daily portfolio return (TRI)
    fut_cc: np.ndarray  # simple close-to-close futures-proxy return
    fut_on: np.ndarray  # simple overnight (close t-1 -> open t)
    fut_id: np.ndarray  # simple intraday (open t -> close t)
    id_ok: np.ndarray  # a valid open exists, so a position can change at the open


def legs(native: pd.DataFrame, portfolio: str, futures: str = "n50") -> Legs:
    """Daily legs on native sessions from the native NSE panel."""
    port = np.expm1(native[f"r_{portfolio}"].to_numpy(float) / 100.0)
    c = native[f"{futures}_pri"].to_numpy(float)
    o = native[f"{futures}_open"].to_numpy(float)
    ok = native[f"{futures}_open_valid"].to_numpy(bool) & np.isfinite(o)
    prev = np.r_[np.nan, c[:-1]]
    cc = c / prev - 1.0
    fid = np.where(ok, c / o - 1.0, 0.0)
    fon = np.where(ok, o / prev - 1.0, cc)
    return Legs(native.index, port, cc, fon, fid, ok)


def monthly_betas(lg: Legs, window: int = 252) -> pd.Series:
    """beta_m per calendar month m: estimated on the ``window`` sessions ending the
    session before m's last session; NaN without a full window."""
    months = lg.dates.to_period("M")
    out = {}
    for m in months.unique():
        last = int(np.flatnonzero(months == m)[-1])
        lo, hi = last - window, last  # rows lo..last-1
        if lo < 1:
            out[m] = np.nan
            continue
        x, y = lg.fut_cc[lo:hi], lg.port[lo:hi]
        k = np.isfinite(x) & np.isfinite(y)
        if k.sum() < window:
            out[m] = np.nan
            continue
        xc = x[k] - x[k].mean()
        out[m] = float(xc @ (y[k] - y[k].mean()) / (xc @ xc))
    return pd.Series(out)


def target_positions(
    lg: Legs, betas: pd.Series, state: np.ndarray, h_on: float, s_bar: float | None
) -> dict[str, np.ndarray]:
    """Target short-futures notional per session for every strategy."""
    months = lg.dates.to_period("M")
    prev_month = months - 1
    beta_t = betas.reindex(prev_month).to_numpy(float)  # beta decided at the previous month-end
    beta_t = np.nan_to_num(beta_t, nan=0.0)
    out = {
        "U": np.zeros(len(lg.dates)),
        "B": beta_t,
        "C": h_on * beta_t * state.astype(float),
    }
    out["S"] = np.full(len(lg.dates), float(s_bar) if s_bar is not None else np.nan)
    return out


@dataclass(frozen=True)
class SimResult:
    net: np.ndarray
    gross: np.ndarray
    cost: np.ndarray
    h: np.ndarray
    sold: np.ndarray
    bought: np.ndarray


def simulate(lg: Legs, target: np.ndarray, stt: SttSchedule, non_stt: float) -> SimResult:
    """Execute targets at the open (or keep yesterday's position when no valid open)."""
    n = len(lg.dates)
    h = np.empty(n)
    for t in range(n):
        h[t] = target[t] if (lg.id_ok[t] or t == 0) else h[t - 1]
    h_prev = np.r_[h[0], h[:-1]]
    gross = lg.port - (h_prev * lg.fut_on + h * lg.fut_id)
    months = lg.dates.to_period("M")
    roll = np.r_[True, months[1:] != months[:-1]]
    sold = np.where(roll, h, np.maximum(h - h_prev, 0.0))
    bought = np.where(roll, np.r_[0.0, h[:-1]], np.maximum(h_prev - h, 0.0))
    cost = trade_costs(lg.dates, sold, bought, stt, non_stt)
    return SimResult(gross - cost, gross, cost, h, sold, bought)


def _cvar_rows(daily: np.ndarray, alpha: float, horizon: int) -> np.ndarray:
    """Row-wise CVaR (positive %, mean of the worst ceil(alpha m) overlapping
    ``horizon``-session compounded returns); ``daily`` is reps x n simple returns."""
    lg = np.log1p(daily)
    cs = np.cumsum(np.pad(lg, ((0, 0), (1, 0))), axis=1)
    r = np.expm1(cs[:, horizon:] - cs[:, :-horizon])
    m = r.shape[1]
    k = max(1, math.ceil(alpha * m))
    worst = np.partition(r, k - 1, axis=1)[:, :k]
    return -100.0 * worst.mean(axis=1)


def metrics(
    sim: SimResult, mask: np.ndarray, alpha: float = 0.05, horizon: int = 5
) -> dict[str, float]:
    """Point metrics over the sessions in ``mask`` (in %, annualised with 252)."""
    net = sim.net[mask]
    if not np.all(np.isfinite(net)):
        raise ValueError("non-finite hedged return inside the evaluation window")
    n = net.size
    wealth = np.cumprod(1.0 + net)
    dd = 1.0 - wealth / np.maximum.accumulate(wealth)
    years = n / 252.0
    return {
        "n_sessions": float(n),
        "ann_return_pct": 100.0 * (float(wealth[-1]) ** (1.0 / years) - 1.0) if n else math.nan,
        "ann_vol_pct": 100.0 * float(np.std(net, ddof=1)) * math.sqrt(252.0),
        "cvar5_5d_pct": float(_cvar_rows(net[None, :], alpha, horizon)[0]),
        "max_drawdown_pct": 100.0 * float(dd.max()),
        "cost_drag_pct_pa": 100.0 * float(sim.cost[mask].mean()) * 252.0,
        "turnover_pa": float((sim.sold[mask] + sim.bought[mask]).sum()) / years,
        "avg_notional": float(sim.h[mask].mean()),
    }


def bootstrap_diffs(
    nets: Mapping[str, np.ndarray],
    pairs: tuple[tuple[str, str], ...] = (("C", "S"), ("C", "U"), ("B", "U")),
    *,
    block: int = 10,
    reps: int = 5000,
    seed: int = 0,
    level: float = 0.95,
    alpha: float = 0.05,
    horizon: int = 5,
    chunk: int = 500,
) -> dict[str, Estimate]:
    """Stationary-bootstrap intervals (sessions resampled jointly for all
    strategies) for differences in annualised vol and 5-day CVaR [D-066]."""
    n = len(next(iter(nets.values())))
    rng = np.random.default_rng(seed)
    draws: dict[str, list[np.ndarray]] = {}
    done = 0
    while done < reps:
        m = min(chunk, reps - done)
        idx = stationary_indices(n, block, m, rng)
        vol = {k: 100.0 * v[idx].std(axis=1, ddof=1) * math.sqrt(252.0) for k, v in nets.items()}
        cv = {k: _cvar_rows(v[idx], alpha, horizon) for k, v in nets.items()}
        for a, b in pairs:
            draws.setdefault(f"vol_{a}_minus_{b}", []).append(vol[a] - vol[b])
            draws.setdefault(f"cvar_{a}_minus_{b}", []).append(cv[a] - cv[b])
        done += m
    out: dict[str, Estimate] = {}
    for a, b in pairs:
        pv = 100.0 * (np.std(nets[a], ddof=1) - np.std(nets[b], ddof=1)) * math.sqrt(252.0)
        pc = float(
            _cvar_rows(nets[a][None, :], alpha, horizon)[0]
            - _cvar_rows(nets[b][None, :], alpha, horizon)[0]
        )
        for key, point in ((f"vol_{a}_minus_{b}", pv), (f"cvar_{a}_minus_{b}", pc)):
            lo, hi = percentile_ci(np.concatenate(draws[key]), level)
            out[key] = Estimate(
                float(point),
                lo,
                hi,
                n,
                "diff/stationary_bootstrap",
                {"block": block, "reps": reps, "seed": seed},
            )
    return out


def s_bar_from_dev(
    lg: Legs, betas: pd.Series, state: np.ndarray, h_on: float, dev_mask: np.ndarray
) -> float:
    """Equal-notional calibration: S's constant ratio = mean development notional of C."""
    tp = target_positions(lg, betas, state, h_on, s_bar=0.0)
    sim_h = np.empty(len(lg.dates))
    for t in range(len(lg.dates)):
        sim_h[t] = tp["C"][t] if (lg.id_ok[t] or t == 0) else sim_h[t - 1]
    return float(sim_h[dev_mask].mean())


def run_portfolio(
    native: pd.DataFrame,
    aligned_state: pd.Series,
    *,
    portfolio: str,
    params: Mapping[str, Any],
    s_bar: float,
    eval_mask: np.ndarray,
    stt: SttSchedule,
    reps: int,
    seed: int,
) -> dict[str, Any]:
    """All strategies, cost scenarios and bootstrap differences for one portfolio."""
    from crn.decision.costs import non_stt_rate

    lg = legs(native, portfolio)
    betas = monthly_betas(lg, int(params["beta_window"]))
    state = state_at_sessions(lg.dates, aligned_state)
    tp = target_positions(lg, betas, state, float(params["h_on"]), s_bar)
    alpha, hor = float(params["cvar_alpha"]), int(params["cvar_horizon_sessions"])
    out: dict[str, Any] = {
        "portfolio": portfolio,
        "s_bar": s_bar,
        "metrics": {},
        "stress_share": float(state[eval_mask].mean()),
    }
    nets_base: dict[str, np.ndarray] = {}
    for sc in ("low", "base", "high"):
        nst = non_stt_rate(params["costs"], sc)
        out["metrics"][sc] = {}
        for k in STRATEGIES:
            sim = simulate(lg, tp[k], stt, nst)
            out["metrics"][sc][k] = metrics(sim, eval_mask, alpha, hor)
            if sc == params["costs"].get("scenario", "base"):
                nets_base[k] = sim.net[eval_mask]
    diffs = bootstrap_diffs(
        nets_base,
        block=int(params["bootstrap_block_sessions"]),
        reps=reps,
        seed=seed,
        alpha=alpha,
        horizon=hor,
    )
    out["diffs"] = diffs
    base = out["metrics"][params["costs"].get("scenario", "base")]
    out["var_reduction_b_vs_u_pct"] = 100.0 * (
        1.0 - (base["B"]["ann_vol_pct"] / base["U"]["ann_vol_pct"]) ** 2
    )
    return out
