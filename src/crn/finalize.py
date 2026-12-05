"""`crn facts finalize`: the one-time H3 freeze of the Fact Registry [D-111].

Order: merge -> validate -> scorecard -> headline -> register the headline's
interval facts -> merge again -> validate -> render docs/headline.md ->
numcheck the rendered headline -> write build/results/headline.json -> freeze.

Only this command writes ``facts.lock.json``. ``crn all`` never reaches it
(see ``crn.cli.STAGES``), so a routine rebuild cannot re-freeze the numbers.
Every path is a parameter, so tests run the whole sequence in ``tmp_path``.
"""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from crn import facts as F
from crn import paths
from crn.decision import headline as HL
from crn.decision import hypotheses as H

HEADLINE_PASS = "P09"  # the pass that owns headline generation and the H3 pack

# Correlation/beta facts that are not single estimates and so carry no interval:
# KPI tiles (latest 60-session value), the extremes of the rolling-60 path, and the
# FX source cross-check. Every other correlation or beta needs a CI and n
# (AGENTS.md §8.2) [D-111].
CI_EXEMPT_PREFIXES = (
    "kpi.corr60.",
    "q2.rolling60_min.",
    "q2.rolling60_max.",
    "data.fx_xcheck.",
    "headline.key_ci_",  # the bounds of the headline interval, not estimates
)

BRANCH_CODES = {"rupee_not_crude": 1, "classify_shock": 2, "signal_passed": 3, "monitor": 4}
ACTION_CODES = {"hedge": 3, "review": 2, "monitor": 1}

KEY_CI_LO = "headline.key_ci_lo.daily.n500_tri.usdinr_two_factor"
KEY_CI_HI = "headline.key_ci_hi.daily.n500_tri.usdinr_two_factor"
BRANCH_CODE_ID = "headline.branch_code.study.n500_tri"
ACTION_CODE_ID = "headline.action_code.study.n500_tri"


DOWNSIDE_CODE_ID = "decision.holdout.downside_verdict_code.n500.holdout"


class FinalizeError(RuntimeError):
    """Validation, headline or numcheck failure; nothing is frozen."""


def _value(facts: Mapping[str, F.Fact], fid: str) -> float | int | str | None:
    fa = facts.get(fid)
    return None if fa is None else fa.value


@dataclass(frozen=True)
class FinalizePaths:
    staging_dir: Path = paths.FACTS_STAGING_DIR
    facts_json: Path = paths.FACTS_JSON
    lock_json: Path = paths.FACTS_LOCK_JSON
    docs_dir: Path = paths.DOCS_DIR
    build_dir: Path = paths.BUILD_DIR
    headline_json: Path = paths.RESULTS_DIR / "headline.json"


def validate(facts: Mapping[str, F.Fact]) -> list[str]:
    """Return every registry defect; an empty list means the registry is valid."""
    errors: list[str] = []
    for fid, fa in facts.items():
        if fid != fa.id:
            errors.append(f"{fid}: key differs from record id {fa.id!r}")
        try:
            F.validate_id(fid)
        except F.FactError as e:
            errors.append(str(e))
        if fa.kind not in F.KINDS:
            errors.append(f"{fid}: unknown kind {fa.kind!r}")
        if not F.PASS_ID_RE.fullmatch(str(fa.pass_id)):
            errors.append(f"{fid}: bad pass_id {fa.pass_id!r}")
        for name in ("unit", "method", "source_table", "display"):
            v = getattr(fa, name)
            if not isinstance(v, str) or not v.strip():
                errors.append(f"{fid}: empty {name}")
        numeric = isinstance(fa.value, int | float) and not isinstance(fa.value, bool)
        if numeric and not math.isfinite(float(fa.value)):
            errors.append(f"{fid}: non-finite value")
        has_lo, has_hi = fa.ci_low is not None, fa.ci_high is not None
        if has_lo != has_hi:
            errors.append(f"{fid}: only one interval bound")
        if has_lo and has_hi and isinstance(fa.value, int | float):
            assert fa.ci_low is not None and fa.ci_high is not None
            if not fa.ci_low <= float(fa.value) <= fa.ci_high:
                errors.append(f"{fid}: value outside its interval")
        if fa.kind in ("correlation", "beta") and not fid.startswith(CI_EXEMPT_PREFIXES):
            if not (has_lo and has_hi):
                errors.append(f"{fid}: {fa.kind} without a confidence interval")
            if fa.n is None:
                errors.append(f"{fid}: {fa.kind} without n")
    return errors


def _merge_and_validate(p: FinalizePaths) -> dict[str, F.Fact]:
    merged = F.merge(p.staging_dir, p.facts_json)
    errors = validate(merged)
    if errors:
        raise FinalizeError("fact validation failed:\n  " + "\n  ".join(errors[:50]))
    return merged


