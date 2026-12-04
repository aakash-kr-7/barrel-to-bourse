"""Prespecified descriptive sensitivity comparisons and the H1 variance contrast."""

from __future__ import annotations

import json
import math
from collections.abc import Iterator
from itertools import combinations

import numpy as np
import pandas as pd

from crn import facts, paths
from crn.align.panel import log_ret
from crn.analysis.common import EQUITIES, SERIES, Analysis
from crn.stats._base import Estimate, percentile_ci
from crn.stats.bootstrap import pw_block_length, stationary_indices
from crn.stats.corr import Method, corr_ci, pearson, winsorize
from crn.stats.regress import ols_hac

TABLE = "robustness/robustness_matrix.parquet"
SUMMARY = "robustness/summary.parquet"
H1_TABLE = "robustness/h1_r2_gap.parquet"
H1_COLS = ("r_brent_usd", "r_usdinr", "r_n500_tri")
LABELS = {
    "brent_usd": "Brent (USD)",
    "brent_inr": "Brent (INR)",
    "usdinr": "USD/INR",
    "n50_tri": "Nifty 50",
    "n500_tri": "Nifty 500",
}


def r2_gap(frame: pd.DataFrame) -> float:
    """Difference between the same-row single-factor R² values with intercepts."""
    oil, fx, y = frame.loc[:, list(H1_COLS)].to_numpy(float).T
    return _gap(oil, fx, y)


def _gap(oil: np.ndarray, fx: np.ndarray, y: np.ndarray) -> float:
    # R² = Pearson² for each one-factor fit with an intercept [D-089].
    return pearson(fx, y) ** 2 - pearson(oil, y) ** 2


def _bootstrap_gap(ctx: Analysis, d: pd.DataFrame, *, stress: bool = False) -> Estimate:
    columns = [*H1_COLS, "vol"] if stress else list(H1_COLS)
    d = d[columns].dropna()
    oil, fx, y = d.loc[:, list(H1_COLS)].to_numpy(float).T
    high = d["vol"].to_numpy() == 1 if stress else None

    def contrast(idx: np.ndarray) -> float:
        if high is None:
            return _gap(oil[idx], fx[idx], y[idx])
        yes, no = idx[high[idx]], idx[~high[idx]]
        return _gap(oil[yes], fx[yes], y[yes]) - _gap(oil[no], fx[no], y[no])

    draws = stationary_indices(
        len(d),
        pw_block_length(oil * y, fx * y),
        ctx.cfg.bootstrap.reps,
        np.random.default_rng(ctx.cfg.seed + int(stress)),
    )
    bounds = percentile_ci(np.array([contrast(indices) for indices in draws]), ctx.cfg.bootstrap.ci)
    return Estimate(contrast(np.arange(len(d))), *bounds, len(d), "stationary_bootstrap_paired_r2")


def _h1(ctx: Analysis, daily: pd.DataFrame) -> None:
    flags = pd.read_parquet(ctx.results_dir / "regimes/flags.parquet")
    flags["date"] = pd.to_datetime(flags["date"])
    d = daily.join(flags.set_index("date")[["vol"]], validate="one_to_one")
    metrics = {
        "h1.r2_diff.daily.n500_tri.fx_minus_oil": _bootstrap_gap(ctx, d),
        "h1.r2_diff_stress.daily.n500_tri.high_minus_low": _bootstrap_gap(ctx, d, stress=True),
    }
    ctx.write(
        H1_TABLE,
        pd.DataFrame(
            [
                {
                    "value": e.point,
                    "lo": e.ci_lo,
                    "hi": e.ci_hi,
                    "n": e.n,
                    "fact_id": ctx.fact(
                        fid, e, source=H1_TABLE, notes="D-069, D-089", unit="R² difference"
                    ),
                }
                for fid, e in metrics.items()
            ]
        ),
    )


def _paired_fx(ctx: Analysis) -> tuple[pd.DataFrame, pd.DataFrame]:
    # Recompute all returns from levels on the intersection to isolate the fixing clock.
    native = pd.read_parquet(paths.INTERIM_DIR / "usdinr_fred.parquet")
    native["date"] = pd.to_datetime(native["date"])
    rates = native.set_index("date")["value"].rename("dexinus")
    levels = ctx.frame(warmup=True).join(rates, how="inner", validate="one_to_one")
    main = pd.DataFrame(index=levels.index)
    for s in SERIES:
        main[f"r_{s}"] = log_ret(levels[s], levels[s].shift())
    alternative = main.copy()
    inr = levels["brent_usd"] * levels["dexinus"]
    alternative["r_brent_inr"] = log_ret(inr, inr.shift())
    alternative["r_usdinr"] = log_ret(levels["dexinus"], levels["dexinus"].shift())
    return main.loc[levels["in_sample"]], alternative.loc[levels["in_sample"]]


