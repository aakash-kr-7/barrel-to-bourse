"""Describe the frozen market regimes and H3 and H6 comparisons."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from crn import paths
from crn.analysis.common import EQUITIES, FX_SIGN, PAIRS, Analysis, short
from crn.config import StudyConfig
from crn.stats import shocktype
from crn.stats._base import Estimate, percentile_ci
from crn.stats.bootstrap import pw_block_length, stationary_indices
from crn.stats.corr import pearson
from crn.stats.regimes import conditional_corr, forbes_rigobon, regime_difference, regime_frame
from crn.stats.regress import ols_hac

_CASE_YEARS = (2022, 2026)  # D-084. Calendar-year windows are independent of the anchors.
_ANCHOR_DATES = ("2022-02-24", "2026-03-11")  # D-084, R-042
_STATES = {"oil_trend": (1, -1), "fx_trend": (1, -1), "vol": (1, 0), "shock_type": (1, -1)}
_REGIME_NOTES = (
    f"Descriptive. Flags use returns through the prior aligned session [D-056, D-057]. {FX_SIGN}"
)
_H3_NOTES = (
    "Descriptive. Same-row VIX-based sign buckets proxy demand and supply/risk-off "
    "shocks using fixed development dead-bands. Measures use classified days "
    "[D-027, D-058, D-088, R-016]."
)
_H6_NOTES = (
    "Descriptive. Calendar-year crude slopes condition on the rupee return. "
    "Event dates provide historical context [D-053, D-084, R-042]."
)


def read_vix(local_dir: Path) -> pd.Series:
    """Read only the aligned VIX log return from the local licensed series [D-027]."""
    frame = pd.read_csv(
        local_dir / "dataset_daily_vix.csv", usecols=["date", "r_vix"], parse_dates=["date"]
    )
    vix = frame.set_index("date")["r_vix"]
    if not vix.index.is_unique or not vix.index.is_monotonic_increasing:
        raise ValueError("the local VIX dates must be unique and sorted")
    return vix


def build_flags(
    frame: pd.DataFrame, vix: pd.Series, cfg: StudyConfig
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Return public point-in-time flags and a separate, local-only VIX-derived frame."""
    shock = cfg.shock_type
    bands = shocktype.DeadBands(
        float(shock["calibrated"]["oil_deadband"]),
        float(shock["calibrated"]["vix_deadband"]),
        float(shock["deadband_quantile"]),
        0,  # Frozen thresholds are used as configuration, without refitting.
    )
    labels = shocktype.classify(frame[shock["oil_series"]], vix, bands)
    share = shocktype.demand_share(labels, int(shock["window"]), int(shock["min_classified"]))
    reg = cfg.regimes
    flags = regime_frame(
        frame,
        oil=shock["oil_series"],
        equity={"nifty50": "r_n50_tri", "nifty500": "r_n500_tri"}[reg.vol_index],
        oil_trend_window=reg.oil_trend_window,
        fx_trend_window=reg.fx_trend_window,
        vol_window=reg.vol_window,
        demand_share=share,
    )
    local = pd.concat([labels, share, flags.pop("demand_regime")], axis=1)
    return flags.rename(columns={"vol_high": "vol"}), local


def _adjusted(values: np.ndarray, high: np.ndarray) -> float:
    above, below = values[high], values[~high]
    if len(above) < 3 or len(below) < 2:
        return math.nan
    low_var = float(below[:, 0].var(ddof=1))
    if low_var <= 0:
        return math.nan
    return forbes_rigobon(
        pearson(above[:, 0], above[:, 1]), float(above[:, 0].var(ddof=1)), low_var
    )


def volatility_adjusted_corr(
    x: pd.Series, y: pd.Series, high: pd.Series, cfg: StudyConfig
) -> Estimate:
    """High-state sensitivity. Resample dates with labels and recompute both variances."""
    clean = pd.concat([x.rename("x"), y.rename("y"), high.rename("high")], axis=1).dropna()
    values = clean[["x", "y"]].to_numpy(float)
    flags = clean["high"].to_numpy(bool)
    n = int(flags.sum())
    point = _adjusted(values, flags)
    method = "forbes_rigobon/stationary_bootstrap"
    if not math.isfinite(point):
        return Estimate(point, math.nan, math.nan, n, method)
    bs = cfg.bootstrap
    block = (
        bs.block_length
        if isinstance(bs.block_length, int)
        else pw_block_length(values[:, 0] * values[:, 1], values[:, 0] ** 2)
    )
    idx = stationary_indices(len(clean), block, bs.reps, np.random.default_rng(cfg.seed))
    draws = np.fromiter((_adjusted(values[j], flags[j]) for j in idx), float, bs.reps)
    return Estimate(point, *percentile_ci(draws, bs.ci), n, method)


