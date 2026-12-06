"""Parameterized exploratory analyses shared by the UI and tool dispatcher."""

from __future__ import annotations

import json
import math
from dataclasses import asdict
from itertools import combinations
from pathlib import Path
from typing import Any, Literal

import numpy as np
import pandas as pd

from crn import paths
from crn.ai.events_verify import audit_context, select_timeline
from crn.align.panel import LEVELS
from crn.decision import hedge_oos
from crn.decision.calibrate import qkey
from crn.decision.common import seed_for
from crn.decision.costs import SttSchedule
from crn.decision.gate import hedge_verdict
from crn.interactive.data_access import (
    data_frame,
    date_range,
    load_daily_panel,
    records,
    slice_dates,
    study_config,
)
from crn.stats import corr, leadlag, partial, regimes, regress, rolling, variance
from crn.stats._base import Estimate, pairwise_complete
from crn.stats.bootstrap import pw_block_length, stationary_intervals

Result = dict[str, Any]
Interval = Literal["fisher", "bootstrap"]
Regime = Literal["volatility", "crude", "rupee"]
OIL, FX, INR = "r_brent_usd", "r_usdinr", "r_brent_inr"
HOLDOUT = paths.RESULTS_DIR / "decision" / "holdout"


def _result(
    summary: str,
    *,
    n: int,
    status: str = "ok",
    data: Any = None,
    metadata: Result | None = None,
    warnings: list[str] | None = None,
    **stats: Any,
) -> Result:
    notes = list(warnings or [])
    if metadata and metadata.get("small_sample_warning"):
        notes.append(metadata["small_sample_warning"])
    return {
        "status": status,
        "summary": summary,
        "data": data,
        "stats": {"n": n, **stats},
        "warnings": notes,
        "metadata": metadata or {},
    }


def _insufficient(n: int, reason: str, metadata: Result | None = None, **stats: Any) -> Result:
    return _result(reason, n=n, status="insufficient_data", metadata=metadata, **stats)


def _estimate(e: Estimate) -> Result:
    valid = all(math.isfinite(v) for v in (e.point, e.ci_lo, e.ci_hi))
    return {
        "status": "ok" if valid else "insufficient_data",
        "point": e.point if valid else None,
        "ci_lo": e.ci_lo if valid else None,
        "ci_hi": e.ci_hi if valid else None,
        "n": int(e.n),
        "method": e.method,
        **{
            key: None if isinstance(v, float) and not math.isfinite(v) else v
            for key, v in e.extras.items()
        },
    }


def _name(name: str) -> str:
    return name if name.startswith("r_") else f"r_{name}"


def _names(names: list[str]) -> list[str]:
    out = [_name(name) for name in names]
    if len(set(out)) != len(out):
        raise ValueError("Choose distinct return series. Level and return names are aliases.")
    return out


def _analysis(
    names: list[str], start_date: str | None, end_date: str | None, freq: str = "daily"
) -> tuple[pd.DataFrame, Result]:
    frame, meta = data_frame(start_date, end_date, freq)
    available = [column for column in frame if column.startswith("r_")]
    missing = sorted(set(names) - set(available))
    if missing:
        raise ValueError(f"Unknown returns {missing}. Available at {freq}: {', '.join(available)}.")
    return frame.set_index("date")[names].replace([np.inf, -np.inf], np.nan), meta


def _informative(frame: pd.DataFrame) -> bool:
    """Check the intercept and design for rank deficiency before fitting or residualising."""
    if frame.empty:
        return False
    return bool(
        np.linalg.matrix_rank(np.column_stack([np.ones(len(frame)), frame.to_numpy(float)]))
        == frame.shape[1] + 1
    )


def _exact_corr(e: Estimate) -> Estimate:
    # A self-correlation or an exact linear relationship is the Fisher limit.
    if e.n >= 4 and e.method.endswith("/fisher_z") and math.isfinite(e.point) and abs(e.point) >= 1:
        point = math.copysign(1, e.point)
        return Estimate(point, point, point, e.n, e.method, e.extras)
    return e


