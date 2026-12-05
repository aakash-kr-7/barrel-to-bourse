"""Independent checks of the frozen protocol [D-104, D-109]."""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from scipy.stats import linregress

from crn import paths
from crn.config import StudyConfig, load_config, resolve_cutoff
from crn.guard import load_for_decision

LEVELS = (
    "brent_usd",
    "usdinr",
    "brent_inr",
    "n50_tri",
    "n500_tri",
    "n50_pri",
    "n500_pri",
    "usd_broad",
)
CORE = ("brent_usd", "usdinr", "n50_tri", "n500_tri")
EXCLUSIONS = (
    "special_session",
    "weekend",
    "nse_holiday",
    "fbil_not_published",
    "uk_holiday",
    "us_holiday",
    "source_gap",
    "after_latest",
)


@dataclass(frozen=True)
class ReplicationInputs:
    cfg: StudyConfig
    cutoff: pd.Timestamp
    aligned: pd.DataFrame
    native: pd.DataFrame
    predictions: pd.DataFrame


def load_inputs(final: Path, holdout: Path) -> ReplicationInputs:
    """Route each date-bearing input through the existing H2 guard."""
    cfg = load_config()
    cutoff = pd.Timestamp(resolve_cutoff(cfg))
    aligned = (
        load_for_decision(
            pd.read_csv(final / "dataset_daily.csv", parse_dates=["date"]),
            "holdout",
        )
        .set_index("date")
        .sort_index()
    )
    native = (
        load_for_decision(pd.read_parquet(final / "dataset_daily_native_nse.parquet"), "holdout")
        .set_index("date")
        .sort_index()
    )
    predictions = (
        load_for_decision(pd.read_parquet(holdout / "local" / "downside_path.parquet"), "holdout")
        .set_index("date")
        .sort_index()
    )
    return ReplicationInputs(cfg, cutoff, aligned.loc[:cutoff], native.loc[:cutoff], predictions)


def _threshold(cfg: StudyConfig, series: str) -> float:
    percentile = str(float(cfg.shock_study["quantile"]) * 100).removesuffix(".0").replace(".", "")
    return float(cfg.shock_study["calibrated"]["thresholds"][f"{series}_q{percentile}"])


def shock_days(inputs: ReplicationInputs) -> pd.DataFrame:
    """Build eligible outcomes by indexing forward on the native NSE calendar."""
    cfg = inputs.cfg
    native = inputs.native
    spec = cfg.shock_study
    horizon = int(spec["horizon_sessions"])
    native_dates = native.index
    outcome_date = pd.Series(native_dates, index=native_dates).shift(-horizon)
    outcomes = pd.DataFrame(index=native_dates)
    for index in spec["indices"]:
        valid = native[f"{index}_open_valid"].shift(-1, fill_value=False)
        first_open = native[f"{index}_open"].shift(-1).where(valid)
        outcomes[index] = 100 * (native[f"{index}_pri"].shift(-horizon) / first_open - 1)
    shared = inputs.aligned.loc[pd.Timestamp(cfg.split.holdout_start) : inputs.cutoff]
    shared = shared.loc[shared["in_sample"]]
    eligible = outcomes.dropna().index.intersection(shared.index)
    eligible = eligible[outcome_date.loc[eligible] <= inputs.cutoff]
    series = str(spec["triggers"]["primary"]["series"])
    target = outcomes.loc[eligible, str(spec["primary_index"])]
    return pd.DataFrame(
        {
            "native_position": native_dates.get_indexer(eligible),
            "trigger": shared.loc[eligible, series].ge(_threshold(cfg, series)),
            "loss": target.le(float(spec["loss_threshold_pct"])),
        },
        index=eligible,
    )


def episode_count(positions: pd.Series, cfg: StudyConfig) -> int:
    """Count connected components of the native-session outcome intervals."""
    gaps = positions.sort_values().diff()
    return int((gaps.isna() | gaps.gt(int(cfg.shock_study["episode_max_gap_sessions"]))).sum())


