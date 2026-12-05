"""numcheck: fail on any number a reader sees that no fact backs.

Input is check-mode output from :mod:`crn.templating`, where every fact is
wrapped as ``⟦F:<id>⟧<display>⟦/F⟧``. Everything inside a sentinel is trusted
(and, when a FactStore is given, its ID must exist and its text must equal the
fact's display string). Every other digit must match the whitelist in
``config/numcheck_whitelist.yaml`` [D-023]; otherwise it is a violation.
"""

from __future__ import annotations

import fnmatch
import math
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from crn import paths
from crn.facts import FactError, FactStore
from crn.templating import part_display

SENTINEL_RE = re.compile(r"⟦F:([^⟧]*)⟧(.*?)⟦/F⟧", re.DOTALL)
FENCE_RE = re.compile(r"^(```|~~~).*?^\1[^\n]*$", re.DOTALL | re.MULTILINE)
HTML_TAG_RE = re.compile(r"<[^>]*>")
# Style and script bodies and comments are not reader-visible text [D-114].
HTML_HIDDEN_RE = re.compile(
    r"<(style|script)\b[^>]*>.*?</\1\s*>|<!--.*?-->", re.DOTALL | re.IGNORECASE
)
DIGIT_TOKEN_RE = re.compile(r"[+\-−]?\d[\d,]*(?:\.\d+)?%?")
SCANNED_SUFFIXES = (".md", ".txt", ".html", ".htm", ".csv", ".json", ".tex")

_BEFORE = r"(?<![A-Za-z0-9.,])"
_AFTER = r"(?![A-Za-z0-9])"


@dataclass(frozen=True)
class Whitelist:
    token_res: tuple[re.Pattern[str], ...]
    strip_res: tuple[re.Pattern[str], ...]
    context_res: tuple[re.Pattern[str], ...]
    skip_code_globs: tuple[str, ...]

    @classmethod
    def load(cls, path: Path | None = None) -> Whitelist:
        with (path or paths.NUMCHECK_WHITELIST_YAML).open(encoding="utf-8") as fh:
            raw: dict[str, Any] = yaml.safe_load(fh) or {}
        return cls(
            token_res=tuple(
                re.compile(_BEFORE + "(?:" + p["pattern"] + ")" + _AFTER)
                for p in raw.get("token_patterns", [])
            ),
            strip_res=tuple(re.compile(p["pattern"]) for p in raw.get("strip_patterns", [])),
            context_res=tuple(
                re.compile(p["pattern"], re.MULTILINE) for p in raw.get("context_patterns", [])
            ),
            skip_code_globs=tuple(raw.get("skip_code_blocks_in", [])),
        )


@dataclass(frozen=True)
class Violation:
    file: str
    line: int
    token: str
    text: str

    def __str__(self) -> str:
        return f"{self.file}:{self.line}: bare number {self.token!r} in: {self.text.strip()[:120]}"


@dataclass
class NumcheckResult:
    files_scanned: int = 0
    facts_seen: int = 0
    violations: list[Violation] = field(default_factory=list)
    sentinel_errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.violations and not self.sentinel_errors


