"""One parser per source family, driven by ``config/sources.yaml``.

Every parser takes the raw bytes of one file (never re-saved, never edited) and
returns a :class:`Parsed` record:

* ``frame``: one row per accepted observation with ``date``, the value
  column(s) and the provenance triple ``source_file`` (path relative to
  ``data/raw``), ``source_row`` (1-based physical row in the raw file: CSV line,
  Excel row, HTML ``<tr>`` ordinal or XML line) and ``source_sha256``;
* ``rejects``: rows that carry a date but no usable value, with a reason;
* ``n_missing``: cells holding a documented publisher missing token (EIA ``NA``,
  H.10 ``ND``), which are absences rather than defects.

Rows that belong to another quotation (FBIL GBP/EUR/JPY) are not selected and
not counted as rejects. No value is ever filled, interpolated or rounded.
"""

from __future__ import annotations

import csv
import datetime as dt
import io
import re
import warnings
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from html.parser import HTMLParser
from typing import Any
from xml.parsers import expat

import pandas as pd

from crn.ingest.sources import FAMILY

PROVENANCE = ("source_file", "source_row", "source_sha256")
OHLC = ("open", "high", "low", "close")
REJECT_COLUMNS = ("series", "source_file", "source_row", "source_sha256", "reason", "raw")

# Date formats accepted for the NSE exports. P01 observed only "%d %b %Y"; the
# others are the variants the NSE report form has used, accepted only when the
# text matches the format exactly (no ambiguous day/month order is admitted).
NSE_DATE_FORMATS = ("%d %b %Y", "%d-%b-%Y", "%d-%b-%y", "%d %B %Y")
INDEX_NAMES = {"n50": "NIFTY 50", "n500": "NIFTY 500"}


class ParseError(ValueError):
    """A raw file does not match its registered schema or identity."""


@dataclass
class Parsed:
    series: str
    publisher: str
    frame: pd.DataFrame
    rejects: pd.DataFrame
    n_missing: int = 0
    n_rows_read: int = 0
    notes: list[str] = field(default_factory=list)
    # (date, source_row, token) for each documented publisher missing marker
    missing: list[tuple[dt.date, int, str]] = field(default_factory=list)