def _pair(x: pd.Series, y: pd.Series, method: corr.Method, ci: Interval, cfg: Any) -> Result:
    a, b = pairwise_complete(x, y)
    n = len(a)
    minimum = 10 if ci == "bootstrap" else 4
    if n < minimum or np.ptp(a) == 0 or np.ptp(b) == 0:
        return _estimate(Estimate(math.nan, math.nan, math.nan, n, f"{method}/{ci}"))
    return _estimate(
        _exact_corr(
            corr.corr_ci(a, b, method=method, ci=ci, seed=cfg.seed, reps=cfg.bootstrap.reps)
        )
    )


def run_correlation(
    x: str,
    y: str,
    start_date: str,
    end_date: str,
    freq: str = "daily",
    method: corr.Method = "pearson",
    ci_method: Interval = "fisher",
    controls: list[str] | None = None,
) -> Result:
    """Estimate an association between paired returns, optionally controlling for factors."""
    if method not in ("pearson", "spearman", "winsorized"):
        raise ValueError("method must be pearson, spearman, or winsorized.")
    if ci_method not in ("fisher", "bootstrap"):
        raise ValueError("ci_method must be fisher or bootstrap.")
    controls = controls or []
    names = [_name(x), _name(y)]
    control_names = _names(controls)
    if set(names) & set(control_names):
        raise ValueError("Controls must differ from the two return series.")
    first, second = names
    frame, meta = _analysis(list(dict.fromkeys(names + control_names)), start_date, end_date, freq)
    if control_names:
        if method != "pearson" or ci_method != "fisher":
            raise ValueError("Partial correlations use Pearson with a Fisher interval.")
        clean = frame.dropna()
        n = len(clean)
        if n <= 3 + len(control_names) or any(
            not _informative(clean[control_names + [name]]) for name in set(names)
        ):
            return _insufficient(n, "Too few complete rows or no residual variation.", meta)
        estimate = _estimate(
            partial.partial_corr(clean[first], clean[second], clean[control_names])
        )
    else:
        estimate = _pair(frame[first], frame[second], method, ci_method, study_config())
    if estimate["status"] != "ok":
        return _insufficient(
            estimate["n"],
            "Correlation interval requires more usable rows.",
            meta,
            correlation=estimate,
        )
    return _result(
        f"{x} and {y} return correlation is {estimate['point']:+.3f} (n={estimate['n']}).",
        n=estimate["n"],
        metadata=meta,
        correlation=estimate,
        controls=control_names,
    )


def run_correlation_matrix(
    series_list: list[str],
    start_date: str,
    end_date: str,
    freq: str = "daily",
    method: corr.Method = "pearson",
) -> Result:
    """Return symmetric correlation, confidence-limit and complete-pair count matrices."""
    names = _names(series_list)
    if len(names) < 2:
        raise ValueError("Select at least two distinct series.")
    if method not in ("pearson", "spearman", "winsorized"):
        raise ValueError("method must be pearson, spearman, or winsorized.")
    frame, meta = _analysis(names, start_date, end_date, freq)
    estimates = corr.corr_matrix(
        {name: frame[name].to_numpy(float) for name in names}, method=method
    )
    cells: dict[tuple[str, str], Result] = {}
    for (a, b), value in estimates.items():
        cells[a, b] = cells[b, a] = _estimate(_exact_corr(value))
    usable = any(cell["status"] == "ok" for cell in cells.values())
    for name in names:
        cells[name, name] = _pair(frame[name], frame[name], method, "fisher", study_config())
    matrix: Result = {"series": series_list}
    for key in ("point", "ci_lo", "ci_hi", "n", "status"):
        matrix[key] = [[cells[a, b][key] for b in names] for a in names]
    return _result(
        f"{method.capitalize()} return correlations across {len(names)} series.",
        n=len(frame),
        data=matrix,
        metadata=meta,
        status="ok" if usable else "insufficient_data",
    )


