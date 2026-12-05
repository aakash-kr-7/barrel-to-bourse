"""Generate the explain-every-number sheet (``docs/explain_every_number.md``) [D-113].

Scope: every fact the signed-off dashboard view shows, plus every fact the brief, the
slide spec, the headline, the commentary and the playbook quote. Each fact gets a card:
meaning, how it is computed, inputs, sample size, interval method, code location and
decisions. Cards come from family rules keyed on the fact-ID grammar [D-022]; the
glossary's hand-polished entries (``polish: true``) replace the generated meaning, method
and inputs for the numbers a committee reader meets first.

The output is itself a fact template: values enter as ``f()``/``ci()``/``nobs()`` tokens,
so ``crn docs render`` fills them from the frozen registry and numcheck verifies them.
The generator writes words only and never a number.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

import yaml

from crn import paths
from crn.facts import Fact, FactStore
from crn.templating import make_env

SENTINEL_RE = re.compile(r"⟦F:([^⟧#]+)(?:#[a-z_]+)?⟧")

# Templates whose quoted facts join the sheet: (directory, template, label in "Shown in").
QUOTING_TEMPLATES: tuple[tuple[str, str, str], ...] = (
    ("brief", "brief_template.html.j2", "brief"),
    ("slides", "SLIDE_SPEC.md", "slides"),
    ("docs", "headline.md", "headline"),
    ("docs", "commentary.md", "commentary"),
    ("docs", "playbook.md", "playbook"),
)

SERIES = {
    "brent_usd": "Brent in US dollars",
    "brent_inr": "Brent in rupees",
    "usdinr": "USD/INR",
    "n500_tri": "Nifty 500 TRI",
    "n50_tri": "Nifty 50 TRI",
    "n500": "Nifty 500",
    "n50": "Nifty 50",
    "spread": "the Nifty 500 minus Nifty 50 return spread",
}
SOURCES = {
    "brent_usd": "Brent spot, EIA [R-025]",
    "brent_inr": "Brent spot (EIA) times USD/INR (RBI, then FBIL)",
    "usdinr": "USD/INR reference rate, RBI to 2018-07-09 and FBIL after [R-028, R-029]",
    "n500": "Nifty 500 index, NSE Indices [R-030]",
    "n50": "Nifty 50 index, NSE Indices [R-030]",
}
REGIMES = {
    "fx_trend": ("the rupee in a weakening trend", "the rupee in a strengthening trend"),
    "oil_trend": ("Brent in a rising trend", "Brent in a falling trend"),
    "vol": ("high-volatility days", "low-volatility days"),
    "shock_type": ("a demand-led crude regime", "a supply-led crude regime"),
}
HEDGES = {
    "u": "the unhedged portfolio",
    "b": "the rolling-beta hedge",
    "c": "the stress-conditioned hedge",
    "s": "the static hedge matched to the conditioned hedge's average development notional",
}
MODELS = {
    "two_factor": "the two-factor model (Brent-USD and USD/INR)",
    "brent_inr_only": "the Brent-INR-only model",
    "brent_usd_only": "the Brent-USD-only model",
    "usdinr_only": "the USD/INR-only model",
}
FREQ = {"daily": "daily", "weekly": "weekly", "monthly": "monthly", "annual_fy": "financial-year"}
DAILY_RETURNS = (
    "Daily log returns times one hundred on common trading dates, computed after the inner "
    "join; no date is filled forward [D-002, D-003]."
)


@dataclass(frozen=True)
class Card:
    fact_id: str
    label: str
    meaning: str
    how: str
    inputs: str
    code: str
    decisions: str
    family: str


def _series_inputs(text: str) -> str:
    text = text.replace("two_factor", "brent_usd usdinr")
    found = [v for k, v in SOURCES.items() if re.search(rf"(?<![a-z0-9]){k}(?![0-9])", text)]
    return "; ".join(dict.fromkeys(found)) + "." if found else ""


def _pair(token: str) -> tuple[str, str]:
    x, _, y = token.partition("__")
    return SERIES.get(x, x), SERIES.get(y, y)


def interval_text(f: Fact) -> str:
    """Interval method in words (never a digit), from the fact's method string."""
    m = f.method.lower()
    if f.ci_low is None:
        return "None: a point value."
    if "hac_nw" in m or "newey" in m:
        return "Ninety-five per cent, Newey-West HAC standard errors, automatic lag [D-053]."
    if "episode-cluster" in m:
        return "Ninety-five per cent, episode-cluster bootstrap [D-061]."
    if "joint_date" in m:
        return "Ninety-five per cent, joint-date stationary bootstrap [D-077]."
    if "independent_year" in m:
        return "Ninety-five per cent, independent stationary bootstrap within each year [D-052]."
    if "forbes_rigobon" in m:
        return "Ninety-five per cent, stationary bootstrap of the adjusted correlation [D-057]."
    if f.id.startswith("decision.") and "bootstrap" in m:
        return "Ninety-five per cent, stationary bootstrap with a fixed mean block [D-066]."
    if "bootstrap" in m:
        return "Ninety-five per cent, stationary block bootstrap, percentile interval [D-052]."
    if "fisher" in m:
        return "Ninety-five per cent, Fisher z interval."
    return "Ninety-five per cent, as registered with the fact."


