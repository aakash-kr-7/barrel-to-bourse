"""The Holdout Seal: decision experiments cannot read holdout data by accident.

``load_for_decision(df, "development")`` truncates at ``split.dev_end`` and
asserts nothing later survives. ``load_for_decision(df, "holdout")`` returns
the full frame only when ALL three conditions hold [D-014, D-024]:

1. ``build_control/holdout_seal.json`` has ``status == "sealed_frozen"`` and a
   ``methodology_frozen_sha256`` equal to the SHA-256 of the current
   ``docs/methodology_frozen.md``;
2. the git tag ``protocol-frozen`` exists;
3. the environment variable ``CRN_UNSEAL`` equals ``I_HAVE_H2_SIGNOFF``.

The first successful holdout load appends an ``unseal`` event (timestamp,
commit, user) to the seal file and, when ``build_control/pass_logs/`` exists,
to the active pass log. On a fresh clone the pass logs are absent (git-ignored
by design): the event then goes to the seal file only, and nothing fails.
"""

from __future__ import annotations

import datetime as dt
import getpass
import hashlib
import json
import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import pandas as pd

from crn import gitinfo, paths
from crn.logging_utils import now_ist_iso

UNSEAL_ENV_VAR = "CRN_UNSEAL"
UNSEAL_ENV_VALUE = "I_HAVE_H2_SIGNOFF"
PROTOCOL_TAG = "protocol-frozen"
ACTIVE_PASS_LOG_ENV_VAR = "CRN_ACTIVE_PASS_LOG"

Phase = Literal["development", "holdout"]

INITIAL_SEAL: dict[str, Any] = {"status": "sealed_unfrozen", "dev_end": "2023-12-31", "events": []}


class HoldoutSealError(PermissionError):
    """Holdout data was requested without every unseal condition."""


@dataclass(frozen=True)
class GuardContext:
    """Where the guard looks. Defaults point at the real repository."""

    seal_path: Path = paths.HOLDOUT_SEAL_JSON
    frozen_md_path: Path = paths.METHODOLOGY_FROZEN_MD
    pass_logs_dir: Path = paths.PASS_LOGS_DIR
    repo_root: Path = paths.ROOT
    dev_end: dt.date | None = None  # None -> read config/study.yaml


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _dates(df: pd.DataFrame) -> pd.DatetimeIndex:
    if isinstance(df.index, pd.DatetimeIndex):
        return df.index
    if "date" in df.columns:
        return pd.DatetimeIndex(pd.to_datetime(df["date"]))
    raise TypeError("load_for_decision needs a DatetimeIndex or a 'date' column")


def _dev_end(ctx: GuardContext) -> dt.date:
    if ctx.dev_end is not None:
        return ctx.dev_end
    from crn.config import load_config

    return load_config().split.dev_end


def read_seal(path: Path) -> dict[str, Any]:
    if not path.exists():
        raise HoldoutSealError(f"seal file missing: {path}")
    with path.open(encoding="utf-8") as fh:
        data: dict[str, Any] = json.load(fh)
    return data


def _write_seal(path: Path, data: Mapping[str, Any]) -> None:
    tmp = path.with_suffix(".json.tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    tmp.replace(path)


def unseal_problems(ctx: GuardContext, env: Mapping[str, str] | None = None) -> list[str]:
    """Every unmet holdout condition, as readable messages (empty = may unseal)."""
    env = os.environ if env is None else env
    problems: list[str] = []

    try:
        seal = read_seal(ctx.seal_path)
    except (HoldoutSealError, json.JSONDecodeError) as e:
        problems.append(f"seal unreadable: {e}")
        seal = {}
    status = seal.get("status")
    if status != "sealed_frozen":
        problems.append(f"seal status is {status!r}, need 'sealed_frozen'")
    expected = seal.get("methodology_frozen_sha256")
    if not ctx.frozen_md_path.exists():
        problems.append(f"{ctx.frozen_md_path.name} does not exist")
    elif not expected:
        problems.append("seal has no methodology_frozen_sha256")
    else:
        actual = _sha256_file(ctx.frozen_md_path)
        if actual != expected:
            problems.append(
                f"methodology_frozen.md hash mismatch: seal {expected[:12]}…, file {actual[:12]}…"
            )

    if not gitinfo.tag_exists(PROTOCOL_TAG, ctx.repo_root):
        problems.append(f"git tag {PROTOCOL_TAG!r} does not exist")

    if env.get(UNSEAL_ENV_VAR) != UNSEAL_ENV_VALUE:
        problems.append(f"environment variable {UNSEAL_ENV_VAR} is not set to the sign-off value")
    return problems


def _active_pass_log(pass_logs_dir: Path, env: Mapping[str, str]) -> Path | None:
    named = env.get(ACTIVE_PASS_LOG_ENV_VAR)
    if named:
        p = Path(named)
        p = p if p.is_absolute() else pass_logs_dir / p
        return p if p.exists() else None
    logs = [p for p in pass_logs_dir.glob("P[0-9][0-9]_*.md") if p.is_file()]
    return max(logs, key=lambda p: p.stat().st_mtime) if logs else None


def _record_unseal(ctx: GuardContext, env: Mapping[str, str]) -> dict[str, Any] | None:
    seal = read_seal(ctx.seal_path)
    events: list[dict[str, Any]] = seal.setdefault("events", [])
    if any(e.get("type") == "unseal" for e in events):
        return None
    try:
        user = getpass.getuser()
    except OSError:
        user = "unknown"
    event = {
        "type": "unseal",
        "timestamp_ist": now_ist_iso(),
        "commit": gitinfo.head_commit(ctx.repo_root),
        "user": user,
    }
    events.append(event)
    _write_seal(ctx.seal_path, seal)

    if ctx.pass_logs_dir.is_dir():
        log = _active_pass_log(ctx.pass_logs_dir, env)
        if log is not None:
            with log.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(
                    f"\n- HOLDOUT UNSEAL EVENT: {event['timestamp_ist']} · commit "
                    f"{event['commit']} · user {event['user']}\n"
                )
    return event


def load_for_decision(
    df: pd.DataFrame,
    phase: Phase,
    *,
    ctx: GuardContext | None = None,
    env: Mapping[str, str] | None = None,
) -> pd.DataFrame:
    """Return the rows a decision experiment may read in ``phase``."""
    ctx = ctx or GuardContext()
    env = os.environ if env is None else env
    if phase == "development":
        dev_end = pd.Timestamp(_dev_end(ctx))
        idx = _dates(df)
        mask = idx.normalize() <= dev_end
        out = df.loc[mask].copy()
        out_idx = _dates(out)
        if len(out_idx) and out_idx.max().normalize() > dev_end:  # pragma: no cover - invariant
            raise HoldoutSealError("development frame still holds holdout dates")
        return out
    if phase == "holdout":
        problems = unseal_problems(ctx, env)
        if problems:
            raise HoldoutSealError("holdout is sealed:\n  - " + "\n  - ".join(problems))
        _record_unseal(ctx, env)
        return df.copy()
    raise ValueError(f"phase must be 'development' or 'holdout', got {phase!r}")
