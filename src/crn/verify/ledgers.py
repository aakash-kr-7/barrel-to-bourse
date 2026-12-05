"""`crn verify ledgers`: structural checks on the governance records.

The ledgers live in ``build_control/``, which git ignores except for
``holdout_seal.json``. On a fresh clone they are absent by design: the check
then reports ``governance records are local-only; skipped`` and passes.

Format the parser expects (AGENTS.md §4):
  * entries start with a level-3 heading ``### D-001: title`` (``R-``, ``AIERR-``);
  * fields are bullet lines ``- **Field:** value``;
  * Change Records in a pass log are defined as ``- **CR-P05-01**`` or ``### CR-P05-01``.

Failures: IDs not unique or not sequential; a D-entry without a valid strength
(S1-S4) or a falsifier; a status or "supersedes" link to a missing ID; an
R-entry without a grade; an R-entry graded below B that backs a fact; a pass
log without an exit-gate section; a PASS_INDEX row without a matching log;
a malformed Change Record sequence.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from crn import paths
from crn.facts import FACT_ID_RE

SKIP_MESSAGE = "governance records are local-only; skipped"

ENTRY_RE = {
    "D": re.compile(r"^###\s+(D-(\d{3}))\b", re.MULTILINE),
    "R": re.compile(r"^###\s+(R-(\d{3}))\b", re.MULTILINE),
    "AIERR": re.compile(r"^###\s+(AIERR-(\d{3}))\b", re.MULTILINE),
}
FIELD_RE = re.compile(r"^\s*[-*]\s+\*\*(.+?):\*\*[ \t]*(.*)$", re.MULTILINE)
STRENGTH_RE = re.compile(r"^\s*S[1-4]\b")
GRADE_RE = re.compile(r"^\s*([A-E])\b")
SUPERSEDED_BY_RE = re.compile(r"superseded\s+by\s+(D-\d{3})", re.IGNORECASE)
SUPERSEDES_RE = re.compile(r"\bsupersedes\s+(D-\d{3})", re.IGNORECASE)
R_REF_RE = re.compile(r"\bR-\d{3}\b")
CR_DEF_RE = re.compile(r"^(?:#{2,4}\s+|\s*[-*]\s+\*\*)(CR-P(\d{2})-(\d{2}))\b", re.MULTILINE)
PASS_LOG_RE = re.compile(r"^(P\d{2})_[A-Za-z0-9_\-]+\.md$")
PASS_INDEX_ROW_RE = re.compile(r"^\|[ \t]*(P\d{2})[ \t]*\|(.*)$", re.MULTILINE)
EXIT_GATE_RE = re.compile(r"^#{1,6}\s.*exit\s+gate", re.IGNORECASE | re.MULTILINE)
FACT_TOKEN_RE = re.compile(rf"\b{FACT_ID_RE.pattern.removeprefix('^').removesuffix('$')}\b")


@dataclass
class Entry:
    id: str
    number: int
    title: str
    fields: dict[str, str]
    body: str


@dataclass
class LedgerReport:
    skipped: bool = False
    errors: list[str] = field(default_factory=list)
    counts: dict[str, int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not self.errors


def parse_entries(text: str, kind: str) -> list[Entry]:
    rx = ENTRY_RE[kind]
    matches = list(rx.finditer(text))
    entries: list[Entry] = []
    for i, m in enumerate(matches):
        end = matches[i + 1].start() if i + 1 < len(matches) else len(text)
        chunk = text[m.start() : end]
        # Stop the entry at the next level-1/2 heading (section break).
        first_nl = chunk.find("\n")
        if first_nl != -1:
            sec = re.compile(r"^#{1,2}\s", re.MULTILINE).search(chunk, first_nl + 1)
            if sec:
                chunk = chunk[: sec.start()]
        title_line = chunk.splitlines()[0]
        fields = {k.strip().lower(): v.strip() for k, v in FIELD_RE.findall(chunk)}
        entries.append(Entry(m.group(1), int(m.group(2)), title_line, fields, chunk))
    return entries


def _check_sequence(entries: list[Entry], label: str, errors: list[str]) -> None:
    seen: set[str] = set()
    for expected, e in enumerate(entries, start=1):
        if e.id in seen:
            errors.append(f"{label}: duplicate id {e.id}")
        seen.add(e.id)
        if e.number != expected:
            errors.append(f"{label}: {e.id} out of sequence (expected #{expected:03d})")


def _field(e: Entry, *names: str) -> str | None:
    for n in names:
        v = e.fields.get(n.lower())
        if v is not None:
            return v
    return None


def _facts_r_refs(facts_path: Path) -> dict[str, list[str]]:
    """R-IDs cited by each fact (in notes or source_table)."""
    if not facts_path.exists():
        return {}
    data = json.loads(facts_path.read_text(encoding="utf-8"))
    refs: dict[str, list[str]] = {}
    for fid, rec in data.get("facts", {}).items():
        text = " ".join(str(rec.get(k) or "") for k in ("notes", "source_table", "method"))
        for r in R_REF_RE.findall(text):
            refs.setdefault(r, []).append(fid)
    return refs


def verify_ledgers(
    control_dir: Path | None = None,
    facts_path: Path | None = None,
) -> LedgerReport:
    cdir = control_dir or paths.BUILD_CONTROL_DIR
    fpath = facts_path or paths.FACTS_JSON
    files = {
        "D": cdir / "decision_ledger.md",
        "R": cdir / "research_ledger.md",
        "AIERR": cdir / "ai_error_log.md",
    }
    logs_dir = cdir / "pass_logs"
    report = LedgerReport()
    present = [p.exists() for p in files.values()] + [logs_dir.is_dir()]
    if not any(present):
        report.skipped = True
        return report
    errors = report.errors
    for p in files.values():
        if not p.exists():
            errors.append(f"{p.name} missing while other governance records exist")
    # The extracted evaluator package ships the three ledgers without local pass records [D-121].
    if not logs_dir.is_dir() and (
        (cdir / "HANDOFF.md").exists() or not (cdir / "holdout_seal.json").is_file()
    ):
        errors.append("pass_logs/ missing while other governance records exist")

    parsed: dict[str, list[Entry]] = {}
    for kind, p in files.items():
        if p.exists():
            parsed[kind] = parse_entries(p.read_text(encoding="utf-8"), kind)
            _check_sequence(parsed[kind], p.name, errors)
            report.counts[kind] = len(parsed[kind])

    d_ids = {e.id for e in parsed.get("D", [])}
    for e in parsed.get("D", []):
        strength = _field(e, "strength")
        if not strength or not STRENGTH_RE.match(strength):
            errors.append(f"{e.id}: missing or invalid strength (need S1-S4)")
        falsifier = _field(e, "falsifier")
        if not falsifier:
            errors.append(f"{e.id}: missing falsifier")
        status = _field(e, "status") or ""
        if not status:
            errors.append(f"{e.id}: missing status")
        # "Status update (Pxx)" lines are the one permitted append to an old entry.
        all_status = " ".join(v for k, v in e.fields.items() if k.startswith("status"))
        for ref in SUPERSEDED_BY_RE.findall(all_status):
            if ref not in d_ids:
                errors.append(f"{e.id}: status points to missing {ref}")
        for ref in SUPERSEDES_RE.findall(e.body):
            if ref not in d_ids:
                errors.append(f"{e.id}: supersedes missing {ref}")

    grades: dict[str, str] = {}
    for e in parsed.get("R", []):
        g = _field(e, "grade", "reliability grade")
        m = GRADE_RE.match(g or "")
        if not m:
            errors.append(f"{e.id}: missing reliability grade (A-E)")
            continue
        grades[e.id] = m.group(1)
        used_by = _field(e, "used by") or ""
        fact_ids = [t for t in FACT_TOKEN_RE.findall(used_by) if FACT_ID_RE.fullmatch(t)]
        if fact_ids and grades[e.id] not in ("A", "B"):
            errors.append(
                f"{e.id}: grade {grades[e.id]} backs fact(s) {', '.join(fact_ids)}; need A or B"
            )
    for rid, fids in _facts_r_refs(fpath).items():
        if rid not in grades:
            errors.append(f"facts.json cites {rid}, which the research ledger does not hold")
        elif grades[rid] not in ("A", "B"):
            errors.append(
                f"{rid}: grade {grades[rid]} backs fact(s) {', '.join(fids)}; need A or B"
            )

    if logs_dir.is_dir():
        logs: dict[str, Path] = {}
        for p in sorted(logs_dir.glob("*.md")):
            if p.name == "PASS_INDEX.md":
                continue
            m = PASS_LOG_RE.match(p.name)
            if not m:
                continue
            logs.setdefault(m.group(1), p)
            text = p.read_text(encoding="utf-8")
            if not EXIT_GATE_RE.search(text):
                errors.append(f"{p.name}: no exit-gate section")
            crs = CR_DEF_RE.findall(text)
            seen_cr: set[str] = set()
            for n, (cr_id, pass_num, seq) in enumerate(crs, start=1):
                if f"P{pass_num}" != m.group(1):
                    errors.append(f"{p.name}: {cr_id} belongs to another pass")
                if cr_id in seen_cr:
                    errors.append(f"{p.name}: duplicate {cr_id}")
                seen_cr.add(cr_id)
                if int(seq) != n:
                    errors.append(f"{p.name}: {cr_id} out of sequence (expected #{n:02d})")
        report.counts["pass_logs"] = len(logs)
        index = logs_dir / "PASS_INDEX.md"
        if not index.exists():
            errors.append("pass_logs/PASS_INDEX.md missing")
        else:
            for pid, row in PASS_INDEX_ROW_RE.findall(index.read_text(encoding="utf-8")):
                cells = [cell.strip() for cell in row.strip().rstrip("|").split("|")]
                if len(cells) == 7 and cells[3].lower() == "planned":
                    continue
                if pid not in logs:
                    errors.append(f"PASS_INDEX row {pid} has no matching pass log")
    return report
