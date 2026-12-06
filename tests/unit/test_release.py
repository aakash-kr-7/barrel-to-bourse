"""Release gates of `crn verify all` [D-127]: each helper with a planted failure."""

from __future__ import annotations

import json
import zipfile
from pathlib import Path

import pytest

from crn.verify import release

SHA = "19a2f818644a2333cda5ad66b6b6415c906bfacc13df01bdaf3fe83cbad27c7f"


def test_private_entries_flags_every_private_category() -> None:
    names = [
        "START_HERE.md",
        "build_control/decision_ledger.md",
        "build_control/holdout_seal.json",
        "reference/Assignment.docx",
        "AGENTS.md",
        "prompts.md",
        "p11.prompts.md",
        "build_control/pass_logs/P11_x.md",
        "build_control/HANDOFF.md",
        "data/raw/nifty/nifty500_tri_2026.csv",
        "data/raw/fx/fbil/x.xlsx",
        ".env",
        ".claude/settings.json",
        "notes/x.md",
        "x/Crude_Rupee_Nifty_Study_Guide.pdf",
    ]
    bad = release.private_entries(names)
    assert "START_HERE.md" not in bad
    assert "build_control/decision_ledger.md" not in bad
    assert "build_control/holdout_seal.json" not in bad
    assert len(bad) == len(names) - 3


def test_banned_regex_catches_claims_and_phrases_not_neighbours() -> None:
    assert release.BANNED_RE.search("Forward-fill attenuates correlation by 8%")
    assert release.BANNED_RE.search("the rupee causes the fall")
    assert not release.BANNED_RE.search("not a causal estimate")
    assert not release.BANNED_RE.search("alphabetical order")


def _sha_tree(tmp_path: Path, shown: str) -> Path:
    (tmp_path / "build/facts").mkdir(parents=True)
    (tmp_path / "build/facts/facts.lock.json").write_text(json.dumps({"sha256": SHA}))
    (tmp_path / "build/dashboard_data").mkdir(parents=True)
    (tmp_path / "build/dashboard_data/meta.json").write_text(json.dumps({"facts_sha256": SHA}))
    (tmp_path / "dashboard/dist").mkdir(parents=True)
    (tmp_path / "dashboard/dist/index.html").write_text(f"<p>{SHA}</p>")
    for rel in (
        "brief/out/brief.numbers.txt",
        "slides/out/deck.numbers.txt",
        "slides/out/qa_cheat_sheet.numbers.txt",
    ):
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(f"Facts sha256 {SHA[:12]}.")
    (tmp_path / "docs/rendered").mkdir(parents=True)
    (tmp_path / "docs/rendered/commentary.md").write_text(f"Facts sha256 {shown}.")
    return tmp_path


def test_sha_consistency_passes_and_fails(tmp_path: Path) -> None:
    assert release.check_sha_consistency(_sha_tree(tmp_path / "a", SHA[:12])) == []
    problems = release.check_sha_consistency(_sha_tree(tmp_path / "b", "deadbeef0000"))
    assert problems == ["commentary: sha256 deadbeef0000 is not the locked facts hash"]


def test_package_check_reports_private_member(tmp_path: Path) -> None:
    (tmp_path / "submission").mkdir()
    with zipfile.ZipFile(tmp_path / "submission/crude_rupee_nifty_20990101.zip", "w") as z:
        z.writestr("README.md", "x")
        z.writestr("AGENTS.md", "x")
    problems = release.check_package(tmp_path)
    assert any("AGENTS.md" in p for p in problems)
    assert any("standalone brief" in p for p in problems)


@pytest.mark.parametrize("n_unseal", [0, 2])
def test_seal_requires_exactly_one_unseal(tmp_path: Path, n_unseal: int) -> None:
    (tmp_path / "build_control").mkdir()
    events = [{"type": "unseal", "timestamp_ist": "x", "commit": "y"}] * n_unseal
    (tmp_path / "build_control/holdout_seal.json").write_text(json.dumps({"events": events}))
    assert release.check_seal(tmp_path) == [
        f"holdout seal records {n_unseal} unseal events; exactly one is required"
    ]


def test_banned_scan_skips_negated_rules_but_not_claims(tmp_path: Path) -> None:
    (tmp_path / "README.md").write_text(
        "**Trap.** Never say the rupee causes equity falls.\n"
        "The rupee causes equity falls.\n"
        "Never repeat: forward-fill attenuates correlation by 8%.\n",
        encoding="utf-8",
    )
    problems = [p for p in release.check_banned(tmp_path) if p.startswith("README.md")]
    assert problems == [
        "README.md:2: 'causes'",
        "README.md:3: 'forward-fill attenuates correlation by 8%'",
    ]
