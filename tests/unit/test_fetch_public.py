from __future__ import annotations

import csv
import hashlib
import logging
from datetime import date
from pathlib import Path

import pytest

from crn import paths
from crn.ingest import fetch_public as fetch
from crn.ingest.fetch_nse_disabled import fetch_nse

FIXTURES = paths.TESTS_DIR / "fixtures" / "acquisition"


def test_publisher_fixtures() -> None:
    first = date(2015, 1, 2)
    assert fetch.parse_brent((FIXTURES / "synthetic_brent.xls").read_bytes()) == {
        "brent_usd": [first, date(2015, 1, 6)]
    }
    assert fetch.parse_board((FIXTURES / "synthetic_h10.zip").read_bytes()) == {
        "usdinr_fred": [first],
        "usd_broad": [first],
    }
    assert fetch.parse_vix((FIXTURES / "synthetic_vix.csv").read_bytes()) == {"vix": [first]}
    with pytest.raises(ValueError):
        fetch.parse_vix(b"DATE,OPEN,CLOSE\n01/02/2015,1,2")
    with pytest.raises(NotImplementedError, match="terms-of-use"):
        fetch_nse()


def test_acquisition_manifest_and_retrievals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    payloads = {
        fetch.BRENT: (FIXTURES / "synthetic_brent.xls").read_bytes(),
        fetch.BOARD: (FIXTURES / "synthetic_h10.zip").read_bytes(),
        fetch.CBOE: (FIXTURES / "synthetic_vix.csv").read_bytes(),
    }
    calls = []

    def get(url: str, **kwargs: object) -> fetch.requests.Response:
        calls.append(url)
        response = fetch.requests.Response()
        response.status_code = 200
        response._content = payloads[url]
        return response

    monkeypatch.setattr(fetch.requests, "get", get)
    monkeypatch.setattr(fetch, "get_logger", logging.getLogger)
    first = fetch.fetch_public(tmp_path)
    second = fetch.fetch_public(tmp_path)
    assert len(first) == 3 and len(second) == 2
    assert not set(first).intersection(second)
    assert calls.count(fetch.CBOE) == 1
    assert fetch.verify_manifest(tmp_path) == 7
    with (tmp_path / "manifest.csv").open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        assert tuple(reader.fieldnames or ()) == fetch.FIELDS
        for row in reader:
            original = payloads[row["url"]]
            assert (tmp_path / row["source_file"]).read_bytes() == original
            assert row["sha256"] == hashlib.sha256(original).hexdigest()
    first[0].write_bytes(b"changed")
    with pytest.raises(ValueError, match="Raw source differs"):
        fetch.verify_manifest(tmp_path)
