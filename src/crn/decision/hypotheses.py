"""Mechanical scoring of hypotheses H1-H6 from named facts (methodology.md §j) [D-069].

Every rule reads fact IDs listed in ``REQUIRED`` and returns one of
``supported`` / ``not_supported`` / ``inconclusive``. Template for a
directional claim with a 95% interval:
  supported      point in the expected direction AND the interval excludes 0 on that side
  not_supported  point opposite to the expected direction (or exactly 0)
  inconclusive   point in the expected direction but the interval includes 0
A missing fact gives ``inconclusive`` and is listed in ``missing``.
H1, H2, H3 feed the headline rule. All six are descriptive (full sample).
"""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Any

FREQS = ("daily", "weekly", "monthly")
IDX = "n500_tri"

# The fact-ID contract: the analysis layer must register these IDs.
REQUIRED: dict[str, list[str]] = {
    "H1": [f"h1.r2_diff.daily.{IDX}.fx_minus_oil"],
    "H1b": [f"h1.r2_diff_stress.daily.{IDX}.high_minus_low"],
    "H2": [f"q5.wald_p.{f}.{IDX}.two_factor" for f in FREQS]
    + [f"q5.aic.{f}.{IDX}.two_factor" for f in FREQS]
    + [f"q5.aic.{f}.{IDX}.brent_inr_only" for f in FREQS],
    "H3": [
        f"h3.corr.daily.brent_usd__{IDX}.demand",
        f"h3.corr.daily.brent_usd__{IDX}.supply",
        f"h3.corr_diff.daily.brent_usd__{IDX}.demand_minus_supply",
    ],
    "H4": [f"q3.leadlag_maxabs.daily.{x}__{IDX}.lags_2_20" for x in ("brent_usd", "usdinr")]
    + [f"q3.leadlag_band.daily.{x}__{IDX}.max_stat" for x in ("brent_usd", "usdinr")],
    "H5": [f"q4.beta_diff.daily.n500_minus_n50.{x}" for x in ("brent_usd", "usdinr")],
    "H6": [f"h6.abs_beta_diff.daily.{IDX}.brent_usd_2022_minus_2026"],
}


@dataclass(frozen=True)
class FactView:
    """Minimal view of a fact: value and optional interval."""

    value: float
    ci_low: float | None = None
    ci_high: float | None = None


@dataclass(frozen=True)
class Verdict:
    hypothesis: str
    verdict: str
    detail: Mapping[str, Any] = field(default_factory=dict)
    missing: tuple[str, ...] = ()


def directional(f: FactView | None, expect: int) -> str:
    """Template rule for one fact with an interval; expect = +1 or -1."""
    if f is None or not math.isfinite(f.value):
        return "inconclusive"
    if f.value * expect <= 0:
        return "not_supported"
    if f.ci_low is None or f.ci_high is None:
        return "inconclusive"
    if (expect > 0 and f.ci_low > 0) or (expect < 0 and f.ci_high < 0):
        return "supported"
    return "inconclusive"


def _get(
    facts: Mapping[str, FactView], ids: list[str]
) -> tuple[dict[str, FactView], tuple[str, ...]]:
    got = {i: facts[i] for i in ids if i in facts}
    return got, tuple(i for i in ids if i not in facts)


def h1(f: Mapping[str, FactView]) -> Verdict:
    """USD/INR explains more Nifty 500 variance than Brent-USD (R²_fx - R²_oil > 0)."""
    got, miss = _get(f, REQUIRED["H1"])
    return Verdict("H1", directional(got.get(REQUIRED["H1"][0]), +1), {}, miss)


def h1b(f: Mapping[str, FactView]) -> Verdict:
    """The FX-minus-oil R² gap is larger in high-volatility than in low-volatility regimes."""
    got, miss = _get(f, REQUIRED["H1b"])
    return Verdict("H1b", directional(got.get(REQUIRED["H1b"][0]), +1), {}, miss)


