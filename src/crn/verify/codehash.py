"""`crn verify code-hash`: one SHA-256 over the frozen decision code [D-072].

The hash covers every file under src/crn/stats/ and src/crn/decision/ except
``__pycache__`` folders and compiled files. Files are taken in sorted order of
their POSIX path relative to src/crn/; each contributes ``path\\n`` followed by
its bytes with CRLF and CR normalised to LF, then a NUL separator. Line-ending
normalisation makes the hash identical on Windows and on a POSIX clone.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from crn import paths

FROZEN_DIRS = ("stats", "decision")


def frozen_files(package_dir: Path | None = None) -> list[Path]:
    base = package_dir or paths.PACKAGE_DIR
    out: list[Path] = []
    for d in FROZEN_DIRS:
        for p in (base / d).rglob("*"):
            if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".pyc", ".pyo"):
                out.append(p)
    return sorted(out, key=lambda p: p.relative_to(base).as_posix())


def decision_code_sha256(package_dir: Path | None = None) -> str:
    base = package_dir or paths.PACKAGE_DIR
    h = hashlib.sha256()
    for p in frozen_files(base):
        rel = p.relative_to(base).as_posix()
        data = p.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        h.update(rel.encode("utf-8") + b"\n")
        h.update(data)
        h.update(b"\x00")
    return h.hexdigest()


def seal_code_hash(seal_path: Path | None = None) -> str | None:
    p = seal_path or paths.HOLDOUT_SEAL_JSON
    if not p.exists():
        return None
    with p.open(encoding="utf-8") as fh:
        v = json.load(fh).get("decision_code_sha256")
    return str(v) if v else None


def check_against_seal(
    package_dir: Path | None = None, seal_path: Path | None = None
) -> tuple[bool, str]:
    """(ok, message): does the current code hash equal the sealed one?"""
    actual = decision_code_sha256(package_dir)
    sealed = seal_code_hash(seal_path)
    if sealed is None:
        return False, f"seal has no decision_code_sha256 (current {actual})"
    if sealed != actual:
        return (
            False,
            f"decision code changed since freeze: seal {sealed[:12]}…, current {actual[:12]}…",
        )
    return True, f"decision code matches the seal ({actual})"
