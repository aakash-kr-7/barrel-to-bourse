"""`crn facts finalize`: validation, headline guard and freeze, on temp copies only [D-111]."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from crn import cli, paths
from crn import facts as F
from crn.finalize import (
    KEY_CI_HI,
    KEY_CI_LO,
    FinalizeError,
    FinalizePaths,
    finalize,
    validate,
)

needs_staging = pytest.mark.skipif(
    not (paths.FACTS_STAGING_DIR / "P07.json").exists(), reason="real staging facts absent"
)


def _beta(**kw: object) -> F.Fact:
    base = F.build_fact(
        "q9.beta.daily.n500_tri.test",
        -1.0,
        unit="% per %",
        kind="beta",
        method="ols",
        source_table="t",
        pass_id="P05",
        ci_low=-1.5,
        ci_high=-0.5,
        n=100,
    )
    return F.Fact(**{**base.to_json(), **kw})


def test_validate_accepts_a_clean_fact() -> None:
    fa = _beta()
    assert validate({fa.id: fa}) == []


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"ci_low": None, "ci_high": None}, "without a confidence interval"),
        ({"n": None}, "without n"),
        ({"ci_low": -0.9}, "value outside its interval"),
        ({"ci_high": None}, "only one interval bound"),
        ({"method": " "}, "empty method"),
        ({"kind": "vibes"}, "unknown kind"),
        ({"pass_id": "X1"}, "bad pass_id"),
    ],
)
def test_validate_catches_planted_defects(change: dict[str, object], message: str) -> None:
    fa = _beta(**change)
    errors = validate({fa.id: fa})
    assert any(message in e for e in errors), errors


def test_rolling_extremes_are_exempt_from_the_interval_rule() -> None:
    fa = _beta(id="q2.rolling60_min.daily.brent_usd__n500_tri.full", ci_low=None, ci_high=None)
    assert validate({fa.id: fa}) == []


def _copy(tmp_path: Path) -> FinalizePaths:
    staging = tmp_path / "staging"
    shutil.copytree(paths.FACTS_STAGING_DIR, staging)
    return FinalizePaths(
        staging_dir=staging,
        facts_json=tmp_path / "facts.json",
        lock_json=tmp_path / "facts.lock.json",
        docs_dir=paths.DOCS_DIR,
        build_dir=tmp_path / "build",
        headline_json=tmp_path / "headline.json",
    )


@needs_staging
def test_finalize_on_a_copy_chooses_branch_a_and_freezes_only_the_copy(tmp_path: Path) -> None:
    real_lock_before = paths.FACTS_LOCK_JSON.exists()
    p = _copy(tmp_path)
    out = finalize(p)
    head = out["headline"]
    assert (head["branch"], head["action_key"], head["gate"]) == (
        "rupee_not_crude",
        "monitor",
        "NO-ACTION",
    )
    assert head["key_fact_id"] == "q5.beta.daily.n500_tri.usdinr_two_factor"
    store = F.FactStore.load(p.facts_json)
    key = store.fact(head["key_fact_id"])
    assert store.get(KEY_CI_LO) == key.ci_low and store.get(KEY_CI_HI) == key.ci_high
    lock = json.loads(p.lock_json.read_text(encoding="utf-8"))
    assert lock["sha256"] == F.file_sha256(p.facts_json)
    assert lock["n_facts"] == len(store)
    assert {"config_hash", "git_commit"} <= set(lock)
    assert (p.build_dir / "rendered" / "headline.md").exists()
    # re-running is idempotent: same facts, same hash
    assert finalize(p)["lock"]["sha256"] == lock["sha256"]
    assert paths.FACTS_LOCK_JSON.exists() == real_lock_before


@needs_staging
def test_finalize_refuses_when_the_outcome_differs_from_the_prose(tmp_path: Path) -> None:
    p = _copy(tmp_path)
    f05 = p.staging_dir / "P05.json"
    payload = json.loads(f05.read_text(encoding="utf-8"))
    rec = payload["facts"]["h3.corr_diff.daily.brent_usd__n500_tri.demand_minus_supply"]
    rec.update(value=-0.1, ci_low=-0.2, ci_high=0.0)
    f05.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(FinalizeError, match="H3"):
        finalize(p)
    assert not p.lock_json.exists()


def test_crn_all_never_freezes() -> None:
    names = [name for name, _ in cli.STAGES]
    fns = [fn for _, fn in cli.STAGES]
    assert "finalize" not in names and "freeze" not in names
    assert cli.facts_finalize not in fns and cli.facts_freeze not in fns


@pytest.mark.parametrize("signed", [True, False])
def test_crn_all_rebuilds_reports_only_after_signed_holdout(
    monkeypatch: pytest.MonkeyPatch,
    signed: bool,
) -> None:
    from crn import cli, guard

    events: list[str] = []
    monkeypatch.setattr(
        guard,
        "read_seal",
        lambda _path: {"status": "sealed_frozen" if signed else "frozen_awaiting_signoff"},
    )
    monkeypatch.setattr(cli, "decision", lambda phase, calibrate_only: events.append(phase))
    monkeypatch.setattr(cli, "decision_report", lambda phase: events.append(f"report:{phase}"))
    cli.decision_all()
    assert events == (["development", "holdout", "report:holdout"] if signed else ["development"])
