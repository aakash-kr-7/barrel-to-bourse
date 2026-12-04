"""Shared fixtures. Tests never touch the real build/ or build_control/ trees."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from crn import paths


@pytest.fixture
def study_yaml_copy(tmp_path: Path) -> Path:
    dst = tmp_path / "study.yaml"
    shutil.copyfile(paths.STUDY_YAML, dst)
    return dst
