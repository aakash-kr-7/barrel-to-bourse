"""Descriptive lead-lag scans and time-zone regressions on aligned returns."""

from __future__ import annotations

from itertools import product
from typing import Any

import numpy as np
import pandas as pd

from crn.analysis.common import EQUITIES, FACTORS, Analysis, short
from crn.stats._base import Estimate
from crn.stats.corr import fisher_ci
from crn.stats.leadlag import leadlag_band
from crn.stats.regress import ols_hac

_LEADLAG = "q3/leadlag.parquet"
_TZ = "q3/tz_split.parquet"
_LEADLAG_NOTES = (
    "Descriptive aligned returns with k > 0 when the factor leads [D-013, D-054, D-086, R-049]."
)
_SPLIT_NOTES = (
    "Descriptive adjacent aligned dates and valid PRI opens, Newey-West HAC "
    "[D-012, D-042, D-053, R-048]."
)
_FBIL_NOTES = (
    "Descriptive close-to-close TRI on t versus FX on t+1 within the FBIL era "
    "[D-012, D-028, D-053, R-008, R-048]."
)


def _curve_rows(
    ctx: Analysis, panel: pd.DataFrame, freq: str, max_lag: int, x: str, y: str, variant: str
) -> list[dict[str, Any]]:
    x_column = f"r_{x}"
    is_intraday = variant == "open_to_close"
    y_column = f"r_{short(y)}_intraday" if is_intraday else f"r_{y}"
    # D-086: the engine drops missing rows before shifting. Refuse a compressed calendar.
    for column in (x_column, y_column):
        if not np.isfinite(panel[column].to_numpy(dtype=float)).all():
            raise ValueError(f"{freq} lead-lag inputs must be gap-free: {column}")

    cfg = ctx.cfg
    curve = leadlag_band(
        panel[x_column],
        panel[y_column],
        max_lag=max_lag,
        level=cfg.bootstrap.ci,
        reps=cfg.bootstrap.reps,
        seed=cfg.seed,
    )
    significant = curve.significant
    pair = f"{x}__{y}"
    prefix = "intraday_" if is_intraday else ""
    band_id = ctx.fact(
        f"q3.leadlag_band.{freq}.{pair}.{prefix}max_stat",
        curve.max_band,
        source=_LEADLAG,
        notes=_LEADLAG_NOTES,
        unit="absolute Pearson r",
        n=curve.n,
        method="independent_stationary_bootstrap/max_statistic_null",
    )
    if freq == "daily" and not is_intraday and y == "n500_tri" and x in ("brent_usd", "usdinr"):
        h4_lags = curve.rho.loc[2:20].abs()
        ctx.fact(
            f"q3.leadlag_maxabs.daily.{pair}.lags_2_20",
            float(h4_lags.max()),
            source=_LEADLAG,
            notes=_LEADLAG_NOTES,
            unit="absolute Pearson r",
            n=curve.n - int(h4_lags.idxmax()),
        )

    rows = []
    for k in range(-max_lag, max_lag + 1):
        rho = float(curve.rho.loc[k])
        n = curve.n - abs(k)
        lo, hi = fisher_ci(rho, n, level=cfg.bootstrap.ci)
        fact_id = None
        if abs(k) <= 1:
            suffix = f"lag{'m' if k < 0 else ''}{abs(k)}"
            fact_id = ctx.fact(
                f"q3.leadlag.{freq}.{pair}.{prefix}{suffix}",
                Estimate(rho, lo, hi, n, "pearson/fisher_z"),
                source=_LEADLAG,
                notes=_LEADLAG_NOTES + " Fisher interval for the observed r.",
                kind="correlation",
                unit="Pearson r",
            )
        rows.append(
            {
                "x": x,
                "y": short(y),
                "freq": freq,
                "y_return": variant,
                "k": k,
                "rho": rho,
                "ci_lo": lo,
                "ci_hi": hi,
                "band_pointwise_lo": float(curve.pointwise_lo.loc[k]),
                "band_pointwise_hi": float(curve.pointwise_hi.loc[k]),
                "band_maxstat": curve.max_band,
                "n": n,
                "significant": bool(significant.loc[k]),
                "fact_id": fact_id,
                "band_fact_id": band_id,
            }
        )
    return rows


def _tz_row(
    ctx: Analysis,
    predictor: pd.Series,
    outcome: pd.Series,
    *,
    x: str,
    y: str,
    component: str,
    reverse: bool = False,
) -> dict[str, Any]:
    result = ols_hac(outcome, predictor.rename("factor").to_frame())
    estimate = result.beta("factor", level=ctx.cfg.bootstrap.ci)
    pair, y_short = f"{x}__{y}", short(y)
    if reverse:
        test, fid, notes = "fx_lag_minus1", f"q3.fx_lagm1.daily.{pair}.beta", _FBIL_NOTES
        timing = f"{y_short} close-to-close on t vs FBIL USD/INR on the next aligned date"
    else:
        test, fid, notes = "tz_split", f"q3.tz_split.daily.{pair}.{component}", _SPLIT_NOTES
        timing = f"{x} on day t vs {y_short} {component} return on the next aligned date"
    beta_id = ctx.fact(fid, estimate, source=_TZ, notes=notes, kind="beta", unit="% per %")
    se = result.se["factor"]
    se_id = ctx.fact(f"{fid}_se", se, source=_TZ, notes=notes, unit="% per %", n=result.n)
    r2_id = ctx.fact(f"{fid}_r2", result.r2, source=_TZ, notes=notes, unit="R squared", n=result.n)
    return {
        "test": test,
        "x": x,
        "y": y_short,
        "component": component,
        "timing": timing,
        "beta": estimate.point,
        "se": se,
        "lo": estimate.ci_lo,
        "hi": estimate.ci_hi,
        "n": result.n,
        "r2": result.r2,
        "fact_id": beta_id,
        "se_fact_id": se_id,
        "r2_fact_id": r2_id,
    }


def run(ctx: Analysis) -> None:
    """Write lead-lag profiles, the PRI split and the reverse FBIL regression."""
    daily = ctx.frame()
    weekly = ctx.frame("weekly")
    leadlag_rows = []
    for freq, panel, max_lag in (("daily", daily, ctx.cfg.leadlag.max_lag), ("weekly", weekly, 8)):
        variants = ("close_to_close", "open_to_close") if freq == "daily" else ("close_to_close",)
        for x, y, variant in product(FACTORS, EQUITIES, variants):
            leadlag_rows.extend(_curve_rows(ctx, panel, freq, max_lag, x, y, variant))
    ctx.write(_LEADLAG, pd.DataFrame(leadlag_rows))

    rows = []
    fbil = daily["usdinr_administrator"].eq("FBIL")
    # D-028: only returns with both fixing levels administered by FBIL qualify.
    next_fx = daily["r_usdinr"].where(fbil & fbil.shift(fill_value=False)).shift(-1)
    for y in EQUITIES:
        open_valid = daily[f"{short(y)}_open_valid"].eq(True)
        for component, x in product(("overnight", "intraday"), ("brent_usd", "usdinr")):
            # Shift on the original grid, then let HAC drop missing outcomes [D-042].
            outcome = daily[f"r_{short(y)}_{component}"].where(open_valid).shift(-1)
            rows.append(_tz_row(ctx, daily[f"r_{x}"], outcome, x=x, y=y, component=component))
        rows.append(
            _tz_row(
                ctx,
                daily[f"r_{y}"],
                next_fx,
                x="usdinr",
                y=y,
                component="close_to_close",
                reverse=True,
            )
        )
    ctx.write(_TZ, pd.DataFrame(rows))
