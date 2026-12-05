from __future__ import annotations

import json
from pathlib import Path

import pytest

from crn.verify.ledgers import SKIP_MESSAGE, verify_ledgers

D_OK = """# Decision ledger

### D-001: First decision
- **Decision:** Use log returns.
- **Strength:** S1 (identity)
- **Falsifier:** none plausible
- **Status:** active

### D-002: Second decision
- **Decision:** Replace D-001 wording; supersedes D-001.
- **Strength:** S2
- **Falsifier:** a test result
- **Status:** active
"""

R_OK = """# Research ledger

### R-001: FRED series
- **Grade:** A
- **Used by:** q1.corr.daily.brent_usd__n50.pearson

### R-002: Blog post
- **Grade:** D
- **Used by:** D-001
"""

AIERR_OK = """# AI error log

### AIERR-001: Wrong claim
- **Pass:** P00
"""

LOG_OK = """# P00 pass log

- **CR-P00-01** changed something

## Exit gate checklist
- ok
"""

INDEX_OK = """| Pass | Model |
|---|---|
| P00 | Claude |
"""


def _tree(root: Path, **overrides: str) -> Path:
    files = {
        "decision_ledger.md": D_OK,
        "research_ledger.md": R_OK,
        "ai_error_log.md": AIERR_OK,
        "pass_logs/P00_scaffold.md": LOG_OK,
        "pass_logs/PASS_INDEX.md": INDEX_OK,
    }
    files.update(overrides)
    for rel, text in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if text is not None:
            p.write_text(text, encoding="utf-8")
    return root


def test_good_fixture_passes(tmp_path: Path) -> None:
    rep = verify_ledgers(_tree(tmp_path / "bc"), tmp_path / "facts.json")
    assert rep.ok, rep.errors
    assert rep.counts == {"D": 2, "R": 2, "AIERR": 1, "pass_logs": 1}


@pytest.mark.parametrize(("status", "ok"), [("planned", True), ("closed", False)])
def test_index_requires_log_after_planning(tmp_path: Path, status: str, ok: bool) -> None:
    row = f"| P01 | Astra | — | — | {status} | — | — | source verification |\n"
    control = _tree(tmp_path, **{"pass_logs/PASS_INDEX.md": INDEX_OK + row})
    assert verify_ledgers(control, tmp_path / "facts.json").ok is ok


def test_absent_ledgers_skip(tmp_path: Path) -> None:
    bc = tmp_path / "bc"
    bc.mkdir()
    (bc / "holdout_seal.json").write_text("{}", encoding="utf-8")  # fresh-clone state
    rep = verify_ledgers(bc, tmp_path / "facts.json")
    assert rep.skipped and rep.ok


def test_missing_control_dir_skips(tmp_path: Path) -> None:
    rep = verify_ledgers(tmp_path / "nope", tmp_path / "facts.json")
    assert rep.skipped


