"""Describe how co-movement and factor slopes change after global controls."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
import pandas as pd

from crn.analysis.common import EQUITIES, FX_SIGN, Analysis, short
from crn.analysis.regimes import read_vix
from crn.config import StudyConfig
from crn.stats._base import Estimate, percentile_ci
from crn.stats.bootstrap import pw_block_length, stationary_indices
from crn.stats.corr import corr_ci
from crn.stats.partial import partial_corr
from crn.stats.regress import ols_hac

_FACTORS = ("brent_usd", "usdinr")
_USD = "usd_broad_change"
_VIX = {"vix_t": "vix_change_t", "vix_tm1": "vix_change_tm1"}
_NOTES = (
    "Descriptive. Raw and controlled models use common complete rows. Raw betas "
    "include both Brent-USD and USD/INR; controlled betas also include the H.10 "
    "broad-dollar return and the stated VIX return. VIX and the broad dollar use US clocks "
    f"[D-027, D-075]. {FX_SIGN}"
)


def control_estimates(
    frame: pd.DataFrame, vix: pd.Series, equity: str, cfg: StudyConfig
) -> dict[str, dict[str, dict[str, Estimate]]]:
    """Fit same-row and prior-session VIX variants on common complete dates."""
    bs = cfg.bootstrap
    y = f"r_{equity}"
    factors = [f"r_{name}" for name in _FACTORS]
    variants = {variant: [col, _USD] for variant, col in _VIX.items()}
    # VIX is already on the common-session grid. Lag before restricting to complete dates.
    joined = (
        frame[[y, *factors, "r_usd_broad"]]
        .rename(columns={"r_usd_broad": _USD})
        .assign(
            vix_change_t=vix,
            vix_change_tm1=vix.shift(1),
        )
        .dropna()
    )
    raw = ols_hac(joined[y], joined[factors])
    fits = {variant: ols_hac(joined[y], joined[[*factors, *z]]) for variant, z in variants.items()}
    raws = {
        name: corr_ci(joined[col], joined[y], level=bs.ci)
        for name, col in zip(_FACTORS, factors, strict=True)
    }

    block = (
        bs.block_length
        if isinstance(bs.block_length, int)
        else pw_block_length(*(joined[col].to_numpy(float) for col in joined.columns))
    )
    idx = stationary_indices(len(joined), block, bs.reps, np.random.default_rng(cfg.seed))
    bootstrap = {variant: np.full((bs.reps, len(factors)), math.nan) for variant in variants}
    for i, positions in enumerate(idx):
        draw = joined.iloc[positions].reset_index(drop=True)
        base = ols_hac(draw[y], draw[factors]).params
        for variant, z in variants.items():
            fitted = ols_hac(draw[y], draw[[*factors, *z]]).params
            bootstrap[variant][i] = [
                fitted[col] / base[col] if base[col] else math.nan for col in factors
            ]

    result: dict[str, dict[str, dict[str, Estimate]]] = {}
    for variant, z in variants.items():
        by_factor: dict[str, dict[str, Estimate]] = {}
        for k, (name, col) in enumerate(zip(_FACTORS, factors, strict=True)):
            numerator, denominator = fits[variant].params[col], raw.params[col]
            by_factor[name] = {
                "raw": raws[name],
                "partial": partial_corr(joined[col], joined[y], joined[z], bs.ci),
                "beta_raw": raw.beta(col, bs.ci),
                "beta_controlled": fits[variant].beta(col, bs.ci),
                "survival_ratio": Estimate(
                    numerator / denominator if denominator else math.nan,
                    *percentile_ci(bootstrap[variant][:, k], bs.ci),
                    raw.n,
                    "beta_ratio/joint_date_stationary_bootstrap",
                ),
            }
        result[variant] = by_factor
    return result


def run(ctx: Analysis) -> None:
    """Write control aggregates and their facts without exporting daily VIX values."""
    daily = ctx.frame("daily")
    vix = read_vix(ctx.local_dir)
    if not daily.index.isin(vix.index).all():
        raise ValueError("local VIX file must have a row for every aligned study session")

    source = "controls/controls.parquet"
    rows: list[dict[str, Any]] = []
    for equity in EQUITIES:
        estimates = control_estimates(daily, vix, equity, ctx.cfg)
        for variant, by_factor in estimates.items():
            for factor, measures in by_factor.items():
                pair = f"{factor}__{short(equity)}"
                row: dict[str, Any] = {
                    "pair": pair,
                    "variant": variant,
                    "controls": [_VIX[variant], _USD],
                    "n": measures["raw"].n,
                }
                for column, stem, kind, unit in (
                    ("raw", "corr", "correlation", "Pearson r"),
                    ("partial", "corr", "correlation", "partial r"),
                    ("beta_raw", "beta", "beta", "% per %"),
                    ("beta_controlled", "beta", "beta", "% per %"),
                    ("survival_ratio", "survival", "ratio", "controlled / raw"),
                ):
                    value = measures[column]
                    notes = f"{_NOTES} Controls: {_VIX[variant]} and {_USD}."
                    if column == "survival_ratio":
                        notes += " The signed ratio can be unstable when the raw beta is near zero."
                    row[column] = value.point
                    row[f"{column}_lo"] = value.ci_lo
                    row[f"{column}_hi"] = value.ci_hi
                    row[f"{column}_fact_id"] = ctx.fact(
                        f"controls.{stem}.daily.{pair}.{variant}_{column}",
                        value,
                        source=source,
                        notes=notes,
                        kind=kind,
                        unit=unit,
                    )
                rows.append(row)
    ctx.write(source, pd.DataFrame(rows))