def hedge_points(inputs: ReplicationInputs) -> dict[str, float]:
    """Reprice C and S from levels, native opens, and the configured cost schedule."""
    cfg, native, aligned = inputs.cfg, inputs.native, inputs.aligned
    spec = cfg.hedge
    portfolio = str(spec["primary_portfolio"])
    proxy = str(spec["futures_proxy"])
    prefix = proxy.removesuffix("_pri")
    close, opening = native[proxy], native[f"{prefix}_open"]
    previous_close = close.shift()
    valid_open = native[f"{prefix}_open_valid"] & opening.notna()
    overnight = (opening / previous_close - 1).where(valid_open, close / previous_close - 1)
    intraday = (close / opening - 1).where(valid_open, 0.0)
    portfolio_return = native[portfolio] / native[portfolio].shift() - 1
    proxy_return = close / previous_close - 1
    months = native.index.to_period("M")
    window = int(spec["beta_window"])
    last_by_month = pd.Series(np.arange(len(native)), index=months).groupby(level=0).last()
    betas = {}
    for month, position in last_by_month.items():
        if position > window:
            rows = slice(position - window, position)
            betas[month + 1] = float(
                linregress(proxy_return.iloc[rows], portfolio_return.iloc[rows]).slope
            )
    current_beta = np.array([betas.get(month, 0.0) for month in months])

    stress_spec = spec["stress"]
    shock_series = str(cfg.shock_study["triggers"]["primary"]["series"])
    fx = aligned["r_usdinr"].rolling(int(stress_spec["fx_window"])).sum()
    oil = aligned[shock_series].ge(_threshold(cfg, shock_series))
    recent_shock = oil.rolling(int(stress_spec["trigger_lookback_sessions"]), min_periods=1).max()
    stress = fx.ge(float(spec["calibrated"]["fx20_threshold"])) | recent_shock.gt(0)
    last_aligned = stress.index.searchsorted(native.index, side="left") - 1
    stress_at_open = stress.to_numpy()[last_aligned] & (last_aligned >= 0)

    target = pd.Series(float(spec["h_on"]) * current_beta * stress_at_open, index=native.index)
    # A missed opening print retains the last executed hedge, not an imputed market level.
    execution_date = native.index[
        np.maximum.accumulate(np.where(valid_open, np.arange(len(native)), 0))
    ]
    conditional = pd.Series(target.loc[execution_date].to_numpy(), index=native.index)
    static = pd.Series(float(spec["calibrated"]["s_bar"][portfolio]), index=native.index)
    development = native["in_sample"] & (native.index <= pd.Timestamp(cfg.split.dev_end))
    holdout = native["in_sample"] & (native.index >= pd.Timestamp(cfg.split.holdout_start))

    costs = spec["costs"]
    stt = pd.read_csv(paths.ROOT / costs["stt_schedule"], parse_dates=["effective_from"])
    rates = stt.loc[stt["instrument"].eq("index_future") & stt["leg"].eq("sell")]
    rates = rates.sort_values("effective_from")
    rate_index = rates["effective_from"].searchsorted(native.index, side="right") - 1
    rate = np.where(rate_index >= 0, rates["rate"].to_numpy()[np.maximum(rate_index, 0)], np.nan)
    non_stt = float(costs["non_stt_bps_per_side"][costs["scenario"]]) / 10_000
    rolls = np.r_[True, months[1:] != months[:-1]]
    horizon = int(spec["cvar_horizon_sessions"])
    alpha = float(spec["cvar_alpha"])
    points = {"development_notional": float(conditional.loc[development].mean())}
    for strategy, position in (("C", conditional), ("S", static)):
        previous = position.shift()
        trade = position - previous
        sold = trade.clip(lower=0).where(~rolls, position)
        bought = (-trade).clip(lower=0).where(~rolls, previous.fillna(0))
        net = portfolio_return - previous * overnight - position * intraday
        net = net - sold * rate - (sold + bought) * non_stt
        held = net.loc[holdout].to_numpy(dtype=float)
        if not np.isfinite(held).all():
            raise ValueError(f"non-finite {strategy} return in the evaluation window")
        windows = np.lib.stride_tricks.sliding_window_view(1 + held, horizon)
        compounded = windows.prod(axis=1) - 1
        tail = np.sort(compounded)[: math.ceil(alpha * len(compounded))]
        points[strategy] = float(-100 * tail.mean())
    return points