def _rule(f: Fact) -> Card:  # noqa: C901 - one branch per fact family, read top to bottom
    i = f.id
    p = i.split(".")
    fam = ".".join(p[:2])

    def card(label: str, meaning: str, how: str, inputs: str, code: str, dec: str) -> Card:
        return Card(i, label, meaning, how, inputs, code, dec, fam)

    if fam == "q1.corr":
        x, y = _pair(p[3])
        return card(
            f"Correlation, {x} with {y} ({FREQ.get(p[2], p[2])})",
            f"How closely {x} and {y} returns moved together over the full sample.",
            "Pearson correlation of the two return series on common dates.",
            DAILY_RETURNS + " " + _series_inputs(p[3]),
            "crn.analysis.q1:run; crn.stats.corr:corr_ci",
            "[D-002, D-003, D-006]",
        )
    if fam == "kpi.corr60":
        x, y = _pair(p[3])
        what = {
            "latest": "The latest sixty-session rolling correlation",
            "histmean": "The average of all sixty-session rolling correlations",
            "pctile": "Where the latest sixty-session correlation ranks in its own history",
        }[p[2]]
        return card(
            f"Sixty-session correlation, {x} with {y}: {p[2]}",
            f"{what} between {x} and {y}.",
            "Pearson correlation over a trailing window of sixty common sessions; the rank "
            "is the share of past windows at or below the latest value.",
            DAILY_RETURNS + " " + _series_inputs(p[3]),
            "crn.analysis.q2:run; crn.stats.rolling:rolling_corr",
            "[D-047, D-055, D-090]",
        )
    if fam == "q3.leadlag":
        x, y = _pair(p[3])
        lag = {
            "lag0": "on the same date",
            "lag1": f"{x} leading by one session",
            "lagm1": f"{y} leading by one session",
        }[p[4]]
        return card(
            f"Lead-lag correlation, {x} and {y}, {lag}",
            f"The correlation of {x} and {y} returns {lag}.",
            "Cross-correlation at the stated lag; significance is judged against a "
            "family-wise max-statistic bootstrap band across all lags.",
            DAILY_RETURNS + " " + _series_inputs(p[3]),
            "crn.analysis.q3:run; crn.stats.leadlag:cross_corr",
            "[D-012, D-013, D-054, D-086]",
        )
    if fam == "q3.tz_split":
        x, y = _pair(p[3])
        part = (
            "overnight (previous close to open)"
            if p[4] == "overnight"
            else "intraday (open to close)"
        )
        return card(
            f"Time-zone split, {x} slope on the {part} Nifty 500 return",
            f"How the {part} part of the Nifty 500 return moved with the previous day's "
            f"{x} return.",
            "OLS slope of the Nifty 500 overnight or intraday price-index return on the lagged "
            "factor return; separates cross-time-zone transmission from a same-day link.",
            DAILY_RETURNS + " Nifty 500 price index opens and closes. " + _series_inputs(p[3]),
            "crn.analysis.q3:run; crn.stats.regress:ols_hac",
            "[D-012, D-086, D-090]",
        )
    if fam == "q4.beta":
        idx, fac = SERIES[p[3]], SERIES[p[4]]
        return card(
            f"Slope of {idx} on {fac}",
            f"The {idx} move, in per cent, that coincided with a one per cent {fac} move.",
            "OLS slope of the daily index total-return log return on the factor return.",
            DAILY_RETURNS + " " + _series_inputs(p[3] + " " + p[4]),
            "crn.analysis.q4:run; crn.stats.regress:ols_hac",
            "[D-005, D-053, D-059]",
        )
    if fam == "q4.beta_diff":
        fac = SERIES[p[4]]
        return card(
            f"Slope difference, Nifty 500 minus Nifty 50, on {fac}",
            f"How much more (or less) the broad market moved with {fac} than large caps did.",
            "Slope of the paired daily spread (Nifty 500 minus Nifty 50 return) on the factor, "
            "which equals the difference of the two slopes on the same dates.",
            DAILY_RETURNS + " " + _series_inputs("n500 n50 " + p[4]),
            "crn.analysis.q4:run; crn.stats.spread:spread_regression",
            "[D-059, D-077]",
        )
    if fam == "q4.spreadcorr":
        x, y = _pair(p[3])
        return card(
            f"Correlation of {x} with {y} ({FREQ.get(p[2], p[2])})",
            f"Whether the broad-minus-large-cap spread moved with {y}.",
            "Pearson correlation of the spread return and the factor return at the stated "
            "frequency, using end-of-period values.",
            "End-of-period returns [D-004]. " + _series_inputs("n500 n50 " + p[3]),
            "crn.analysis.q4:run; crn.stats.corr:corr_ci",
            "[D-004, D-006, D-077]",
        )
    if fam == "context.sector_weight":
        sector = p[3].replace("_", " ")
        return card(
            f"{SERIES[p[2]]} weight in {sector}",
            f"The share of {SERIES[p[2]]} in {sector} companies, from the NSE factsheet.",
            "Read from the published factsheet; context for the spread, not an estimate.",
            "NSE Indices factsheets [R-030].",
            "crn.analysis.q4:run",
            "[D-059]",
        )
    if fam == "q5.beta":
        idx = SERIES[p[3]]
        name, _, regime = p[4].partition("__")
        for key, model in MODELS.items():  # noqa: B007 - used after break
            if name.endswith(key):
                fac = name[: -len(key) - 1]
                break
        else:  # pragma: no cover - grammar guard
            fac, model = name, name
        cond = ""
        if regime.startswith("vol_"):
            cond = " on " + REGIMES["vol"][0 if regime.endswith("1") else 1]
        return card(
            f"Slope of {idx} on {SERIES.get(fac, fac)}, {model}{cond}",
            f"The {idx} move, in per cent, that coincided with a one per cent "
            f"{SERIES.get(fac, fac)} move in {model}{cond}.",
            "OLS slope of the daily index total-return log return on the model's factor "
            "returns"
            + (", on days flagged with volatility known the day before" if cond else "")
            + ".",
            DAILY_RETURNS + " " + _series_inputs(p[3] + " " + fac),
            "crn.analysis.q5:run; crn.stats.regress:q5_specs",
            "[D-005, D-011, D-053]" + (" [D-056]" if cond else ""),
        )
    if fam in {"q5.r2", "q5.adjr2", "q5.aic", "q5.bic", "q5.oosr2"}:
        idx, model = SERIES[p[3]], MODELS[p[4]]
        fit = {
            "q5.r2": ("R-squared", "Share of daily index return variance the model accounts for."),
            "q5.adjr2": ("Adjusted R-squared", "R-squared penalised for the number of factors."),
            "q5.aic": ("AIC", "Akaike information criterion; lower is better within one index."),
            "q5.bic": ("BIC", "Bayesian information criterion; lower is better within one index."),
            "q5.oosr2": (
                "Out-of-sample R-squared",
                "Fit on data the model had not seen: re-estimated each month on an expanding "
                "window and scored on the next month.",
            ),
        }[fam]
        return card(
            f"{fit[0]}, {idx}, {model}",
            fit[1],
            "From the OLS fit of the nested Q5 models on identical dates."
            if fam != "q5.oosr2"
            else "Expanding-window, monthly re-estimation [D-078].",
            DAILY_RETURNS + " " + _series_inputs(p[3] + " " + p[4]),
            "crn.analysis.q5:run; crn.stats.oos:oos_r2_expanding"
            if fam == "q5.oosr2"
            else "crn.analysis.q5:run; crn.stats.regress:q5_specs",
            "[D-011, D-078]" if fam == "q5.oosr2" else "[D-011]",
        )
    if fam in {"q5.wald_p", "q5.wald_stat"}:
        return card(
            f"Wald test, two-factor model against Brent-INR, {SERIES[p[3]]} ({p[2]})",
            "Tests whether the rupee and crude-in-dollars slopes are equal, which is what "
            "pricing crude in rupees assumes. A small p-value rejects Brent-INR as enough.",
            "Wald test of equal slopes in the two-factor model with Newey-West HAC covariance.",
            DAILY_RETURNS + " " + _series_inputs(p[3] + " brent_usd usdinr"),
            "crn.analysis.q5:run; crn.stats.regress:wald_equal",
            "[D-011, D-053, D-094]",
        )
    if fam == "q5.var":
        what = {
            "share_fx": "Share of Brent-INR return variance that comes from the rupee leg.",
            "share_oil": "Share of Brent-INR return variance that comes from the dollar crude leg.",
            "corr": "Correlation of Brent-INR and Brent-USD returns.",
            "ratio": "Ratio of rupee-leg variance to crude-leg variance.",
        }[p[4]]
        return card(
            "Brent-INR variance anatomy: " + p[4].replace("_", " "),
            what,
            "Decomposes the Brent-INR log return into its Brent-USD and USD/INR legs and "
            "splits the variance, covariance term included.",
            DAILY_RETURNS + " " + _series_inputs("brent_usd usdinr"),
            "crn.analysis.q5:run; crn.stats.variance:brent_inr_anatomy",
            "[D-076]",
        )
    if fam in {"regime.beta", "regime.corr"}:
        reg, _, state = p[2].rpartition("_")
        hi = state == "hi"
        x, y = _pair(p[3])
        kind = "slope" if fam == "regime.beta" else "correlation"
        adj = " (Forbes-Rigobon adjusted)" if p[4] == "fr" else ""
        return card(
            f"{kind.capitalize()} of {y} on {x} on {REGIMES[reg][0 if hi else 1]}{adj}",
            f"The {kind} on {REGIMES[reg][0 if hi else 1]} only.",
            "Estimated on the days in the regime; regime flags use information to the day "
            "before [D-056]."
            + (
                " Adjusted for higher volatility in the high state; sensitivity only [D-057]."
                if adj
                else ""
            ),
            DAILY_RETURNS + " " + _series_inputs(p[3]),
            "crn.analysis.regimes:run; crn.stats.regimes:conditional_corr",
            "[D-056, D-057, D-091]",
        )
    if fam in {"regime.diff", "regime.diffp"}:
        reg = p[2]
        x, y = _pair(p[3])
        kind = "slope" if p[4] == "beta" else "correlation"
        hi_name, lo_name = REGIMES[reg]
        if fam == "regime.diffp":
            return card(
                f"Bootstrap p-value, {kind} difference, {hi_name} minus {lo_name}, {x}",
                "How unusual the regime difference would be if there were none; descriptive "
                "only, not a confirmatory test [D-070].",
                "Share of bootstrap differences on the other side of zero, doubled.",
                DAILY_RETURNS + " " + _series_inputs(p[3]),
                "crn.analysis.regimes:run; crn.stats.regimes:regime_difference",
                "[D-057, D-070]",
            )
        return card(
            f"{kind.capitalize()} difference, {hi_name} minus {lo_name}: {y} on {x}",
            f"How much the {kind} of {y} on {x} differed between {hi_name} and {lo_name}.",
            "Difference of the two regime estimates; interval from resampling dates with "
            "their regime labels.",
            DAILY_RETURNS + " " + _series_inputs(p[3]),
            "crn.analysis.regimes:run; crn.stats.regimes:regime_difference",
            "[D-056, D-057, D-091]",
        )
    if fam == "regime.h6":
        year = p[4].rsplit("_", 1)[1]
        return card(
            f"Crude slope of the Nifty 500 in {year}",
            f"The Nifty 500 move per one per cent Brent-USD move within calendar {year}.",
            "OLS slope on the year's common dates; part of the H6 policy-dampening contrast.",
            DAILY_RETURNS + " " + _series_inputs("brent_usd n500"),
            "crn.analysis.regimes:yearly_crude_beta_contrast",
            "[D-069, D-098]",
        )
    if fam == "h6.abs_beta_diff":
        return card(
            "H6 contrast: absolute crude slope, 2022 minus 2026",
            "Whether crude's slope on the market was smaller in 2026 than in 2022, as policy "
            "dampening would imply.",
            "Difference of the absolute yearly slopes; each year resampled independently.",
            DAILY_RETURNS + " " + _series_inputs("brent_usd n500"),
            "crn.analysis.regimes:yearly_crude_beta_contrast",
            "[D-069, D-098]",
        )
    if fam in {"h3.corr", "h3.corr_diff"}:
        return card(
            "H3 shock-type correlation: " + p[4].replace("_", " "),
            "Correlation of Brent-USD and Nifty 500 returns on days the classifier labels "
            "demand-led or supply-led, or the gap between them.",
            "Days are labelled by the signs of the same-day Brent-USD return and VIX change "
            "outside development dead-bands; descriptive buckets, not identified shocks.",
            DAILY_RETURNS
            + " VIX change, Cboe [R-032], aggregates only. "
            + _series_inputs("brent_usd n500"),
            "crn.analysis.regimes:run; crn.stats.shocktype:classify",
            "[D-058, D-069, D-095]",
        )
    if fam == "h1.r2_diff":
        return card(
            "H1: R-squared of the rupee-only model minus the crude-only model",
            "How much more of the daily Nifty 500 variance the rupee explains than crude does.",
            "Difference of the two one-factor R-squared values on identical dates; paired "
            "bootstrap interval.",
            DAILY_RETURNS + " " + _series_inputs("brent_usd usdinr n500"),
            "crn.analysis.robustness:run; crn.analysis.robustness:r2_gap",
            "[D-069, D-089, D-093]",
        )
    if fam == "controls.beta":
        which = "with" if p[4].endswith("controlled") else "without"
        return card(
            f"Rupee slope of the Nifty 500 {which} a same-day VIX control",
            f"The one-factor rupee slope on dates with VIX data, {which} the same-day VIX "
            "change in the regression.",
            "OLS with Newey-West HAC errors; the VIX control is descriptive, since VIX and "
            "the market move on the same day.",
            DAILY_RETURNS + " VIX change, Cboe [R-032]. " + _series_inputs("usdinr n500"),
            "crn.analysis.controls:control_estimates",
            "[D-075]",
        )
    if fam == "headline.key_ci_lo" or fam == "headline.key_ci_hi":
        end = "Lower" if fam.endswith("lo") else "Upper"
        return card(
            f"{end} end of the headline interval",
            f"{end} end of the headline coefficient's interval.",
            "Registered at the headline freeze so the brief and slides can quote it.",
            "Same model and rows as the headline coefficient.",
            "crn.decision.headline:run",
            "[D-068, D-111]",
        )
    if p[0] == "data":
        return card(
            "Dataset: " + " ".join(p[1:]).replace("_", " "),
            {
                "data.analytical_cutoff": "The last date on which all four core series exist.",
                "data.native_latest": "The latest native observation date of the series.",
                "data.panel": "Number of common trading dates in the analysis sample.",
            }.get(fam, "A dataset count or date."),
            "From the alignment step: native latest dates, common calendar and inner join.",
            "The raw publisher snapshots listed in the data dictionary.",
            "crn.align.pipeline:build_align",
            "[D-003, D-031, D-044]",
        )
    if p[0] == "protocol":
        what = {
            "protocol.threshold": "The development-sample quantile that defines a crude shock "
            "day in rupees.",
            "protocol.stress_fx20": "The development-sample ninetieth percentile of the "
            "twenty-session USD/INR return; above it the rupee stress state is on.",
            "protocol.loss_threshold": "The next-week return at or below which a week counts "
            "as a loss, measured from the next NSE open to the close five sessions later.",
            "protocol.gate_min_rd": "The minimum risk difference the shock gate requires.",
        }.get(fam, "A frozen protocol constant.")
        label = {
            "protocol.threshold": "Crude-shock threshold: Brent-INR daily return",
            "protocol.stress_fx20": "Rupee stress threshold: twenty-session USD/INR return",
            "protocol.loss_threshold": "Next-week loss threshold",
            "protocol.gate_min_rd": "Minimum risk difference for the shock gate",
        }.get(fam, "Protocol constant")
        return card(
            label,
            what,
            "Fixed on development data (2016-04-01 to 2023-12-31) and frozen before the holdout "
            "was read.",
            "Development rows of the aligned panel.",
            "crn.decision.calibrate:compute",
            "[D-014, D-060, D-063, D-072]",
        )
    if fam == "context.cost":
        return card(
            "Securities transaction tax on the sale of an index future",
            "The statutory STT rate on the sell leg of an index future, by effective date.",
            "Read from the dated STT schedule; not estimated.",
            "Finance Act schedule [R-037].",
            "crn.decision.costs:trade_costs",
            "[D-033, D-064]",
        )
    if p[0] == "decision":
        return _decision_card(f, card)
    return card(
        i,
        "See the fact's method and notes.",
        f.method and "Registered method; see the source table.",
        "",
        "",
        "",
    )


