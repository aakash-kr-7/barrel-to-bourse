"""A1 manifest rebuild and the raw-immutability rule."""

from __future__ import annotations

import csv
import hashlib
import shutil
from pathlib import Path

import pytest

from crn import paths
from crn.ingest.fetch_public import FIELDS
from crn.ingest.manifest import ManifestError, read_manifest, rebuild_manifest

FX = paths.TESTS_DIR / "fixtures" / "ingest"
GLOBS = {"n50_pri": "nifty/nifty50_pri_*.csv", "usdinr_rbi": "fx/rbi/rbi_refrate_*"}


def _tree(tmp: Path, *, with_log: bool = True) -> Path:
    raw = tmp / "raw"
    (raw / "nifty").mkdir(parents=True)
    (raw / "fx" / "rbi").mkdir(parents=True)
    shutil.copyfile(FX / "nifty50_pri_sample.csv", raw / "nifty" / "nifty50_pri_2015.csv")
    shutil.copyfile(FX / "rbi_sample.xls", raw / "fx" / "rbi" / "rbi_refrate_2015.xls")
    if with_log:
        with (raw / "download_log.csv").open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh, lineterminator="\n")
            w.writerow(["file_name", "url", "downloaded_at_ist", "browser", "notes"])
            w.writerow(
                [
                    "nifty/nifty50_pri_2015.csv",
                    "https://nse.example/hist",
                    "2026-12-04T15:00:00+05:30",
                    "Chrome",
                    "5 rows",
                ]
            )
            w.writerow(
                [
                    "fx/rbi/rbi_refrate_2015.xls",
                    "https://rbi.example/arch",
                    "2026-12-04T15:57:55+05:30",
                    "Chrome",
                    "4 rows",
                ]
            )
    return raw


def test_rebuild_registers_hand_downloads_with_log_metadata(tmp_path: Path) -> None:
    raw = _tree(tmp_path)
    res = rebuild_manifest(raw, raw_globs=GLOBS)
    assert sorted(res.added) == ["fx/rbi/rbi_refrate_2015.xls", "nifty/nifty50_pri_2015.csv"]
    rows = {r["source_file"]: r for r in read_manifest(raw / "manifest.csv")}
    nifty = rows["nifty/nifty50_pri_2015.csv"]
    assert nifty["url"] == "https://nse.example/hist"
    assert nifty["downloaded_at"] == "2026-12-04T15:00:00+05:30"
    assert nifty["n_rows"] == "5" and nifty["first_date"] == "2015-12-24"
    payload = (raw / "nifty" / "nifty50_pri_2015.csv").read_bytes()
    assert nifty["sha256"] == hashlib.sha256(payload).hexdigest()
    with (raw / "manifest.csv").open(encoding="utf-8") as fh:
        assert tuple(next(csv.reader(fh))) == FIELDS
    # second run: nothing added, file bytes unchanged (deterministic)
    before = (raw / "manifest.csv").read_bytes()
    res2 = rebuild_manifest(raw, raw_globs=GLOBS)
    assert res2.added == [] and not res2.changed
    assert (raw / "manifest.csv").read_bytes() == before


def test_modified_raw_bytes_fail_the_manifest_check(tmp_path: Path) -> None:
    raw = _tree(tmp_path)
    rebuild_manifest(raw, raw_globs=GLOBS)
    target = raw / "nifty" / "nifty50_pri_2015.csv"
    data = bytearray(target.read_bytes())
    data[-3] = ord("9") if data[-3] != ord("9") else ord("8")  # flip one digit
    target.write_bytes(bytes(data))
    with pytest.raises(ManifestError, match="SHA-256 changed"):
        rebuild_manifest(raw, raw_globs=GLOBS)


def test_deleted_raw_file_fails(tmp_path: Path) -> None:
    raw = _tree(tmp_path)
    rebuild_manifest(raw, raw_globs=GLOBS)
    (raw / "fx" / "rbi" / "rbi_refrate_2015.xls").unlink()
    with pytest.raises(ManifestError, match="missing"):
        rebuild_manifest(raw, raw_globs=GLOBS)


def test_hand_download_without_log_row_fails(tmp_path: Path) -> None:
    raw = _tree(tmp_path, with_log=False)
    with pytest.raises(ManifestError, match="download_log"):
        rebuild_manifest(raw, raw_globs=GLOBS)


def test_unknown_file_fails(tmp_path: Path) -> None:
    raw = _tree(tmp_path)
    (raw / "stray.txt").write_text("x", encoding="utf-8")
    with pytest.raises(ManifestError, match="no raw_glob"):
        rebuild_manifest(raw, raw_globs=GLOBS)


@pytest.mark.skipif(not paths.RAW_MANIFEST_CSV.exists(), reason="no raw tree")
def test_real_manifest_verifies_without_writing() -> None:
    res = rebuild_manifest(write=False)
    assert res.added == [] and len(res.rows) >= 72
