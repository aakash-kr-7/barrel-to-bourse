"""Nested crude and currency regressions, variance anatomy and beta stability."""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

from crn.analysis.common import EQUITIES, FX_SIGN, Analysis, short
from crn.stats.corr import corr_ci
from crn.stats.oos import oos_r2_expanding
from crn.stats.regress import q5_specs, rolling_betas
from crn.stats.variance import brent_inr_anatomy

_MODELS = "q5/models.parquet"
_TESTS = "q5/tests.parquet"
_OOS = "q5/oos_r2.parquet"
_VARIANCE = "q5/variance_anatomy.parquet"
_OIL, _FX, _INR = "r_brent_usd", "r_usdinr", "r_brent_inr"
_DESIGN = [_OIL, _FX]
_SPEC_NOTES = f"Descriptive nested OLS fits on identical rows [D-005, D-011, D-053]. {FX_SIGN}"
_OOS_NOTES = (
    "Descriptive stability of contemporaneous betas. Expanding training with monthly re-estimation "
    f"against an expanding historical mean [D-078]. {FX_SIGN}"
)


def _period_flags(
    flags: pd.DataFrame,
    ends: pd.DatetimeIndex,
    bases: pd.DatetimeIndex,
) -> pd.DataFrame:
    # Choose the first common session after each return's actual base [D-056].
    flag_dates = pd.DatetimeIndex(flags.index, name="flag_date").as_unit("ns")
    tagged = pd.merge_asof(
        pd.DataFrame({"base": bases.as_unit("ns"), "end": ends}),
        flags.set_axis(flag_dates).reset_index(),
        left_on="base",
        right_on="flag_date",
        direction="forward",
        allow_exact_matches=False,
    ).set_index("end")
    return tagged[list(flags.columns)].where(tagged["flag_date"].le(tagged.index), axis=0)


