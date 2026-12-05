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
    html = dist / "index.html"
    checks = [
        [
            sys.executable,
            "-m",
            "crn.cli",
            "verify",
            "parity",
        ],
        [sys.executable, str(paths.DASHBOARD_DIR / "scripts/domtext.py")],
    ]

    def run_checks(file: Path, expected_code: int) -> None:
        for command in checks:
            process = subprocess.run(
                [*command, "--fixture", "--html", str(file), "--out", str(report)],
                cwd=paths.ROOT,
                capture_output=True,
                timeout=60,
                check=False,
            )
            assert process.returncode == expected_code, process.stdout + process.stderr

    run_checks(html, 0)
    result = json.loads((report / "parity.json").read_text(encoding="utf-8"))
    assert result["ok"]
    assert result["n_elements"] > 0
    assert result["parity_cases"] and all(case["ok"] for case in result["parity_cases"])
    variance = paths.DASHBOARD_DIR / "fixtures/out/results/q5_variance.json"
    shares = json.loads(variance.read_text(encoding="utf-8"))
    assert abs(shares["share_oil"]["value"] + shares["share_fx"]["value"] - 1) < 1e-9

    for selector, replacement in (
        ("[data-fact-part=ci]", "95% CI -999.99 to +0.00"),
        ("[data-provenance=facts_sha256]", "0" * 64),
    ):
        mutation = f"""<script>
          const value = {json.dumps(replacement)};
          const update = () => document.querySelectorAll({json.dumps(selector)}).forEach(n => {{
            if (n.textContent !== value) n.textContent = value;
          }});
          new MutationObserver(update).observe(document.documentElement, {{
            subtree:true, childList:true,
          }});
          update();
        </script>"""
        changed = dist / "tampered.html"
        changed.write_text(html.read_text(encoding="utf-8") + mutation, encoding="utf-8")
        run_checks(changed, 1)