def yearly_crude_beta_contrast(
    frame: pd.DataFrame, equity: str, cfg: StudyConfig
) -> tuple[Estimate, Estimate, Estimate]:
    """HAC betas and |beta old| minus |beta current| with independent year resampling."""
    oil, fx, y = "r_brent_usd", "r_usdinr", f"r_{equity}"
    bs = cfg.bootstrap
    rng = np.random.default_rng(cfg.seed)
    yearly = [frame.loc[frame.index.year == year, [y, oil, fx]].dropna() for year in _CASE_YEARS]
    betas = [ols_hac(part[y], part[[oil, fx]]).beta(oil, bs.ci) for part in yearly]
    draws = []
    for part in yearly:
        block = (
            bs.block_length
            if isinstance(bs.block_length, int)
            else pw_block_length(*(part[col].to_numpy(float) for col in (y, oil, fx)))
        )
        indices = stationary_indices(len(part), block, bs.reps, rng)
        boot_beta = np.empty(bs.reps)
        for i, positions in enumerate(indices):
            draw = part.iloc[positions].reset_index(drop=True)
            boot_beta[i] = ols_hac(draw[y], draw[[oil, fx]]).params[oil]
        draws.append(np.abs(boot_beta))
    older, current = betas
    diff = Estimate(
        abs(older.point) - abs(current.point),
        *percentile_ci(draws[0] - draws[1], bs.ci),
        older.n + current.n,
        "abs_beta_diff/independent_year_stationary_bootstrap",
    )
    return older, current, diff


def _estimate(
    ctx: Analysis,
    row: dict[str, Any],
    column: str,
    fid: str,
    estimate: Estimate,
    *,
    source: str,
    notes: str,
    kind: str,
    unit: str,
) -> None:
    row[column] = estimate.point
    row[f"{column}_lo"] = estimate.ci_lo
    row[f"{column}_hi"] = estimate.ci_hi
    row[f"{column}_fact_id"] = ctx.fact(
        fid, estimate, source=source, notes=notes, kind=kind, unit=unit
    )


def _regime_tables(ctx: Analysis, frame: pd.DataFrame, flags: pd.DataFrame) -> None:
    bs = ctx.cfg.bootstrap
    stats_path, diff_path = "regimes/regime_stats.parquet", "regimes/diff_tests.parquet"
    rows: list[dict[str, Any]] = []
    differences: list[dict[str, Any]] = []
    for split, (a, b) in _STATES.items():
        groups = flags[split]
        a_mask = (groups == a).where(groups.notna())
        notes = _REGIME_NOTES
        if split == "shock_type":
            notes += " States use the prior trailing demand share [D-027, D-058, D-088, R-016]."
        for x, y in PAIRS:
            pair = f"{short(x)}__{short(y)}"
            xcol, ycol = f"r_{x}", f"r_{y}"
            data = frame[[xcol, ycol]].dropna()
            xx, yy = data[xcol], data[ycol]
            for state in (a, b):
                mask = groups.eq(state).reindex(data.index)
                rho = conditional_corr(xx, yy, mask, bs.ci)
                part = data.loc[mask]
                beta = (
                    ols_hac(part[ycol], part[[xcol]]).beta(xcol, bs.ci)
                    if len(part) > 3
                    else Estimate(math.nan, math.nan, math.nan, len(part), "ols/hac")
                )
                suffix = {1: "hi", -1: "lo", 0: "zero"}[state]
                row: dict[str, Any] = {"split": split, "pair": pair, "state": state, "n": rho.n}
                _estimate(
                    ctx,
                    row,
                    "rho",
                    f"regime.corr.{split}_{suffix}.{pair}.raw",
                    rho,
                    source=stats_path,
                    notes=notes,
                    kind="correlation",
                    unit="Pearson r",
                )
                _estimate(
                    ctx,
                    row,
                    "beta",
                    f"regime.beta.{split}_{suffix}.{pair}.hac",
                    beta,
                    source=stats_path,
                    notes=notes,
                    kind="beta",
                    unit="% per %",
                )
                row.update(
                    rho_fr=math.nan, rho_fr_lo=math.nan, rho_fr_hi=math.nan, rho_fr_fact_id=None
                )
                if split == "vol" and state == 1:
                    fr = volatility_adjusted_corr(xx, yy, a_mask, ctx.cfg)
                    _estimate(
                        ctx,
                        row,
                        "rho_fr",
                        f"regime.corr.{split}_{suffix}.{pair}.fr",
                        fr,
                        source=stats_path,
                        kind="correlation",
                        unit="Pearson r (Forbes–Rigobon)",
                        notes=notes
                        + " High-volatility sensitivity using both source variances [R-014].",
                    )
                rows.append(row)
            for engine_stat in ("corr", "beta"):
                label = "rho" if engine_stat == "corr" else "beta"
                diff = regime_difference(
                    xx,
                    yy,
                    a_mask,
                    stat=engine_stat,
                    reps=bs.reps,
                    seed=ctx.cfg.seed,
                    level=bs.ci,
                    block=bs.block_length if isinstance(bs.block_length, int) else None,
                )
                row = {
                    "split": split,
                    "pair": pair,
                    "stat": label,
                    "n": diff.diff.n,
                    "n_a": diff.diff.extras["n_a"],
                    "n_b": diff.diff.extras["n_b"],
                    "p": diff.p_two_sided,
                }
                _estimate(
                    ctx,
                    row,
                    "diff",
                    f"regime.diff.{split}.{pair}.{label}",
                    diff.diff,
                    source=diff_path,
                    notes=notes,
                    kind="statistic",
                    unit="difference",
                )
                row["p_fact_id"] = ctx.fact(
                    f"regime.diffp.{split}.{pair}.{label}",
                    diff.p_two_sided,
                    n=diff.diff.n,
                    source=diff_path,
                    notes=notes,
                    kind="pvalue",
                    unit="p-value",
                )
                differences.append(row)
    ctx.write(stats_path, pd.DataFrame(rows))
    ctx.write(diff_path, pd.DataFrame(differences))