def _decision_card(f: Fact, card: Callable[..., Card]) -> Card:
    p = f.id.split(".")
    metric = p[2]
    shock = (
        "crn.decision.runner:run_shock; crn.decision.shock_study:shock_effect",
        "[D-060, D-061, D-062, D-073]",
    )
    hedge = (
        "crn.decision.runner:run_hedge; crn.decision.hedge_oos:metrics",
        "[D-063, D-064, D-066]",
    )
    model = (
        "crn.decision.runner:run_downside; crn.decision.downside_model:evaluate",
        "[D-065, D-066]",
    )
    holdout = "Holdout rows, 2024-01-01 to the analytical cutoff; run once [D-014, D-103]. "
    if metric.startswith("shock_") or metric == "power_at_min_rd":
        what = {
            "shock_rd": "Risk difference: the next-week loss rate after trigger days minus the "
            "rate on ordinary days.",
            "shock_rd_ci_lo": "Lower end of the risk difference's interval; the gate's "
            "deciding value.",
            "shock_p_trig": "Share of trigger days followed by a next-week loss.",
            "shock_p_base": "Share of ordinary days followed by a next-week loss.",
            "shock_episodes": "Number of independent trigger episodes after chaining overlapping "
            "outcome windows.",
            "shock_trig_days": "Number of eligible trigger days.",
            "shock_trig_days_year": "Trigger days in one calendar year (descriptive).",
            "shock_rd_excl_largest": "Risk difference after dropping the largest episode.",
            "shock_rd_loyo": "Risk difference after leaving out one holdout year.",
            "shock_rd_q90": "Risk difference using the lower registered trigger quantile.",
            "shock_rd_q975": "Risk difference using the higher registered trigger quantile.",
            "power_at_min_rd": "Power of the shock test to detect the minimum risk difference, "
            "projected from development data.",
        }.get(metric, "Shock-study statistic.")
        code, dec = shock
        if metric == "power_at_min_rd":
            code = "crn.decision.shock_study:power_summary"
        if metric == "shock_trig_days_year":
            label = f"Shock study: trigger days in {p[4].lstrip('y')}, {SERIES.get(p[3], p[3])}"
        elif metric == "shock_rd_loyo":
            label = f"Shock study: risk difference omitting {p[4].lstrip('y')}, {SERIES[p[3]]}"
        elif metric in {"shock_rd_excl_largest", "shock_rd_q90", "shock_rd_q975"}:
            label = f"Shock study: {what.removesuffix('.')}, {SERIES[p[3]]}"
        else:
            label = (
                f"Shock study: {metric.replace('_', ' ')} "
                f"({p[4]} trigger, {SERIES.get(p[3], p[3])})"
            )
        return card(
            label,
            what,
            "Trigger: a Brent-INR daily return at or above its development quantile. Outcome: "
            "the price-index return from the next NSE open to the close five sessions later.",
            holdout + _series_inputs("brent_inr " + p[3]),
            code,
            dec,
        )
    if metric.startswith("hedge_"):
        strat = HEDGES.get(p[4], "")
        what = {
            "hedge_cvar": "Expected shortfall (average of the worst five-session returns) "
            f"for {strat}.",
            "hedge_cvar_c_minus_s": "Tail loss of the conditioned hedge minus the static hedge; "
            "below zero would favour the conditioned hedge.",
            "hedge_cvar_c_minus_s_point": "The same tail-loss difference under an alternative "
            "non-STT cost assumption.",
            "hedge_cvar_c_minus_u": "Tail loss of the conditioned hedge minus the unhedged "
            "portfolio.",
            "hedge_vol": f"Annualised volatility of {strat}, net of costs.",
            "hedge_vol_c_minus_s": "Volatility of the conditioned hedge minus the static hedge.",
            "hedge_vol_c_minus_u": "Volatility of the conditioned hedge minus the unhedged "
            "portfolio.",
            "hedge_cost_drag": f"Annual trading-cost drag of {strat}, per cent of NAV.",
            "hedge_notional": f"Average short futures notional of {strat}, as a share of NAV.",
            "hedge_stress_share": "Share of holdout sessions with the rupee stress state on.",
        }.get(metric, "Hedge-test statistic.")
        return card(
            "Hedge test: " + metric.replace("_", " ") + (f", {strat}" if strat else ""),
            what,
            "Walk-forward simulation on native NSE sessions with Nifty futures (proxied by the "
            "Nifty 50 price index), dated STT and a labelled non-STT cost assumption.",
            holdout + _series_inputs("n500 n50 usdinr brent_inr"),
            *hedge,
        )
    if metric.startswith("downside_"):
        what = {
            "downside_auc": "Ranking skill: the chance a loss week gets a higher predicted "
            "probability than a non-loss week; one half is no skill.",
            "downside_bss_vs_vol": "Brier skill score against a volatility-only benchmark; "
            "above zero is skill.",
            "downside_bss_vs_vol_pct": "The same Brier skill score, in per cent.",
            "downside_bss_vs_clim": "Brier skill score against the base rate.",
        }.get(metric, "Downside-model statistic.")
        return card(
            "Downside model: " + metric.replace("_", " "),
            what,
            "Regularised logistic model of next-week loss, fitted on development rows only and "
            "scored once on the holdout.",
            holdout + _series_inputs("brent_usd usdinr n500"),
            *model,
        )
    if metric.startswith("replay_"):
        return card(
            "Replay: " + metric.replace("_", " "),
            "A value from the replay of the largest holdout shock episode.",
            "Replays the frozen rules day by day through the selected episode.",
            holdout + _series_inputs("brent_inr n500"),
            "crn.decision.runner:run_replay",
            "[D-067, D-110]",
        )
    if metric.startswith("cost_"):
        return card(
            "Round-trip cost of an index-future trade",
            "Base round-trip cost in basis points: STT on the sell leg plus the labelled "
            "non-STT assumption on both legs.",
            "From the dated STT schedule and the cost assumptions.",
            "Finance Act schedule [R-037]; cost assumptions in the study configuration.",
            "crn.decision.costs:trade_costs",
            "[D-033, D-064]",
        )
    if metric.startswith("shocktype_"):
        return card(
            "Shock-type correlation gap on unseen data",
            "Demand-minus-supply correlation of Brent-USD and Nifty 500 on holdout rows.",
            "The H3 classifier applied with development dead-bands to holdout rows.",
            holdout + _series_inputs("brent_usd n500"),
            "crn.decision_report.runner:report_shocktype",
            "[D-058, D-101]",
        )
    if metric.startswith("gate"):
        return card(
            "Shock gate outcome",
            "The pre-registered gate's verdict: act, review, monitor or no action.",
            "Six conditions on the holdout shock study, mapped to fixed language.",
            holdout,
            "crn.decision.gate:evaluate_shock_gate",
            "[D-062]",
        )
    return card(metric.replace("_", " "), "Decision-layer statistic.", "", holdout, "", "[D-103]")


