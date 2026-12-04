"""`crn data manifest`: rebuild ``data/raw/manifest.csv`` and enforce raw immutability.

Rules (AGENTS.md §7, [D-027]):

* Every file listed in the existing manifest must still exist with the recorded
  byte length and SHA-256. A changed or missing file is a hard failure: raw data
  is immutable, and a new retrieval needs a new file name.
* Every hand download in ``download_log.csv`` must have a manifest row. The
  rebuilt manifest takes ``url`` and ``downloaded_at`` from the download log for
  those files (the human record), and ``downloaded_at = retrieved_at_utc`` for
  publisher fetches.
* A raw file that no manifest row lists is registered from its family parser
  (first/last date, row count) when it matches a ``raw_glob`` in
  ``config/sources.yaml``; any other unlisted file is a failure.

The rebuild is deterministic: existing rows keep their order, new rows are
appended in path order, and the file is rewritten only when its bytes change.
"""

from __future__ import annotations

import csv
import fnmatch
import hashlib
import io
from dataclasses import dataclass
from pathlib import Path

from crn import paths
from crn.ingest.fetch_public import FIELDS, _manifest_lock

IGNORED_NAMES = {".gitkeep", "manifest.csv", "download_log.csv", ".manifest.lock", ".fetch.lock"}
DOWNLOAD_LOG_FIELDS = ("file_name", "url", "downloaded_at_ist", "browser", "notes")


class ManifestError(ValueError):
    """The raw tree breaks the immutability or registration rules."""


@dataclass(frozen=True)
class ManifestResult:
    rows: list[dict[str, str]]
    added: list[str]
    changed: bool


def sha256_bytes(payload: bytes) -> str:
    return hashlib.sha256(payload).hexdigest()


def read_manifest(path: Path) -> list[dict[str, str]]:
    """Read a manifest written under the P01 schema or the current one."""
    if not path.exists():
        return []
    with path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        cols = tuple(reader.fieldnames or ())
        legacy = FIELDS[:-1]
        if cols not in (FIELDS, legacy):
            raise ManifestError(f"unexpected manifest columns: {cols}")
        return [dict(r) for r in reader]


def read_download_log(path: Path) -> dict[str, dict[str, str]]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as fh:
        reader = csv.DictReader(fh)
        if tuple(reader.fieldnames or ()) != DOWNLOAD_LOG_FIELDS:
            raise ManifestError(f"unexpected download_log columns: {reader.fieldnames}")
        out: dict[str, dict[str, str]] = {}
        for r in reader:
            if r["file_name"] in out:
                raise ManifestError(f"download_log lists {r['file_name']} twice")
            out[r["file_name"]] = dict(r)
        return out


def _raw_files(raw: Path) -> list[str]:
    files = []
    for p in sorted(raw.rglob("*")):
        if p.is_file() and p.name not in IGNORED_NAMES and not p.name.startswith(".tmp"):
            rel = p.relative_to(raw).as_posix()
            if rel.endswith(".tmp"):
                continue
            files.append(rel)
    return files


def _series_for(rel: str, globs: dict[str, str]) -> list[str]:
    return [sid for sid, g in globs.items() if fnmatch.fnmatch(rel, g)]


def check_immutable(raw: Path, rows: list[dict[str, str]]) -> None:
    """Fail if any listed file is missing or its bytes changed."""
    problems: list[str] = []
    for row in rows:
        p = (raw / row["source_file"]).resolve()
        if not p.is_relative_to(raw.resolve()):
            problems.append(f"{row['source_file']}: path outside data/raw")
            continue
        if not p.is_file():
            problems.append(f"{row['source_file']}: listed in the manifest but missing")
            continue
        payload = p.read_bytes()
        if len(payload) != int(row["bytes"]) or sha256_bytes(payload) != row["sha256"]:
            problems.append(
                f"{row['source_file']}: SHA-256 changed (raw data is immutable; "
                "store a new retrieval under a new file name)"
            )
    if problems:
        raise ManifestError("raw manifest check failed:\n  " + "\n  ".join(problems))


def rebuild_manifest(
    raw_dir: Path | None = None,
    *,
    write: bool = True,
    raw_globs: dict[str, str] | None = None,
) -> ManifestResult:
    """Verify, extend and (re)write the raw manifest. See the module docstring."""
    from crn.ingest.sources import load_sources

    raw = raw_dir or paths.RAW_DIR
    manifest_path = raw / "manifest.csv"
    old = read_manifest(manifest_path)
    check_immutable(raw, old)
    log = read_download_log(raw / "download_log.csv")
    globs = raw_globs if raw_globs is not None else load_sources().raw_globs()

    listed = {r["source_file"] for r in old}
    for name in log:
        if name not in listed and not (raw / name).is_file():
            raise ManifestError(f"download_log lists {name}, which is not in data/raw")

    rows: list[dict[str, str]] = []
    for r in old:
        row = {k: r.get(k, "") for k in FIELDS}
        entry = log.get(r["source_file"])
        if entry is not None:
            row["url"] = entry["url"]
            row["downloaded_at"] = entry["downloaded_at_ist"]
        else:
            row["downloaded_at"] = r["retrieved_at_utc"]
        rows.append(row)

    added: list[str] = []
    for rel in _raw_files(raw):
        if rel in listed:
            continue
        sids = _series_for(rel, globs)
        if not sids:
            raise ManifestError(
                f"{rel}: unlisted raw file that matches no raw_glob in sources.yaml"
            )
        payload = (raw / rel).read_bytes()
        digest = sha256_bytes(payload)
        entry = log.get(rel)
        from crn.ingest.parsers import parse_file

        for sid in sids:
            parsed = parse_file(sid, payload, rel, digest)
            dates = sorted(parsed.frame["date"])
            if not dates:
                raise ManifestError(f"{rel}: no valid {sid} observations")
            if entry is None and sid not in ("brent_usd", "usdinr_fred", "usd_broad", "vix"):
                raise ManifestError(f"{rel}: hand-downloaded file has no download_log row")
            stamp = entry["downloaded_at_ist"] if entry else ""
            rows.append(
                dict(
                    series_id=sid,
                    publisher=parsed.publisher,
                    url=entry["url"] if entry else "",
                    retrieved_at_utc=stamp,
                    sha256=digest,
                    bytes=str(len(payload)),
                    first_date=dates[0].date().isoformat(),
                    last_date=dates[-1].date().isoformat(),
                    n_rows=str(len(dates)),
                    licence_note="registered by crn data manifest",
                    source_file=rel,
                    downloaded_at=stamp,
                )
            )
        added.append(rel)

    buf = io.StringIO(newline="")
    writer = csv.DictWriter(buf, FIELDS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    new_bytes = buf.getvalue().encode("utf-8")
    old_bytes = manifest_path.read_bytes() if manifest_path.exists() else b""
    changed = new_bytes != old_bytes
    if write and changed:
        with _manifest_lock(raw):
            tmp = manifest_path.with_suffix(".csv.tmp")
            tmp.write_bytes(new_bytes)
            tmp.replace(manifest_path)
    return ManifestResult(rows=rows, added=added, changed=changed)