def _variant_row(
    sid: str, label: str, variant: str, base: Estimate, val: Estimate
) -> dict[str, object]:
    return {
        "stat_id": sid,
        "label": label,
        "variant": variant,
        "base": base.point,
        "base_lo": base.ci_lo,
        "base_hi": base.ci_hi,
        "base_n": base.n,
        "value": val.point,
        "ci_lo": val.ci_lo,
        "ci_hi": val.ci_hi,
        "n": val.n,
        "delta": val.point - base.point,
        "same_sign": bool(np.sign(base.point) == np.sign(val.point)),
        "within_ci": (base.ci_lo <= val.point <= base.ci_hi) if math.isfinite(base.ci_lo) else None,
    }


def _exhibit(ctx: Analysis) -> Iterator[dict[str, object]]:
    records = json.loads((ctx.staging_dir / "P02.json").read_text(encoding="utf-8"))["facts"]
    for pair, x in (("brent_n50", "brent_usd"), ("usdinr_n50", "usdinr")):
        for lag in ("lag_m1", "lag0", "lag_p1"):
            ids = [f"data.ffill_exhibit.{lag}.{pair}.{s}" for s in ("inner", "ffill")]
            inner, other = (facts.Fact.from_json(records[fid]) for fid in ids)

            def as_est(f: facts.Fact) -> Estimate:
                if f.ci_low is None or f.ci_high is None or f.n is None:
                    raise ValueError(f"P02 exhibit {f.id} is missing interval or sample size")
                return Estimate(float(f.value), f.ci_low, f.ci_high, f.n, f.method)

            code = {"lag_m1": "m1", "lag0": "0", "lag_p1": "1"}[lag]
            sid = (
                f"q1.corr.daily.{x}__n50_tri.pearson"
                if lag == "lag0"
                else (f"q3.leadlag.daily.{x}__n50_tri.lag{code}")
            )
            row = _variant_row(
                sid,
                f"{LABELS[x]} with Nifty 50 ({lag})",
                "forward_fill_exhibit",
                as_est(inner),
                as_est(other),
            )
            row.update(base_fact_id=ids[0], variant_fact_id=ids[1])
            yield row


