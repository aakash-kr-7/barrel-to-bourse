"""Shared command options and QA report output."""

from __future__ import annotations

import argparse
from pathlib import Path

from crn import paths
from crn.verify.parity import FIXTURE, HTML, OUT, read_json, write_json


def arguments(name: str, *, figures: bool = False) -> argparse.ArgumentParser:
    """Give each browser check the same local HTML and report arguments."""
    parser = argparse.ArgumentParser(description=name)
    parser.add_argument("--html", type=Path, default=HTML)
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--fixture", action="store_true")
    if figures:
        parser.add_argument("--figures", type=Path, default=paths.FIGURES_DIR / "dashboard")
    return parser


def input_folder(fixture: bool) -> Path:
    """Resolve the facts and returns used by the selected build."""
    return FIXTURE if fixture else paths.DASHBOARD_DATA_DIR


def explore_filters(folder: Path) -> dict[str, str]:
    """The agreed weekly Russia–Ukraine view for browser checks."""
    cutoff = read_json(folder / "meta.json")["analytical_cutoff"]
    return {
        "start": "2022-01-01",
        "end": min(cutoff, "2022-12-31"),
        "freq": "weekly",
        "crude": "usd",
        "index": "both",
    }


def report(out: Path, name: str, data: dict[str, object], summary: str) -> int:
    """Persist and report the check's exit status."""
    write_json(out / f"{name}.json", data)
    status = "PASS" if data["ok"] else "FAIL"
    print(f"{name}: {status} - {summary}")
    return 0 if data["ok"] else 1