def test_cli_skip_message(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from typer.testing import CliRunner

    from crn import cli, paths

    monkeypatch.setattr(paths, "BUILD_CONTROL_DIR", tmp_path / "absent")
    res = CliRunner().invoke(cli.app, ["verify", "ledgers"])
    assert res.exit_code == 0
    assert SKIP_MESSAGE in res.output


@pytest.mark.parametrize(
    ("override", "needle"),
    [
        ({"decision_ledger.md": D_OK.replace("D-002", "D-003")}, "out of sequence"),
        ({"decision_ledger.md": D_OK + D_OK.split("# Decision ledger")[1]}, "duplicate id"),
        ({"decision_ledger.md": D_OK.replace("- **Strength:** S2\n", "")}, "strength"),
        ({"decision_ledger.md": D_OK.replace("S2", "strong")}, "strength"),
        ({"decision_ledger.md": D_OK.replace("- **Falsifier:** a test result\n", "")}, "falsifier"),
        (
            {
                "decision_ledger.md": D_OK.replace(
                    "- **Status:** active\n", "- **Status:** superseded by D-009\n", 1
                )
            },
            "missing D-009",
        ),
        (
            {"decision_ledger.md": D_OK.replace("supersedes D-001", "supersedes D-007")},
            "supersedes missing D-007",
        ),
        (
            {"decision_ledger.md": D_OK + "- **Status update (P05):** superseded by D-077\n"},
            "missing D-077",
        ),
        ({"research_ledger.md": R_OK.replace("- **Grade:** A\n", "")}, "grade"),
        ({"research_ledger.md": R_OK.replace("- **Grade:** A", "- **Grade:** C")}, "need A or B"),
        ({"ai_error_log.md": AIERR_OK.replace("AIERR-001", "AIERR-002")}, "out of sequence"),
        (
            {"pass_logs/P00_scaffold.md": LOG_OK.replace("## Exit gate checklist", "## Notes")},
            "exit-gate",
        ),
        ({"pass_logs/PASS_INDEX.md": INDEX_OK + "| P01 | Astra |\n"}, "P01 has no matching"),
        (
            {"pass_logs/P00_scaffold.md": LOG_OK.replace("CR-P00-01", "CR-P00-02")},
            "out of sequence",
        ),
        ({"pass_logs/P00_scaffold.md": LOG_OK.replace("CR-P00-01", "CR-P03-01")}, "another pass"),
    ],
)
def test_broken_fixture_fails(tmp_path: Path, override: dict[str, str], needle: str) -> None:
    rep = verify_ledgers(_tree(tmp_path / "bc", **override), tmp_path / "facts.json")
    assert not rep.ok
    assert any(needle in e for e in rep.errors), rep.errors


def test_partial_records_fail(tmp_path: Path) -> None:
    bc = _tree(tmp_path / "bc")
    (bc / "ai_error_log.md").unlink()
    rep = verify_ledgers(bc, tmp_path / "facts.json")
    assert any("ai_error_log.md missing" in e for e in rep.errors)


def test_extracted_evaluator_ledgers_need_no_local_pass_logs(tmp_path: Path) -> None:
    control = tmp_path / "build_control"
    control.mkdir()
    for name, contents in (
        ("decision_ledger.md", D_OK),
        ("research_ledger.md", R_OK),
        ("ai_error_log.md", AIERR_OK),
        ("holdout_seal.json", "{}"),
    ):
        (control / name).write_text(contents, encoding="utf-8")

    report = verify_ledgers(control, tmp_path / "facts.json")
    assert report.ok and not report.skipped, report.errors
    assert report.counts == {"D": 2, "R": 2, "AIERR": 1}

    (control / "HANDOFF.md").touch()
    assert (
        "pass_logs/ missing while other governance records exist"
        in verify_ledgers(control, tmp_path / "facts.json").errors
    )


def test_fact_citing_low_grade_r_entry_fails(tmp_path: Path) -> None:
    bc = _tree(tmp_path / "bc")
    facts = tmp_path / "facts.json"
    facts.write_text(
        json.dumps(
            {
                "facts": {
                    "q1.corr.daily.a__b": {
                        "notes": "method [D-001]; context [R-002]",
                        "source_table": "t",
                        "method": "m",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    rep = verify_ledgers(bc, facts)
    assert any("R-002: grade D backs fact" in e for e in rep.errors)
    facts.write_text(
        json.dumps(
            {
                "facts": {
                    "q1.corr.daily.a__b": {
                        "notes": "source [R-001]",
                        "source_table": "t",
                        "method": "m",
                    }
                }
            }
        ),
        encoding="utf-8",
    )
    assert verify_ledgers(bc, facts).ok


def test_fact_citing_unknown_r_entry_fails(tmp_path: Path) -> None:
    bc = _tree(tmp_path / "bc")
    facts = tmp_path / "facts.json"
    facts.write_text(
        json.dumps({"facts": {"q1.corr.daily.a__b": {"notes": "[R-099]"}}}), encoding="utf-8"
    )
    rep = verify_ledgers(bc, facts)
    assert any("R-099" in e for e in rep.errors)


def test_real_ledgers_if_present() -> None:
    """The project's own ledgers pass (skipped on a fresh clone)."""
    rep = verify_ledgers()
    if rep.skipped:
        pytest.skip(SKIP_MESSAGE)
    assert rep.ok, rep.errors
    assert rep.counts["D"] >= 20
