"""Deterministic routes and evidence formatting for the offline guided analyst."""

from __future__ import annotations

import calendar
import re
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date
from typing import Any

Result = dict[str, Any]
Dispatch = Callable[[str, dict[str, Any]], Result]
LABELS = {
    "brent_usd": "Brent USD",
    "brent_inr": "Brent INR",
    "usdinr": "USD/INR",
    "n500_tri": "Nifty 500 TRI",
    "n50_tri": "Nifty 50 TRI",
    "n500_pri": "Nifty 500 PRI",
    "n50_pri": "Nifty 50 PRI",
    "usd_broad": "Broad USD",
}
_MONTHS = {month.lower(): i for i, month in enumerate(calendar.month_name) if month}
_MONTHS.update({month.lower(): i for i, month in enumerate(calendar.month_abbr) if month})
_MONTH_PATTERN = "|".join(sorted(_MONTHS, key=len, reverse=True))
FX_NOTE = "USD/INR ↑ = rupee weaker."
POWER_NOTE = (
    "The frozen study has about 10 annual periods and about 40 post-2023 monthly periods. "
    "Usable returns can be fewer, so treat these estimates as descriptive when samples are small."
)
DATA_GAP = (
    "The compiled dataset has no FPI or other foreign-flow series, derivatives positioning, "
    "or intraday volume or tick data. The aligned closing levels and returns cannot answer "
    "a question that requires those inputs."
)
_MISSING = re.compile(
    r"\b(?:fpi|fii|foreign (?:portfolio |institutional )?(?:inflows?|outflows?|flows?|"
    r"investors?|investments?)|(?:derivatives? )?positioning|open interest|"
    r"intraday (?:trading )?volumes?|tick(?:[- ]by[- ]tick| data|s)?)\b"
)


@dataclass(frozen=True)
class AnalystContext:
    start_date: str
    end_date: str
    freq: str = "daily"
    index: str = "n500_tri"
    crude: str = "brent_usd"
    window: int = 60
    broad_usd: bool = False


def normalize(question: str) -> str:
    text = question.casefold().replace("–", "-").replace("−", "-")
    text = re.sub(r"\busd\s*[/ -]?\s*inr\b", "usdinr", text)
    text = re.sub(r"\bhedg(?:e[sd]?|ing)\b", "hedge", text)
    text = re.sub(r"\btrigger(?:s|ed|ing)?\b", "trigger", text)
    text = re.sub(r"\bcorrelat(?:ions?|es?|ed|ing)\b", "correlation", text)
    return re.sub(r"\s+", " ", text).strip()


def missing_scope(question: str) -> bool:
    return bool(_MISSING.search(normalize(question)))


def _dates(text: str, context: AnalystContext) -> dict[str, str]:
    explicit = re.findall(r"\b\d{4}-\d{2}-\d{2}\b", text)
    if len(explicit) >= 2:
        start, end = explicit[0], explicit[1]
    elif explicit:
        start = end = explicit[0]
    elif match := re.search(rf"\b({_MONTH_PATTERN})\s+(20\d{{2}})\b", text):
        month, year = _MONTHS[match[1]], int(match[2])
        start = date(year, month, 1).isoformat()
        end = date(year, month, calendar.monthrange(year, month)[1]).isoformat()
    elif match := re.search(r"\b(20\d{2})\s*(?:-|to|through)\s*(20\d{2}|\d{2})\b", text):
        start, end = (
            f"{match[1]}-01-01",
            f"{int(match[2]) + (2000 if len(match[2]) == 2 else 0)}-12-31",
        )
    elif match := re.search(r"\b(20\d{2})\b", text):
        start, end = f"{match[1]}-01-01", f"{match[1]}-12-31"
    else:
        start, end = context.start_date, context.end_date
    return {"start_date": start, "end_date": end}


def _series(text: str, context: AnalystContext) -> tuple[str, str, list[str]]:
    index_match = re.search(r"\bnifty\s*(500|50)\b", text)
    index = context.index
    if index_match:
        kind = "pri" if re.search(r"\b(?:pri|price index)\b", text) else "tri"
        index = f"n{index_match[1]}_{kind}"
    oil = (
        "brent_inr"
        if re.search(r"\bbrent(?:\s+crude)?\s+(?:in\s+)?(?:inr|rupees?)\b", text)
        else "brent_usd"
        if re.search(r"\bbrent(?:\s+crude)?\s+(?:in\s+)?(?:usd|dollars?)\b", text)
        else context.crude
    )
    factors = []
    if re.search(r"\b(?:brent|crude|oil)\b", text):
        factors.append(oil)
    if re.search(r"\b(?:rupee|usdinr|fx|exchange rate)\b", text):
        factors.append("usdinr")
    return index, oil, factors or [oil]


