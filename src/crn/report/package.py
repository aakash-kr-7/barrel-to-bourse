"""Build the private evaluator archive and enforce its file rules [D-021, D-121]."""

from __future__ import annotations

import fnmatch
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import yaml

from crn import paths
from crn.logging_utils import now_ist
from crn.verify.ledgers import verify_ledgers

RELEASE_FILES = {
    "brief/out/brief.pdf": "brief.pdf",
    "brief/out/brief.numbers.txt": "brief.numbers.txt",
    "brief/out/brief.html": "brief/brief.html",
    "dashboard/index.html": "dashboard/source/index.html",
    "dashboard/dist/index.html": "dashboard/index.html",
    "slides/out/deck.pptx": "deck.pptx",
    "slides/out/deck.pdf": "deck.pdf",
    "slides/out/deck.numbers.txt": "deck.numbers.txt",
    "docs/rendered/speaker_notes.md": "speaker_notes.md",
}
REQUIRED = (
    *RELEASE_FILES,
    "START_HERE.md",
    "build_control/decision_ledger.md",
    "build_control/research_ledger.md",
    "build_control/ai_error_log.md",
    "build_control/holdout_seal.json",
    "build_control/fix_queue.md",
    "build/dashboard_data/meta.json",
    "build/facts/facts.json",
    "data/final/crude_rupee_nifty_dataset.xlsx",
    "data/raw/manifest.csv",
    "docs/HUMAN_DOWNLOADS.md",
    "dashboard/package-lock.json",
    "notebooks/explore_results.ipynb",
    "build/figures/dashboard/index.json",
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
        return p.name != ".gitkeep" and matches(name, include) and not matches(name, exclude)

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
                if name in ("brief/brief.html", "slides/speaker_notes.md"):
                    continue
                if name.startswith("build/figures/dashboard/"):
                    arcname = "screenshots/" + file.name
                elif name.startswith("slides/out/thumbs/"):
                    arcname = "thumbnails/" + file.name
                else:
                    arcname = RELEASE_FILES.get(name, name)
                if name == "START_HERE.md":
                    text = file.read_text(encoding="utf-8")
                    text = (
                        text.replace("brief/brief.pdf", "brief.pdf")
                        .replace("dashboard/dist/index.html", "dashboard/index.html")
                        .replace(
                            "then run, from the repository root in PowerShell:",
                            "then run the commands below in a source checkout that contains the "
                            "`protocol-frozen` Git tag. The ZIP contains the compiled holdout and "
                            "its code. With the source files in place, the extracted ZIP can "
                            "rebuild the dataset with `uv run crn data` and `uv run crn align`. "
                            "For the full rebuild, run from the tagged checkout root "
                            "in PowerShell:",
                        )
                        .replace(
                            "the deck in `slides/` | The ten-minute committee talk; "
                            "speaker script in "
                            "`docs/rendered/speaker_notes.md`",
                            "`deck.pptx` or `deck.pdf` | The ten-minute committee talk; script in "
                            "`speaker_notes.md`",
                        )
                    )
                    zip_file.writestr(arcname, text)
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
                "data/final/manifest.sha256",
                "".join(f"{sha}  {Path(name).name}\n" for name, sha in final.items()),
            )
        with ZipFile(temp_zip) as zip_file:
            entries = set(zip_file.namelist())
            if len(entries) != len(zip_file.namelist()):
                raise ValueError("The evaluator package has duplicate paths")
            if zip_file.testzip() is not None or any(matches(name, exclude) for name in entries):
                raise ValueError("The evaluator package failed its integrity or exclusion check")
            if not set(RELEASE_FILES.values()).issubset(entries):
                raise ValueError("The evaluator package is missing release outputs")
        tmp_brief = Path(temp) / brief.name
        shutil.copyfile(root / "brief/out/brief.pdf", tmp_brief)
        temp_zip.replace(archive)
        tmp_brief.replace(brief)
    return archive, brief, len(entries)
