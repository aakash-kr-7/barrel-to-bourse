"""Descriptive rolling stability and pre-registered anomaly episodes."""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from crn.analysis.common import PAIRS, Analysis, short
from crn.stats._base import Estimate
from crn.stats.corr import fisher_ci
from crn.stats.rolling import anomaly_flags, anomaly_scores, fisher_band, rolling_corr

_ROLLING = "q2/rolling.parquet"
_KPI = "q2/kpi_corr60.parquet"
_ANOMALIES = "q2/anomalies.parquet"
_ROLLING_NOTES = "Descriptive rolling Pearson on full aligned windows [D-003, D-052, D-055]."
_ANOMALY_NOTES = "Descriptive point-in-time anomaly on the frozen six-pair rule [D-055, D-072]."


def _kpi_rows(
    ctx: Analysis, pair: str, canonical_pair: str, band: pd.DataFrame, window: int
) -> list[dict[str, Any]]:
    last = band.iloc[-1]
    rho = band["rho"]
    history = rho.dropna()
    latest = float(last.rho)
    sign = np.sign(rho).fillna(0)
    sign_runs = sign.groupby(sign.ne(sign.shift()).cumsum()).agg(["first", "size"])
    long_runs = int(((sign_runs["first"] != 0) & (sign_runs["size"] >= window)).sum())
    latest_estimate = Estimate(latest, float(last.lo), float(last.hi), window, "pearson/fisher_z")
    rows = [
        {
            "pair": pair,
            "metric": "latest",
            "value": latest,
            "lo": last.lo,
            "hi": last.hi,
            "n": window,
            "fact_id": ctx.fact(
                f"kpi.corr60.latest.{canonical_pair}",
                latest_estimate,
                source=_KPI,
                notes=_ROLLING_NOTES,
                kind="correlation",
                unit="Pearson r",
            ),
        }
    ]
    summaries = (
        ("hist_mean", "histmean", float(history.mean()), "correlation", "Pearson r"),
        ("hist_median", "histmedian", float(history.median()), "correlation", "Pearson r"),
        ("hist_p10", "histp10", float(history.quantile(0.1)), "correlation", "Pearson r"),
        ("hist_p90", "histp90", float(history.quantile(0.9)), "correlation", "Pearson r"),
        ("hist_min", "histmin", float(history.min()), "correlation", "Pearson r"),
        ("hist_max", "histmax", float(history.max()), "correlation", "Pearson r"),
        (
            "pctile",
            "pctile",
            float((history <= latest).mean()) if np.isfinite(latest) else np.nan,
            "probability",
            "percentile rank",
        ),
        (
            "share_positive",
            "sharepos",
            float((history > 0).mean()),
            "probability",
            "share of windows",
        ),
        (
            "share_negative",
            "shareneg",
            float((history < 0).mean()),
            "probability",
            "share of windows",
        ),
        ("n_sign_regimes_ge60", "nsignregimes", long_runs, "count", "regimes"),
    )
    for metric, suffix, value, kind, unit in summaries:
        if suffix in ("histmin", "histmax"):
            extreme = "min" if suffix == "histmin" else "max"
            fid = f"q2.rolling60_{extreme}.daily.{canonical_pair}.full"
        else:
            fid = f"kpi.corr60.{suffix}.{canonical_pair}"
        fact_id = ctx.fact(
            fid,
            value,
            source=_KPI,
            kind=kind,
            unit=unit,
            n=len(history),
            notes=_ROLLING_NOTES + " Summary of observed windows through the cutoff.",
        )
        rows.append(
            {
                "pair": pair,
                "metric": metric,
                "value": value,
                "lo": np.nan,
                "hi": np.nan,
                "n": len(history),
                "fact_id": fact_id,
            }
        )
    return rows


def _anomaly_runs(
    rho: pd.Series, pair: str, window: int, threshold: float, min_ref: int, target_rate: float
) -> list[dict[str, Any]]:
    scores = anomaly_scores(rho, window, min_ref=min_ref)
    flags = anomaly_flags(scores, threshold).to_numpy(dtype=bool)
    endpoints = np.flatnonzero(np.diff(np.r_[False, flags, False]))
    # D-055: the detector centres in Fisher space. Convert its reference to Pearson r for display.
    fisher_z = np.arctanh(rho.clip(-0.999999, 0.999999))
    reference = np.tanh(fisher_z.expanding(min_ref).mean().shift(window))
    runs = []
    for begin, end in endpoints.reshape(-1, 2):
        peak = scores.iloc[begin:end].abs().idxmax()
        runs.append(
            {
                "pair": pair,
                "window": window,
                "start": rho.index[begin],
                "end": rho.index[end - 1],
                "peak_date": peak,
                "peak_value": float(rho.loc[peak]),
                "reference_mean": float(reference.loc[peak]),
                "z_score": float(scores.loc[peak]),
                "false_alarm_rate_calibrated": target_rate,
            }
        )
    return runs