def estimate_text(estimate: Result, *, units: str = "", digits: int = 3) -> str:
    point = estimate.get("point")
    if point is None or estimate.get("ci_lo") is None or estimate.get("ci_hi") is None:
        count = estimate.get("n")
        return (
            f"Insufficient data for a 95% interval (n = {count:,})."
            if count is not None
            else ("Insufficient data for a 95% interval.")
        )
    return (
        f"**{point:+.{digits}f}{units}** (95% CI {estimate['ci_lo']:+.{digits}f} to "
        f"{estimate['ci_hi']:+.{digits}f}{units}; n = {estimate['n']:,})"
    )


def _hedge(tool: Dispatch, dates: dict[str, str], index: str) -> str:
    response = tool("run_hedge_comparison", {**dates, "index": index.replace("_pri", "_tri")})
    if response["status"] != "ok":
        return response["summary"]
    stats = response["stats"]
    tactical, standing = stats["tactical_c_vs_s"], stats["standing_b_vs_u"]
    cs, bu = tactical["cvar_difference_pp"], standing["cvar_difference_pp"]
    base, protected = standing["comparator"], standing["strategy"]
    meta = response["metadata"]
    scope = f"{meta['eval_start']} to {meta['eval_end']}"
    decision = (
        "The audited rule supported a switch."
        if tactical["switch"]
        else ("The audited rule kept the static hedge.")
    )
    return (
        f"**Tactical switch (C vs S).** {decision} {tactical['reason']} The change in five-session "
        f"tail loss was {estimate_text(cs, units=' percentage points', digits=2)}.\n\n"
        f"**Standing full-beta hedge (B vs U).** Five-session tail loss went from "
        f"{base['cvar5_5d_pct']:.2f}% to {protected['cvar5_5d_pct']:.2f}%, a change of "
        f"{estimate_text(bu, units=' percentage points', digits=2)}. Variance changed by "
        f"{standing['variance_change_pct']:+.2f}%. {standing['tradeoff']}\n\n"
        f"Evaluation range: {scope}. The standing hedge tests protection while the tactical "
        "comparison tests switching against a static hedge."
    )


def _monitoring(tool: Dispatch, dates: dict[str, str]) -> str:
    response = tool("get_market_snapshot", dates)
    if response["status"] != "ok":
        return response["summary"]
    stats = response["stats"]
    rule = stats["monitoring_rule"]
    if not rule:
        return "The published monitoring thresholds are unavailable in this checkout."
    signal = stats["stress_signal"]
    return (
        f"**Either condition turns on the published stress signal.** A trailing "
        f"{rule['rupee_window_sessions']}-session USD/INR log move of "
        f"**{rule['rupee_threshold_pct']:.2f}% or more**, or a daily Brent INR log move of "
        f"**{rule['brent_inr_threshold_pct']:.2f}% or more** in the last "
        f"{rule['brent_inr_lookback_sessions']} aligned sessions.\n\n"
        f"It was **{'on' if signal['active'] else 'off'}** as of {signal['as_of']}. "
        f"{FX_NOTE} The dashboard's VIX simulator is hypothetical."
    )


def _correlations(
    tool: Dispatch,
    dates: dict[str, str],
    factors: list[str],
    index: str,
    frequencies: list[str],
    controls: list[str],
) -> str:
    rows = []
    for freq in frequencies:
        for factor in factors:
            result = tool(
                "run_correlation",
                {
                    **dates,
                    "x": factor,
                    "y": index,
                    "freq": freq,
                    "controls": controls,
                },
            )
            estimate = result["stats"].get("correlation", result["stats"])
            rows.append(
                f"- {freq.capitalize()} {LABELS[factor]} × {LABELS[index]}: "
                f"{estimate_text(estimate)}"
            )
    notes = "\n\n" + FX_NOTE if "usdinr" in factors else ""
    if any(freq.startswith("annual") or freq == "monthly" for freq in frequencies):
        notes += "\n\n" + POWER_NOTE
    return "\n".join(rows) + notes


def _rolling(
    tool: Dispatch,
    dates: dict[str, str],
    factor: str,
    index: str,
    freq: str,
    window: int,
) -> str:
    result = tool(
        "run_rolling_correlation",
        {
            **dates,
            "x": factor,
            "y": index,
            "freq": freq,
            "window": window,
            "use_history": True,
        },
    )
    point = result["stats"].get("latest")
    if not point:
        power = " " + POWER_NOTE if freq.startswith("annual") or freq == "monthly" else ""
        return result["summary"] + power
    estimate = {**point, "point": point["rho"]}
    return (
        f"The latest {window}-{('session' if freq == 'daily' else 'period')} correlation in "
        f"the requested range was {estimate_text(estimate)} for {LABELS[factor]} × "
        f"{LABELS[index]}, ending {point['date']}. "
        "Earlier observations can enter the trailing window."
        + (f" {FX_NOTE}" if factor == "usdinr" else "")
        + (f" {POWER_NOTE}" if freq.startswith("annual") or freq == "monthly" else "")
    )


