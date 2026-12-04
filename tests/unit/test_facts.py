from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pytest

from crn import facts as F

BASE = dict(unit="r", method="pearson on log returns", source_table="q1_corr.parquet")


def _reg(staging: Path, fid: str, value, kind: str = "correlation", pass_id: str = "P05", **kw):
    return F.register(fid, value, kind=kind, pass_id=pass_id, staging_dir=staging, **BASE, **kw)


# --- ID grammar ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "fid",
    [
        "q1.corr.daily.brent_usd__n50.pearson",
        "q1.corr.weekly.brent_inr__n500",
        "data.fx_splice.daily.usdinr.zscore",
        "kpi.level.latest.brent_usd",
    ],
)
def test_valid_ids(fid: str) -> None:
    assert F.validate_id(fid) == fid


@pytest.mark.parametrize(
    "fid",
    [
        "Q1.corr.daily.brent_usd__n50",  # uppercase
        "q1.corr.daily",  # too few segments
        "q1.corr.daily.a.b.c",  # too many segments
        "q1..daily.brent_usd",  # empty segment
        "q1.corr.daily.brent-usd",  # hyphen
        "q1.corr.daily.brent usd",  # space
        "",
    ],
)
def test_invalid_ids(fid: str) -> None:
    with pytest.raises(F.FactError):
        F.validate_id(fid)


# --- formatters ---------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "value", "expected"),
    [
        ("correlation", 0.123, "+0.12"),
        ("correlation", -0.456, "-0.46"),
        ("beta", -1.234, "-1.23"),
        ("pvalue", 0.0004, "<0.001"),
        ("pvalue", 0.04567, "0.046"),
        ("probability", 0.1234, "12.3%"),
        ("pp_difference", 12.34, "+12.3 pp"),
        ("pp_difference", -3.05, "-3.0 pp"),
        ("ratio", 1.5, "1.50"),
        ("level", 26203.456, "26,203.46"),
        ("pct_change", 4.56, "+4.6%"),
        ("pct_change", -23.21, "-23.2%"),
        ("count", 2587, "2,587"),
        ("date", "2026-12-01", "2026-12-01"),
        ("r2", 0.12345, "0.123"),
        ("aic", 12345.67, "12,345.7"),
        ("statistic", 3.14159, "3.14"),
    ],
)
def test_formatters(kind: str, value, expected: str) -> None:
    assert F.format_value(kind, value) == expected


def test_every_kind_has_a_formatter() -> None:
    assert set(F.FORMATTERS) == set(F.KINDS)


# --- validation -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kind", "value", "kw"),
    [
        ("correlation", 1.2, {}),
        ("pvalue", -0.1, {}),
        ("probability", 1.5, {}),
        ("count", 2.5, {}),
        ("level", float("nan"), {}),
        ("correlation", 0.5, {"ci_low": 0.6, "ci_high": 0.8}),
        ("correlation", 0.5, {"ci_low": 0.4}),
        ("bogus", 1.0, {}),
        ("date", "31/12/2023", {}),
    ],
)
def test_build_fact_rejects(kind: str, value, kw: dict) -> None:
    with pytest.raises(F.FactError):
        F.build_fact("q1.corr.daily.x__y", value, kind=kind, pass_id="P05", **BASE, **kw)


def test_bad_pass_id() -> None:
    with pytest.raises(F.FactError):
        F.build_fact("q1.corr.daily.x__y", 0.1, kind="correlation", pass_id="5", **BASE)


def test_numpy_scalar_becomes_python() -> None:
    fact = F.build_fact(
        "q1.corr.daily.x__y", np.float64(0.25), kind="correlation", pass_id="P05", **BASE
    )
    assert type(fact.value) is float
    json.dumps(fact.to_json())


def test_display_override() -> None:
    fact = F.build_fact(
        "q1.corr.daily.x__y", 0.25, kind="correlation", pass_id="P05", display="0.25", **BASE
    )
    assert fact.display == "0.25"


# --- register / merge / freeze ------------------------------------------------------------


