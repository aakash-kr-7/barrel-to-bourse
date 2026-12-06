"""Release gates run by `crn verify all` after the core checks [D-127].

Each check returns a list of problems; an empty list means it passed. The checks read the
built outputs (rendered documents, the dashboard build and its QA reports, the brief and
deck PDFs, the evaluator package) and the governance records. None writes into the
project tree, except the fact re-derivation, which writes only to a temporary folder.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import tempfile
import zipfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from crn import paths

# Invariant 14 and the language rules of AGENTS §9, as the dashboard DOM scan states them.
BANNED_CLAIMS = (
    r"urals discount of \$5\.60",
    r"nifty 50\s*=\s*49\.00% of free-float market cap",
    r"nifty 50\s*[≈~]\s*54\.5% of nifty 500",
    r"nifty 500 tri/pri 5-year cagrs of 12\.18%\s*/\s*10\.52%",
    r"rbi moved to transaction-based reference rate on 2 may 2016",
    r"forward-fill attenuates correlation by 8%",
    r"brent variance is 47[×x] fx variance",
)
BANNED_PHRASES = (r"proves", r"causes", r"caused by", r"drives", r"guaranteed", r"alpha")
BANNED_RE = re.compile(
    r"(?<!\w)(?:" + "|".join(BANNED_CLAIMS + BANNED_PHRASES) + r")(?!\w)", re.IGNORECASE
)
CLAIM_RE = re.compile(r"(?<!\w)(?:" + "|".join(BANNED_CLAIMS) + r")(?!\w)", re.IGNORECASE)
# A banned word inside a rule against it ("never say the rupee causes ...") is not a claim.
NEGATION_RE = re.compile(r"\b(?:never|not|no|nor|avoid)\b[^.;:]*$", re.IGNORECASE)
MARKERS = re.compile(r"\b(?:FIXTURE|UNFROZEN)\b")
SHA_RE = re.compile(r"sha-?256\s+([0-9a-f]{8,64})\b", re.IGNORECASE)

# Paths that must never enter the evaluator package (AGENTS §12, config/package.yaml).
PRIVATE_PREFIXES = (
    "reference/",
    "artefact_docs/",
    "notes/",
    "scratch/",
    ".claude/",
    ".cursor/",
    ".codex/",
    ".gemini/",
    ".git/",
    ".venv/",
    "build_control/pass_logs/",
    "build_control/p09/",
    "data/raw/nifty/",
    "data/raw/fx/fbil/",
    "data/raw/fx/rbi/",
    "data/raw/controls/local/",
    "data/interim/local/",
    "data/final/local/",
    "build/logs/",
    "submission/",
)
PRIVATE_NAMES = {
    "AGENTS.md",
    "CLAUDE.md",
    "CLAUDE.local.md",
    "GEMINI.md",
    "prompts.md",
    "FInal_recommendation.pdf",
    ".mcp.json",
    ".env",
    "build_control/HANDOFF.md",
    "build_control/PASS_INDEX.md",
    "build_control/mock_panel_report.md",
}
PRIVATE_PATTERNS = (
    re.compile(r"(^|/)[^/]*\.prompts\.md$"),
    re.compile(r"Study_Guide", re.IGNORECASE),
    re.compile(r"(^|/)\.env(\.|$)"),
    re.compile(r"\.(pem|key)$"),
    re.compile(r"(^|/)RBRTEd_[^/]*\.xls$"),
)


@dataclass(frozen=True)
class Check:
    name: str
    problems: list[str]

    @property
    def ok(self) -> bool:
        return not self.problems


def _text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def reader_texts(root: Path) -> list[Path]:
    """Evaluator-facing text: rendered docs, root docs, PDF text and the dashboard DOM text."""
    files = sorted((root / "docs" / "rendered").glob("*.md"))
    files += [root / n for n in ("README.md", "START_HERE.md", "LICENSING.md")]
    files += [
        root / "brief" / "out" / "brief.numbers.txt",
        root / "slides" / "out" / "deck.numbers.txt",
        root / "slides" / "out" / "qa_cheat_sheet.numbers.txt",
        root / "build" / "qa" / "dashboard" / "dom_text.md",
    ]
    return files


def check_code_hash(root: Path) -> list[str]:
    from crn.verify.codehash import check_against_seal

    ok, msg = check_against_seal(seal_path=root / "build_control" / "holdout_seal.json")
    return [] if ok else [msg]


def check_pdfs(root: Path) -> list[str]:
    """Check the release PDFs against their number evidence and handout page limits."""
    from pypdf import PdfReader

    from crn.facts import FactStore
    from crn.report.committee_facts import with_committee_facts
    from crn.verify import numcheck

    store = with_committee_facts(FactStore.load(root / "build/facts/facts.json"), root)
    problems: list[str] = []
    handouts = (
        root / "brief" / "out" / "brief.pdf",
        root / "slides" / "out" / "qa_cheat_sheet.pdf",
    )
    for pdf in (*handouts, root / "slides" / "out" / "deck.pdf"):
        evidence = pdf.with_name(pdf.stem + ".numbers.txt")
        if not pdf.is_file() or not evidence.is_file():
            problems.append(f"{pdf.relative_to(root).as_posix()}: PDF or its text evidence missing")
            continue
        res = numcheck.scan_path(pdf, store=store, evidence=evidence)
        problems += [f"{pdf.name}: {v}" for v in res.violations]
        problems += [f"{pdf.name}: {e}" for e in res.sentinel_errors]
        if pdf in handouts and len(PdfReader(str(pdf)).pages) != 1:
            problems.append(f"{pdf.name} is not exactly one page")
    return problems


def check_dashboard_qa(root: Path) -> list[str]:
    """The DOM number check and the other browser gates ran on the current build and passed."""
    qa = root / "build" / "qa" / "dashboard"
    html = root / "dashboard" / "dist" / "index.html"
    problems: list[str] = []
    if not html.is_file():
        return ["dashboard/dist/index.html missing: run `crn dashboard build`"]
    report = qa / "qa_all.json"
    if not report.is_file():
        return ["build/qa/dashboard/qa_all.json missing: run dashboard/scripts/qa_all.py"]
    if report.stat().st_mtime < html.stat().st_mtime:
        problems.append("dashboard QA is older than dashboard/dist/index.html: rerun qa_all.py")
    payload = json.loads(_text(report))
    codes = payload.get("exit_codes", {})
    if payload.get("ok") is not True:
        problems.append("dashboard QA (qa_all.py) did not pass")
    for name in ("build", "parity", "torture", "a11y", "domtext", "offline", "screens"):
        if codes.get(name) != 0:
            problems.append(f"dashboard QA gate {name} did not pass")
    return problems


def check_replication(root: Path) -> list[str]:
    """Rerun the cross-family replication tests; they need the H2 sign-off opt-in."""
    from crn.guard import UNSEAL_ENV_VALUE, UNSEAL_ENV_VAR

    if os.getenv(UNSEAL_ENV_VAR) != UNSEAL_ENV_VALUE:
        return [f"replication needs the H2 opt-in: set {UNSEAL_ENV_VAR} as in docs/p07_runbook.md"]
    tests = root / "tests" / "integration" / "test_replication_decision.py"
    # The project's pytest config already passes -q; a second -q would hide the summary line.
    run = subprocess.run(
        [sys.executable, "-m", "pytest", "-rs", "-p", "no:cacheprovider", str(tests)],
        cwd=root,
        capture_output=True,
        text=True,
        check=False,
    )
    summary = next(
        (line for line in reversed(run.stdout.splitlines()) if re.search(r"\d+ \w+ in ", line)),
        "",
    )
    if run.returncode != 0:
        return [f"replication tests failed: {summary or run.returncode}"]
    if "skipped" in summary or not re.search(r"\d+ passed", summary):
        return [f"replication tests did not run in full: {summary!r}"]
    return []


def check_facts_rederive(root: Path) -> list[str]:
    """Merging the staging files again reproduces facts.json and the frozen lock byte for byte."""
    from crn.facts import file_sha256, merge

    facts = root / "build" / "facts" / "facts.json"
    lock = json.loads(_text(root / "build" / "facts" / "facts.lock.json"))
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "facts.json"
        merge(root / "build" / "facts" / "staging", out)
        again = file_sha256(out)
    problems = []
    if again != lock["sha256"]:
        problems.append(f"re-merged facts sha256 {again[:12]} differs from the lock")
    if file_sha256(facts) != lock["sha256"]:
        problems.append("build/facts/facts.json no longer matches facts.lock.json")
    return problems


def check_banned(root: Path) -> list[str]:
    problems = []
    for path in reader_texts(root):
        if not path.is_file():
            problems.append(f"{path.relative_to(root).as_posix()}: missing")
            continue
        for n, line in enumerate(_text(path).splitlines(), 1):
            for m in BANNED_RE.finditer(line):
                negated = NEGATION_RE.search(line[: m.start()])
                if negated and not CLAIM_RE.fullmatch(m.group(0)):
                    continue
                problems.append(f"{path.relative_to(root).as_posix()}:{n}: {m.group(0)!r}")
    return problems


def check_manifest(root: Path) -> list[str]:
    from crn.ingest.manifest import ManifestError, check_immutable, read_manifest

    raw = root / "data" / "raw"
    try:
        check_immutable(raw, read_manifest(raw / "manifest.csv"))
    except ManifestError as exc:
        return [str(exc)]
    return []


def check_markers(root: Path) -> list[str]:
    problems = []
    meta = json.loads(_text(root / "build" / "dashboard_data" / "meta.json"))
    if meta.get("frozen") is not True or meta.get("data_source") != "real":
        problems.append("dashboard meta is not the frozen real-data build")
    for path in reader_texts(root):
        if path.is_file() and MARKERS.search(_text(path)):
            problems.append(f"{path.relative_to(root).as_posix()}: FIXTURE or UNFROZEN marker")
    return problems


def latest_package(root: Path) -> Path | None:
    zips = sorted((root / "submission").glob("crude_rupee_nifty_*.zip"))
    return zips[-1] if zips else None


def private_entries(names: list[str]) -> list[str]:
    bad = []
    for name in names:
        n = name.replace("\\", "/").removeprefix("./")
        if (
            n in PRIVATE_NAMES
            or n.startswith(PRIVATE_PREFIXES)
            or any(p.search(n) for p in PRIVATE_PATTERNS)
        ):
            bad.append(n)
    return bad


def check_package(root: Path) -> list[str]:
    archive = latest_package(root)
    if archive is None:
        return ["no evaluator package in submission/: run `crn package`"]
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        bad = z.testzip()
    problems = [f"{archive.name}: private path packaged: {n}" for n in private_entries(names)]
    if bad:
        problems.append(f"{archive.name}: corrupt member {bad}")
    if not (root / "submission" / "brief.pdf").is_file():
        problems.append("submission/brief.pdf (standalone brief) missing")
    return problems


def check_sha_consistency(root: Path) -> list[str]:
    """One facts hash across the signed-off dashboard, handouts, deck and commentary."""
    lock = json.loads(_text(root / "build" / "facts" / "facts.lock.json"))["sha256"]
    problems = []
    meta = json.loads(_text(root / "build" / "dashboard_data" / "meta.json"))
    if meta.get("facts_sha256") != lock:
        problems.append("dashboard meta facts_sha256 differs from facts.lock.json")
    html = root / "dashboard" / "dist" / "index.html"
    if not html.is_file() or lock not in _text(html):
        problems.append("dashboard/dist/index.html does not carry the locked facts sha256")
    surfaces = {
        "brief footer": root / "brief" / "out" / "brief.numbers.txt",
        "deck footer": root / "slides" / "out" / "deck.numbers.txt",
        "Q&A sheet footer": root / "slides" / "out" / "qa_cheat_sheet.numbers.txt",
        "commentary": root / "docs" / "rendered" / "commentary.md",
    }
    for label, path in surfaces.items():
        shown = SHA_RE.findall(_text(path)) if path.is_file() else []
        if not shown:
            problems.append(f"{label}: no facts sha256 shown ({path.relative_to(root).as_posix()})")
        problems += [
            f"{label}: sha256 {s} is not the locked facts hash"
            for s in shown
            if not lock.startswith(s.lower())
        ]
    return problems


def _git(root: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=False)


def check_seal(root: Path) -> list[str]:
    """Exactly one unseal event, recorded after the protocol-frozen tag and descended from it."""
    seal = json.loads(_text(root / "build_control" / "holdout_seal.json"))
    unseals = [e for e in seal.get("events", []) if e.get("type") == "unseal"]
    if len(unseals) != 1:
        return [f"holdout seal records {len(unseals)} unseal events; exactly one is required"]
    event = unseals[0]
    tag_time = _git(root, "log", "-1", "--format=%cI", "protocol-frozen").stdout.strip()
    if not tag_time:
        return ["git tag protocol-frozen not found"]
    problems = []
    if event["timestamp_ist"] <= tag_time:
        problems.append(f"unseal at {event['timestamp_ist']} is not after the tag ({tag_time})")
    anc = _git(root, "merge-base", "--is-ancestor", "protocol-frozen", event["commit"])
    if anc.returncode != 0:
        problems.append("the unseal commit does not descend from protocol-frozen")
    return problems


CHECKS: tuple[tuple[str, Callable[[Path], list[str]]], ...] = (
    ("code hash against the seal", check_code_hash),
    ("brief and deck PDF numbers", check_pdfs),
    ("dashboard QA on current build", check_dashboard_qa),
    ("replication", check_replication),
    ("facts re-derivation", check_facts_rederive),
    ("banned claims and phrases", check_banned),
    ("raw manifest hashes", check_manifest),
    ("no FIXTURE or UNFROZEN marker", check_markers),
    ("package excludes private paths", check_package),
    ("one facts sha256 everywhere", check_sha_consistency),
    ("holdout seal: one unseal after the tag", check_seal),
)


def run_all(root: Path | None = None) -> list[Check]:
    r = root or paths.ROOT
    results = []
    for name, fn in CHECKS:
        try:
            problems = fn(r)
        except Exception as exc:  # noqa: BLE001 - report the failure as the check's result
            problems = [f"{type(exc).__name__}: {exc}"]
        results.append(Check(name, problems))
    return results
