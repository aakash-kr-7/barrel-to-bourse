"""Confirmatory experiment 3: the downside-risk model (methodology.md §h.3) [D-065].

Target at aligned session t: 1{simple PRI return open(t+1) -> close(t+5) <= -2 %}
(Nifty 500 primary, Nifty 50 reported). Features, all known before the NSE open
of t+1 (Brent's day-t close and the day-t FX fixing are public by then):

  brent_usd_ret_{1,5,20}  trailing sums of r_brent_usd over 1/5/20 aligned sessions to t
  usdinr_ret_{1,5,20}     the same for r_usdinr (positive = rupee weakening)
  equity_rvol_20          std of the index's native daily TRI log returns, 20 sessions to t

VIX and dVIX are excluded from model inputs (owner decision D-027; model card),
and so is the VIX-based shock-type state. The broad-dollar index is excluded
because its point-in-time release cannot be reconstructed (model card).

Model: L2 logistic regression on standardised features (sklearn Pipeline;
the scaler is fitted inside each training fold). C is chosen from c_grid by
expanding-window time-series CV inside development with a gap of 5 sessions
between train and test (overlapping 5-session targets would leak otherwise),
scored by mean log loss; ties go to the smaller C. Baselines: climatology
(development base rate) and a vol-only logistic model chosen the same way.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

from crn.decision.shock_study import native_outcomes
from crn.stats._base import Estimate, percentile_ci
from crn.stats.bootstrap import stationary_indices

EPS = 1e-12


def build_features(aligned: pd.DataFrame, native: pd.DataFrame, index: str) -> pd.DataFrame:
    """Point-in-time features on aligned dates (each row uses data dated <= t)."""
    f = pd.DataFrame(index=aligned.index)
    for name, col in (("brent_usd", "r_brent_usd"), ("usdinr", "r_usdinr")):
        for w in (1, 5, 20):
            f[f"{name}_ret_{w}"] = aligned[col].rolling(w, min_periods=w).sum()
    rv = native[f"r_{index}_tri"].rolling(20, min_periods=20).std(ddof=1)
    f["equity_rvol_20"] = rv.reindex(aligned.index)
    return f


def build_target(
    native: pd.DataFrame,
    index: str,
    dates: pd.DatetimeIndex,
    loss_pct: float = -2.0,
    horizon: int = 5,
) -> pd.DataFrame:
    """Outcome and loss indicator for each date (NaN when the window is undefined)."""
    no = native_outcomes(native, index, horizon).reindex(dates)
    y = (no["outcome"] <= loss_pct).astype(float).where(no["outcome"].notna())
    return pd.DataFrame({"outcome": no["outcome"], "y": y, "end_date": no["end_date"]})


def model_frame(
    aligned: pd.DataFrame,
    native: pd.DataFrame,
    index: str,
    features: Sequence[str],
    start: pd.Timestamp,
    end: pd.Timestamp,
    loss_pct: float = -2.0,
) -> pd.DataFrame:
    """Rows in [start, end] (in-sample aligned dates) with complete features and a
    target window that ends on or before ``end`` [D-073]."""
    a = aligned[(aligned.index >= start) & (aligned.index <= end)]
    if "in_sample" in a.columns:
        a = a[a["in_sample"].astype(bool)]
    X = build_features(aligned, native, index).reindex(a.index)[list(features)]
    tgt = build_target(native, index, a.index, loss_pct)
    d = pd.concat([X, tgt], axis=1)
    d = d[d["y"].notna() & (d["end_date"] <= end)].dropna(subset=list(features))
    return d


def make_model(C: float) -> Pipeline:
    return Pipeline(
        [("scale", StandardScaler()), ("logit", LogisticRegression(C=C, max_iter=2000))]
    )


def log_loss(y: np.ndarray, p: np.ndarray) -> float:
    p = np.clip(p, EPS, 1 - EPS)
    return float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))


def brier(y: np.ndarray, p: np.ndarray) -> float:
    return float(np.mean((p - y) ** 2))


def ts_folds(
    n: int, n_splits: int, gap: int, min_train_fraction: float
) -> list[tuple[np.ndarray, np.ndarray]]:
    """Expanding-window folds: train = [0, s - gap), test = [s, e)."""
    first = int(math.floor(min_train_fraction * n))
    edges = np.linspace(first, n, n_splits + 1).astype(int)
    folds = []
    for s, e in zip(edges[:-1], edges[1:], strict=True):
        tr = np.arange(0, max(s - gap, 0))
        te = np.arange(s, e)
        if tr.size and te.size:
            folds.append((tr, te))
    return folds


@dataclass(frozen=True)
class CvResult:
    best_c: float
    scores: dict[float, float]
    oof_pred: np.ndarray  # out-of-fold predictions at best C (NaN outside test folds)


def select_c(
    X: np.ndarray,
    y: np.ndarray,
    grid: Sequence[float],
    *,
    n_splits: int,
    gap: int,
    min_train_fraction: float,
) -> CvResult:
    """Choose C by mean out-of-fold log loss (ties -> smaller C)."""
    folds = ts_folds(len(y), n_splits, gap, min_train_fraction)
    scores: dict[float, float] = {}
    oof: dict[float, np.ndarray] = {}
    for C in sorted(grid):
        pred = np.full(len(y), np.nan)
        losses = []
        for tr, te in folds:
            if len(np.unique(y[tr])) < 2:
                p = np.full(te.size, y[tr].mean())
            else:
                p = make_model(C).fit(X[tr], y[tr]).predict_proba(X[te])[:, 1]
            pred[te] = p
            losses.append(log_loss(y[te], p))
        scores[float(C)] = float(np.mean(losses))
        oof[float(C)] = pred
    best = min(scores, key=lambda c: (round(scores[c], 12), c))
    return CvResult(best, scores, oof[best])


def calibration_table(y: np.ndarray, p: np.ndarray, bins: int = 10) -> pd.DataFrame:
    """Equal-count bins of predicted probability (by rank): n, mean predicted, observed rate."""
    order = np.argsort(p, kind="mergesort")
    groups = np.array_split(order, bins)
    rows = []
    for i, g in enumerate(groups):
        if g.size == 0:
            continue
        rows.append(
            {
                "bin": i + 1,
                "n": int(g.size),
                "mean_pred": float(p[g].mean()),
                "obs_rate": float(y[g].mean()),
                "p_min": float(p[g].min()),
                "p_max": float(p[g].max()),
            }
        )
    return pd.DataFrame(rows)


def _auc(y: np.ndarray, p: np.ndarray) -> float:
    return float(roc_auc_score(y, p)) if 0 < y.sum() < y.size else float("nan")


def evaluate(
    y: np.ndarray,
    p_model: np.ndarray,
    p_vol: np.ndarray,
    p_clim: np.ndarray,
    *,
    block: int = 10,
    reps: int = 5000,
    seed: int = 0,
    level: float = 0.95,
    bins: int = 10,
) -> dict[str, Any]:
    """Holdout (or in-sample reference) metrics with stationary-bootstrap intervals [D-066]."""

    def stats(yy: np.ndarray, pm: np.ndarray, pv: np.ndarray, pc: np.ndarray) -> dict[str, float]:
        bm, bv, bc = brier(yy, pm), brier(yy, pv), brier(yy, pc)
        return {
            "brier": bm,
            "brier_vol": bv,
            "brier_clim": bc,
            "bss_vs_clim": 1.0 - bm / bc if bc > 0 else math.nan,
            "bss_vs_vol": 1.0 - bm / bv if bv > 0 else math.nan,
            "log_loss": log_loss(yy, pm),
            "auc": _auc(yy, pm),
        }

    point = stats(y, p_model, p_vol, p_clim)
    n = y.size
    idx = stationary_indices(n, block, reps, np.random.default_rng(seed))
    draws = {k: np.empty(reps) for k in point}
    for i in range(reps):
        j = idx[i]
        s = stats(y[j], p_model[j], p_vol[j], p_clim[j])
        for k in point:
            draws[k][i] = s[k]
    est = {}
    for k, v in point.items():
        lo, hi = percentile_ci(draws[k], level)
        est[k] = Estimate(
            float(v), lo, hi, n, f"{k}/stationary_bootstrap", {"block": block, "reps": reps}
        )
    return {
        "estimates": est,
        "calibration": calibration_table(y, p_model, bins),
        "n": n,
        "events": int(y.sum()),
        "base_rate": float(y.mean()),
    }