def _hypothesis_tables(ctx: Analysis, frame: pd.DataFrame, labels: pd.Series) -> None:
    bs = ctx.cfg.bootstrap
    rows_h3: list[dict[str, Any]] = []
    rows_h6: list[dict[str, Any]] = []
    h3_path, h6_path = "regimes/h3.parquet", "regimes/h6.parquet"
    candidates = pd.read_csv(paths.EVENT_ANCHOR_LIST_CSV)
    anchors = candidates.loc[candidates["date"].isin(_ANCHOR_DATES)].set_index("date")
    if not anchors.index.is_unique or set(anchors.index) != set(_ANCHOR_DATES):
        raise ValueError("the event list must contain exactly one row per H6 anchor date")
    for equity in EQUITIES:
        x, y = frame["r_brent_usd"], frame[f"r_{equity}"]
        pair_id = f"brent_usd__{equity}"
        row: dict[str, Any] = {"pair": f"brent_usd__{short(equity)}"}
        for bucket in (shocktype.DEMAND, shocktype.SUPPLY):
            corr = conditional_corr(x, y, labels.eq(bucket), bs.ci)
            row[f"n_{bucket}"] = corr.n
            _estimate(
                ctx,
                row,
                f"rho_{bucket}",
                f"h3.corr.daily.{pair_id}.{bucket}",
                corr,
                source=h3_path,
                notes=_H3_NOTES,
                kind="correlation",
                unit="Pearson r",
            )
        mask = labels.map({shocktype.DEMAND: True, shocktype.SUPPLY: False})
        contrast = regime_difference(
            x,
            y,
            mask,
            reps=bs.reps,
            seed=ctx.cfg.seed,
            level=bs.ci,
            block=bs.block_length if isinstance(bs.block_length, int) else None,
        )
        _estimate(
            ctx,
            row,
            "diff",
            f"h3.corr_diff.daily.{pair_id}.demand_minus_supply",
            contrast.diff,
            source=h3_path,
            notes=_H3_NOTES,
            kind="statistic",
            unit="difference",
        )
        rows_h3.append(row)

        old, current, diff = yearly_crude_beta_contrast(frame, equity, ctx.cfg)
        row = {"y": short(equity)}
        for year, anchor_date, beta in zip(_CASE_YEARS, _ANCHOR_DATES, (old, current), strict=True):
            row[f"window_{year}_start"] = f"{year}-01-01"
            row[f"window_{year}_end"] = min(f"{year}-12-31", frame.index.max().date().isoformat())
            row[f"anchor_{year}_date"] = anchor_date
            row[f"anchor_{year}_title"] = str(anchors.at[anchor_date, "title"])
            row[f"anchor_{year}_url"] = str(anchors.at[anchor_date, "primary_url"])
            _estimate(
                ctx,
                row,
                f"beta_{year}",
                f"regime.h6.daily.{short(equity)}.beta_{year}",
                beta,
                source=h6_path,
                notes=_H6_NOTES,
                kind="beta",
                unit="% per %",
            )
        _estimate(
            ctx,
            row,
            "abs_diff",
            f"h6.abs_beta_diff.daily.{equity}.brent_usd_2022_minus_2026",
            diff,
            source=h6_path,
            notes=_H6_NOTES,
            kind="statistic",
            unit="% per %",
        )
        rows_h6.append(row)
    ctx.write(h3_path, pd.DataFrame(rows_h3))
    ctx.write(h6_path, pd.DataFrame(rows_h6))


def run(ctx: Analysis) -> None:
    """Write aligned flags and regime aggregates, keeping daily shock data local [D-088]."""
    frame = ctx.frame("daily")
    flags, local = build_flags(ctx.frame("daily", warmup=True), read_vix(ctx.local_dir), ctx.cfg)
    flags = flags.reindex(frame.index)
    local = local.reindex(frame.index)
    ctx.write("regimes/flags.parquet", flags.rename_axis("date").reset_index())
    paths.ensure_dir(ctx.local_dir)
    local_path = ctx.local_dir / "regime_shock_type.parquet"
    tmp = local_path.with_suffix(".parquet.tmp")
    local.rename_axis("date").reset_index().to_parquet(tmp, index=False)
    tmp.replace(local_path)
    _regime_tables(ctx, frame, flags.assign(shock_type=local["demand_regime"].map({1: 1, 0: -1})))
    _hypothesis_tables(ctx, frame, local["shock_type"])