def _register_headline(h: HL.Headline, key: F.Fact, staging_dir: Path) -> None:
    common: dict[str, Any] = {
        "pass_id": HEADLINE_PASS,
        "source_table": "build/results/headline.json",
        "staging_dir": staging_dir,
    }
    assert key.ci_low is not None and key.ci_high is not None
    for fid, bound, side in ((KEY_CI_LO, key.ci_low, "lower"), (KEY_CI_HI, key.ci_high, "upper")):
        F.register(
            fid,
            bound,
            unit=key.unit,
            kind=key.kind,
            method=f"{side} bound of the 95% interval of {key.id} ({key.method})",
            n=key.n,
            sample=key.sample,
            notes=f"Copied from {key.id} so prose can show its interval [D-068, D-111].",
            **common,
        )
    F.register(
        BRANCH_CODE_ID,
        BRANCH_CODES[h.branch],
        unit="1 A rupee_not_crude, 2 B classify_shock, 3 C signal_passed, 4 D monitor",
        kind="count",
        method="frozen headline rule, methodology_frozen.md §7 [D-068]",
        notes="Mechanical output of crn.decision.headline.choose [D-111].",
        **common,
    )
    F.register(
        ACTION_CODE_ID,
        ACTION_CODES[h.action_key],
        unit="3 hedge, 2 review, 1 monitor",
        kind="count",
        method="frozen action cap, methodology_frozen.md §7 [D-068]",
        notes="Mechanical output of crn.decision.headline.choose [D-111].",
        **common,
    )


def _render_headline(store: F.FactStore, p: FinalizePaths) -> list[Path]:
    from crn.decision_report.docs import render

    if not (p.docs_dir / "headline.md").exists():
        raise FinalizeError(f"{p.docs_dir / 'headline.md'} is missing")
    return render(store, docs_dir=p.docs_dir, build_dir=p.build_dir, names=("headline.md",))


def finalize(p: FinalizePaths | None = None) -> dict[str, Any]:
    """Run the H3 freeze sequence and return the lock record."""
    from crn.verify import numcheck

    p = p or FinalizePaths()
    merged = _merge_and_validate(p)
    views = H.views_from_store(F.FactStore(merged))
    head = HL.choose(views)
    if head.missing:
        raise FinalizeError(f"headline inputs missing: {', '.join(head.missing)}")
    # docs/headline.md states this exact outcome in words. If the inputs ever
    # differ, refuse to freeze rather than publish prose the facts contradict.
    # H3 must hold for the "changes sign" clause (finding G03) [D-111].
    expected = {
        "branch": (head.branch, "rupee_not_crude"),
        "gate": (head.gate, "NO-ACTION"),
        "hedge": (head.hedge, "not_supported"),
        "H3": (head.verdicts.get("H3"), "supported"),
        "downside": (_value(merged, DOWNSIDE_CODE_ID), 0),
    }
    wrong = {k: got for k, (got, want) in expected.items() if got != want}
    key = merged.get(head.fact_ids[0])
    if wrong or key is None or key.ci_low is None:
        raise FinalizeError(
            f"outcome {wrong or head.branch} differs from what docs/headline.md states; "
            "rewrite the headline for this outcome before freezing"
        )
    _register_headline(head, key, p.staging_dir)
    merged = _merge_and_validate(p)
    store = F.FactStore(merged)

    rendered = _render_headline(store, p)
    check = [x for x in rendered if x.parent.name == "rendered_check"]
    res = numcheck.NumcheckResult()
    for path in check:
        r = numcheck.scan_path(path, store=store)
        res.violations.extend(r.violations)
        res.sentinel_errors.extend(r.sentinel_errors)
    if not res.ok:
        lines = [str(v) for v in res.violations] + res.sentinel_errors
        raise FinalizeError("numcheck failed on the headline:\n  " + "\n  ".join(lines))

    scores = H.score_all(views)
    record = {
        "branch": head.branch,
        "branch_letter": "ABCD"[BRANCH_CODES[head.branch] - 1],
        "action_key": head.action_key,
        "gate": head.gate,
        "hedge": head.hedge,
        "key_fact_id": head.fact_ids[0],
        "ci_fact_ids": [KEY_CI_LO, KEY_CI_HI],
        "fact_ids": list(head.fact_ids),
        "template": head.template,
        "hypotheses": {k: v.verdict for k, v in scores.items()},
        "label": "descriptive headline; decision tests confirmatory",
    }
    p.headline_json.parent.mkdir(parents=True, exist_ok=True)
    p.headline_json.write_text(
        json.dumps(record, indent=2, ensure_ascii=False) + "\n", encoding="utf-8", newline="\n"
    )
    lock = F.freeze(p.facts_json, p.lock_json)
    return {"lock": lock, "headline": record, "rendered": [str(x) for x in rendered]}