def quoted_ids(store: FactStore, root: Path) -> dict[str, set[str]]:
    """Fact IDs and where they are shown: dashboard sections plus quoting templates."""
    from crn.report.render import doc_context
    from crn.verify.parity import default_fact_ids

    shown: dict[str, set[str]] = {}
    for section, ids in default_fact_ids(paths.DASHBOARD_DATA_DIR).items():
        for fid in ids:
            shown.setdefault(fid, set()).add(f"dashboard ({section})")
    ctx = doc_context(root)
    for tdir, name, label in QUOTING_TEMPLATES:
        src = root / tdir / name
        if not src.exists():
            continue
        env = make_env(store, check_mode=True, template_dirs=[src.parent, root / "docs"])
        text = env.get_template(name).render(**ctx)
        for fid in SENTINEL_RE.findall(text):
            shown.setdefault(fid, set()).add(label)
    # Facts the dashboard reads by a composed ID (the level cards) are not found by the
    # scan above; the glossary names where they are shown (MP-07).
    for fid, entry in load_glossary(root / "docs" / "fact_glossary.yaml").items():
        labels = entry.get("shown_in") or []
        for label in labels if isinstance(labels, list) else []:
            if fid in store:
                shown.setdefault(fid, set()).add(str(label))
    return shown


def load_glossary(path: Path | None = None) -> dict[str, dict[str, object]]:
    p = path or (paths.ROOT / "docs" / "fact_glossary.yaml")
    return dict(yaml.safe_load(p.read_text(encoding="utf-8"))["facts"])


