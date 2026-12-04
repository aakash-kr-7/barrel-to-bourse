"""Evidence gates and the gate-to-language mapping (methodology.md §h) [D-062].

Shock-study gate (primary trigger, Nifty 500, holdout):

  G1  independent episodes >= 15
  G2  risk difference >= +10 pp
  G3  lower 95% bound of the risk difference > 0
  G4  the risk difference is > 0 at both robustness quantiles (P90, P97.5)
  G5  the risk difference is > 0 after removing the largest episode
  G6  the risk difference is > 0 when any single calendar year is left out

  ACT        all of G1..G6
  REVIEW     not ACT, but G2 and G4 (large and directionally consistent)
  MONITOR    neither, but the risk difference is > 0
  NO-ACTION  risk difference <= 0, or undefined (no trigger or no baseline)

Outcome codes registered as facts: NO-ACTION 0, MONITOR 1, REVIEW 2, ACT 3.
Hedge test: C beats S when the 95% interval of CVaR(C) - CVaR(S) lies below 0
(supported); point >= 0 is not supported; otherwise inconclusive.
Downside model: incremental skill when BSS vs the vol-only model > 0 with a
lower 95% bound > 0; otherwise "no incremental skill".
"""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from crn.stats._base import Estimate

OUTCOME_CODES = {"NO-ACTION": 0, "MONITOR": 1, "REVIEW": 2, "ACT": 3}
CODE_OUTCOMES = {v: k for k, v in OUTCOME_CODES.items()}

LANGUAGE = {
    "ACT": (
        "Act: when the primary trigger fires, cut equity beta with Nifty futures at the next "
        "NSE open, sized by the walk-forward beta."
    ),
    "REVIEW": (
        "Review: the trigger marks a materially higher loss risk but the evidence is not "
        "strong enough for a mechanical rule; convene a review when it fires."
    ),
    "MONITOR": (
        "Monitor: loss risk after triggers was higher in point terms only; no mechanical "
        "rebalancing."
    ),
    "NO-ACTION": ("No action: trigger days were not followed by higher loss risk out of sample."),
}


def _pos(v: float) -> bool:
    return isinstance(v, int | float) and math.isfinite(v) and v > 0


@dataclass(frozen=True)
class GateResult:
    outcome: str
    code: int
    language: str
    conditions: Mapping[str, bool] = field(default_factory=dict)
    values: Mapping[str, Any] = field(default_factory=dict)


def evaluate_shock_gate(
    rd: Estimate,
    n_episodes: int,
    robustness: Mapping[str, Any],
    gate_cfg: Mapping[str, Any],
    quantile_keys: tuple[str, str] = ("q90", "q975"),
) -> GateResult:
    """Apply G1..G6 and map to ACT / REVIEW / MONITOR / NO-ACTION [D-062]."""
    loyo = robustness.get("rd_loyo", {}) or {}
    c = {
        "G1_min_episodes": n_episodes >= int(gate_cfg["min_episodes"]),
        "G2_min_rd": math.isfinite(rd.point) and rd.point >= float(gate_cfg["min_rd_pp"]),
        "G3_ci_lower": math.isfinite(rd.ci_lo) and rd.ci_lo > float(gate_cfg["ci_lower_gt_pp"]),
        "G4_quantiles": all(_pos(robustness.get(f"rd_{k}", float("nan"))) for k in quantile_keys),
        "G5_excl_largest": _pos(robustness.get("rd_excl_largest", float("nan"))),
        "G6_loyo": bool(loyo) and all(_pos(v) for v in loyo.values()),
    }
    if all(c.values()):
        out = "ACT"
    elif c["G2_min_rd"] and c["G4_quantiles"]:
        out = "REVIEW"
    elif _pos(rd.point):
        out = "MONITOR"
    else:
        out = "NO-ACTION"
    vals = {
        "rd_pp": rd.point,
        "rd_ci_lo": rd.ci_lo,
        "rd_ci_hi": rd.ci_hi,
        "n_episodes": n_episodes,
        **{k: v for k, v in robustness.items() if k != "rd_loyo"},
        "rd_loyo": dict(loyo),
    }
    return GateResult(out, OUTCOME_CODES[out], LANGUAGE[out], c, vals)


def hedge_verdict(cvar_diff_c_minus_s: Estimate) -> str:
    """supported / not_supported / inconclusive for 'C reduces 5-day CVaR vs S'."""
    d = cvar_diff_c_minus_s
    if not math.isfinite(d.point):
        return "inconclusive"
    if math.isfinite(d.ci_hi) and d.ci_hi < 0:
        return "supported"
    if d.point >= 0:
        return "not_supported"
    return "inconclusive"


def downside_verdict(bss_vs_vol: Estimate) -> str:
    """'incremental_skill' only if BSS > 0 and its lower bound > 0, else 'no_incremental_skill'."""
    if _pos(bss_vs_vol.point) and _pos(bss_vs_vol.ci_lo):
        return "incremental_skill"
    return "no_incremental_skill"


VERDICT_CODES = {
    "not_supported": -1,
    "inconclusive": 0,
    "supported": 1,
    "no_incremental_skill": 0,
    "incremental_skill": 1,
}