def run(ctx: Analysis) -> None:
    """Write the fixed comparison grid and summarize the number of sign agreements."""
    audit = pd.read_csv(ctx.final_dir / "outlier_log.csv")
    source = "data/final/outlier_log.csv"
    for key, value in (("rows", len(audit)), ("excluded", int(audit["action"].ne("kept").sum()))):
        ctx.fact(
            f"data.outliers.{key}.daily.all",
            value,
            source=source,
            notes="D-041",
            kind="count",
            unit="rows",
        )
    ctx.fact(
        "context.fx_quote.daily.usdinr.unit",
        1,
        source="docs/data_sources.md",
        notes="USD/INR quote denominator [D-028, R-029].",
        kind="count",
        unit="US dollar",
    )
    daily = ctx.frame()
    _h1(ctx, daily)
    settings = ctx.cfg.robustness
    clip = tuple(map(float, settings["winsor"]))
    covid_start, covid_end = map(pd.Timestamp, settings["ex_covid"])
    ex_covid = daily.loc[~daily.index.to_series().between(covid_start, covid_end)]
    pre_2026 = daily.loc[: pd.Timestamp(settings["pre_2026_end"])]
    main_fx, alt_fx = _paired_fx(ctx)
    rows = []
    pri_delta = []

    def estimate(data: pd.DataFrame, x: str, y: str, method: Method = "pearson") -> Estimate:
        return corr_ci(
            data[f"r_{x}"],
            data[f"r_{y}"],
            method=method,
            level=ctx.cfg.bootstrap.ci,
            winsor=(clip[0], clip[1]),
        )

    for freq in ("daily", "weekly"):
        data = daily if freq == "daily" else ctx.frame(freq)
        for x, y in combinations(SERIES, 2):
            label = f"{freq.capitalize()} correlation of {LABELS[x]} with {LABELS[y]}"
            sid = f"q1.corr.{freq}.{x}__{y}.pearson"
            base = estimate(data, x, y)
            for method in ("spearman", "winsorized"):
                rows.append(_variant_row(sid, label, method, base, estimate(data, x, y, method)))
            if freq != "daily":
                continue
            if y in EQUITIES:
                px, py = x.replace("_tri", "_pri"), y.replace("_tri", "_pri")
                pri = estimate(daily, px, py)
                pri_delta.append(abs(pri.point - base.point))
                rows.append(_variant_row(sid, label, "pri", base, pri))
            rows.append(_variant_row(sid, label, "ex_covid", base, estimate(ex_covid, x, y)))
            rows.append(_variant_row(sid, label, "pre_2026", base, estimate(pre_2026, x, y)))
            if {x, y} & {"brent_inr", "usdinr"}:
                rows.append(
                    _variant_row(
                        sid,
                        label,
                        "dexinus_paired_calendar",
                        estimate(main_fx, x, y),
                        estimate(alt_fx, x, y),
                    )
                )
    fiscal, calendar = ctx.frame("annual_fy"), ctx.frame("annual_cy")
    for x, y in combinations(SERIES, 2):
        sid = f"q1.corr.annual_fy.{x}__{y}.pearson"
        label = f"Annual correlation of {LABELS[x]} with {LABELS[y]}"
        rows.append(
            _variant_row(
                sid, label, "calendar_year", estimate(fiscal, x, y), estimate(calendar, x, y)
            )
        )

    controls = ["r_brent_usd", "r_usdinr"]
    for y in EQUITIES:
        fits = {
            name: ols_hac(data[f"r_{y}"], data[controls])
            for name, data in (
                ("full", daily),
                ("ex_covid", ex_covid),
                ("pre_2026", pre_2026),
                ("dexinus_paired_calendar", alt_fx),
                ("paired_calendar_base", main_fx),
            )
        }
        clipped = daily[[f"r_{y}", *controls]].apply(
            lambda s: winsorize(s.to_numpy(float), clip[0], clip[1])
        )
        fits["winsorized"] = ols_hac(clipped[f"r_{y}"], clipped[controls])
        for x in controls:
            sid = f"q5.beta.daily.{y}.{x[2:]}_two_factor"
            label = f"Daily {LABELS[y]} beta on {LABELS[x[2:]]}"
            for variant in ("ex_covid", "pre_2026", "dexinus_paired_calendar", "winsorized"):
                reference = (
                    "paired_calendar_base" if variant == "dexinus_paired_calendar" else "full"
                )
                rows.append(
                    _variant_row(
                        sid, label, variant, fits[reference].beta(x), fits[variant].beta(x)
                    )
                )
    rows.extend(_exhibit(ctx))
    matrix = pd.DataFrame(rows)
    ctx.write(TABLE, matrix)
    summary = []
    for sid, group in matrix.groupby("stat_id", sort=False):
        label = str(group["label"].iloc[0])
        variants = len(group)
        agreements = int(group["same_sign"].sum())
        token = str(sid).replace(".", "_")
        summary.append(
            {
                "stat_id": sid,
                "label": label,
                "n_variants": variants,
                "n_same_sign": agreements,
                "n_variants_fact_id": ctx.fact(
                    f"robust.{token}.counts.n_variants",
                    variants,
                    kind="count",
                    unit="variants",
                    source=SUMMARY,
                    notes="D-071, D-089",
                ),
                "n_same_sign_fact_id": ctx.fact(
                    f"robust.{token}.counts.n_same_sign",
                    agreements,
                    kind="count",
                    unit="variants",
                    source=SUMMARY,
                    notes="D-071, D-089",
                ),
            }
        )
    ctx.write(SUMMARY, pd.DataFrame(summary))
    fid = ctx.fact(
        "robust.pri_max_abs_delta.daily.matrix",
        max(pri_delta),
        unit="correlation",
        source="robustness/pri_summary.parquet",
        notes="D-005, D-071",
    )
    ctx.write(
        "robustness/pri_summary.parquet",
        pd.DataFrame([{"max_abs_delta": max(pri_delta), "fact_id": fid}]),
    )