def _reject_frame(rows: list[dict[str, Any]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=list(REJECT_COLUMNS)).astype(
        {"source_row": "int64"} if rows else {}
    )


def _frame(records: list[dict[str, Any]], value_cols: tuple[str, ...]) -> pd.DataFrame:
    cols = ["date", *value_cols, *PROVENANCE]
    df = pd.DataFrame(records, columns=cols)
    df["date"] = pd.to_datetime(df["date"])
    for c in value_cols:
        if c != "fix_time":
            df[c] = df[c].astype("float64")
    df["source_row"] = df["source_row"].astype("int64")
    df["source_file"] = df["source_file"].astype(str)
    df["source_sha256"] = df["source_sha256"].astype(str)
    return df


_NUM_RE = re.compile(r"^[+-]?\d+(?:\.\d+)?$")


def parse_number(text: Any) -> float | None:
    """Parse a published decimal: strips quotes, spaces and thousands separators.

    Returns None for a blank, a dash or any text that is not a plain decimal.
    """
    if text is None:
        return None
    if isinstance(text, int | float) and not isinstance(text, bool):
        return float(text)
    s = str(text).strip().strip('"').replace(",", "").replace(" ", "").replace(" ", "")
    if not s or not _NUM_RE.match(s):
        return None
    return float(s)


def parse_nse_date(text: str) -> dt.date:
    s = text.strip()
    for fmt in NSE_DATE_FORMATS:
        try:
            return dt.datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    raise ParseError(f"unrecognised NSE date {text!r}")


def _header_key(h: str) -> str:
    return re.sub(r"\s+", "", h).lower()


# ---------------------------------------------------------------------------------
# NSE Indices CSV (price OHLC and total-return panels)
# ---------------------------------------------------------------------------------


def _nse_rows(payload: bytes) -> tuple[list[str], list[tuple[int, list[str]]]]:
    text = payload.decode("utf-8-sig")
    reader = csv.reader(io.StringIO(text, newline=""))
    rows: list[tuple[int, list[str]]] = []
    header: list[str] | None = None
    for rec in reader:
        line = reader.line_num
        if header is None:
            header = rec
            continue
        if not any(c.strip() for c in rec):
            continue
        rows.append((line, rec))
    if header is None:
        raise ParseError("empty NSE file")
    return header, rows


def parse_nifty_pri(series: str, payload: bytes, source_file: str, sha: str) -> Parsed:
    header, rows = _nse_rows(payload)
    expect = ["indexname", "date", "open", "high", "low", "close"]
    if [_header_key(h) for h in header] != expect:
        raise ParseError(f"{source_file}: unexpected price header {header}")
    want_name = INDEX_NAMES[series.split("_")[0]]
    recs, rejects = [], []
    for line, rec in rows:
        if rec[0].strip().upper() != want_name:
            raise ParseError(f"{source_file} row {line}: index {rec[0]!r} is not {want_name}")
        day = parse_nse_date(rec[1])
        vals = [parse_number(v) for v in rec[2:6]]
        if vals[3] is None:  # a close is required; a missing open is kept as NaN
            rejects.append(
                dict(
                    series=series,
                    source_file=source_file,
                    source_row=line,
                    source_sha256=sha,
                    reason="missing or non-numeric close",
                    raw=",".join(rec),
                )
            )
            continue
        recs.append(
            dict(
                date=day,
                open=vals[0] if vals[0] is not None else float("nan"),
                high=vals[1] if vals[1] is not None else float("nan"),
                low=vals[2] if vals[2] is not None else float("nan"),
                close=vals[3],
                source_file=source_file,
                source_row=line,
                source_sha256=sha,
            )
        )
    return Parsed(series, "NSE Indices", _frame(recs, OHLC), _reject_frame(rejects), 0, len(rows))


def parse_nifty_tri(series: str, payload: bytes, source_file: str, sha: str) -> Parsed:
    header, rows = _nse_rows(payload)
    keys = [_header_key(h) for h in header]
    if keys[:3] != ["indexname", "date", "totalreturnsindex"]:
        raise ParseError(f"{source_file}: unexpected TRI header {header}")
    want_name = INDEX_NAMES[series.split("_")[0]]
    recs, rejects = [], []
    for line, rec in rows:
        if rec[0].strip().upper() != want_name:
            raise ParseError(f"{source_file} row {line}: index {rec[0]!r} is not {want_name}")
        day = parse_nse_date(rec[1])
        v = parse_number(rec[2])  # gross Total Returns Index, never the net column
        if v is None:
            rejects.append(
                dict(
                    series=series,
                    source_file=source_file,
                    source_row=line,
                    source_sha256=sha,
                    reason="missing or non-numeric Total Returns Index",
                    raw=",".join(rec),
                )
            )
            continue
        recs.append(
            dict(date=day, value=v, source_file=source_file, source_row=line, source_sha256=sha)
        )
    return Parsed(
        series, "NSE Indices", _frame(recs, ("value",)), _reject_frame(rejects), 0, len(rows)
    )


# ---------------------------------------------------------------------------------
# RBI reference-rate archive: HTML table served with an .xls extension
# ---------------------------------------------------------------------------------


class _TableRows(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.rows: list[list[str]] = []
        self._row: list[str] | None = None
        self._cell: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "tr":
            self._row = []
        elif tag in ("td", "th") and self._row is not None:
            self._cell = []

    def handle_endtag(self, tag: str) -> None:
        if tag in ("td", "th") and self._row is not None and self._cell is not None:
            self._row.append("".join(self._cell).strip())
            self._cell = None
        elif tag == "tr" and self._row is not None:
            self.rows.append(self._row)
            self._row = None

    def handle_data(self, data: str) -> None:
        if self._cell is not None:
            self._cell.append(data)


def parse_rbi(series: str, payload: bytes, source_file: str, sha: str) -> Parsed:
    if payload[:4] == b"PK\x03\x04" or payload[:8] == b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1":
        raise ParseError(f"{source_file}: expected an HTML table, found a binary workbook")
    p = _TableRows()
    p.feed(payload.decode("utf-8", errors="strict"))
    if not p.rows or [_header_key(c) for c in p.rows[0]] != ["date", "usd(inr/1usd)"]:
        raise ParseError(f"{source_file}: unexpected RBI header {p.rows[:1]}")
    recs, rejects = [], []
    for i, row in enumerate(p.rows[1:], start=2):  # <tr> ordinal; the header is row 1
        day = dt.datetime.strptime(row[0], "%d/%m/%Y").date()
        v = parse_number(row[1]) if len(row) > 1 else None
        if v is None:
            rejects.append(
                dict(
                    series=series,
                    source_file=source_file,
                    source_row=i,
                    source_sha256=sha,
                    reason="blank or non-numeric rate",
                    raw="|".join(row),
                )
            )
            continue
        recs.append(
            dict(date=day, value=v, source_file=source_file, source_row=i, source_sha256=sha)
        )
    return Parsed(
        series,
        "Reserve Bank of India",
        _frame(recs, ("value",)),
        _reject_frame(rejects),
        0,
        len(p.rows) - 1,
    )


# ---------------------------------------------------------------------------------
# FBIL reference rates: OOXML workbook served with an .xls extension
# ---------------------------------------------------------------------------------


def parse_fbil(series: str, payload: bytes, source_file: str, sha: str) -> Parsed:
    import openpyxl

    if payload[:4] != b"PK\x03\x04":
        raise ParseError(f"{source_file}: expected OOXML bytes")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # openpyxl warns about the page header only
        wb = openpyxl.load_workbook(io.BytesIO(payload), read_only=True, data_only=True)
    try:
        ws = wb["Reference Rates"]
        recs, rejects = [], []
        n_read = 0
        for r, row in enumerate(ws.iter_rows(values_only=True), start=1):
            if r < 3:
                continue
            cells = list(row) + [None] * (5 - len(row))
            if r == 3:
                hdr = [_header_key(str(c or "")) for c in cells[:5]]
                if hdr != ["date", "time", "currencypairs", "rate", "comments"]:
                    raise ParseError(f"{source_file}: unexpected FBIL header {cells[:5]}")
                continue
            if all(c in (None, "") for c in cells[:5]):
                continue
            label = re.sub(r"\s+", "", str(cells[2] or ""))
            if label != "INR/1USD":  # both "INR / 1 USD" and "INR/1 USD" occur [AIERR-014]
                continue
            n_read += 1
            d0 = cells[0]
            if isinstance(d0, dt.datetime):
                day = d0.date()
            else:
                day = dt.datetime.strptime(str(d0).strip(), "%d %b %Y").date()
            v = parse_number(cells[3])
            if v is None:
                rejects.append(
                    dict(
                        series=series,
                        source_file=source_file,
                        source_row=r,
                        source_sha256=sha,
                        reason="blank or non-numeric rate",
                        raw="|".join(str(c) for c in cells[:5]),
                    )
                )
                continue
            recs.append(
                dict(
                    date=day,
                    value=v,
                    fix_time=str(cells[1] or "").strip(),
                    source_file=source_file,
                    source_row=r,
                    source_sha256=sha,
                )
            )
    finally:
        wb.close()
    return Parsed(
        series,
        "Financial Benchmarks India Pvt Ltd",
        _frame(recs, ("value", "fix_time")),
        _reject_frame(rejects),
        0,
        n_read,
    )


# ---------------------------------------------------------------------------------
# EIA history workbook (BIFF .xls)
# ---------------------------------------------------------------------------------

EIA_MISSING = {"", "NA", "-", "--", "W"}


def parse_eia_xls(series: str, payload: bytes, source_file: str, sha: str) -> Parsed:
    import xlrd

    book = xlrd.open_workbook(file_contents=payload)
    sheet = book.sheet_by_name("Data 1")
    if sheet.row_values(1)[:2] != ["Sourcekey", "RBRTE"] or sheet.cell_value(2, 0) != "Date":
        raise ParseError(f"{source_file}: unexpected EIA workbook schema (B2 must be RBRTE)")
    recs, rejects = [], []
    missing: list[tuple[dt.date, int, str]] = []
    n_missing = 0
    for i in range(3, sheet.nrows):
        d, v = sheet.row_values(i)[:2]
        if d in ("", None):
            continue
        day = xlrd.xldate_as_datetime(d, book.datemode).date()
        if isinstance(v, str) and v.strip() in EIA_MISSING:
            n_missing += 1
            missing.append((day, i + 1, v.strip() or "blank"))
            continue
        val = parse_number(v)
        if val is None:
            rejects.append(
                dict(
                    series=series,
                    source_file=source_file,
                    source_row=i + 1,
                    source_sha256=sha,
                    reason="non-numeric price",
                    raw=str(v),
                )
            )
            continue
        recs.append(
            dict(date=day, value=val, source_file=source_file, source_row=i + 1, source_sha256=sha)
        )
    return Parsed(
        series,
        "EIA",
        _frame(recs, ("value",)),
        _reject_frame(rejects),
        n_missing,
        sheet.nrows - 3,
        missing=missing,
    )


# ---------------------------------------------------------------------------------
# Federal Reserve Board H.10 SDMX archive (the DEXINUS and DTWEXBGS originals)
# ---------------------------------------------------------------------------------

H10_SERIES = {"usdinr_fred": "RXI_N.B.IN", "usd_broad": "JRXWTFB_N.B"}


def _h10_obs(xml_bytes: bytes, series_name: str) -> list[tuple[int, dict[str, str]]]:
    """Namespace-aware streaming read of one daily series, keeping XML line numbers.

    DTDs and entity declarations are refused, so the parser cannot expand
    external or recursive entities.
    """
    parser = expat.ParserCreate(namespace_separator="|")
    parser.SetParamEntityParsing(expat.XML_PARAM_ENTITY_PARSING_NEVER)
    out: list[tuple[int, dict[str, str]]] = []
    state = {"in": False, "found": 0}

    def refuse(*_: Any) -> None:
        raise ParseError("H.10 XML contains a DTD or entity declaration")

    def start(name: str, attrs: dict[str, str]) -> None:
        local = name.rsplit("|", 1)[-1]
        if local == "Series":
            state["in"] = attrs.get("SERIES_NAME") == series_name and attrs.get("FREQ") == "9"
            if state["in"]:
                state["found"] += 1
        elif local == "Obs" and state["in"]:
            out.append((parser.CurrentLineNumber, dict(attrs)))

    def end(name: str) -> None:
        if name.rsplit("|", 1)[-1] == "Series":
            state["in"] = False

    parser.StartDoctypeDeclHandler = refuse
    parser.EntityDeclHandler = refuse
    parser.StartElementHandler = start
    parser.EndElementHandler = end
    parser.Parse(xml_bytes, True)
    if state["found"] != 1:
        raise ParseError(f"H.10 series {series_name} (FREQ=9) found {state['found']} times")
    return out


def parse_h10(series: str, payload: bytes, source_file: str, sha: str) -> Parsed:
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        xml = z.read("H10_data.xml")
    member = f"{source_file}!H10_data.xml"
    recs, rejects = [], []
    missing: list[tuple[dt.date, int, str]] = []
    n_missing = 0
    obs = _h10_obs(xml, H10_SERIES[series])
    for line, a in obs:
        day = dt.date.fromisoformat(a["TIME_PERIOD"])
        status = a.get("OBS_STATUS")
        if status == "ND":
            n_missing += 1
            missing.append((day, line, "ND"))
            continue
        v = parse_number(a.get("OBS_VALUE"))
        if status != "A" or v is None or v == -9999:
            rejects.append(
                dict(
                    series=series,
                    source_file=member,
                    source_row=line,
                    source_sha256=sha,
                    reason=f"unexpected status {status} / value {a.get('OBS_VALUE')}",
                    raw=str(a),
                )
            )
            continue
        recs.append(dict(date=day, value=v, source_file=member, source_row=line, source_sha256=sha))
    return Parsed(
        series,
        "Board of Governors of the Federal Reserve System",
        _frame(recs, ("value",)),
        _reject_frame(rejects),
        n_missing,
        len(obs),
        missing=missing,
    )


# ---------------------------------------------------------------------------------
# Cboe VIX history CSV (local descriptive control only [D-027])
# ---------------------------------------------------------------------------------


def parse_cboe(series: str, payload: bytes, source_file: str, sha: str) -> Parsed:
    text = payload.decode("utf-8-sig")
    reader = csv.reader(io.StringIO(text, newline=""))
    header = next(reader)
    if header != ["DATE", "OPEN", "HIGH", "LOW", "CLOSE"]:
        raise ParseError(f"{source_file}: unexpected Cboe header {header}")
    recs, rejects = [], []
    n = 0
    for rec in reader:
        if not rec:
            continue
        n += 1
        line = reader.line_num
        day = dt.datetime.strptime(rec[0].strip(), "%m/%d/%Y").date()
        v = parse_number(rec[4])
        if v is None:
            rejects.append(
                dict(
                    series=series,
                    source_file=source_file,
                    source_row=line,
                    source_sha256=sha,
                    reason="missing close",
                    raw=",".join(rec),
                )
            )
            continue
        recs.append(
            dict(date=day, value=v, source_file=source_file, source_row=line, source_sha256=sha)
        )
    return Parsed(series, "Cboe", _frame(recs, ("value",)), _reject_frame(rejects), 0, n)


PARSERS: dict[str, Callable[[str, bytes, str, str], Parsed]] = {
    "nifty_pri": parse_nifty_pri,
    "nifty_tri": parse_nifty_tri,
    "rbi": parse_rbi,
    "fbil": parse_fbil,
    "eia_xls": parse_eia_xls,
    "h10": parse_h10,
    "cboe": parse_cboe,
}


def parse_file(series: str, payload: bytes, source_file: str, sha: str) -> Parsed:
    """Dispatch to the family parser registered for ``series``."""
    return PARSERS[FAMILY[series]](series, payload, source_file, sha)
