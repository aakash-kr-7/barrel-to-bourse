"""Paired Nifty 500 minus Nifty 50 exposures and dated factsheet context."""

from __future__ import annotations

import re
from typing import Any

import pandas as pd
import pdfplumber

from crn import paths
from crn.analysis.common import EQUITIES, FACTORS, FX_SIGN, Analysis, short
from crn.ingest.manifest import check_immutable, read_manifest
from crn.stats.corr import corr_ci
from crn.stats.regress import RegResult, ols_hac, rolling_betas
from crn.stats.spread import spread_regression

_TWO_FACTORS = ["r_brent_usd", "r_usdinr"]
_SPREAD = "spread"
_BETAS = "q4/betas.parquet"
_DIFF = "q4/spread_diff_boot.parquet"
_CORR = "q4/spread_corr.parquet"
_REGIMES = "q4/regime_betas.parquet"
_SECTOR_TABLE = "q4/sector_weights.parquet"
_BETA_NOTES = f"Descriptive paired TRI exposures [D-005, D-053, D-077]. {FX_SIGN}"
_SECTORS = (
    "Financial Services",
    "Oil, Gas & Consumable Fuels",
    "Information Technology",
    "Capital Goods",
    "Healthcare",
    "Automobile and Auto Components",
    "Chemicals",
)
_FACTSHEET_AS_OF = "2026-11-30"
# These are the eight values previously transcribed in R-012. The other values come from the PDFs.
_LEDGER_WEIGHTS = {"n50": (39.18, 9.15, 7.91, 1.22), "n500": (32.23, 6.78, 6.49, 6.61)}


def _sector_weights_from_text(text: str) -> dict[str, float]:
    header, start, after_header = text.partition("Sector Weight(%)")
    table, end, _ = after_header.partition("## Based on Price Return Index.")
    if not (start and end and "November 30, 2026" in header):
        raise ValueError(f"expected the sector table from the {_FACTSHEET_AS_OF} NSE factsheet")
    weights = {}
    for sector in _SECTORS:
        matches = re.findall(rf"^{re.escape(sector)}\s+([0-9]+\.[0-9]{{2}})\b", table, re.M)
        if len(matches) > 1:
            raise ValueError(f"duplicate factsheet weight for {sector}")
        if matches:
            weights[sector] = float(matches[0])
    return weights


def _write_sector_weights(ctx: Analysis) -> None:
    manifest = read_manifest(paths.RAW_MANIFEST_CSV)
    rows = []
    for y, ledger_weights in _LEDGER_WEIGHTS.items():
        matches = [
            row
            for row in manifest
            if row["series_id"] == f"{y}_factsheet" and row["last_date"] == _FACTSHEET_AS_OF
        ]
        if len(matches) != 1:
            raise ValueError(f"expected one hashed {y} factsheet dated {_FACTSHEET_AS_OF}")
        source = matches[0]
        check_immutable(paths.RAW_DIR, matches)
        # The Nifty 50 PDF has duplicate glyphs in its masthead.
        with pdfplumber.open(paths.RAW_DIR / source["source_file"]) as pdf:
            weights = _sector_weights_from_text(pdf.pages[0].dedupe_chars().extract_text())
        if tuple(weights.get(sector) for sector in _SECTORS[:4]) != ledger_weights:
            raise ValueError(f"{y} factsheet sector weights disagree with R-012")
        for sector in _SECTORS:
            pct = weights.get(sector)
            fact_id = None
            value = None
            if pct is not None:
                slug = re.sub(r"[^a-z0-9]+", "_", sector.lower()).strip("_")
                value = pct / 100
                fact_id = ctx.fact(
                    f"context.sector_weight.{y}.{slug}.pct",
                    value,
                    source=_SECTOR_TABLE,
                    notes=f"Context only. NSE Indices factsheet dated {_FACTSHEET_AS_OF} [R-012].",
                    kind="probability",
                    unit="share of index weight",
                    method="NSE factsheet",
                )
            elif (y, sector) != ("n50", "Chemicals"):
                raise ValueError(f"expected a published {sector} weight in the {y} factsheet")
            rows.append(
                {
                    "sector": sector,
                    "y": y,
                    "value": value,
                    "fact_id": fact_id,
                    "status": "published" if pct is not None else "not_listed_in_factsheet",
                    "as_of": _FACTSHEET_AS_OF,
                    "source": source["url"],
                    "source_file": source["source_file"],
                    "source_sha256": source["sha256"],
                }
            )
    ctx.write(_SECTOR_TABLE, pd.DataFrame(rows))


def _paired(frame: pd.DataFrame) -> pd.DataFrame:
    data = frame[[*(f"r_{y}" for y in EQUITIES), *_TWO_FACTORS]].dropna().copy()
    data[_SPREAD] = data["r_n500_tri"] - data["r_n50_tri"]
    return data