def _blank_keep_newlines(m: re.Match[str]) -> str:
    return "".join("\n" if ch == "\n" else " " for ch in m.group(0))


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(paths.ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def rounded_beta(value: float) -> str:
    """One decimal in prose (half away from zero), with unsigned zero [D-137]."""
    magnitude = math.floor(abs(value) * 10 + 0.5)
    sign = "-" if magnitude and value < 0 else ""
    return f"{sign}{magnitude / 10:.1f}"


def reading_display(display: str) -> str:
    """Keep registered precision and omit the sign of rounded zero."""
    return display[1:] if re.fullmatch(r"-0\.0+%?", display) else display


def scan_text(
    text: str,
    *,
    filename: str = "<text>",
    whitelist: Whitelist | None = None,
    store: FactStore | None = None,
    skip_code_blocks: bool | None = None,
    strip_html: bool | None = None,
) -> NumcheckResult:
    wl = whitelist or Whitelist.load()
    res = NumcheckResult(files_scanned=1)

    def _sentinel(m: re.Match[str]) -> str:
        fid, inner = m.group(1), m.group(2)
        fid, _, part = fid.partition("#")  # "<id>#ci_low": a part of the fact [D-114]
        res.facts_seen += 1
        if store is not None:
            if fid not in store:
                res.sentinel_errors.append(f"{filename}: unknown fact id {fid!r}")
            elif part:
                try:
                    fact = store.fact(fid)
                    if (
                        part == "round1"
                        and fact.kind == "beta"
                        and isinstance(fact.value, float | int)
                    ):
                        want = rounded_beta(fact.value)
                    else:
                        want = part_display(fact, part)
                except FactError as exc:
                    res.sentinel_errors.append(f"{filename}: {exc}")
                else:
                    if inner != want:
                        res.sentinel_errors.append(
                            f"{filename}: fact {fid!r} part {part!r} shows {inner!r}, "
                            f"registry says {want!r}"
                        )
            elif inner not in (store.display(fid), reading_display(store.display(fid))):
                res.sentinel_errors.append(
                    f"{filename}: fact {fid!r} shows {inner!r}, registry says "
                    f"{store.display(fid)!r}"
                )
        return _blank_keep_newlines(m)

    body = SENTINEL_RE.sub(_sentinel, text)
    if "⟦F:" in body or "⟦/F⟧" in body:
        res.sentinel_errors.append(f"{filename}: unbalanced fact sentinel")
        body = body.replace("⟦/F⟧", " ").replace("⟦F:", " ")

    if skip_code_blocks is None:
        skip_code_blocks = any(fnmatch.fnmatch(filename, g) for g in wl.skip_code_globs)
    if skip_code_blocks:
        body = FENCE_RE.sub(_blank_keep_newlines, body)
    if strip_html is None:
        strip_html = filename.lower().endswith((".html", ".htm"))
    if strip_html:
        body = HTML_HIDDEN_RE.sub(_blank_keep_newlines, body)
        body = HTML_TAG_RE.sub(_blank_keep_newlines, body)

    for lineno, line in enumerate(body.split("\n"), start=1):
        work = line
        for rx in wl.context_res:
            work = rx.sub(" ", work)
        for rx in wl.strip_res:
            work = rx.sub(" ", work)
        for rx in wl.token_res:
            work = rx.sub(" ", work)
        for m in DIGIT_TOKEN_RE.finditer(work):
            res.violations.append(Violation(filename, lineno, m.group(0), line))
    return res


def iter_files(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    return sorted(
        p for p in target.rglob("*") if p.is_file() and p.suffix.lower() in SCANNED_SUFFIXES
    )


def scan_path(
    target: Path,
    *,
    whitelist: Whitelist | None = None,
    store: FactStore | None = None,
    evidence: Path | None = None,
) -> NumcheckResult:
    wl = whitelist or Whitelist.load()
    total = NumcheckResult()
    for p in iter_files(target):
        if p.suffix.lower() == ".pdf":
            r = scan_pdf(p, evidence=evidence, whitelist=wl, store=store)
        else:
            r = scan_text(
                p.read_text(encoding="utf-8"), filename=_rel(p), whitelist=wl, store=store
            )
        total.files_scanned += 1
        total.facts_seen += r.facts_seen
        total.violations.extend(r.violations)
        total.sentinel_errors.extend(r.sentinel_errors)
    return total


def scan_pdf(
    target: Path, *, evidence: Path | None, whitelist: Whitelist, store: FactStore | None
) -> NumcheckResult:
    """Check extracted PDF numbers against the checked source text when available [D-123]."""
    import pdfplumber

    with pdfplumber.open(target) as pdf:
        pages = [page.dedupe_chars().extract_text() or "" for page in pdf.pages]
    if not pages or not all(page.strip() for page in pages):
        return NumcheckResult(1, sentinel_errors=[f"{target.name}: empty PDF text layer"])
    if evidence is None:
        return scan_text("\n".join(pages), filename=_rel(target), whitelist=whitelist, store=store)
    if store is None:
        return NumcheckResult(1, sentinel_errors=[f"{target.name}: PDF evidence needs facts.json"])
    checked = evidence.read_text(encoding="utf-8")
    result = scan_text(checked, filename=evidence.name, whitelist=whitelist, store=store)
    expected = SENTINEL_RE.sub(r"\2", checked).split("\f")
    if len(expected) == 1:
        pages = ["\n".join(pages)]
    if len(expected) != len(pages):
        result.sentinel_errors.append(f"{target.name}: PDF and evidence page counts differ")
        return result

    def numbers(text: str) -> Counter[str]:
        normalized = unicodedata.normalize("NFKC", text).replace("−", "-")
        normalized = re.sub(r"-(?:[ \t]*\n[ \t]*)+(?=\d)", "-", normalized)
        return Counter(DIGIT_TOKEN_RE.findall(normalized))

    for index, (observed, source) in enumerate(zip(pages, expected, strict=True), 1):
        actual, want = numbers(observed), numbers(source)
        if actual != want:
            result.sentinel_errors.append(
                f"{target.name} p{index}: missing numbers {list((want - actual).elements())}; "
                f"unexpected numbers {list((actual - want).elements())}"
            )
    return result


SELF_TEST_CLEAN = (
    "## 3.1 Correlation\n"
    "The ⟦F:q1.corr.daily.brent_usd__n50.pearson⟧+0.12⟦/F⟧ daily correlation over the "
    "60-day window since 2016-04-01 (FY17 onwards, lag +1, k=1) is descriptive [D-013].\n"
)
SELF_TEST_PLANTED = SELF_TEST_CLEAN + "Nifty 500 fell 23.2% in March.\n"
SELF_TEST_EXPECTED = {"23.2%"}


def self_test(whitelist: Whitelist | None = None) -> tuple[bool, str]:
    """Plant a bare number and prove numcheck catches it; prove clean text passes."""
    wl = whitelist or Whitelist.load()
    clean = scan_text(SELF_TEST_CLEAN, whitelist=wl)
    planted = scan_text(SELF_TEST_PLANTED, whitelist=wl)
    tokens = {v.token for v in planted.violations}
    ok = clean.ok and not planted.ok and tokens == SELF_TEST_EXPECTED
    msg = (
        f"clean sample: {len(clean.violations)} violations (expect 0); "
        f"planted sample: caught {sorted(tokens)} (expect {sorted(SELF_TEST_EXPECTED)})"
    )
    return ok, msg
