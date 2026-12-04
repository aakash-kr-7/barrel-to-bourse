"""Explicit original-publisher acquisition and immutable provenance registration."""

from __future__ import annotations

import csv
import hashlib
import io
import math
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from zipfile import ZipFile

import requests
import xlrd

from crn import paths
from crn.logging_utils import get_logger

BRENT = "https://www.eia.gov/dnav/pet/hist_xls/RBRTEd.xls"
BOARD = "https://www.federalreserve.gov/releases/h10/data/FRB_h10_xml.zip"
CBOE = "https://cdn-api.cboe.com/api/global/us_indices/daily_prices/VIX_History.csv"
FIELDS = (
    "series_id",
    "publisher",
    "url",
    "retrieved_at_utc",
    "sha256",
    "bytes",
    "first_date",
    "last_date",
    "n_rows",
    "licence_note",
    "source_file",
    "downloaded_at",  # P02: retrieval time (publisher fetch) or download_log time (hand download)
)
SeriesDates = dict[str, list[date]]


def _observations(rows: Iterable[tuple[date, float]]) -> list[date]:
    dates: list[date] = []
    for day, value in rows:
        if not math.isfinite(value) or value <= 0:
            raise ValueError(f"Unexpected source value on {day}")
        dates.append(day)
    if not dates or dates != sorted(set(dates)):
        raise ValueError("Empty, duplicate or unordered source dates")
    return dates


def parse_brent(payload: bytes) -> SeriesDates:
    book = xlrd.open_workbook(file_contents=payload)
    sheet = book.sheet_by_name("Data 1")
    if sheet.row_values(1)[:2] != ["Sourcekey", "RBRTE"] or sheet.cell_value(2, 0) != "Date":
        raise ValueError("Unexpected EIA workbook schema")
    return {
        "brent_usd": _observations(
            (xlrd.xldate_as_datetime(d, book.datemode).date(), float(v))
            for d, v in (sheet.row_values(i)[:2] for i in range(3, sheet.nrows))
            if v not in ("", "NA", "-", "--", "W")
        )
    }


def parse_board(payload: bytes) -> SeriesDates:
    with ZipFile(io.BytesIO(payload)) as archive, archive.open("H10_data.xml") as xml:
        root = ET.parse(xml)
    # Board daily identifiers. Monthly and old goods-only indexes share the archive.
    names = {"usdinr_fred": "RXI_N.B.IN", "usd_broad": "JRXWTFB_N.B"}
    result = {}
    for series, name in names.items():
        nodes = root.findall(f".//{{*}}Series[@SERIES_NAME='{name}']")
        if len(nodes) != 1 or nodes[0].attrib["FREQ"] != "9":
            raise ValueError(f"Unexpected H.10 series {name}")
        observations = nodes[0].findall("{*}Obs")
        if any(obs.attrib["OBS_STATUS"] not in {"A", "ND"} for obs in observations):
            raise ValueError(f"Unrecognised H.10 observation status for {name}")
        result[series] = _observations(
            (date.fromisoformat(obs.attrib["TIME_PERIOD"]), float(obs.attrib["OBS_VALUE"]))
            for obs in observations
            if obs.attrib["OBS_STATUS"] == "A"
        )
    return result


def parse_vix(payload: bytes) -> SeriesDates:
    reader = csv.DictReader(io.StringIO(payload.decode("utf-8-sig")))
    if reader.fieldnames != ["DATE", "OPEN", "HIGH", "LOW", "CLOSE"]:
        raise ValueError("Unexpected Cboe VIX history schema")
    return {
        "vix": _observations(
            (datetime.strptime(row["DATE"], "%m/%d/%Y").date(), float(row["CLOSE"]))
            for row in reader
            if row["CLOSE"] not in {"", "NA"}
        )
    }


@contextmanager
def _manifest_lock(raw_dir: Path, name: str = ".manifest.lock") -> Iterator[None]:
    """Serialize short manifest transactions. A terminated writer releases its OS lock."""
    lock = raw_dir / name
    with lock.open("a+b") as stream:
        stream.seek(0)
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(stream.fileno(), msvcrt.LK_LOCK, 1)
        else:
            import fcntl

            fcntl.flock(stream, fcntl.LOCK_EX)
        yield