def h2(f: Mapping[str, FactView]) -> Verdict:
    """Two-factor beats Brent-INR at every frequency: Wald p < 0.05 AND lower AIC.
    supported = all three frequencies; not_supported = none; inconclusive otherwise."""
    got, miss = _get(f, REQUIRED["H2"])
    wins = 0
    detail = {}
    for fr in FREQS:
        p = got.get(f"q5.wald_p.{fr}.{IDX}.two_factor")
        a2 = got.get(f"q5.aic.{fr}.{IDX}.two_factor")
        a1 = got.get(f"q5.aic.{fr}.{IDX}.brent_inr_only")
        ok = (
            p is not None
            and a2 is not None
            and a1 is not None
            and p.value < 0.05
            and a2.value < a1.value
        )
        detail[fr] = bool(ok)
        wins += bool(ok)
    v = (
        "supported"
        if wins == 3 and not miss
        else ("not_supported" if wins == 0 and not miss else "inconclusive")
    )
    return Verdict("H2", v, detail, miss)


def h3(f: Mapping[str, FactView]) -> Verdict:
    """Crude-Nifty correlation is + on demand days and - on supply days: supported =
    difference (demand - supply) interval > 0 AND demand point > 0 AND supply point < 0."""
    got, miss = _get(f, REQUIRED["H3"])
    dm, sp, df = (got.get(i) for i in REQUIRED["H3"])
    base = directional(df, +1)
    if base == "supported" and not (dm and sp and dm.value > 0 and sp.value < 0):
        base = "inconclusive"
    return Verdict("H3", base, {}, miss)


def h4(f: Mapping[str, FactView]) -> Verdict:
    """No multi-day lead: for both Brent-USD and USD/INR, max |rho(k)| over k = 2..20
    stays at or below the max-statistic band. Any exceedance = not_supported."""
    got, miss = _get(f, REQUIRED["H4"])
    if miss:
        return Verdict("H4", "inconclusive", {}, miss)
    exceed = {
        x: got[f"q3.leadlag_maxabs.daily.{x}__{IDX}.lags_2_20"].value
        > got[f"q3.leadlag_band.daily.{x}__{IDX}.max_stat"].value
        for x in ("brent_usd", "usdinr")
    }
    return Verdict("H4", "not_supported" if any(exceed.values()) else "supported", exceed, miss)


def h5(f: Mapping[str, FactView]) -> Verdict:
    """The Nifty 500 - Nifty 50 spread loads on at least one factor (two-sided):
    supported if either beta difference's interval excludes 0; inconclusive otherwise."""
    got, miss = _get(f, REQUIRED["H5"])
    hit = any(
        v.ci_low is not None and v.ci_high is not None and (v.ci_low > 0 or v.ci_high < 0)
        for v in got.values()
    )
    return Verdict("H5", "supported" if hit else "inconclusive", {}, miss)


def h6(f: Mapping[str, FactView]) -> Verdict:
    """The 2026 crude beta is smaller in magnitude than 2022's: |b2022| - |b2026| > 0."""
    got, miss = _get(f, REQUIRED["H6"])
    return Verdict("H6", directional(got.get(REQUIRED["H6"][0]), +1), {}, miss)


RULES: dict[str, Callable[[Mapping[str, FactView]], Verdict]] = {
    "H1": h1,
    "H1b": h1b,
    "H2": h2,
    "H3": h3,
    "H4": h4,
    "H5": h5,
    "H6": h6,
}


def score_all(facts: Mapping[str, FactView]) -> dict[str, Verdict]:
    return {k: rule(facts) for k, rule in RULES.items()}


def views_from_store(store: Any) -> dict[str, FactView]:
    """FactView mapping from a crn.facts.FactStore (numeric facts only)."""
    out = {}
    for fid in store.ids():
        fa = store.fact(fid)
        if isinstance(fa.value, int | float):
            out[fid] = FactView(float(fa.value), fa.ci_low, fa.ci_high)
    return out
