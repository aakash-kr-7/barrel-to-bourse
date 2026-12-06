"""Closed-form verification of the standard-library ZIP headline fit."""

from __future__ import annotations

import math
import runpy
from pathlib import Path
from statistics import NormalDist

import pytest

from crn import paths


def test_fit_fx_with_two_bartlett_lags() -> None:
    fit_fx = runpy.run_path(str(paths.ROOT / "reproduce_headline.py"))["fit_fx"]
    rows = [
        (oil, fx, 5 + 2 * oil - 3 * fx + oil * fx)
        for _ in range(2)
        for oil in (-1, 1)
        for fx in (-1, 1)
    ]
    # Orthogonal factors give beta_fx = -3 and the residual score is oil / 8.
    # The zero-, one-, and two-lag cross-products are 8/64, 1/64, -6/64.
    width = NormalDist().inv_cdf(0.975) / math.sqrt(12)
    assert fit_fx(rows) == pytest.approx((-3, -3 - width, -3 + width), abs=1e-12)


def test_compiled_manifest_rejects_tampering(tmp_path: Path) -> None:
    verifier = runpy.run_path(str(paths.ROOT / "reproduce_headline.py"))
    data = tmp_path / "dataset_daily.csv"
    data.write_text("date\n", encoding="utf-8", newline="\n")
    digest = verifier["sha256"](data)
    (tmp_path / "manifest.sha256").write_text(f"{digest}  {data.name}\n", encoding="utf-8")
    assert verifier["verify_manifest"](tmp_path) == 1
    data.write_text("tampered\n", encoding="utf-8", newline="\n")
    with pytest.raises(ValueError, match="Compiled data hash mismatch"):
        verifier["verify_manifest"](tmp_path)
