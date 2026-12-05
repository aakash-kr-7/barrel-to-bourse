"""The Fact Registry: every number a human reads comes from build/facts/facts.json.

Lifecycle
---------
1. ``register()`` writes one fact into ``build/facts/staging/<pass_id>.json``.
   Re-registering the same ID in the same pass replaces it (stages are re-runnable).
2. ``merge()`` combines every staging file into ``build/facts/facts.json``,
   sorted by ID. Two staging files that carry the same ID with different values
   are a hard failure (:class:`FactConflictError`).
3. ``freeze()`` writes ``facts.lock.json`` = {sha256, n_facts, created_at,
   config_hash, git_commit}. Templates render from the frozen file.
4. ``get()`` / ``display()`` (or a :class:`FactStore`) serve templates.

ID grammar [D-022]: dotted lowercase,
``<question>.<metric>.<frequency>.<pair_or_series>[.<variant>]``,
e.g. ``q1.corr.daily.brent_usd__n50.pearson``. Pairs join series IDs with ``__``.
Study-wide event audit facts use ``ai.events.<metric>`` [D-108].
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import math
import re
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from crn import paths
from crn.logging_utils import now_ist_iso

FACT_ID_RE = re.compile(
    r"^(?:[a-z][a-z0-9_]*(?:\.[a-z0-9][a-z0-9_]*){3,4}|ai\.events\.[a-z0-9][a-z0-9_]*)$"
)
PASS_ID_RE = re.compile(r"^P\d{2}$")

KINDS = (
    "correlation",
    "beta",
    "pvalue",
    "probability",
    "pp_difference",
    "ratio",
    "level",
    "pct_change",
    "count",
    "date",
    "r2",
    "aic",
    "statistic",
)


class FactError(ValueError):
    """A fact is malformed (bad ID, kind, value or range)."""


class FactConflictError(FactError):
    """The same fact ID carries different values in two staging files."""


class FactNotFoundError(KeyError):
    """A template asked for a fact ID that facts.json does not hold."""


# ---------------------------------------------------------------------------------
# display formatters, one per kind [D-022]
# ---------------------------------------------------------------------------------


def _fmt_correlation(v: Any) -> str:
    return f"{float(v):+.2f}"


def _fmt_beta(v: Any) -> str:
    return f"{float(v):+.2f}"


def _fmt_pvalue(v: Any) -> str:
    return "<0.001" if float(v) < 0.001 else f"{float(v):.3f}"


def _fmt_probability(v: Any) -> str:
    return f"{float(v) * 100:.1f}%"


def _fmt_pp_difference(v: Any) -> str:
    return f"{float(v):+.1f} pp"


def _fmt_ratio(v: Any) -> str:
    return f"{float(v):.2f}"


def _fmt_level(v: Any) -> str:
    return f"{float(v):,.2f}"


def _fmt_pct_change(v: Any) -> str:
    return f"{float(v):+.1f}%"


def _fmt_count(v: Any) -> str:
    return f"{int(v):,}"


def _fmt_date(v: Any) -> str:
    return v.isoformat() if isinstance(v, dt.date) else str(v)


def _fmt_r2(v: Any) -> str:
    return f"{float(v):.3f}"


def _fmt_aic(v: Any) -> str:
    return f"{float(v):,.1f}"


def _fmt_statistic(v: Any) -> str:
    return f"{float(v):.2f}"


FORMATTERS: dict[str, Callable[[Any], str]] = {
    "correlation": _fmt_correlation,
    "beta": _fmt_beta,
    "pvalue": _fmt_pvalue,
    "probability": _fmt_probability,
    "pp_difference": _fmt_pp_difference,
    "ratio": _fmt_ratio,
    "level": _fmt_level,
    "pct_change": _fmt_pct_change,
    "count": _fmt_count,
    "date": _fmt_date,
    "r2": _fmt_r2,
    "aic": _fmt_aic,
    "statistic": _fmt_statistic,
}
assert set(FORMATTERS) == set(KINDS)


def format_value(kind: str, value: Any) -> str:
    if kind not in FORMATTERS:
        raise FactError(f"unknown kind {kind!r}; allowed: {', '.join(KINDS)}")
    return FORMATTERS[kind](value)


# ---------------------------------------------------------------------------------
# the record
# ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class Fact:
    id: str
    value: float | int | str
    unit: str
    display: str
    kind: str
    method: str
    source_table: str
    pass_id: str
    ci_low: float | None = None
    ci_high: float | None = None
    n: int | None = None
    sample: str | None = None
    notes: str | None = None

    def to_json(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_json(cls, d: dict[str, Any]) -> Fact:
        return cls(**d)


def validate_id(fact_id: str) -> str:
    if not isinstance(fact_id, str) or not FACT_ID_RE.fullmatch(fact_id):
        raise FactError(
            f"bad fact id {fact_id!r}: expected "
            "<question>.<metric>.<frequency>.<pair_or_series>[.<variant>] "
            "or ai.events.<metric> in dotted lowercase"
        )
    return fact_id


def _check_number(name: str, v: Any) -> None:
    if isinstance(v, bool) or not isinstance(v, int | float):
        raise FactError(f"{name} must be a number, got {v!r}")
    if not math.isfinite(float(v)):
        raise FactError(f"{name} must be finite, got {v!r}")


def build_fact(
    id: str,  # noqa: A002 - the registry's public signature uses `id`
    value: Any,
    *,
    unit: str,
    kind: str,
    method: str,
    source_table: str,
    pass_id: str,
    display: str | None = None,
    ci_low: float | None = None,
    ci_high: float | None = None,
    n: int | None = None,
    sample: str | None = None,
    notes: str | None = None,
) -> Fact:
    """Validate the inputs and return a Fact (no I/O)."""
    validate_id(id)
    if kind not in KINDS:
        raise FactError(f"{id}: unknown kind {kind!r}; allowed: {', '.join(KINDS)}")
    if not PASS_ID_RE.fullmatch(pass_id):
        raise FactError(f"{id}: pass_id must look like P05, got {pass_id!r}")
    for name, s in (("unit", unit), ("method", method), ("source_table", source_table)):
        if not isinstance(s, str) or not s.strip():
            raise FactError(f"{id}: {name} must be a non-empty string")

    if kind == "date":
        if isinstance(value, dt.date):
            value = value.isoformat()
        try:
            dt.date.fromisoformat(str(value))
        except ValueError as e:
            raise FactError(f"{id}: date facts need an ISO date, got {value!r}") from e
    else:
        _check_number(f"{id}: value", value)
        if hasattr(value, "item"):  # numpy scalar -> python scalar
            value = value.item()
    if kind == "correlation" and not -1.0 <= float(value) <= 1.0:
        raise FactError(f"{id}: correlation outside [-1, 1]: {value}")
    if kind in ("pvalue", "probability", "r2") and not 0.0 <= float(value) <= 1.0:
        raise FactError(f"{id}: {kind} outside [0, 1]: {value}")
    if kind == "count" and (float(value) != int(value) or int(value) < 0):
        raise FactError(f"{id}: count must be a non-negative integer: {value}")

    for name, bound in (("ci_low", ci_low), ("ci_high", ci_high)):
        if bound is not None:
            _check_number(f"{id}: {name}", bound)
    if ci_low is not None and ci_high is not None:
        if not ci_low <= ci_high:
            raise FactError(f"{id}: ci_low {ci_low} > ci_high {ci_high}")
        if kind != "date" and not ci_low <= float(value) <= ci_high:
            raise FactError(f"{id}: value {value} outside its CI [{ci_low}, {ci_high}]")
    if (ci_low is None) != (ci_high is None):
        raise FactError(f"{id}: give both ci_low and ci_high, or neither")
    if n is not None and (isinstance(n, bool) or not isinstance(n, int) or n < 0):
        raise FactError(f"{id}: n must be a non-negative integer")

    return Fact(
        id=id,
        value=value,
        unit=unit,
        display=display if display is not None else format_value(kind, value),
        kind=kind,
        method=method,
        source_table=source_table,
        pass_id=pass_id,
        ci_low=None if ci_low is None else float(ci_low),
        ci_high=None if ci_high is None else float(ci_high),
        n=n,
        sample=sample,
        notes=notes,
    )


# ---------------------------------------------------------------------------------
# staging, merge, freeze
# ---------------------------------------------------------------------------------


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with tmp.open("w", encoding="utf-8", newline="\n") as fh:
        json.dump(payload, fh, indent=2, sort_keys=True, ensure_ascii=False)
        fh.write("\n")
    tmp.replace(path)


def _read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def register(
    id: str,  # noqa: A002
    value: Any,
    *,
    unit: str,
    kind: str,
    method: str,
    source_table: str,
    pass_id: str,
    display: str | None = None,
    ci_low: float | None = None,
    ci_high: float | None = None,
    n: int | None = None,
    sample: str | None = None,
    notes: str | None = None,
    staging_dir: Path | None = None,
) -> Fact:
    """Validate a fact and write it into ``staging/<pass_id>.json``."""
    fact = build_fact(
        id,
        value,
        unit=unit,
        kind=kind,
        method=method,
        source_table=source_table,
        pass_id=pass_id,
        display=display,
        ci_low=ci_low,
        ci_high=ci_high,
        n=n,
        sample=sample,
        notes=notes,
    )
    sdir = staging_dir or paths.FACTS_STAGING_DIR
    path = sdir / f"{pass_id}.json"
    payload: dict[str, Any] = (
        _read_json(path) if path.exists() else {"pass_id": pass_id, "facts": {}}
    )
    payload["facts"][fact.id] = fact.to_json()
    _write_json(path, payload)
    return fact


def _same_value(a: Any, b: Any) -> bool:
    if isinstance(a, int | float) and isinstance(b, int | float):
        return a == b or math.isclose(float(a), float(b), rel_tol=1e-12, abs_tol=0.0)
    return a == b


def merge(staging_dir: Path | None = None, out_path: Path | None = None) -> dict[str, Fact]:
    """Combine staging files into facts.json (sorted by ID).

    Raises FactConflictError when one ID appears with different values.
    Identical duplicates are kept once (the earliest pass wins).
    """
    sdir = staging_dir or paths.FACTS_STAGING_DIR
    out = out_path or paths.FACTS_JSON
    merged: dict[str, Fact] = {}
    origin: dict[str, str] = {}
    conflicts: list[str] = []
    files = sorted(sdir.glob("P*.json")) if sdir.exists() else []
    for f in files:
        payload = _read_json(f)
        for fid, rec in payload.get("facts", {}).items():
            fact = Fact.from_json(rec)
            validate_id(fid)
            if fid in merged:
                if not _same_value(merged[fid].value, fact.value):
                    conflicts.append(
                        f"{fid}: {merged[fid].value!r} ({origin[fid]}) vs {fact.value!r} ({f.name})"
                    )
                continue
            merged[fid] = fact
            origin[fid] = f.name
    if conflicts:
        raise FactConflictError("conflicting fact values:\n  " + "\n  ".join(conflicts))
    ordered = {k: merged[k] for k in sorted(merged)}
    _write_json(out, {"facts": {k: v.to_json() for k, v in ordered.items()}})
    return ordered


def file_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 16), b""):
            h.update(chunk)
    return h.hexdigest()


def freeze(
    facts_path: Path | None = None,
    lock_path: Path | None = None,
    *,
    config_path: Path | None = None,
) -> dict[str, Any]:
    """Write facts.lock.json for the current facts.json and return it."""
    from crn import config as _config
    from crn import gitinfo

    fpath = facts_path or paths.FACTS_JSON
    lpath = lock_path or paths.FACTS_LOCK_JSON
    if not fpath.exists():
        raise FileNotFoundError(f"{fpath} does not exist: run merge() first")
    data = _read_json(fpath)
    lock = {
        "sha256": file_sha256(fpath),
        "n_facts": len(data.get("facts", {})),
        "created_at": now_ist_iso(),
        "config_hash": _config.config_hash(config_path),
        "git_commit": gitinfo.head_commit(),
    }
    _write_json(lpath, lock)
    return lock


def verify_lock(facts_path: Path | None = None, lock_path: Path | None = None) -> bool:
    """True when facts.json still hashes to the value frozen in facts.lock.json."""
    fpath = facts_path or paths.FACTS_JSON
    lpath = lock_path or paths.FACTS_LOCK_JSON
    return file_sha256(fpath) == _read_json(lpath)["sha256"]


# ---------------------------------------------------------------------------------
# read side, for templates
# ---------------------------------------------------------------------------------


class FactStore:
    """An immutable, in-memory view of one facts.json."""

    def __init__(self, facts: dict[str, Fact]) -> None:
        self._facts = dict(facts)

    @classmethod
    def load(cls, path: Path | None = None) -> FactStore:
        p = path or paths.FACTS_JSON
        data = _read_json(p)
        return cls({k: Fact.from_json(v) for k, v in data.get("facts", {}).items()})

    def __contains__(self, fact_id: object) -> bool:
        return fact_id in self._facts

    def __len__(self) -> int:
        return len(self._facts)

    def ids(self) -> list[str]:
        return sorted(self._facts)

    def fact(self, fact_id: str) -> Fact:
        try:
            return self._facts[fact_id]
        except KeyError:
            raise FactNotFoundError(fact_id) from None

    def get(self, fact_id: str) -> float | int | str:
        return self.fact(fact_id).value

    def display(self, fact_id: str) -> str:
        return self.fact(fact_id).display


def get(fact_id: str, path: Path | None = None) -> float | int | str:
    return FactStore.load(path).get(fact_id)


def display(fact_id: str, path: Path | None = None) -> str:
    return FactStore.load(path).display(fact_id)
