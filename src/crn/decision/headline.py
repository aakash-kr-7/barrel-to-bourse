"""The pre-registered headline selection rule, as code (methodology.md §h.5) [D-068].

Inputs are named facts only (hypothesis verdicts are computed from facts by
crn.decision.hypotheses; decision outcomes come from the holdout facts).
Branches are tested in order; the first match wins.

  A "rupee_not_crude"   H1 supported AND H2 supported
  B "classify_shock"    H3 supported
  C "signal_passed"     shock gate = ACT, OR the hedge test is supported
                        (C reduces 5-day CVaR vs S with the interval below 0)
  D "monitor"           everything else

The ACTION attached to branches A and B is capped by the decision evidence:
gate ACT or hedge supported -> "hedge" language; gate REVIEW -> "review";
otherwise -> "monitor, no mechanical rebalance". Branch C is the only branch
whose action is "act"; branch D always says monitor.
Every branch names the fact IDs that fill its sentence (one number, one CI).
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from crn.decision import hypotheses as H
from crn.decision.gate import CODE_OUTCOMES
from crn.decision.hypotheses import FactView

IDX = H.IDX

GATE_CODE_ID = "decision.holdout.gate_code.n500.primary"
HEDGE_CVAR_ID = "decision.holdout.hedge_cvar_c_minus_s.n500_tri.base"
SHOCK_RD_ID = "decision.holdout.shock_rd.n500.primary"
BETA_FX_ID = f"q5.beta.daily.{IDX}.usdinr_two_factor"
CORR_FULL_ID = f"q1.corr.daily.brent_usd__{IDX}.pearson"
ROLL_MIN_ID = f"q2.rolling60_min.daily.brent_usd__{IDX}.full"
ROLL_MAX_ID = f"q2.rolling60_max.daily.brent_usd__{IDX}.full"
VAR_RED_ID = "decision.holdout.hedge_var_reduction.n500_tri.b_vs_u"

TEMPLATES = {
    "rupee_not_crude": (
        "It's the rupee, not crude: a 1% rupee fall coincided with a {{ f('"
        + BETA_FX_ID
        + "') }}% "
        "Nifty 500 move (95% CI shown with the fact); crude's effect changes sign with the type "
        "of shock, so {action}."
    ),
    "classify_shock": (
        "The average crude-Nifty correlation of {{ f('"
        + CORR_FULL_ID
        + "') }} hides two opposite regimes: "
        "{{ f('h3.corr.daily.brent_usd__" + IDX + ".demand') }} in demand-led moves and "
        "{{ f('h3.corr.daily.brent_usd__"
        + IDX
        + ".supply') }} in supply shocks. Classify the shock before "
        "you hedge; {action}."
    ),
    "signal_passed": (
        "A rupee-priced crude shock raised the chance of a 2% Nifty 500 loss over the next week by "
        "{{ f('" + SHOCK_RD_ID + "') }} out of sample; act on the trigger with Nifty futures."
    ),
    "monitor": (
        "Correlations are real but unstable: the 60-day crude-Nifty correlation has ranged from "
        "{{ f('"
        + ROLL_MIN_ID
        + "') }} to {{ f('"
        + ROLL_MAX_ID
        + "') }}, and a beta hedge cut variance by "
        "{{ f('" + VAR_RED_ID + "') }} out of sample. Monitor; don't mechanically rebalance."
    ),
}

BRANCH_FACTS = {
    "rupee_not_crude": [BETA_FX_ID],
    "classify_shock": [
        CORR_FULL_ID,
        f"h3.corr.daily.brent_usd__{IDX}.demand",
        f"h3.corr.daily.brent_usd__{IDX}.supply",
    ],
    "signal_passed": [SHOCK_RD_ID],
    "monitor": [ROLL_MIN_ID, ROLL_MAX_ID, VAR_RED_ID],
}

ACTIONS = {
    "hedge": (
        "hedge rupee-led drawdowns with Nifty futures when the stress signal fires, "
        "not oil headlines"
    ),
    "review": "treat rupee-led stress as a trigger to review exposure, not as a mechanical rule",
    "monitor": "monitor rupee-led stress; the decision tests do not support a mechanical rebalance",
}


@dataclass(frozen=True)
class Headline:
    branch: str
    action_key: str
    template: str
    fact_ids: tuple[str, ...]
    verdicts: Mapping[str, str] = field(default_factory=dict)
    gate: str = "NO-ACTION"
    hedge: str = "inconclusive"
    missing: tuple[str, ...] = ()


def _hedge_verdict(f: FactView | None) -> str:
    from crn.decision.gate import hedge_verdict
    from crn.stats._base import Estimate

    if f is None:
        return "inconclusive"
    lo = f.ci_low if f.ci_low is not None else float("nan")
    hi = f.ci_high if f.ci_high is not None else float("nan")
    return hedge_verdict(Estimate(f.value, lo, hi, 0, "fact"))


def choose(facts: Mapping[str, FactView]) -> Headline:
    """Apply the rule to a mapping of fact ID -> FactView."""
    v = H.score_all(facts)
    gate_fact = facts.get(GATE_CODE_ID)
    gate = CODE_OUTCOMES.get(int(gate_fact.value), "NO-ACTION") if gate_fact else "NO-ACTION"
    hedge = _hedge_verdict(facts.get(HEDGE_CVAR_ID))
    missing = tuple(m for k in ("H1", "H2", "H3") for m in v[k].missing)
    missing += tuple(i for i in (GATE_CODE_ID, HEDGE_CVAR_ID) if i not in facts)
    passed = gate == "ACT" or hedge == "supported"
    action = "hedge" if passed else ("review" if gate == "REVIEW" else "monitor")
    if v["H1"].verdict == "supported" and v["H2"].verdict == "supported":
        branch = "rupee_not_crude"
    elif v["H3"].verdict == "supported":
        branch = "classify_shock"
    elif passed:
        branch, action = "signal_passed", "hedge"
    else:
        branch, action = "monitor", "monitor"
    tpl = TEMPLATES[branch].replace("{action}", ACTIONS[action])
    return Headline(
        branch,
        action,
        tpl,
        tuple(BRANCH_FACTS[branch]),
        {k: x.verdict for k, x in v.items()},
        gate,
        hedge,
        missing,
    )


def run(facts_path: object = None) -> Headline:
    """Load facts.json (default build/facts/facts.json) and choose the headline."""
    from pathlib import Path

    from crn.facts import FactStore

    store = FactStore.load(Path(str(facts_path)) if facts_path else None)
    return choose(H.views_from_store(store))