def _rolling_pair(
    x: pd.Series, y: pd.Series, window: int, freq: str
) -> tuple[pd.DataFrame, float, bool]:
    cfg = study_config()
    rho = rolling.rolling_corr(x, y, window)
    rho = rho.where(np.isfinite(rho)).clip(-1, 1)
    band = rolling.fisher_band(rho, window).rename(columns={"lo": "ci_lo", "hi": "ci_hi"})
    band["n"] = window
    band["score"] = rolling.anomaly_scores(rho, window, int(cfg.anomaly["min_reference"]))
    pair = {_name(str(x.name)), _name(str(y.name))}
    calibrated = (
        freq == "daily"
        and window == cfg.anomaly["window"]
        and any(pair == set(p) for p in cfg.anomaly["pairs"])
    )
    threshold = float(cfg.anomaly["calibrated"]["threshold"])
    band["flag"] = (
        rolling.anomaly_flags(band["score"], threshold)
        .astype("boolean")
        .where(band["score"].notna())
    )
    return band.dropna(subset=["rho"]).rename_axis("date"), threshold, calibrated


def run_rolling_correlation(
    x: str,
    y: str,
    window: int = 60,
    start_date: str | None = None,
    end_date: str | None = None,
    freq: str = "daily",
    use_history: bool = False,
) -> Result:
    """Return rolling Pearson correlations and point-in-time anomaly diagnostics."""
    if window < 4:
        raise ValueError("window must be at least 4 for Fisher intervals.")
    a, b = _names([x, y])
    frame, meta = _analysis([a, b], start_date, end_date, freq)
    n = len(frame.dropna())
    if frame.empty or (n < window and not use_history):
        return _insufficient(n, f"At least {window} complete observations are needed.", meta)
    history = frame
    if use_history and start_date is not None:
        history, source = _analysis([a, b], None, end_date, freq)
        meta["history_start_date"] = source["observed_start_date"]
    band, threshold, calibrated = _rolling_pair(history[a], history[b], window, freq)
    if use_history:
        band = band.loc[band.index >= frame.index[0]]
    if band.empty:
        return _insufficient(n, f"No variable window of {window} complete observations.", meta)
    flags = band.loc[band["flag"].eq(True).fillna(False)]
    breaks = [d.date().isoformat() for d in flags.index]
    points = records(band.reset_index())
    return _result(
        f"{len(band)} rolling {window}-observation correlations for {x} and {y}.",
        n=n,
        data=points,
        metadata=meta,
        latest=points[-1],
        anomaly_threshold=threshold,
        anomaly_threshold_calibrated=calibrated,
        extreme_break_dates=breaks,
        minimum_date=band["rho"].idxmin().date().isoformat(),
        maximum_date=band["rho"].idxmax().date().isoformat(),
        warnings=[]
        if calibrated
        else ["Flags use the pooled daily calibration as a descriptive reference for this setup."],
    )


def run_lead_lag(
    x: str,
    y: str,
    max_lag: int = 20,
    start_date: str | None = None,
    end_date: str | None = None,
    include_band: bool = True,
) -> Result:
    """Cross-correlate complete daily returns across signed common-session lags."""
    if max_lag < 0:
        raise ValueError("max_lag must be non-negative.")
    a, b = _names([x, y])
    frame, meta = _analysis([a, b], start_date, end_date)
    clean = frame.dropna()
    n = len(clean)
    if n - max_lag < (10 if include_band else 4) or (clean.nunique() < 2).any():
        return _insufficient(n, "Too few variable complete pairs for the requested lags.", meta)
    cfg = study_config()
    result = (
        leadlag.leadlag_band(
            clean[a], clean[b], max_lag=max_lag, reps=cfg.bootstrap.reps, seed=cfg.seed
        )
        if include_band
        else None
    )
    rho = result.rho if result else leadlag.cross_corr(clean[a], clean[b], max_lag)
    rows = []
    for lag, point in rho.items():
        count = n - abs(lag)
        lo, hi = corr.fisher_ci(point, count)
        row = _estimate(_exact_corr(Estimate(point, lo, hi, count, "pearson/fisher_z")))
        row["lag"] = lag
        if result is not None:
            row["exceeds_familywise_band"] = bool(result.significant.loc[lag])
            null_limits = [float(result.pointwise_lo.loc[lag]), float(result.pointwise_hi.loc[lag])]
            row["pointwise_null_band"] = [v if math.isfinite(v) else None for v in null_limits]
        rows.append(row)
    band = result.max_band if result is not None else None
    return _result(
        f"Daily cross-correlations for {x} and {y} across ±{max_lag} lags.",
        n=n,
        data=rows,
        metadata=meta,
        familywise_95_null_band=[-band, band] if band is not None and math.isfinite(band) else None,
        warnings=[
            "Nifty closes at 15:30 IST, USD/INR is an India reference fixing, and EIA Brent "
            "reflects the later London market. k=0 pairs common dates with different clocks. "
            "k=+1 pairs x today with y next session; k=-1 pairs x with y the prior session. "
            "Missing pair rows are dropped before lagging. Timing alone cannot establish causality."
        ],
    )


