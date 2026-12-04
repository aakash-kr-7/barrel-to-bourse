"""Entry points for the descriptive pipeline."""

from __future__ import annotations

import importlib
import time
from collections.abc import Callable
from typing import Any

import pandas as pd
import typer
from rich.console import Console

from crn import facts, paths
from crn.analysis.common import Analysis
from crn.config import load_config

ORDER = ("q1", "q2", "q3", "regimes", "q4", "q5", "controls", "robustness", "scorecard")
NEEDS_FLAGS = ("q4", "q5", "robustness")
console = Console()
analysis_app = typer.Typer(
    help="Descriptive analyses for the aligned sample.", invoke_without_command=True
)


def _flags(ctx: Analysis) -> pd.DataFrame:
    paths_and_columns = [
        (ctx.results_dir / "regimes/flags.parquet", ["date", "oil_trend", "fx_trend", "vol"]),
        (ctx.local_dir / "regime_shock_type.parquet", ["date", "demand_regime"]),
    ]
    frames = []
    for file, columns in paths_and_columns:
        flags = pd.read_parquet(file, columns=columns)
        flags["date"] = pd.to_datetime(flags["date"])
        frames.append(flags.set_index("date"))
    return frames[0].join(frames[1], validate="one_to_one")


def _one(ctx: Analysis, section: str, **kwargs: Any) -> None:
    started = time.perf_counter()
    if section == "scorecard":
        facts.merge(ctx.staging_dir, ctx.facts_path)
    ctx.begin(section)
    handler = importlib.import_module(f"crn.analysis.{section}")
    handler.run(ctx, **kwargs)
    if section != "scorecard":
        ctx.commit_facts()
    console.print(f"analysis {section}: {time.perf_counter() - started:.2f}s")


def run(selected: str | None = None) -> None:
    """Run one analysis or the complete descriptive pipeline."""
    ctx = Analysis(load_config())
    ordered = ORDER if selected is None else (selected,)
    for section in ordered:
        if section in NEEDS_FLAGS and not (ctx.results_dir / "regimes/flags.parquet").exists():
            _one(ctx, "regimes")
        kwargs = {"flags": _flags(ctx)} if section in ("q4", "q5") else {}
        _one(ctx, section, **kwargs)
    if selected is None:
        from crn.analysis.results_docs import render

        render(paths.DOCS_DIR, paths.BUILD_DIR, facts.FactStore.load(ctx.facts_path))


@analysis_app.callback()
def analysis_main(ctx: typer.Context) -> None:
    """Run every descriptive analysis when no question is specified."""
    if ctx.invoked_subcommand is None:
        run()


def _command(name: str) -> Callable[[], None]:
    def execute() -> None:
        run(name)

    return execute


for question in ORDER:
    analysis_app.command(question, help=f"Write descriptive {question} results.")(
        _command(question)
    )