def run(ctx: Analysis) -> None:
    """Write rolling traces, historical summaries and contiguous flagged runs."""
    cfg = ctx.cfg
    panel = ctx.frame()
    rolling_tables: list[pd.DataFrame] = []
    kpis: list[dict[str, Any]] = []
    anomalies: list[dict[str, Any]] = []
    frozen_window = int(cfg.anomaly["window"])
    threshold = float(cfg.anomaly["calibrated"]["threshold"])
    target_rate = float(cfg.anomaly["target_false_alarm_rate"])
    min_ref = int(cfg.anomaly["min_reference"])
    frozen_pairs = set(cfg.anomaly["pairs"])
    for x, y in PAIRS:
        pair = f"{short(x)}__{short(y)}"
        canonical_pair = f"{x}__{y}"
        x_column, y_column = f"r_{x}", f"r_{y}"
        for window in cfg.rolling.windows:
            rho = rolling_corr(panel[x_column], panel[y_column], window)
            band = fisher_band(rho, window, level=cfg.bootstrap.ci)
            rolling_tables.append(
                band.assign(pair=pair, window=window).rename_axis("date").reset_index()
            )
            if window == 60:
                kpis.extend(_kpi_rows(ctx, pair, canonical_pair, band, window))
            elif len(band):
                last = band.iloc[-1]
                ctx.fact(
                    f"q2.rolling.daily.{canonical_pair}.latest{window}",
                    Estimate(
                        float(last.rho), float(last.lo), float(last.hi), window, "pearson/fisher_z"
                    ),
                    source=_ROLLING,
                    notes=_ROLLING_NOTES,
                    kind="correlation",
                    unit="Pearson r",
                )
            if window == frozen_window and (x_column, y_column) in frozen_pairs:
                anomalies.extend(_anomaly_runs(rho, pair, window, threshold, min_ref, target_rate))

    anomalies.sort(key=lambda row: (row["start"], row["pair"]))
    for order, row in enumerate(anomalies, 1):
        anomaly_id = f"A{order:02d}"
        row["anomaly_id"] = anomaly_id
        peak = row["peak_value"]
        lo, hi = fisher_ci(peak, frozen_window, level=cfg.bootstrap.ci)
        row["peak_value_fact_id"] = ctx.fact(
            f"q2.anomaly.daily.{anomaly_id.lower()}.peak_value",
            Estimate(peak, lo, hi, frozen_window, "pearson/fisher_z"),
            source=_ANOMALIES,
            notes=_ANOMALY_NOTES + " Pointwise interval at a selected peak.",
            kind="correlation",
            unit="Pearson r",
        )
        for metric in ("reference_mean", "z_score"):
            row[f"{metric}_fact_id"] = ctx.fact(
                f"q2.anomaly.daily.{anomaly_id.lower()}.{metric}",
                row[metric],
                source=_ANOMALIES,
                notes=_ANOMALY_NOTES,
                unit="standardised score" if metric == "z_score" else "Pearson r",
            )
    ctx.fact(
        "protocol.anomaly_false_alarm_rate.daily.rolling60.target",
        target_rate,
        source="docs/methodology.md",
        kind="probability",
        unit="per-session probability",
        notes=_ANOMALY_NOTES + " Nominal calibration target under the stationary null.",
    )
    ctx.write(_ROLLING, pd.concat(rolling_tables, ignore_index=True))
    ctx.write(_KPI, pd.DataFrame(kpis))
    ctx.write(
        _ANOMALIES,
        pd.DataFrame(
            anomalies,
            columns=[
                "anomaly_id",
                "pair",
                "window",
                "start",
                "end",
                "peak_date",
                "peak_value",
                "reference_mean",
                "z_score",
                "false_alarm_rate_calibrated",
                "peak_value_fact_id",
                "reference_mean_fact_id",
                "z_score_fact_id",
            ],
        ),
    )