def _fit_rows(
    ctx: Analysis,
    data: pd.DataFrame,
    freq: str,
    equity: str,
    regime: str,
    state: int | None,
    model_rows: list[dict[str, Any]],
    test_rows: list[dict[str, Any]],
    oos_rows: list[dict[str, Any]],
) -> None:
    y = f"r_{equity}"
    result = q5_specs(data, y)
    key = {"freq": freq, "y": short(equity), "regime": regime, "state": state}
    suffix = "" if regime == "full" else f"__{regime}_{str(state).replace('-', 'minus')}"
    for spec, fit in (
        ("brent_usd_only", result.oil_only),
        ("brent_inr_only", result.inr_only),
        ("usdinr_only", result.fx_only),
        ("two_factor", result.two_factor),
    ):
        model_key = {**key, "spec": spec}
        metrics: dict[str, float | str | None] = {}
        for metric, token, value, kind, unit in (
            ("r2", "r2", fit.r2, "r2", "R²"),
            ("adj_r2", "adjr2", fit.adj_r2, "statistic", "adjusted R²"),
            ("aic", "aic", fit.aic, "aic", "AIC"),
            ("bic", "bic", fit.bic, "aic", "BIC"),
        ):
            metrics[metric] = value
            metrics[f"{metric}_fact_id"] = ctx.fact(
                f"q5.{token}.{freq}.{equity}.{spec}{suffix}",
                value,
                source=_MODELS,
                notes=_SPEC_NOTES,
                kind=kind,
                unit=unit,
                method="OLS model fit",
                n=fit.n,
            )
        for column in fit.params:
            term = column.removeprefix("r_")
            est = fit.beta(column, ctx.cfg.bootstrap.ci)
            fid = ctx.fact(
                f"q5.beta.{freq}.{equity}.{term}_{spec}{suffix}",
                est,
                source=_MODELS,
                notes=_SPEC_NOTES,
                kind="beta",
                unit="% log return" if term == "const" else "% per %",
            )
            model_rows.append(
                {
                    **model_key,
                    **metrics,
                    "n": fit.n,
                    "hac_lags": fit.hac_lags,
                    "term": term,
                    "beta": est.point,
                    "se": fit.se[column],
                    "ci_lo": est.ci_lo,
                    "ci_hi": est.ci_hi,
                    "fact_id": fid,
                }
            )
        min_train = int(ctx.cfg.descriptive["oos_min_train"])
        columns = [column for column in fit.params if column != "const"]
        oos = oos_r2_expanding(data[y], data[columns], min_train=min_train)
        if len(data) < min_train:
            status = "insufficient_training_rows"
        elif oos.n == 0:
            status = "no_oos_rows"
        elif not math.isfinite(oos.point):
            status = "undefined_benchmark"
        else:
            status = "available"
        oos_fid = None
        if status == "available":
            oos_fid = ctx.fact(
                f"q5.oosr2.{freq}.{equity}.{spec}{suffix}",
                oos,
                source=_OOS,
                notes=_OOS_NOTES,
                unit="OOS R²",
            )
        oos_rows.append(
            {
                **model_key,
                "value": oos.point,
                "n": oos.n,
                "n_available": fit.n,
                "fact_id": oos_fid,
                "status": status,
                "min_train": min_train,
                "sse_model": oos.extras["sse_model"],
                "sse_mean": oos.extras["sse_mean"],
            }
        )

    n = result.two_factor.n
    q = int(result.nested["q"])
    for test, token, statistic, p, df, df_den, unit, method in (
        (
            "wald_equal_betas",
            "wald",
            result.wald.extras["chi2"],
            result.wald.extras["p"],
            1,
            None,
            "χ²",
            "Newey-West HAC Wald",
        ),
        (
            "f_nested",
            "f",
            result.nested["f"],
            result.nested["f_p"],
            q,
            n - result.two_factor.k,
            "F",
            "classical nested F",
        ),
        (
            "lr_nested",
            "lr",
            result.nested["lr"],
            result.nested["lr_p"],
            q,
            None,
            "χ²",
            "Gaussian likelihood-ratio",
        ),
    ):
        tail = f"{freq}.{equity}.two_factor{suffix}"
        stat_id = ctx.fact(
            f"q5.{token}_stat.{tail}",
            float(statistic),
            source=_TESTS,
            notes=_SPEC_NOTES,
            unit=unit,
            method=method,
            n=n,
        )
        p_id = ctx.fact(
            f"q5.{token}_p.{tail}",
            float(p),
            source=_TESTS,
            notes=_SPEC_NOTES,
            kind="pvalue",
            unit="p-value",
            method=method,
            n=n,
        )
        test_rows.append(
            {
                **key,
                "test": test,
                "stat": statistic,
                "p": p,
                "df": df,
                "df_den": df_den,
                "n": n,
                "stat_fact_id": stat_id,
                "p_fact_id": p_id,
            }
        )


def _write_variance(ctx: Analysis, frame: pd.DataFrame) -> None:
    data = frame[[_OIL, _FX, _INR]].dropna()
    result = brent_inr_anatomy(data[_OIL], data[_FX], data[_INR])
    notes = f"Descriptive sample moments and covariance shares [D-011, D-076]. {FX_SIGN}"
    squared = "(% log return)²"
    rows = []
    for metric, field, value, kind, unit in (
        ("var_brent_usd", "brent_usd.var", result.var_oil, "statistic", squared),
        ("var_usdinr", "usdinr.var", result.var_fx, "statistic", squared),
        ("cov_oil_fx", "brent_usd__usdinr.cov", result.cov_oil_fx, "statistic", squared),
        ("var_brent_inr", "brent_inr.var", result.var_inr, "statistic", squared),
        ("var_ratio", "brent_usd__usdinr.ratio", result.var_ratio_oil_to_fx, "ratio", "×"),
        ("share_fx", "brent_inr.share_fx", result.share_fx, "probability", "variance share"),
        ("share_oil", "brent_inr.share_oil", result.share_oil, "probability", "variance share"),
    ):
        if kind == "probability" and not 0 <= value <= 1:
            # A covariance allocation is signed and can exceed the total variance.
            kind = "statistic"
        fact_id = ctx.fact(
            f"q5.var.daily.{field}",
            value,
            source=_VARIANCE,
            notes=notes,
            kind=kind,
            unit=unit,
            method="sample moments",
            n=result.n,
        )
        rows.append(
            {
                "freq": "daily",
                "metric": metric,
                "value": value,
                "n": result.n,
                "lo": None,
                "hi": None,
                "fact_id": fact_id,
            }
        )
    r = corr_ci(data[_INR], data[_OIL], level=ctx.cfg.bootstrap.ci)
    corr_fact = ctx.fact(
        "q5.var.daily.brent_inr__brent_usd.corr",
        r,
        source=_VARIANCE,
        notes=notes + " Pearson interval [D-052].",
        kind="correlation",
        unit="Pearson r",
    )
    rows.append(
        {
            "freq": "daily",
            "metric": "corr_inr_usd",
            "value": r.point,
            "n": r.n,
            "lo": r.ci_lo,
            "hi": r.ci_hi,
            "fact_id": corr_fact,
        }
    )
    ctx.write(_VARIANCE, pd.DataFrame(rows).assign(identity_max_abs=result.identity_max_abs))