def _beta_rows(
    ctx: Analysis,
    freq: str,
    y: str,
    fit: RegResult,
    *,
    regime: str | None = None,
    state: int | None = None,
) -> list[dict[str, Any]]:
    rows = []
    for column in _TWO_FACTORS:
        factor = column.removeprefix("r_")
        est = fit.beta(column, ctx.cfg.bootstrap.ci)
        source = _BETAS if regime is None else _REGIMES
        fid = (
            f"q4.beta.{freq}.{y}.{factor}"
            if regime is None
            else f"q4.regime_beta.{freq}.{y}.{factor}_{regime}_{str(state).replace('-', 'minus')}"
        )
        fact_id = ctx.fact(fid, est, source=source, notes=_BETA_NOTES, kind="beta", unit="% per %")
        rows.append(
            {
                "freq": freq,
                "y": y,
                "factor": factor,
                "beta": est.point,
                "se": fit.se[column],
                "ci_lo": est.ci_lo,
                "ci_hi": est.ci_hi,
                "n": fit.n,
                "r2": fit.r2,
                "fact_id": fact_id,
            }
        )
    return rows


def _write_regime_betas(ctx: Analysis, paired: pd.DataFrame, flags: pd.DataFrame) -> None:
    rows = []
    for regime in flags.columns:
        flag = flags[regime].reindex(paired.index)
        for state in sorted(int(value) for value in flag.dropna().unique()):
            data = paired.loc[flag.eq(state)]
            if len(data) <= len(_TWO_FACTORS) + 2:
                continue
            fit = ols_hac(data[_SPREAD], data[_TWO_FACTORS])
            for row in _beta_rows(ctx, "daily", _SPREAD, fit, regime=regime, state=state):
                rows.append({**row, "regime": regime, "state": state})
    ctx.write(_REGIMES, pd.DataFrame(rows))


def run(ctx: Analysis, *, flags: pd.DataFrame | None = None) -> None:
    """Write paired exposures, spread correlations, conditional betas and sector context."""
    betas, differences, correlations = [], [], []
    config = ctx.cfg
    for freq in config.frequencies:
        frame = ctx.frame(freq)
        spread = frame["r_n500_tri"] - frame["r_n50_tri"]
        for factor in FACTORS:
            est = corr_ci(spread, frame[f"r_{factor}"], level=config.bootstrap.ci)
            fact_id = ctx.fact(
                f"q4.spreadcorr.{freq}.spread__{factor}.pearson",
                est,
                source=_CORR,
                notes=f"Descriptive spread correlation [D-005, D-052, D-077]. {FX_SIGN}",
                kind="correlation",
                unit="Pearson r",
            )
            correlations.append(
                {
                    "freq": freq,
                    "factor": factor,
                    "value": est.point,
                    "lo": est.ci_lo,
                    "hi": est.ci_hi,
                    "n": est.n,
                    "fact_id": fact_id,
                }
            )
        if freq not in config.descriptive["q5_frequencies"]:
            continue
        data = _paired(frame)
        factors = data[_TWO_FACTORS]
        result = spread_regression(
            data["r_n500_tri"],
            data["r_n50_tri"],
            factors,
            reps=config.bootstrap.reps,
            seed=config.seed,
            level=config.bootstrap.ci,
        )
        for y in EQUITIES:
            betas.extend(_beta_rows(ctx, freq, short(y), ols_hac(data[f"r_{y}"], factors)))
        betas.extend(_beta_rows(ctx, freq, _SPREAD, result.hac))
        for column, est in result.diff.items():
            factor = column.removeprefix("r_")
            fact_id = ctx.fact(
                f"q4.beta_diff.{freq}.n500_minus_n50.{factor}",
                est,
                source=_DIFF,
                notes=f"Descriptive joint-date stationary bootstrap [D-077]. {FX_SIGN}",
                kind="beta",
                unit="% per %",
            )
            differences.append(
                {
                    "freq": freq,
                    "factor": factor,
                    "value": est.point,
                    "lo": est.ci_lo,
                    "hi": est.ci_hi,
                    "n": est.n,
                    "fact_id": fact_id,
                    "reps": est.extras["reps"],
                    "block": est.extras["block"],
                    "seed": est.extras["seed"],
                }
            )
    ctx.write(_BETAS, pd.DataFrame(betas))
    ctx.write(_DIFF, pd.DataFrame(differences))
    ctx.write(_CORR, pd.DataFrame(correlations))
    daily = ctx.frame()
    paired = _paired(daily)
    roll = rolling_betas(
        paired[_SPREAD],
        paired[_TWO_FACTORS],
        window=max(config.rolling.windows),
        level=config.bootstrap.ci,
    ).reindex(daily.index)
    ctx.write(
        "q4/rolling_spread_betas.parquet",
        pd.concat(
            [
                pd.DataFrame(
                    {
                        "date": roll.index,
                        "factor": column.removeprefix("r_"),
                        "beta": roll[column],
                        "lo": roll[f"{column}_lo"],
                        "hi": roll[f"{column}_hi"],
                        "n": roll["n"].where(roll[column].notna(), 0).astype(int),
                    }
                )
                for column in _TWO_FACTORS
            ],
            ignore_index=True,
        ),
    )
    if flags is not None:
        _write_regime_betas(ctx, paired, flags)
    _write_sector_weights(ctx)
