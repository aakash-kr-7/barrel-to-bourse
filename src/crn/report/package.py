"""Build the private evaluator archive and enforce its file rules [D-021, D-121, D-150]."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import posixpath
import re
import shutil
import tempfile
from html import escape
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit
from zipfile import ZIP_DEFLATED, ZipFile

import yaml
from markdown_it import MarkdownIt

from crn import paths
from crn.logging_utils import now_ist
from crn.verify.ledgers import verify_ledgers

COMPILED_MANIFEST = "data/final/manifest.sha256"
RELEASE_FILES = {
    "brief/out/committee_brief.pdf": "brief.pdf",
    "brief/out/committee_brief.numbers.txt": "brief.numbers.txt",
    "dashboard/dist/index.html": "dashboard/dist/index.html",
    "slides/out/committee/deck.pptx": "deck.pptx",
    "slides/out/committee/deck.pdf": "deck.pdf",
    "slides/out/committee/deck.numbers.txt": "deck.numbers.txt",
    "slides/out/qa_cheat_sheet.pdf": "qa_cheat_sheet.pdf",
    "slides/out/qa_cheat_sheet.numbers.txt": "qa_cheat_sheet.numbers.txt",
    "docs/rendered/committee_speaker_notes.md": "speaker_notes.md",
}
REQUIRED = (
    *RELEASE_FILES,
    "START_HERE.md",
    "README.md",
    "reproduce_headline.py",
    "build_control/decision_ledger.md",
    "build_control/research_ledger.md",
    "build_control/ai_error_log.md",
    "build_control/holdout_seal.json",
    "build_control/fix_queue.md",
    "build/dashboard_data/meta.json",
    "build/dashboard_data/committee.json",
    "build/results/brent_increment/evidence.json",
    "docs/analysis_contracts/alfred_dcoilbrenteu_vintages.csv",
    "docs/assignment_coverage.md",
    "docs/ownership_extract.md",
    "docs/verify_committee_finding.md",
    "build/facts/facts.json",
    "build/facts/facts.lock.json",
    "data/final/crude_rupee_nifty_dataset.xlsx",
    "data/final/dataset_daily.csv",
    "data/raw/manifest.csv",
    "docs/HUMAN_DOWNLOADS.md",
    "docs/rendered/ai_usage_note.md",
    "docs/rendered/results_q1_q3.md",
    "docs/rendered/results_q4_q5_regimes.md",
    "docs/rendered/results_decision.md",
    "dashboard/package-lock.json",
    "notebooks/explore_results.ipynb",
)
API_METADATA = {
    "id",
    "api_key",
    "request_id",
    "response_id",
    "completion_id",
    "conversation_id",
    "organisation_id",
    "organization_id",
    "project_id",
    "system_fingerprint",
    "api_metadata",
    "headers",
    "authorization",
    "access_token",
}
READING_PAGES = {
    "START_HERE.md",
    "LICENSING.md",
    "data/interim/validation_report.md",
    "docs/HUMAN_DOWNLOADS.md",
    "docs/assignment_coverage.md",
    "docs/brent_increment_decision.md",
    "docs/committee_evidence.md",
    "docs/data_dictionary.md",
    "docs/data_sources.md",
    "docs/p07_runbook.md",
    "docs/source_timing.md",
    "docs/ownership_extract.md",
    "docs/verify_committee_finding.md",
    "docs/rendered/ai_usage_note.md",
    "docs/rendered/event_verification.md",
    "docs/rendered/playbook.md",
    "docs/rendered/results_decision.md",
    "docs/rendered/results_q1_q3.md",
    "docs/rendered/results_q4_q5_regimes.md",
    "speaker_notes.md",
}


def reader_html(name: str, markdown: str) -> str:
    """Make the guide and its evidence readable in a browser straight from disk."""
    renderer = MarkdownIt("commonmark", {"html": True}).enable("table")
    tokens = renderer.parse(markdown)
    title = name
    for index, token in enumerate(tokens):
        if token.type == "heading_open":
            heading = tokens[index + 1].content
            token.attrSet("id", re.sub(r"[^\w -]", "", heading.lower()).replace(" ", "-"))
            if token.tag == "h1":
                title = heading
    for block in tokens:
        for token in block.children or []:
            if token.type != "link_open":
                continue
            link = urlsplit(str(token.attrGet("href") or ""))
            if link.scheme or not link.path:
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), link.path))
            if target in RELEASE_FILES:
                shipped = RELEASE_FILES[target]
                link = link._replace(
                    path=posixpath.relpath(shipped, posixpath.dirname(name) or ".")
                )
                target = shipped
                token.attrSet("href", urlunsplit(link))
            if target in READING_PAGES:
                token.attrSet("href", urlunsplit(link._replace(path=link.path[:-3] + ".html")))
    body = renderer.renderer.render(tokens, renderer.options, {})
    return (
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f"<title>{escape(title)}</title><style>"
        "body{max-width:69rem;margin:2rem auto;padding:0 1rem;color:#16232f;"
        "font:1rem/1.55 system-ui,sans-serif}a{color:#1b4f72}h1,h2{line-height:1.2}"
        "td,th{padding:.45rem .65rem;border:1px solid #d3dfe7;text-align:left}"
        "table{border-collapse:collapse;overflow-wrap:anywhere}code{overflow-wrap:anywhere}"
        "pre{overflow:auto;background:#eef4f7;padding:1rem}"
        "</style><main>" + body + "</main></html>"
    )


def sanitized(value: object) -> object:
    """Remove provider metadata while retaining domain IDs and evidence content."""
    if isinstance(value, dict):
        return {
            key: sanitized(item) for key, item in value.items() if key.lower() not in API_METADATA
        }
    if isinstance(value, list):
        return [sanitized(item) for item in value]
    return value


def matches(name: str, rules: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(name, rule) for rule in rules)


def build() -> tuple[Path, Path, int]:
    """Build and verify the ZIP before replacing the private delivery files."""
    root = paths.ROOT
    config = yaml.safe_load(paths.PACKAGE_YAML.read_text(encoding="utf-8"))
    required = [item for item in REQUIRED if not (root / item).is_file()]
    if required:
        raise ValueError("Missing evaluator files: " + ", ".join(required))
    ledger = verify_ledgers()
    if not ledger.ok or ledger.skipped:
        raise ValueError("Evaluator ledgers failed: " + "; ".join(ledger.errors))
    meta = json.loads((paths.DASHBOARD_DATA_DIR / "meta.json").read_text(encoding="utf-8"))
    facts_sha = hashlib.sha256(paths.FACTS_JSON.read_bytes()).hexdigest()
    if not meta["frozen"] or meta["data_source"] != "real" or meta["facts_sha256"] != facts_sha:
        raise ValueError("The dashboard must match the real, frozen fact registry")
    out = paths.ensure_dir(root / config["output_dir"])
    archive = out / config["zip_name_pattern"].format(date=now_ist().strftime("%Y%m%d"))
    brief = out / "brief.pdf"
    include, exclude = config["include"], config["exclude"]

    def allowed(p: Path) -> bool:
        name = p.relative_to(root).as_posix()
        return (
            p.name != ".gitkeep"
            and name != COMPILED_MANIFEST
            and matches(name, include)
            and not matches(name, exclude)
        )

    # Walk the explicit include patterns so local caches never need to be enumerated.
    files = sorted(
        {
            p
            for pattern in include
            for p in root.glob(pattern[:-3] + "/**/*" if pattern.endswith("/**") else pattern)
            if p.is_file() and allowed(p)
        }
    )
    by_name = {p.relative_to(root).as_posix(): p for p in files}
    if missing := sorted(set(REQUIRED) - by_name.keys()):
        raise ValueError("Package rules excluded required files: " + ", ".join(missing))

    with tempfile.TemporaryDirectory(dir=out) as temp:
        temp_zip = Path(temp) / archive.name
        with ZipFile(temp_zip, "w", compression=ZIP_DEFLATED) as zip_file:
            for name, file in by_name.items():
                arcname = RELEASE_FILES.get(name, name)
                if arcname in READING_PAGES or name == "README.md":
                    text = file.read_text(encoding="utf-8")
                    for original, shipped in RELEASE_FILES.items():
                        folder = posixpath.dirname(arcname) or "."
                        old = posixpath.relpath(original, folder)
                        new = posixpath.relpath(shipped, folder)
                        text = text.replace(f"]({old})", f"]({new})").replace(
                            f"]({old}#", f"]({new}#"
                        )
                    zip_file.writestr(arcname, text)
                    if arcname in READING_PAGES:
                        zip_file.writestr(arcname[:-3] + ".html", reader_html(arcname, text))
                elif name.startswith("docs/ai/cache/") and file.suffix == ".json":
                    data = sanitized(json.loads(file.read_text(encoding="utf-8")))
                    zip_file.writestr(
                        arcname, json.dumps(data, ensure_ascii=False, indent=2) + "\n"
                    )
                else:
                    zip_file.write(file, arcname)
            final = {
                name: hashlib.sha256(p.read_bytes()).hexdigest()
                for name, p in by_name.items()
                if name.startswith("data/final/")
            }
            zip_file.writestr(
                COMPILED_MANIFEST,
                "".join(f"{sha}  {Path(name).name}\n" for name, sha in final.items()),
            )
        with ZipFile(temp_zip, "a", compression=ZIP_DEFLATED) as zip_file:
            manifest = "".join(
                f"{hashlib.sha256(zip_file.read(name)).hexdigest()}  {name}\n"
                for name in sorted(zip_file.namelist())
            )
            zip_file.writestr("SHA256SUMS.txt", manifest)
        with ZipFile(temp_zip) as zip_file:
            entries = set(zip_file.namelist())
            if len(entries) != len(zip_file.namelist()):
                raise ValueError("The evaluator package has duplicate paths")
            if zip_file.testzip() is not None or any(matches(name, exclude) for name in entries):
                raise ValueError("The evaluator package failed its integrity or exclusion check")
            if not set(RELEASE_FILES.values()).issubset(entries):
                raise ValueError("The evaluator package is missing release outputs")
        standalone = [
            (source, out / shipped)
            for source, shipped in RELEASE_FILES.items()
            if shipped in ("brief.pdf", "deck.pptx", "deck.pdf")
        ]
        for source, target in standalone:
            shutil.copyfile(root / source, Path(temp) / target.name)
        temp_zip.replace(archive)
        for _, target in standalone:
            (Path(temp) / target.name).replace(target)
    return archive, brief, len(entries)