def cards(
    store: FactStore, ids: Iterable[str], glossary: dict[str, dict[str, object]]
) -> list[Card]:
    out = []
    for fid in ids:
        c = _rule(store.fact(fid))
        g = glossary.get(fid, {})
        if g.get("polish"):
            c = Card(
                fid,
                c.label,
                str(g.get("meaning", c.meaning)),
                str(g.get("how", c.how)),
                str(g.get("inputs", c.inputs)),
                str(g.get("code", c.code)),
                str(g.get("decisions", c.decisions)),
                c.family,
            )
        out.append(c)
    return out


def _value_line(f: Fact) -> str:
    q = f'"{f.id}"'
    s = f"{{{{ f({q}) }}}}"
    if f.ci_low is not None and f.ci_high is not None:
        s += f" ({{{{ ci({q}) }}}})"
    if f.n is not None:
        s += f"; n = {{{{ nobs({q}) }}}}"
    return s


FAMILY_TITLES = (
    ("headline", "Headline"),
    ("q5", "Q5: crude in rupees, or crude and the rupee separately"),
    ("q1", "Q1: correlations"),
    ("kpi", "Q2: rolling correlations"),
    ("q3", "Q3: lead, lag and time zones"),
    ("q4", "Q4: broad market against large caps"),
    ("context", "Context: sector weights and costs"),
    ("regime", "Regimes"),
    ("h1", "Hypotheses"),
    ("h3", "Hypotheses"),
    ("h6", "Hypotheses"),
    ("controls", "Controls"),
    ("data", "Dataset"),
    ("protocol", "Frozen protocol constants"),
    ("decision", "Decision tests on unseen data"),
)


