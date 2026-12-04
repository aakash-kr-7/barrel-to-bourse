"""Render descriptive results in plain and numcheck modes."""

from __future__ import annotations

from pathlib import Path

from crn.facts import FactStore
from crn.templating import render_file

RESULT_DOCS = ("results_q1_q3.md", "results_q4_q5_regimes.md")


def render(docs_dir: Path, build_dir: Path, store: FactStore) -> None:
    """Render each source narrative with the current fact registry."""
    for filename in RESULT_DOCS:
        for folder, check in (("rendered", False), ("rendered_check", True)):
            render_file(docs_dir / filename, build_dir / folder / filename, store, check_mode=check)
