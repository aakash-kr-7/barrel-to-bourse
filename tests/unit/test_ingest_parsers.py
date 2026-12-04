"""A2 parsers on small fixtures copied from the raw formats (public numbers)."""

from __future__ import annotations

import io
import zipfile

import pandas as pd
import pytest

from crn import paths
from crn.ingest.parsers import ParseError, parse_file, parse_nse_date, parse_number

FX = paths.TESTS_DIR / "fixtures" / "ingest"
ACQ = paths.TESTS_DIR / "fixtures" / "acquisition"
SHA = "a" * 64


def _p(sid: str, path, name: str | None = None):
    return parse_file(sid, path.read_bytes(), name or path.name, SHA)


def test_nifty_price_rows_and_provenance() -> None:
    p = _p("n50_pri", FX / "nifty50_pri_sample.csv")
    f = p.frame
    assert len(f) == 5 and p.rejects.empty
    first = f.iloc[0]
    assert first["date"] == pd.Timestamp("2015-12-31")
    assert (first["open"], first["high"], first["low"], first["close"]) == (
        7897.80,
        7955.55,
        7891.15,
        7946.35,
    )
    # source_row is the physical CSV line: header is line 1
    assert list(f["source_row"]) == [2, 3, 4, 5, 6]
    assert set(f["source_sha256"]) == {SHA}
    assert set(f["source_file"]) == {"nifty50_pri_sample.csv"}


def test_nifty_tri_uses_gross_column() -> None:
    f = _p("n50_tri", FX / "nifty50_tri_sample.csv").frame
    raw = (FX / "nifty50_tri_sample.csv").read_text(encoding="utf-8").splitlines()
    gross = float(raw[1].split('","')[2])
    assert f.iloc[0]["value"] == gross
    assert f.iloc[0]["source_row"] == 2


def test_nifty_wrong_index_name_is_refused() -> None:
    with pytest.raises(ParseError, match="is not NIFTY 500"):
        _p("n500_pri", FX / "nifty50_pri_sample.csv")


def test_nifty_header_variation_and_thousands_separator() -> None:
    payload = (
        b'"IndexName","Date","Open","High","Low","Close"\n'
        b'"NIFTY 50","02-Jan-2015","8,288.70","8,410.60","8,288.70","8,395.45"\n'
        b'"NIFTY 50","01 Jan 2015","-","8294.70","8248.75",""\n'
    )
    p = parse_file("n50_pri", payload, "x.csv", SHA)
    assert p.frame.iloc[0]["close"] == 8395.45
    assert p.frame.iloc[0]["date"] == pd.Timestamp("2015-01-02")
    assert len(p.rejects) == 1 and p.rejects.iloc[0]["source_row"] == 3


def test_number_and_date_helpers() -> None:
    assert parse_number('"12,345.60"') == 12345.60
    assert parse_number(" 66.3260 ") == 66.326
    for bad in ("", "-", "NA", None, "1.2.3"):
        assert parse_number(bad) is None
    with pytest.raises(ParseError):
        parse_nse_date("2015/01/02")


def test_rbi_html_table() -> None:
    p = _p("usdinr_rbi", FX / "rbi_sample.xls")
    f = p.frame
    assert list(f["value"]) == [66.3260, 66.4243, 66.3700, 66.1380]
    assert list(f["source_row"]) == [2, 3, 4, 5]  # <tr> ordinal, header = 1
    assert f.iloc[0]["date"] == pd.Timestamp("2015-12-31")


def test_rbi_rejects_binary_workbook() -> None:
    with pytest.raises(ParseError):
        parse_file("usdinr_rbi", (FX / "fbil_sample.xls").read_bytes(), "x.xls", SHA)


def test_fbil_selects_both_usd_labels_only() -> None:
    f = _p("usdinr_fbil", FX / "fbil_sample.xls").frame
    assert list(f["value"]) == [74.3025, 74.5823, 72.5906]
    assert list(f["source_row"]) == [4, 8, 10]  # Excel rows; GBP/EUR/JPY ignored
    assert set(f["fix_time"]) == {"1:30:00 PM"}


def test_eia_xls_missing_token_counted_not_rejected() -> None:
    p = _p("brent_usd", ACQ / "synthetic_brent.xls")
    assert list(p.frame["value"]) == [50.25, 49.0]
    assert list(p.frame["source_row"]) == [4, 6]
    assert p.n_missing == 1 and p.rejects.empty


def test_h10_series_selection_and_nd() -> None:
    p = _p("usdinr_fred", ACQ / "synthetic_h10.zip")
    assert list(p.frame["value"]) == [60.0]
    assert p.n_missing == 1
    assert p.frame.iloc[0]["source_file"].endswith("!H10_data.xml")


def test_h10_refuses_dtd() -> None:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "H10_data.xml",
            '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><DataSet/>',
        )
    with pytest.raises(ParseError):
        parse_file("usdinr_fred", buf.getvalue(), "evil.zip", SHA)


def test_cboe_vix() -> None:
    p = _p("vix", ACQ / "synthetic_vix.csv")
    assert list(p.frame["value"]) == [12.0] and p.frame.iloc[0]["source_row"] == 2
