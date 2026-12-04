"""Seal mechanics of the decision layer: code hash, frozen config, guarded loading,
calibration check."""

from __future__ import annotations

import datetime as dt
import json
import shutil
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from crn import paths
from crn.config import load_config
from crn.decision import calibrate as CAL
from crn.decision import data as D
from crn.guard import GuardContext, HoldoutSealError
from crn.verify import codehash


def _pkg(tmp_path: Path) -> Path:
    base = tmp_path / "crn"
    for d in ("stats", "decision"):
        (base / d).mkdir(parents=True)
        (base / d / "a.py").write_bytes(b"x = 1\r\ny = 2\r\n")
    (base / "stats" / "__pycache__").mkdir()
    (base / "stats" / "__pycache__" / "a.cpython-312.pyc").write_bytes(b"junk")
    return base


def test_code_hash_normalises_line_endings_and_detects_changes(tmp_path: Path) -> None:
    base = _pkg(tmp_path)
    h1 = codehash.decision_code_sha256(base)
    (base / "stats" / "a.py").write_bytes(b"x = 1\ny = 2\n")
    assert codehash.decision_code_sha256(base) == h1
    (base / "stats" / "__pycache__" / "a.cpython-312.pyc").write_bytes(b"other")
    assert codehash.decision_code_sha256(base) == h1
    (base / "decision" / "a.py").write_bytes(b"x = 1\ny = 3\n")
    assert codehash.decision_code_sha256(base) != h1


def test_check_against_seal(tmp_path: Path) -> None:
    base = _pkg(tmp_path)
    seal = tmp_path / "seal.json"
    seal.write_text(json.dumps({"status": "frozen_awaiting_signoff"}), encoding="utf-8")
    assert not codehash.check_against_seal(base, seal)[0]
    seal.write_text(
        json.dumps({"decision_code_sha256": codehash.decision_code_sha256(base)}), encoding="utf-8"
    )
    assert codehash.check_against_seal(base, seal)[0]


def test_decision_config_hash_ignores_descriptive_sections(tmp_path: Path) -> None:
    src = paths.STUDY_YAML.read_text(encoding="utf-8")
    p = tmp_path / "study.yaml"
    p.write_text(src, encoding="utf-8")
    h = D.decision_config_hash(p)
    p.write_text(src.replace("oos_min_train: 252", "oos_min_train: 300"), encoding="utf-8")
    assert D.decision_config_hash(p) == h
    p.write_text(src.replace("min_rd_pp: 10.0", "min_rd_pp: 5.0"), encoding="utf-8")
    assert D.decision_config_hash(p) != h


def _frames(tmp_path: Path) -> Path:
    dates = pd.bdate_range("2023-11-01", "2024-02-29")
    n = len(dates)
    rng = np.random.default_rng(0)
    al = pd.DataFrame(
        {
            "date": dates,
            "in_sample": True,
            "r_brent_inr": rng.normal(size=n),
            "r_brent_usd": rng.normal(size=n),
            "r_usdinr": rng.normal(size=n),
        }
    )
    nat = pd.DataFrame({"date": dates, "in_sample": True, "n50_pri": 100.0})
    fdir = tmp_path / "final"
    fdir.mkdir()
    al.to_parquet(fdir / "dataset_daily.parquet")
    nat.to_parquet(fdir / "dataset_daily_native_nse.parquet")
    return fdir


def test_development_load_truncates_and_holdout_refuses(tmp_path: Path) -> None:
    fdir = _frames(tmp_path)
    seal = tmp_path / "seal.json"
    seal.write_text(
        json.dumps({"status": "frozen_awaiting_signoff", "dev_end": "2023-12-31", "events": []}),
        encoding="utf-8",
    )
    ctx = GuardContext(
        seal_path=seal,
        frozen_md_path=tmp_path / "missing.md",
        pass_logs_dir=tmp_path / "pl",
        repo_root=tmp_path,
        dev_end=dt.date(2023, 12, 31),
    )
    dd = D.load("development", final_dir=fdir, ctx=ctx, env={})
    assert dd.aligned.index.max() <= pd.Timestamp("2023-12-31")
    assert dd.native.index.max() <= pd.Timestamp("2023-12-31")
    with pytest.raises(HoldoutSealError):
        D.load("holdout", final_dir=fdir, ctx=ctx, env={"CRN_UNSEAL": "I_HAVE_H2_SIGNOFF"})
    # even with the frozen-input check skipped, the guard itself refuses
    with pytest.raises(HoldoutSealError):
        D.load(
            "holdout",
            final_dir=fdir,
            ctx=ctx,
            env={"CRN_UNSEAL": "I_HAVE_H2_SIGNOFF"},
            check_frozen=False,
        )
    assert json.loads(seal.read_text(encoding="utf-8"))["events"] == []


def test_from_frames_rejects_holdout_rows_in_development() -> None:
    cfg = load_config()
    df = pd.DataFrame({"date": pd.to_datetime(["2023-12-29", "2024-01-02"]), "x": [1, 2]})
    with pytest.raises(HoldoutSealError):
        D.from_frames(df, df, "development", cfg, dt.date(2026, 11, 27))


def test_calibration_problems_detects_drift(tmp_path: Path) -> None:
    p = tmp_path / "study.yaml"
    shutil.copyfile(paths.STUDY_YAML, p)
    cfg = load_config(p)
    frozen = {
        s: dict(getattr(cfg, s)["calibrated"]) for s in ("shock_study", "hedge", "downside_model")
    }
    assert CAL.problems(cfg, json.loads(json.dumps(frozen, default=dict))) == []
    bad = json.loads(json.dumps(frozen, default=dict))
    bad["shock_study"]["thresholds"]["r_brent_inr_q95"] += 0.01
    probs = CAL.problems(cfg, bad)
    assert len(probs) == 1 and "r_brent_inr_q95" in probs[0]