def _fit_table(frame: pd.DataFrame, target: str, predictors: list[str]) -> Result | None:
    if len(frame) <= len(predictors) + 2 or not _informative(frame[predictors]):
        return None
    if frame[target].nunique() < 2:
        return None
    fitted = regress.ols_hac(frame[target], frame[predictors])
    return {
        "n": fitted.n,
        "r2": fitted.r2,
        "hac_lags": fitted.hac_lags,
        "betas": {name: _estimate(fitted.beta(name)) for name in fitted.params},
        "wald_equal": {
            f"{a} - {b}": _estimate(regress.wald_equal(fitted, a, b))
            for a, b in combinations(predictors, 2)
        },
    }


def run_regression(
    target: str,
    predictors: list[str],
    start_date: str,
    end_date: str,
    freq: str = "daily",
    rolling_window: int | None = None,
    bootstrap_model_intervals: bool = True,
) -> Result:
    """Fit return OLS with HAC inference and optional rolling coefficient intervals."""
    y, *xs = _names([target, *predictors])
    if not xs:
        raise ValueError("Select at least one predictor.")
    if rolling_window is not None and rolling_window <= len(xs) + 2:
        raise ValueError(f"rolling_window must be at least {len(xs) + 3} for this design.")
    compare = {OIL, FX} <= set(xs) and INR not in (*xs, y)
    restricted_xs = [INR, *(column for column in xs if column not in {OIL, FX})]
    frame, meta = _analysis([y, *xs, *([INR] if compare else [])], start_date, end_date, freq)
    clean = frame[[y, *xs]].dropna()
    fit = _fit_table(clean, y, xs)
    if fit is None:
        return _insufficient(len(clean), "Too few complete rows or a singular design.", meta)

    cfg = study_config()
    stats: Result = {"model": fit}
    notes: list[str] = []
    if compare:
        comparison = frame.dropna()
        restricted = _fit_table(comparison, y, restricted_xs)
        if restricted is not None and len(comparison) == len(clean):
            anatomy = variance.brent_inr_anatomy(comparison[OIL], comparison[FX], comparison[INR])
            stats["brent_inr_only"] = restricted
            stats["brent_inr_anatomy"] = asdict(anatomy)
            notes.append(
                "R² measures explained variation in the target. The Wald test compares "
                "the oil and FX slopes. The anatomy decomposes variance in Brent-INR."
            )

    names = list(frame.columns if "brent_inr_anatomy" in stats else clean.columns)

    def statistics(sample: np.ndarray) -> dict[str, float]:
        out = {"r2": regress.ols_r2(sample[:, 0], sample[:, 1 : len(xs) + 1])}
        if "brent_inr_anatomy" in stats:
            oil, fx = sample[:, names.index(OIL)], sample[:, names.index(FX)]
            inr = sample[:, names.index(INR)]
            restricted_design = sample[:, [names.index(column) for column in restricted_xs]]
            out["restricted_r2"] = regress.ols_r2(sample[:, 0], restricted_design)
            if np.ptp(fx) and np.ptp(inr):
                out.update(asdict(variance.brent_inr_anatomy(oil, fx, inr)))
                out.pop("n")
                out.pop("identity_max_abs")
        return out

    bounds: dict[str, tuple[float, float]] = {}
    if bootstrap_model_intervals and len(clean) >= max(10, len(xs) + 4):
        array = frame[names].dropna().to_numpy(float)
        bounds = stationary_intervals(
            array,
            statistics,
            block=pw_block_length(*array.T),
            reps=cfg.bootstrap.reps,
            seed=cfg.seed,
        )
    if bootstrap_model_intervals:
        fit["r2_interval"] = _estimate(
            Estimate(
                fit["r2"], *bounds.get("r2", (math.nan, math.nan)), fit["n"], "stationary_bootstrap"
            )
        )
    if bootstrap_model_intervals and "brent_inr_only" in stats:
        restricted = stats["brent_inr_only"]
        restricted["r2_interval"] = _estimate(
            Estimate(
                restricted["r2"],
                *bounds.get("restricted_r2", (math.nan, math.nan)),
                restricted["n"],
                "stationary_bootstrap",
            )
        )
        anatomy_stats = stats["brent_inr_anatomy"]
        anatomy_stats["intervals"] = {
            key: _estimate(
                Estimate(
                    value,
                    *bounds.get(key, (math.nan, math.nan)),
                    anatomy_stats["n"],
                    "stationary_bootstrap",
                )
            )
            for key, value in anatomy_stats.items()
            if key not in {"n", "identity_max_abs"}
        }

    series = None
    if rolling_window is not None:
        if len(clean) < rolling_window:
            notes.append("The selected range is shorter than the rolling regression window.")
            series = {"status": "insufficient_data", "n": len(clean), "rows": []}
        else:
            roll = regress.rolling_betas(
                clean[y], clean[xs], window=rolling_window, skip_singular=True
            ).dropna(subset=xs)
            series = {
                "status": "ok" if len(roll) else "insufficient_data",
                "n": len(clean),
                "rows": records(roll.rename_axis("date").reset_index()),
            }
    return _result(
        f"{target} return regression on {len(xs)} factors (n={fit['n']}, R²={fit['r2']:.3f}).",
        n=fit["n"],
        data=series,
        metadata=meta,
        warnings=notes,
        **stats,
    )