def _register(raw: Path, relative: Path, payload: bytes, rows: list[dict[str, str]]) -> None:
    target = raw / relative
    target.parent.mkdir(parents=True, exist_ok=True)
    manifest = raw / "manifest.csv"
    with _manifest_lock(raw):
        existing = manifest.read_bytes() if manifest.exists() else b""
        if existing:
            columns = next(csv.reader(io.StringIO(existing.decode("utf-8-sig"))))
            if tuple(columns) != FIELDS or not existing.endswith(b"\n"):
                raise ValueError("Raw manifest schema or final newline differs")
        buf = io.StringIO(newline="")
        writer = csv.DictWriter(buf, FIELDS, lineterminator="\n")
        if not existing:
            writer.writeheader()
        writer.writerows(rows)
        # Exclusive creation also protects the previous snapshot if clocks collide.
        with tempfile.NamedTemporaryFile(dir=raw, delete=False) as tmp:
            temp = Path(tmp.name)
            try:
                tmp.write(existing + buf.getvalue().encode("utf-8"))
                tmp.flush()
            except BaseException:
                tmp.close()
                temp.unlink(missing_ok=True)
                raise
        try:
            with target.open("xb") as out:
                try:
                    out.write(payload)
                    out.close()
                    temp.replace(manifest)
                except BaseException:
                    out.close()
                    target.unlink(missing_ok=True)
                    raise
        finally:
            temp.unlink(missing_ok=True)


def fetch_public(raw_dir: Path | None = None, *, include_vix: bool = True) -> list[Path]:
    """Retrieve publisher bytes. Cboe permits one personal copy. Reuse it on a repeat."""
    raw = raw_dir or paths.RAW_DIR
    raw.mkdir(parents=True, exist_ok=True)
    with _manifest_lock(raw, ".fetch.lock"):
        return _fetch_sources(raw, include_vix)


def _fetch_sources(raw: Path, include_vix: bool) -> list[Path]:
    jobs = [
        ("brent", "RBRTEd", "xls", "EIA", BRENT, parse_brent, "EIA/Refinitiv; local source"),
        (
            "controls",
            "H10",
            "zip",
            "Federal Reserve Board",
            BOARD,
            parse_board,
            "Board public information; cite Board",
        ),
    ]
    if include_vix:
        jobs.append(
            (
                "controls/local",
                "VIX",
                "csv",
                "Cboe",
                CBOE,
                parse_vix,
                "Personal non-commercial copy; exclude levels and changes from distribution",
            )
        )
    outputs = []
    for group, code, suffix, publisher, url, parser, licence in jobs:
        if code == "VIX" and any((raw / group).glob("VIX_*.csv")):
            with (raw / "manifest.csv").open(encoding="utf-8", newline="") as stream:
                registered = [row for row in csv.DictReader(stream) if row["series_id"] == "vix"]
            files = list((raw / group).glob("VIX_*.csv"))
            if len(files) != 1 or not any(
                row["source_file"] == files[0].relative_to(raw).as_posix()
                and row["sha256"] == hashlib.sha256(files[0].read_bytes()).hexdigest()
                for row in registered
            ):
                raise ValueError("Local Cboe copy does not match its manifest")
            continue
        response = requests.get(url, timeout=(10, 90))
        response.raise_for_status()
        payload = response.content
        series = parser(payload)
        stamp = datetime.now(UTC)
        relative = Path(group) / f"{code}_{stamp:%Y%m%dT%H%M%S%fZ}.{suffix}"
        digest = hashlib.sha256(payload).hexdigest()
        rows = [
            dict(
                series_id=sid,
                publisher=publisher,
                url=url,
                retrieved_at_utc=stamp.isoformat(),
                sha256=digest,
                bytes=str(len(payload)),
                first_date=dates[0].isoformat(),
                last_date=dates[-1].isoformat(),
                n_rows=str(len(dates)),
                licence_note=licence,
                source_file=relative.as_posix(),
                downloaded_at=stamp.isoformat(),
            )
            for sid, dates in series.items()
        ]
        _register(raw, relative, payload, rows)
        outputs.append(raw / relative)
        get_logger("crn.ingest").info("Registered %s (%s)", relative, digest)
    return outputs


def verify_manifest(raw_dir: Path | None = None) -> int:
    """Verify every listed original against its recorded length and SHA-256."""
    raw = raw_dir or paths.RAW_DIR
    count = 0
    with (raw / "manifest.csv").open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        if tuple(reader.fieldnames or ()) != FIELDS:
            raise ValueError("Unexpected manifest schema")
        for row in reader:
            path = (raw / row["source_file"]).resolve()
            if not path.is_relative_to(raw.resolve()):
                raise ValueError("Manifest path outside raw directory")
            payload = path.read_bytes()
            if (
                len(payload) != int(row["bytes"])
                or hashlib.sha256(payload).hexdigest() != row["sha256"]
            ):
                raise ValueError(f"Raw source differs: {row['source_file']}")
            count += 1
    return count
