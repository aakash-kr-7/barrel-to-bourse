"""Exercise the browser parity CLI with an isolated synthetic dashboard build."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from crn import paths


def test_parity_cli_on_fixture(tmp_path: Path) -> None:
    """The parity CLI checks actual fact spans and all cases from a clean file URL."""
    node = shutil.which("node")
    vite = paths.DASHBOARD_DIR / "node_modules" / "vite" / "bin" / "vite.js"
    if not node or not vite.is_file():
        pytest.skip("dashboard Node dependencies unavailable")
    from playwright.sync_api import sync_playwright

    with sync_playwright() as playwright:
        if not Path(playwright.chromium.executable_path).is_file():
            pytest.skip("Playwright Chromium unavailable")
    dist = tmp_path / "dist"
    subprocess.run(
        [node, str(vite), "build", "--outDir", str(dist)],
        check=True,
        cwd=paths.DASHBOARD_DIR,
        env={**os.environ, "CRN_DASHBOARD_DATA": "fixture"},
        capture_output=True,
        timeout=60,
    )
    report = tmp_path / "report"
    subprocess.run(
        [
            sys.executable,
            "-m",
            "crn.cli",
            "verify",
            "parity",
            "--fixture",
            "--html",
            str(dist / "index.html"),
            "--out",
            str(report),
        ],
        check=True,
        cwd=paths.ROOT,
        capture_output=True,
        timeout=60,
    )
    result = json.loads((report / "parity.json").read_text(encoding="utf-8"))
    assert result["ok"]
    assert result["n_elements"] > 0
    assert result["parity_cases"] and all(case["ok"] for case in result["parity_cases"])