def run_regime_comparison(
    x: str,
    y: str,
    regime_by: Regime = "volatility",
    start_date: str | None = None,
    end_date: str | None = None,
) -> Result:
    """Compare return correlations and slopes by regimes known on the prior session."""
    kinds = {
        "volatility": ("vol_high", 0, "high volatility", "low volatility"),
        "crude": ("oil_trend", -1, "rising crude", "falling crude"),
        "rupee": ("fx_trend", -1, "weakening rupee", "strengthening rupee"),
    }
    if regime_by not in kinds:
        raise ValueError("regime_by must be volatility, crude, or rupee.")
    a, b = _names([x, y])
    frame, meta = _analysis([a, b], start_date, end_date)
    cfg = study_config()
    reg = cfg.regimes
    column, low, label_a, label_b = kinds[regime_by]
    history = load_daily_panel().set_index("date")
    flags = regimes.regime_frame(
        history,
        equity={"nifty50": "r_n50_tri", "nifty500": "r_n500_tri"}[reg.vol_index],
        oil_trend_window=reg.oil_trend_window,
        fx_trend_window=reg.fx_trend_window,
        vol_window=reg.vol_window,
    )[column].reindex(frame.index)
    clean = frame.assign(regime=flags).dropna()
    mask = clean["regime"].eq(1)
    groups: Result = {}
    for label, flag in ((label_a, 1), (label_b, low)):
        keep = clean["regime"].eq(flag)
        sample = clean.loc[keep, [a, b]]
        association = _estimate(regimes.conditional_corr(clean[a], clean[b], keep))
        fit = _fit_table(sample, b, [a])
        groups[label] = {
            "n": len(sample),
            "correlation": association,
            "beta": fit["betas"][a] if fit else None,
        }
    if any(
        group["n"] < 10 or group["correlation"]["status"] != "ok" or group["beta"] is None
        for group in groups.values()
    ):
        return _insufficient(
            len(clean),
            "Each regime needs at least 10 variable complete pairs for bootstrap.",
            meta,
            regimes=groups,
        )
    differences = {}
    for stat in ("corr", "beta"):
        diff = regimes.regime_difference(
            clean[a], clean[b], mask, stat=stat, reps=cfg.bootstrap.reps, seed=cfg.seed
        )
        differences[stat] = _estimate(diff.diff)
        differences[stat]["p_two_sided"] = (
            diff.p_two_sided if math.isfinite(diff.p_two_sided) else None
        )
    return _result(
        f"Prior-session regime comparison for {label_a} versus {label_b}.",
        n=len(clean),
        metadata=meta,
        regimes=groups,
        differences=differences,
    )