def test_register_writes_staging(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    _reg(staging, "q1.corr.daily.x__y", 0.31, ci_low=0.2, ci_high=0.4, n=2500)
    data = json.loads((staging / "P05.json").read_text(encoding="utf-8"))
    rec = data["facts"]["q1.corr.daily.x__y"]
    assert rec["value"] == 0.31 and rec["display"] == "+0.31" and rec["n"] == 2500


def test_reregister_same_pass_replaces(tmp_path: Path) -> None:
    staging = tmp_path / "staging"
    _reg(staging, "q1.corr.daily.x__y", 0.31)
    _reg(staging, "q1.corr.daily.x__y", 0.32)
    data = json.loads((staging / "P05.json").read_text(encoding="utf-8"))
    assert data["facts"]["q1.corr.daily.x__y"]["value"] == 0.32


def test_merge_sorts_and_combines(tmp_path: Path) -> None:
    staging, out = tmp_path / "staging", tmp_path / "facts.json"
    _reg(staging, "q2.corr.daily.b__c", 0.2, pass_id="P06")
    _reg(staging, "q1.corr.daily.a__b", 0.1, pass_id="P05")
    _reg(staging, "q1.corr.daily.a__b", 0.1, pass_id="P08")  # identical duplicate is fine
    merged = F.merge(staging, out)
    assert list(merged) == ["q1.corr.daily.a__b", "q2.corr.daily.b__c"]
    assert merged["q1.corr.daily.a__b"].pass_id == "P05"
    on_disk = json.loads(out.read_text(encoding="utf-8"))
    assert list(on_disk["facts"]) == ["q1.corr.daily.a__b", "q2.corr.daily.b__c"]


def test_merge_conflict_fails(tmp_path: Path) -> None:
    staging, out = tmp_path / "staging", tmp_path / "facts.json"
    _reg(staging, "q1.corr.daily.a__b", 0.1, pass_id="P05")
    _reg(staging, "q1.corr.daily.a__b", 0.2, pass_id="P08")
    with pytest.raises(F.FactConflictError, match="q1.corr.daily.a__b"):
        F.merge(staging, out)
    assert not out.exists()


def test_freeze_hash(tmp_path: Path) -> None:
    staging, out, lock = tmp_path / "staging", tmp_path / "facts.json", tmp_path / "lock.json"
    _reg(staging, "q1.corr.daily.a__b", 0.1)
    _reg(staging, "q1.count.daily.aligned.rows", 2500, kind="count")
    F.merge(staging, out)
    result = F.freeze(out, lock)
    expected = hashlib.sha256(out.read_bytes()).hexdigest()
    assert result["sha256"] == expected
    assert result["n_facts"] == 2
    assert len(result["config_hash"]) == 64
    assert {"sha256", "n_facts", "created_at", "config_hash", "git_commit"} == set(result)
    assert json.loads(lock.read_text(encoding="utf-8"))["sha256"] == expected
    assert F.verify_lock(out, lock)
    out.write_text(out.read_text(encoding="utf-8").replace("0.1", "0.2"), encoding="utf-8")
    assert not F.verify_lock(out, lock)


def test_freeze_is_deterministic_in_content(tmp_path: Path) -> None:
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        _reg(d / "staging", "q1.corr.daily.a__b", 0.1)
        F.merge(d / "staging", d / "facts.json")
    assert (a / "facts.json").read_bytes() == (b / "facts.json").read_bytes()


def test_store_get_display(tmp_path: Path) -> None:
    staging, out = tmp_path / "staging", tmp_path / "facts.json"
    _reg(staging, "q1.corr.daily.a__b", -0.234)
    F.merge(staging, out)
    assert F.get("q1.corr.daily.a__b", out) == -0.234
    assert F.display("q1.corr.daily.a__b", out) == "-0.23"
    store = F.FactStore.load(out)
    assert "q1.corr.daily.a__b" in store and len(store) == 1
    with pytest.raises(F.FactNotFoundError):
        store.get("q9.corr.daily.none__none")
