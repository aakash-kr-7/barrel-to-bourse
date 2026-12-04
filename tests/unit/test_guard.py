from __future__ import annotations

import datetime as dt
import hashlib
import json
import subprocess
from pathlib import Path

import pandas as pd
import pytest

from crn import guard

OK_ENV = {guard.UNSEAL_ENV_VAR: guard.UNSEAL_ENV_VALUE}
FROZEN_TEXT = "# Frozen protocol\nOutcome: open(t+1) to close(t+5).\n"


def _git(root: Path, *args: str) -> None:
    # Identity passed per command with -c: no git config file is changed.
    subprocess.run(
        [
            "git",
            "-C",
            str(root),
            "-c",
            "user.name=test",
            "-c",
            "user.email=test@example.invalid",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "tag.gpgsign=false",
            *args,
        ],
        check=True,
        capture_output=True,
    )


@pytest.fixture
def frame() -> pd.DataFrame:
    idx = pd.bdate_range("2023-12-20", "2024-01-10")
    return pd.DataFrame({"r": range(len(idx))}, index=idx)


def _repo(
    tmp_path: Path,
    *,
    status: str = "sealed_frozen",
    tag: bool = True,
    frozen_text: str = FROZEN_TEXT,
    seal_hash: str | None = None,
    pass_logs: bool = True,
) -> guard.GuardContext:
    root = tmp_path / "repo"
    (root / "docs").mkdir(parents=True)
    (root / "build_control").mkdir()
    frozen = root / "docs" / "methodology_frozen.md"
    frozen.write_text(frozen_text, encoding="utf-8")
    digest = seal_hash or hashlib.sha256(frozen.read_bytes()).hexdigest()
    seal = {
        "status": status,
        "dev_end": "2023-12-31",
        "events": [],
        "methodology_frozen_sha256": digest,
    }
    (root / "build_control" / "holdout_seal.json").write_text(json.dumps(seal), encoding="utf-8")
    if pass_logs:
        (root / "build_control" / "pass_logs").mkdir()
        (root / "build_control" / "pass_logs" / "P07_decision.md").write_text(
            "# P07\n", encoding="utf-8"
        )
    _git(root, "init", "-q")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "-m", "init")
    if tag:
        _git(root, "tag", guard.PROTOCOL_TAG)
    return guard.GuardContext(
        seal_path=root / "build_control" / "holdout_seal.json",
        frozen_md_path=frozen,
        pass_logs_dir=root / "build_control" / "pass_logs",
        repo_root=root,
        dev_end=dt.date(2023, 12, 31),
    )


def test_development_truncates(frame: pd.DataFrame, tmp_path: Path) -> None:
    ctx = guard.GuardContext(dev_end=dt.date(2023, 12, 31), seal_path=tmp_path / "none.json")
    out = guard.load_for_decision(frame, "development", ctx=ctx, env={})
    assert out.index.max() == pd.Timestamp("2023-12-29")
    assert (out.index <= pd.Timestamp("2023-12-31")).all()
    assert len(out) < len(frame)


def test_development_with_date_column(frame: pd.DataFrame) -> None:
    df = frame.reset_index(names="date")
    ctx = guard.GuardContext(dev_end=dt.date(2023, 12, 31))
    out = guard.load_for_decision(df, "development", ctx=ctx, env={})
    assert pd.to_datetime(out["date"]).max() <= pd.Timestamp("2023-12-31")


def test_development_reads_config_dev_end(frame: pd.DataFrame) -> None:
    out = guard.load_for_decision(frame, "development", env={})
    assert out.index.max() <= pd.Timestamp("2023-12-31")


def test_bad_phase(frame: pd.DataFrame) -> None:
    with pytest.raises(ValueError):
        guard.load_for_decision(frame, "peek", env={})  # type: ignore[arg-type]


def test_initial_seal_blocks_holdout(frame: pd.DataFrame) -> None:
    # The real repository seal blocks the holdout in every state: before H2 by its
    # status (sealed_unfrozen, then frozen_awaiting_signoff; D-072, CR-P03-07), and
    # after H2 (sealed_frozen) without CRN_UNSEAL. env={} so this test can never
    # perform a real unseal and write an event into the repository seal.
    blocked = "sealed_unfrozen|frozen_awaiting_signoff|CRN_UNSEAL"
    with pytest.raises(guard.HoldoutSealError, match=blocked):
        guard.load_for_decision(frame, "holdout", env={})