def _read_json(path: Path) -> Result:
    data: Result = json.loads(path.read_text(encoding="utf-8"))
    return data


def get_market_snapshot(start_date: str, end_date: str) -> Result:
    """Latest aligned market levels, simple changes, correlations and monitoring context."""
    panel, meta = data_frame(start_date, end_date)
    if panel.empty:
        return _insufficient(0, "No common market sessions in the selected range.", meta)
    cfg = study_config()
    window = int(cfg.anomaly["window"])
    performance = {}
    for name in LEVELS:
        levels = panel[name].dropna()
        if len(levels):
            last = float(levels.iloc[-1])
            performance[name] = {
                "latest_level": last,
                "n": len(levels),
                "simple_change_pct": 100 * (last / levels.iloc[0] - 1) if len(levels) > 1 else None,
            }
    correlations = {}
    monitoring = {}
    grid = panel.set_index("date")
    for a, b in cfg.anomaly["pairs"]:
        key = f"{a} / {b}"
        recent = grid.tail(window)[[a, b]].dropna()
        correlations[key] = {
            "full_period": _pair(grid[a], grid[b], "pearson", "fisher", cfg),
            "recent": (
                _pair(recent[a], recent[b], "pearson", "fisher", cfg)
                if len(recent) == window
                else {"status": "insufficient_data", "n": len(recent)}
            ),
        }
        series, threshold, _ = _rolling_pair(grid[a], grid[b], window, "daily")
        if not series.empty and series.index[-1] == grid.index[-1]:
            monitoring[key] = {**records(series.tail(1).reset_index())[0], "threshold": threshold}
    gate_file = HOLDOUT / "shock_study.json"
    audit_gate = _read_json(gate_file) if gate_file.is_file() else {}
    calibration = HOLDOUT / "calibration.json"
    stress = None
    rule = None
    if calibration.is_file():
        history = load_daily_panel().set_index("date").loc[: grid.index[-1]]
        frozen = _read_json(calibration)["calibration"]
        state = _stress(history, frozen)
        stress = bool(state.iloc[-1])
        stress_cfg = cfg.hedge["stress"]
        quantile = qkey(float(cfg.shock_study["quantile"]))
        rule = {
            "rupee_window_sessions": stress_cfg["fx_window"],
            "rupee_threshold_pct": frozen["hedge"]["fx20_threshold"],
            "brent_inr_lookback_sessions": stress_cfg["trigger_lookback_sessions"],
            "brent_inr_threshold_pct": frozen["shock_study"]["thresholds"][f"{INR}_{quantile}"],
            "logic": "either_signal",
        }
    return _result(
        f"Aligned market snapshot through {meta['observed_end_date']}.",
        n=len(panel),
        metadata=meta,
        data=performance,
        correlation_window=window,
        correlations=correlations,
        monitoring=monitoring,
        stress_signal={"active": stress, "as_of": meta["observed_end_date"]},
        monitoring_rule=rule,
        audited_shock_gate={
            "eval_start": audit_gate.get("eval_start"),
            "eval_end": audit_gate.get("eval_end"),
            "outcome": audit_gate.get("gate", {}).get("outcome"),
            "language": audit_gate.get("gate", {}).get("language"),
        },
        warnings=[
            "Monitoring reflects the requested range. The audited decision gate pertains to "
            "its published holdout and is supplied as historical context."
        ],
    )