def _write_rolling(ctx: Analysis, data: pd.DataFrame) -> None:
    window = int(ctx.cfg.descriptive["rolling_beta_window"])
    rows = []
    for equity in EQUITIES:
        roll = rolling_betas(
            data[f"r_{equity}"],
            data[_DESIGN],
            window=window,
            level=ctx.cfg.bootstrap.ci,
        ).reindex(data.index)
        for column in _DESIGN:
            rows.append(
                pd.DataFrame(
                    {
                        "date": roll.index,
                        "y": short(equity),
                        "factor": column.removeprefix("r_"),
                        "beta": roll[column],
                        "lo": roll[f"{column}_lo"],
                        "hi": roll[f"{column}_hi"],
                        "n": roll["n"].where(roll[column].notna(), 0).astype(int),
                    }
                )
            )
    ctx.write("q5/rolling_betas.parquet", pd.concat(rows, ignore_index=True))


def run(ctx: Analysis, *, flags: pd.DataFrame | None = None) -> None:
    """Write Q5 model diagnostics, optional regime fits, variance and rolling betas."""
    models: list[dict[str, Any]] = []
    tests: list[dict[str, Any]] = []
    oos: list[dict[str, Any]] = []
    coverage: list[dict[str, Any]] = []
    daily_states = (
        {}
        if flags is None
        else {
            regime: sorted(int(value) for value in flags[regime].dropna().unique())
            for regime in flags.columns
        }
    )
    for freq in ctx.cfg.descriptive["q5_frequencies"]:
        frame = ctx.frame(freq)
        point_in_time = None
        if flags is not None:
            point_in_time = (
                flags.reindex(frame.index)
                if freq == "daily"
                else _period_flags(
                    flags,
                    pd.DatetimeIndex(frame.index),
                    pd.DatetimeIndex(frame["base_date"]),
                )
            )
        for equity in EQUITIES:
            data = frame[[f"r_{equity}", _OIL, _FX, _INR]].dropna()
            _fit_rows(ctx, data, freq, equity, "full", None, models, tests, oos)
            if point_in_time is None:
                continue
            for regime, states in daily_states.items():
                flag = point_in_time[regime].reindex(data.index)
                for state in states:
                    bucket = data.loc[flag.eq(state)]
                    usable = len(bucket) > len(_DESIGN) + 2
                    coverage.append(
                        {
                            "freq": freq,
                            "y": short(equity),
                            "regime": regime,
                            "state": state,
                            "n": len(bucket),
                            "status": "fitted" if usable else "insufficient_observations",
                        }
                    )
                    if usable:
                        _fit_rows(ctx, bucket, freq, equity, regime, state, models, tests, oos)
    ctx.write(_MODELS, pd.DataFrame(models))
    ctx.write(_TESTS, pd.DataFrame(tests))
    ctx.write(_OOS, pd.DataFrame(oos))
    if flags is not None:
        ctx.write("q5/regime_coverage.parquet", pd.DataFrame(coverage))
    daily = ctx.frame()
    _write_variance(ctx, daily)
    _write_rolling(ctx, daily)