def test_holdout_all_conditions_met(frame: pd.DataFrame, tmp_path: Path) -> None:
    ctx = _repo(tmp_path)
    out = guard.load_for_decision(frame, "holdout", ctx=ctx, env=OK_ENV)
    assert len(out) == len(frame)
    seal = json.loads(ctx.seal_path.read_text(encoding="utf-8"))
    assert [e["type"] for e in seal["events"]] == ["unseal"]
    assert seal["events"][0]["commit"] and seal["events"][0]["user"]
    log = (ctx.pass_logs_dir / "P07_decision.md").read_text(encoding="utf-8")
    assert "HOLDOUT UNSEAL EVENT" in log
    # A second load records nothing new.
    guard.load_for_decision(frame, "holdout", ctx=ctx, env=OK_ENV)
    seal = json.loads(ctx.seal_path.read_text(encoding="utf-8"))
    assert len(seal["events"]) == 1


def test_fresh_clone_without_pass_logs(frame: pd.DataFrame, tmp_path: Path) -> None:
    ctx = _repo(tmp_path, pass_logs=False)
    out = guard.load_for_decision(frame, "holdout", ctx=ctx, env=OK_ENV)
    assert len(out) == len(frame)
    seal = json.loads(ctx.seal_path.read_text(encoding="utf-8"))
    assert len(seal["events"]) == 1


def test_missing_status(frame: pd.DataFrame, tmp_path: Path) -> None:
    ctx = _repo(tmp_path, status="sealed_unfrozen")
    with pytest.raises(guard.HoldoutSealError, match="sealed_frozen"):
        guard.load_for_decision(frame, "holdout", ctx=ctx, env=OK_ENV)


def test_missing_tag(frame: pd.DataFrame, tmp_path: Path) -> None:
    ctx = _repo(tmp_path, tag=False)
    with pytest.raises(guard.HoldoutSealError, match="protocol-frozen"):
        guard.load_for_decision(frame, "holdout", ctx=ctx, env=OK_ENV)


def test_missing_env(frame: pd.DataFrame, tmp_path: Path) -> None:
    ctx = _repo(tmp_path)
    with pytest.raises(guard.HoldoutSealError, match="CRN_UNSEAL"):
        guard.load_for_decision(frame, "holdout", ctx=ctx, env={})
    with pytest.raises(guard.HoldoutSealError, match="CRN_UNSEAL"):
        guard.load_for_decision(frame, "holdout", ctx=ctx, env={guard.UNSEAL_ENV_VAR: "yes"})


def test_hash_mismatch_detected(frame: pd.DataFrame, tmp_path: Path) -> None:
    ctx = _repo(tmp_path)
    ctx.frozen_md_path.write_text(FROZEN_TEXT + "Edited after freezing.\n", encoding="utf-8")
    with pytest.raises(guard.HoldoutSealError, match="hash mismatch"):
        guard.load_for_decision(frame, "holdout", ctx=ctx, env=OK_ENV)


def test_missing_frozen_file(frame: pd.DataFrame, tmp_path: Path) -> None:
    ctx = _repo(tmp_path)
    ctx.frozen_md_path.unlink()
    with pytest.raises(guard.HoldoutSealError, match="does not exist"):
        guard.load_for_decision(frame, "holdout", ctx=ctx, env=OK_ENV)


def test_failures_listed_together(frame: pd.DataFrame, tmp_path: Path) -> None:
    ctx = _repo(tmp_path, status="sealed_unfrozen", tag=False)
    problems = guard.unseal_problems(ctx, env={})
    assert len(problems) == 3


def test_no_unseal_event_on_failure(frame: pd.DataFrame, tmp_path: Path) -> None:
    ctx = _repo(tmp_path, tag=False)
    with pytest.raises(guard.HoldoutSealError):
        guard.load_for_decision(frame, "holdout", ctx=ctx, env=OK_ENV)
    seal = json.loads(ctx.seal_path.read_text(encoding="utf-8"))
    assert seal["events"] == []


def test_repo_seal_file_is_initial_state() -> None:
    from crn import paths

    seal = json.loads(paths.HOLDOUT_SEAL_JSON.read_text(encoding="utf-8"))
    assert seal["dev_end"] == "2023-12-31"
    assert seal["status"] in ("sealed_unfrozen", "frozen_awaiting_signoff", "sealed_frozen")