def _stress(panel: pd.DataFrame, calibration: Result) -> pd.Series:
    cfg = study_config()
    stress = cfg.hedge["stress"]
    threshold = qkey(float(cfg.shock_study["quantile"]))
    return hedge_oos.stress_state(
        panel,
        fx_window=int(stress["fx_window"]),
        fx_threshold=float(calibration["hedge"]["fx20_threshold"]),
        trigger_series=INR,
        trigger_threshold=calibration["shock_study"]["thresholds"][f"{INR}_{threshold}"],
        lookback=int(stress["trigger_lookback_sessions"]),
    )


def preview_monitoring(
    rupee_move_pct: float, vix_level: float, rupee_threshold_pct: float, vix_threshold: float
) -> dict[str, bool]:
    """Preview an illustrative either-condition alert, without a trade or forecast."""
    rupee = rupee_move_pct >= rupee_threshold_pct
    vix = vix_level >= vix_threshold
    return {"rupee": rupee, "vix": vix, "alert": rupee or vix}


def run_hedge_comparison(
    start_date: str | None = None,
    end_date: str | None = None,
    index: str = "n500_tri",
) -> Result:
    """Report both hedge comparisons on the audited holdout or an exploratory subset."""
    requested_start, requested_end = date_range(start_date, end_date)
    cfg = study_config()
    if index not in cfg.hedge["portfolios"]:
        raise ValueError(f"Unknown hedge index {index!r}. Choose {list(cfg.hedge['portfolios'])}.")
    audit = _read_json(HOLDOUT / "shock_study.json")
    first, last = date_range(audit["eval_start"], audit["eval_end"])
    start = max(first, requested_start) if requested_start is not None else first
    end = min(last, requested_end) if requested_end is not None else last
    meta = {
        "requested_start_date": start_date,
        "requested_end_date": end_date,
        "audited_holdout_start": audit["eval_start"],
        "audited_holdout_end": audit["eval_end"],
        "eval_start": start.date().isoformat(),
        "eval_end": end.date().isoformat(),
    }
    if start > end:
        return _insufficient(
            0, "The selected dates do not overlap the audited hedge holdout.", meta
        )
    full_holdout = (start, end) == (first, last)
    audited_portfolio = _read_json(HOLDOUT / "hedge.json")["portfolios"][index]
    audited_verdict = hedge_verdict(Estimate(**audited_portfolio["diffs"]["cvar_C_minus_S"]))
    notes = []
    if (requested_start is not None and requested_start < first) or (
        requested_end is not None and requested_end > last
    ):
        notes.append("Hedge evaluation dates were clipped to the published holdout.")
    if full_holdout:
        portfolio = audited_portfolio
        estimates = {key: Estimate(**value) for key, value in portfolio["diffs"].items()}
    else:
        native = pd.read_parquet(paths.FINAL_DIR / "dataset_daily_native_nse.parquet")
        native = native.set_index("date").sort_index()
        mask = (native.index >= start) & (native.index <= end)
        if "in_sample" in native:
            mask &= native["in_sample"].to_numpy(bool)
        n = int(mask.sum())
        horizon, alpha = cfg.hedge["cvar_horizon_sessions"], cfg.hedge["cvar_alpha"]
        if n - horizon + 1 < math.ceil(2 / alpha):
            return _insufficient(
                n, "Too few sessions for a five-session tail-loss comparison.", meta
            )
        calibration = _read_json(HOLDOUT / "calibration.json")["calibration"]
        state = _stress(load_daily_panel().set_index("date"), calibration)
        portfolio = hedge_oos.run_portfolio(
            native,
            state,
            portfolio=index,
            params=cfg.hedge,
            s_bar=calibration["hedge"]["s_bar"][index],
            eval_mask=mask,
            stt=SttSchedule.load(),
            reps=cfg.bootstrap.reps,
            seed=seed_for(cfg.seed, "hedge"),
        )
        estimates = portfolio["diffs"]
        notes.append("Subrange estimates are exploratory and use the frozen strategy calibration.")
    base = portfolio["metrics"][cfg.hedge["costs"]["scenario"]]

    def comparison(a: str, b: str) -> Result:
        return {
            "strategy": base[a],
            "comparator": base[b],
            "cvar_difference_pp": _estimate(estimates[f"cvar_{a}_minus_{b}"]),
            "volatility_difference_pp": _estimate(estimates[f"vol_{a}_minus_{b}"]),
        }

    tactical = comparison("C", "S")
    verdict = hedge_verdict(estimates["cvar_C_minus_S"])
    tactical["verdict"] = verdict
    tactical["audited_holdout_verdict"] = audited_verdict
    tactical["switch"] = audited_verdict == "supported"
    tactical["reason"] = {
        "supported": "The tactical hedge lowered five-session tail loss over this range.",
        "not_supported": "Five-session tail loss was higher for the tactical hedge.",
        "inconclusive": "The interval did not establish lower five-session tail loss.",
    }[verdict]
    standing = comparison("B", "U")
    standing["variance_change_pct"] = -portfolio["var_reduction_b_vs_u_pct"]
    standing["tradeoff"] = (
        f"Annualized net return changed from {base['U']['ann_return_pct']:.2f}% to "
        f"{base['B']['ann_return_pct']:.2f}%. Estimated hedge costs were "
        f"{base['B']['cost_drag_pct_pa']:.2f}% of NAV annually."
    )
    meta["evidence"] = "audited_holdout" if full_holdout else "exploratory_holdout_subset"
    return _result(
        f"{index} tactical and standing hedge comparison. {tactical['reason']}",
        n=int(base["U"]["n_sessions"]),
        metadata=meta,
        warnings=notes,
        tactical_c_vs_s=tactical,
        standing_b_vs_u=standing,
    )