def brier_scores(rows: pd.DataFrame) -> dict[str, float]:
    """Score every predictor against exactly the same saved binary targets."""
    target = rows["loss"].to_numpy()
    labels = {"brier": "p_model", "brier_vol": "p_vol_only", "brier_clim": "p_climatology"}
    predictions = rows[list(labels.values())].to_numpy(dtype=float)
    if not np.isin(target, [0, 1]).all() or not np.isfinite(predictions).all():
        raise ValueError("each target row must have a binary label and all three probabilities")
    scores = {
        score: float(np.square(rows[column].to_numpy() - target).mean())
        for score, column in labels.items()
    }
    for baseline in ("clim", "vol"):
        scores[f"bss_vs_{baseline}"] = 1 - scores["brier"] / scores[f"brier_{baseline}"]
    return scores


def calendar_totals(union: pd.DataFrame, cfg: StudyConfig, cutoff: dt.date) -> pd.DataFrame:
    """Count each year and the whole union from the observation flags and absence codes."""
    aligned = union[[f"{series}_present" for series in CORE]].all(axis=1)
    dates = union["date"]
    status = union["exclusion_reason"].astype("string").str.lower()
    indicators = pd.DataFrame(
        {
            "union_rows": 1,
            "aligned_rows": aligned,
            "aligned_in_sample": aligned
            & dates.between(pd.Timestamp(cfg.sample.analysis_start), pd.Timestamp(cutoff)),
            "excluded_rows": ~aligned,
        },
        index=union.index,
    )
    for reason in EXCLUSIONS:
        indicators[f"excluded_{reason}"] = (~aligned & status.eq(reason)).fillna(False).astype(int)
    counts = indicators.astype(int).groupby(dates.dt.year.astype(str)).sum()
    counts.loc["total"] = counts.sum()
    reasons = [f"excluded_{reason}" for reason in EXCLUSIONS]
    counts["reconciles"] = counts["aligned_rows"].add(counts["excluded_rows"]).eq(
        counts["union_rows"]
    ) & counts[reasons].sum(axis=1).eq(counts["excluded_rows"])
    return counts.rename_axis("year")


def brent_identity_error(aligned: pd.DataFrame) -> float:
    """Maximum stored log-return identity residual, excluding the first level-only row."""
    delta = aligned["r_brent_inr"] - (aligned["r_brent_usd"] + aligned["r_usdinr"])
    return float(delta.abs().max())


def period_end_returns(
    aligned: pd.DataFrame, frequency: Literal["weekly", "monthly"], cfg: StudyConfig
) -> pd.DataFrame:
    """Rebuild last-shared-session levels and log changes, without using period tables."""
    dates = pd.DatetimeIndex(aligned.index)
    labels = dates.strftime("%G-W%V" if frequency == "weekly" else "%Y-%m").rename("period")
    last = aligned.groupby(labels).tail(1).copy()
    anchor = pd.Series(last.index, index=last.index)
    nav = last[list(LEVELS)]
    returns = cfg.returns.scale * np.log(nav / nav.shift())
    returns.columns = [f"r_{name}" for name in LEVELS]
    returns.insert(0, "base_date", anchor.shift())
    returns.insert(0, "period_end_date", anchor)
    returns.index = labels[dates.get_indexer(last.index)]
    return returns
