from __future__ import annotations

import dataclasses
import datetime as dt
from pathlib import Path

import pytest
import yaml

from crn import config


def _write(path: Path, data: dict) -> Path:
    path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    return path


def test_real_study_yaml_loads() -> None:
    cfg = config.load_config()
    assert cfg.seed == 20261204
    assert cfg.split.dev_end == dt.date(2023, 12, 31)
    assert cfg.split.holdout_start == dt.date(2024, 1, 1)
    assert cfg.sample.analysis_start == dt.date(2016, 4, 1)
    assert cfg.sample.analytical_cutoff == "auto"
    assert cfg.returns.type == "log" and cfg.returns.scale == 100
    assert cfg.frequencies == ("daily", "weekly", "monthly", "annual_fy", "annual_cy")
    assert cfg.rolling.windows == (60, 180)
    assert cfg.leadlag.max_lag == 20
    assert cfg.bootstrap.reps == 5000
    assert {"brent_usd", "usdinr", "brent_inr", "n50_tri", "n500_tri", "vix"} <= set(cfg.series)
    assert cfg.series["usdinr"].sign.startswith("+ return = rupee weakens")
    assert cfg.series["usdinr_fred"].role == "validation"
    assert "vix" not in cfg.series_ids("control")  # D-027


def test_config_is_frozen() -> None:
    cfg = config.load_config()
    with pytest.raises(dataclasses.FrozenInstanceError):
        cfg.seed = 1  # type: ignore[misc]
    with pytest.raises(TypeError):
        cfg.series["x"] = None  # type: ignore[index]


def test_hash_ignores_comments_and_order(study_yaml_copy: Path, tmp_path: Path) -> None:
    raw = yaml.safe_load(study_yaml_copy.read_text(encoding="utf-8"))
    reordered = dict(reversed(list(raw.items())))
    other = _write(tmp_path / "other.yaml", reordered)
    assert config.config_hash(study_yaml_copy) == config.config_hash(other)
    assert len(config.config_hash(other)) == 64


def test_hash_changes_with_value(study_yaml_copy: Path, tmp_path: Path) -> None:
    raw = yaml.safe_load(study_yaml_copy.read_text(encoding="utf-8"))
    raw["seed"] = 1
    changed = _write(tmp_path / "changed.yaml", raw)
    assert config.config_hash(study_yaml_copy) != config.config_hash(changed)


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda r: r["split"].update(dev_end="2015-06-30"), "split out of order"),
        (lambda r: r["split"].update(holdout_start="2024-01-05"), "day after dev_end"),
        (lambda r: r["sample"].update(seed_level_date="2016-04-02"), "sample dates out of order"),
        (lambda r: r.update(seed="abc"), "seed"),
        (lambda r: r["returns"].update(type="arith"), "returns.type"),
        (lambda r: r.update(frequencies=["daily", "hourly"]), "unknown frequency"),
        (lambda r: r["rolling"].update(windows=[60, 1]), "rolling.windows"),
        (lambda r: r["bootstrap"].update(ci=1.5), "bootstrap.ci"),
        (lambda r: r["sample"].update(analytical_cutoff="2023-06-30"), "analytical_cutoff"),
        (lambda r: r["series"].pop("usdinr"), "usdinr"),
        (lambda r: r.pop("leadlag"), "leadlag"),
    ],
)
def test_validation_rejects(study_yaml_copy: Path, tmp_path: Path, mutate, message: str) -> None:
    raw = yaml.safe_load(study_yaml_copy.read_text(encoding="utf-8"))
    mutate(raw)
    bad = _write(tmp_path / "bad.yaml", raw)
    with pytest.raises(config.ConfigError, match=message):
        config.load_config(bad)


def test_explicit_cutoff_parses(study_yaml_copy: Path, tmp_path: Path) -> None:
    raw = yaml.safe_load(study_yaml_copy.read_text(encoding="utf-8"))
    raw["sample"]["analytical_cutoff"] = "2026-12-01"
    p = _write(tmp_path / "c.yaml", raw)
    assert config.load_config(p).sample.analytical_cutoff == dt.date(2026, 12, 1)