# IDs and outcomes from the archived P09 independent event replication.
_INDEPENDENT_EVENTS = {
    "EV001",
    "EV002",
    "EV004",
    "EV006",
    "EV007",
    "EV008",
    "EV010",
    "EV019",
    "EV020",
    "EV021",
    "EV022",
    "EV023",
    "EV026",
    "EV028",
    "EV029",
    "EV030",
    "EV031",
}


def search_events(
    start_date: str | None = None,
    end_date: str | None = None,
    keyword: str | None = None,
) -> Result:
    """Search the event audit, including review status and timeline selection."""
    start, end = date_range(start_date, end_date)
    log = pd.read_csv(paths.EVENT_LOG_CSV, keep_default_na=False)
    _, _, windows = audit_context()
    timeline = select_timeline(log.to_dict("records"), windows)
    displayed = log["event_id"].isin({event["event_id"] for event in timeline})
    counts = {
        "proposed": len(log),
        "verified_against_primary_records": int(log["status"].eq("accepted").sum()),
        "timeline_displayed": int(displayed.sum()),
    }
    log["date"] = pd.to_datetime(
        log["verified_date"].where(log["verified_date"].ne(""), log["proposed_date"])
    )
    log["shown_on_timeline"] = displayed
    log["review"] = "same_session_primary_source_check"
    log.loc[log["event_id"].isin(_INDEPENDENT_EVENTS), "review"] = "independently_rechecked"
    log.loc[log["event_id"].eq("EV032"), "review"] = "independent_recheck_unresolved"
    selected = slice_dates(log, start, end)
    if keyword:
        matches = (
            selected[["event_id", "proposed_title", "verified_title", "category", "display_label"]]
            .apply(lambda column: column.str.contains(keyword, case=False, regex=False))
            .any(axis=1)
        )
        selected = selected.loc[matches]
    selected = selected.sort_values(["date", "event_id"])
    return _result(
        f"{len(selected)} matching event claims. Of {counts['proposed']} proposed, "
        f"{counts['verified_against_primary_records']} were supported by primary records "
        f"and {counts['timeline_displayed']} appear on the timeline.",
        n=len(selected),
        data=records(selected),
        audit_counts=counts,
        warnings=["Event dates supply context. They do not identify what caused a market move."],
    )
