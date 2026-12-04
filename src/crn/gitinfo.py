"""Read-only git helpers (commit id, tag existence). Never writes git state."""

from __future__ import annotations

import subprocess
from pathlib import Path

from crn import paths


def _git(args: list[str], root: Path | None = None) -> str | None:
    try:
        out = subprocess.run(
            ["git", "-C", str(root or paths.ROOT), *args],
            capture_output=True,
            text=True,
            check=True,
            timeout=15,
        )
    except (OSError, subprocess.CalledProcessError, subprocess.TimeoutExpired):
        return None
    return out.stdout.strip()


def head_commit(root: Path | None = None) -> str | None:
    """Full SHA of HEAD, or None outside a repo / before the first commit."""
    return _git(["rev-parse", "--verify", "--quiet", "HEAD"], root) or None


def tag_exists(tag: str, root: Path | None = None) -> bool:
    out = _git(["tag", "--list", tag], root)
    return out is not None and tag in out.splitlines()


def is_dirty(root: Path | None = None) -> bool:
    out = _git(["status", "--porcelain"], root)
    return bool(out)
