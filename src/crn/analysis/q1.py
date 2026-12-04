"""Descriptive full-sample correlation matrices on aligned log returns."""

from __future__ import annotations

import math
from itertools import combinations
from typing import Any, Literal

import numpy as np
import pandas as pd
from scipy.stats import t

from crn.analysis.common import FX_SIGN, SERIES, Analysis, short
from crn.stats._base import Estimate
from crn.stats.corr import Method, corr_ci

_SOURCE = "q1/corr_long.parquet"
_NOTES = "Descriptive aligned log returns [D-003, D-004, D-005, D-052]."
_BOOT_NOTES = " Stationary percentile intervals [R-045, R-046]."
_ANNUAL_NOTES = " Low-power annual estimate [D-006]."


def _r_critical(n: int, level: float) -> float | None:
    # D-006: invert Pearson's two-sided t reference distribution at actual n.
    if n < 3:
        return None
    t_critical = float(t.ppf((1 + level) / 2, n - 2))
    return t_critical / math.hypot(t_critical, math.sqrt(n - 2))


def _cell(row: dict[str, Any], boot: Estimate | None, rank: Estimate) -> dict[str, Any]:
    cell = {
        **row,
        "boot_lo": boot.ci_lo if boot else None,
        "boot_hi": boot.ci_hi if boot else None,
        "spearman": rank.point,
        "spearman_lo": rank.ci_lo,
        "spearman_hi": rank.ci_hi,
    }
    return {
        key: None if isinstance(value, float) and not math.isfinite(value) else value
        for key, value in cell.items()
    }


def run(ctx: Analysis) -> None:
    """Write unordered pair estimates and symmetric matrices for all study frequencies."""
    cfg = ctx.cfg
    level = cfg.bootstrap.ci
    labels = [short(s) for s in SERIES]
    rows: list[dict[str, Any]] = []
    for frequency in cfg.frequencies:
        panel = ctx.frame(frequency)
        annual = frequency.startswith("annual_")
        r_crit = _r_critical(len(panel), level) if annual else None
        critical_id = None
        if r_crit is not None:
            critical_id = ctx.fact(
                f"q1.r_crit.{frequency}.all.pearson",
                r_crit,
                kind="statistic",
                unit="absolute Pearson r",
                n=len(panel),
                source=_SOURCE,
                notes=_ANNUAL_NOTES.strip(),
            )

        primary_cells: dict[tuple[str, str], dict[str, Any]] = {}
        methods: tuple[tuple[Method, Literal["fisher", "bootstrap"], str], ...] = (
            (("pearson", "fisher", "pearson"), ("spearman", "fisher", "spearman"))
            if annual
            else (
                ("pearson", "fisher", "pearson"),
                ("pearson", "bootstrap", "pearson_bootstrap"),
                ("spearman", "bootstrap", "spearman"),
            )
        )
        for x, y in combinations(SERIES, 2):
            short_x, short_y = short(x), short(y)
            estimates: dict[str, Estimate] = {}
            pair_rows: dict[str, dict[str, Any]] = {}
            for method, ci, suffix in methods:
                estimate = corr_ci(
                    panel[f"r_{x}"],
                    panel[f"r_{y}"],
                    method=method,
                    ci=ci,
                    level=level,
                    reps=cfg.bootstrap.reps,
                    seed=cfg.seed,
                )
                estimates[suffix] = estimate
                pair_crit = _r_critical(estimate.n, level) if annual else None
                significant = (
                    abs(estimate.point) > pair_crit
                    if pair_crit is not None and method == "pearson"
                    else estimate.excludes_zero
                )
                notes = _NOTES
                if annual:
                    notes += _ANNUAL_NOTES
                    if method == "spearman":
                        notes += " Fisher interval for rank correlation is approximate."
                if ci == "bootstrap":
                    notes += _BOOT_NOTES
                fact_id = ctx.fact(
                    f"q1.corr.{frequency}.{x}__{y}.{suffix}",
                    estimate,
                    source=_SOURCE,
                    notes=notes,
                    kind="correlation",
                    unit="Pearson r" if method == "pearson" else "Spearman rho",
                )
                row = {
                    "frequency": frequency,
                    "method": method,
                    "x": short_x,
                    "y": short_y,
                    "r": estimate.point,
                    "ci_lo": estimate.ci_lo,
                    "ci_hi": estimate.ci_hi,
                    "ci_method": ci,
                    "n": estimate.n,
                    "sig": significant,
                    "low_power": annual,
                    "r_crit": pair_crit,
                    "fact_id": fact_id,
                }
                rows.append(row)
                pair_rows[suffix] = row
            cell = _cell(
                pair_rows["pearson"], estimates.get("pearson_bootstrap"), estimates["spearman"]
            )
            cell["boot_fact_id"] = pair_rows.get("pearson_bootstrap", {}).get("fact_id")
            cell["spearman_fact_id"] = pair_rows["spearman"]["fact_id"]
            primary_cells[(short_x, short_y)] = cell
            primary_cells[(short_y, short_x)] = {**cell, "x": short_y, "y": short_x}
        for series, label in zip(SERIES, labels, strict=True):
            values = panel[f"r_{series}"].to_numpy(dtype=float)
            valid = values[np.isfinite(values)]
            identity = 1.0 if len(valid) > 2 and np.ptp(valid) > 0 else None
            primary_cells[(label, label)] = {
                "x": label,
                "y": label,
                "r": identity,
                "ci_lo": None,
                "ci_hi": None,
                "boot_lo": None,
                "boot_hi": None,
                "spearman": identity,
                "spearman_lo": None,
                "spearman_hi": None,
                "n": len(valid),
                "sig": False,
                "fact_id": None,
                "r_crit": r_crit,
                "low_power": annual,
            }
        ctx.json(
            f"q1/corr_matrix_{frequency}.json",
            {
                "frequency": frequency,
                "series": labels,
                "n_periods": len(panel),
                "low_power": annual,
                "r_crit": r_crit,
                "r_crit_fact_id": critical_id,
                "caveat": (
                    f"n = {len(panel)} years; |r| must exceed {r_crit:.2f} to be significant "
                    f"at {(1 - level):.0%}"
                    if r_crit is not None
                    else None
                ),
                "views": {"USD": {"crude": "brent_usd"}, "INR": {"crude": "brent_inr"}},
                "fx_sign": FX_SIGN,
                "matrix": [[primary_cells[(x, y)] for y in labels] for x in labels],
            },
        )
    ctx.write(_SOURCE, pd.DataFrame(rows))