def render_sheet(
    store: FactStore, shown: dict[str, set[str]], glossary: dict[str, dict[str, object]]
) -> str:
    ids = sorted(fid for fid in shown if fid in store)
    polished = [fid for fid in glossary if glossary[fid].get("polish") and fid in shown]
    rest = [fid for fid in ids if fid not in polished]
    lines = [
        "# Explain every number",
        "",
        "USD/INR is INR per 1 USD; a positive return means the rupee weakens.",
        "",
        "One card for every number on the dashboard's signed-off view, the brief and the",
        "slides. Each card gives the value from the frozen fact registry, its meaning, how it",
        "is computed, its inputs, the sample size, the interval method, the code that",
        "produces it and the decisions behind it. The first section holds the numbers a",
        "committee reader meets first, explained by hand; the rest are generated from the",
        "fact-ID grammar and the registry and checked by the same number gate as every",
        "other document [D-022, D-023, D-113].",
        "",
        "Generated by `uv run crn docs explain`; edit `docs/fact_glossary.yaml` or",
        "`crn.report.explain`, not this file.",
        "",
        "## The numbers a reader meets first",
        "",
    ]
    lines += _cards_md(store, cards(store, polished, glossary), shown)
    title_for = dict(FAMILY_TITLES)
    groups: dict[str, list[str]] = {}
    for fid in rest:
        groups.setdefault(title_for.get(fid.split(".")[0], "Other"), []).append(fid)
    order = list(dict.fromkeys(t for _, t in FAMILY_TITLES)) + ["Other"]
    for title in order:
        if title not in groups:
            continue
        lines += [f"## {title}", ""]
        lines += _cards_md(store, cards(store, groups[title], glossary), shown)
    return "\n".join(lines).rstrip() + "\n"


def _cards_md(store: FactStore, cs: list[Card], shown: dict[str, set[str]]) -> list[str]:
    out: list[str] = []
    for c in cs:
        f = store.fact(c.fact_id)
        out += [
            f"### {c.label}",
            "",
            f"`{c.fact_id}`",
            "",
            f"- **Value:** {_value_line(f)}",
            f"- **Meaning:** {c.meaning}",
            f"- **How:** {c.how}",
            f"- **Inputs:** {c.inputs}",
            f"- **Interval:** {interval_text(f)}",
            f"- **Code:** `{c.code}`" if c.code else "- **Code:** see the source table",
            f"- **Decisions:** {c.decisions}",
            f"- **Shown in:** {', '.join(sorted(shown.get(c.fact_id, set())))}",
            "",
        ]
    return out


def write(store: FactStore, root: Path | None = None) -> tuple[Path, int]:
    r = root or paths.ROOT
    shown = quoted_ids(store, r)
    glossary = load_glossary(r / "docs" / "fact_glossary.yaml")
    text = render_sheet(store, shown, glossary)
    out = r / "docs" / "explain_every_number.md"
    out.write_text(text, encoding="utf-8", newline="\n")
    return out, sum(1 for fid in shown if fid in store)