def _lead_lag(tool: Dispatch, dates: dict[str, str], factors: list[str], index: str) -> str:
    lines = []
    for factor in factors:
        result = tool("run_lead_lag", {**dates, "x": factor, "y": index, "max_lag": 20})
        rows = (row for row in result.get("data") or [] if row["point"] is not None)
        peak = max(rows, key=lambda row: abs(row["point"]), default=None)
        if peak:
            evidence = "exceeds" if peak["exceeds_familywise_band"] else "stays within"
            lines.append(
                f"- {LABELS[factor]} × {LABELS[index]}: largest absolute r at "
                f"**lag {peak['lag']:+d}**, {estimate_text(peak)}. It {evidence} "
                "the family-wise null band."
            )
        else:
            lines.append(f"- {LABELS[factor]}: {result['summary']}")
    return (
        "\n".join(lines) + "\n\nPositive lag means the factor is from an earlier common "
        "session than Nifty. Same-date inputs have different market clocks, and the associations "
        "do not establish causality or tradability."
        + (" " + FX_NOTE if "usdinr" in factors else "")
    )


def answer_guided(question: str, context: AnalystContext, tool: Dispatch) -> str:
    """Route common committee questions entirely through the registered Python tools."""
    text = normalize(question)
    if missing_scope(text):
        return DATA_GAP + (" " + POWER_NOTE if re.search(r"\b(?:annual|monthly)\b", text) else "")
    dates = _dates(text, context)
    index, oil, factors = _series(text, context)
    if re.search(r"\bhedge\b|\btactical switch\b|\bstanding full[- ]beta\b", text):
        return _hedge(tool, dates, index)
    if re.search(r"\b(?:trigger|monitoring|alert)\b", text):
        return _monitoring(tool, dates)
    if re.search(r"\b(?:lead|leads|lag|lags)\b", text):
        return _lead_lag(tool, dates, factors, index)

    frequencies = [
        freq
        for freq, pattern in (
            ("daily", r"\bdaily\b"),
            ("weekly", r"\bweekly\b"),
            ("monthly", r"\bmonthly\b"),
            ("annual_fy", r"\b(?:fiscal|financial) year\b|\bfy\b"),
            ("annual_cy", r"\bcalendar year\b|\bcy\b"),
        )
        if re.search(pattern, text)
    ]
    if not frequencies and re.search(r"\bannual\b", text):
        frequencies = ["annual_fy"]
    freq = frequencies[0] if frequencies else context.freq
    match = re.search(r"\b(\d{1,3})\s*[- ]\s*(day|session|period)s?\b", text)
    if "correlation" in text and (match or "rolling" in text):
        freq = "daily" if match and match[2] in ("day", "session") else freq
        window = int(match[1]) if match else context.window
        return _rolling(tool, dates, factors[0], index, freq, window)
    if "correlation" in text:
        controls = ["usd_broad"] if context.broad_usd or "control for broad usd" in text else []
        return _correlations(tool, dates, factors, index, frequencies or [freq], controls)
    if re.search(r"\b(?:beta|sensitivity|regression)\b", text):
        result = tool(
            "run_regression",
            {
                **dates,
                "target": index,
                "predictors": [oil, "usdinr", *(["usd_broad"] if context.broad_usd else [])],
                "freq": freq,
                "bootstrap_model_intervals": False,
            },
        )
        if result["status"] != "ok":
            return result["summary"] + (" " + POWER_NOTE if freq.startswith("annual") else "")
        betas = result["stats"]["model"]["betas"]
        answer = "\n".join(
            f"- {LABELS[factor]}: {estimate_text(betas[f'r_{factor}'], units='%')} of equity "
            "return per 1% factor move, holding the other factors fixed."
            for factor in (oil, "usdinr")
        )
        return (
            answer
            + "\n\n"
            + FX_NOTE
            + (" " + POWER_NOTE if freq.startswith("annual") or freq == "monthly" else "")
        )
    if re.search(r"\b(?:sample size|power|observations|dataset coverage)\b", text):
        result = tool("get_data", {**dates, "freq": freq, "columns": ["date"]})
        return result["summary"] + " " + POWER_NOTE
    return (
        "The Guided Question Runner covers correlations, rolling windows, lead–lag, "
        "sensitivities, monitoring triggers, sample coverage, and hedge comparisons. "
        "Try a starter question or configure an API key for free-form chat."
    )
