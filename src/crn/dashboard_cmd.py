"""`crn dashboard`: build, validate and regenerate the fixture for the single-file dashboard.

The dashboard is a Vite + TypeScript project in dashboard/ [D-009, D-079]. Python
does not build it; these commands run npm and node through subprocess so that
`uv run crn <command>` stays the single entry point (invariant 16).

* ``crn dashboard build``            validate build/dashboard_data/ and build dist/index.html
* ``crn dashboard build --fixture``  the same on dashboard/fixtures/out/ (red FIXTURE banner)
* ``crn dashboard validate``         schema and cross-file checks only
* ``crn dashboard fixture``          regenerate the synthetic fixture
* ``crn dashboard export``           added by P05 (result tables -> build/dashboard_data/)

The built file embeds row-level returns and levels derived from licensed
NSE, FBIL and EIA data, so dashboard/dist/ is git-ignored and ships only in the
private evaluator package [D-085].
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console

from crn import paths

console = Console()

FIXTURE_DIR = paths.DASHBOARD_DIR / "fixtures" / "out"
FIXTURE_SCRIPT = paths.DASHBOARD_DIR / "fixtures" / "make_fixture.py"
DIST_HTML = paths.DASHBOARD_DIR / "dist" / "index.html"

dashboard_app = typer.Typer(
    help="Single-file dashboard: export data, validate, build and regenerate the fixture.",
    no_args_is_help=True,
)


class DashboardError(RuntimeError):
    """npm or node is missing, or a dashboard step failed."""


def _tool(name: str) -> str:
    found = shutil.which(name)  # finds npm.cmd on Windows
    if not found:
        raise DashboardError(
            f"{name} not found on PATH: install Node.js 22.22+ or 24.14+, then run "
            "`npm ci` in dashboard/"
        )
    return found


def _data_env(data_dir: Path | None, fixture: bool) -> dict[str, str]:
    env = dict(os.environ)
    if fixture:
        env["CRN_DASHBOARD_DATA"] = "fixture"
    elif data_dir is not None:
        env["CRN_DASHBOARD_DATA"] = str(data_dir.resolve())
    else:
        env["CRN_DASHBOARD_DATA"] = "real"
    return env


def _run(cmd: list[str], env: dict[str, str]) -> None:
    res = subprocess.run(cmd, cwd=paths.DASHBOARD_DIR, env=env, check=False)  # noqa: S603
    if res.returncode != 0:
        shown = " ".join([Path(cmd[0]).stem, *cmd[1:]])
        raise DashboardError(f"`{shown}` failed with exit {res.returncode}")


def build(data_dir: Path | None = None, *, fixture: bool = False) -> Path:
    """Validate the data and run `npm run build`; return dist/index.html."""
    if not (paths.DASHBOARD_DIR / "node_modules").is_dir():
        raise DashboardError("dashboard/node_modules missing: run `npm ci` in dashboard/ once")
    _run([_tool("npm"), "run", "build"], _data_env(data_dir, fixture))
    return DIST_HTML


def validate(data_dir: Path | None = None, *, fixture: bool = False) -> None:
    """Schema and cross-file checks (dashboard/scripts/validate_data.mjs)."""
    _run([_tool("node"), "scripts/validate_data.mjs"], _data_env(data_dir, fixture))


def make_fixture(out_dir: Path | None = None) -> None:
    """Regenerate the synthetic fixture (deterministic, seed from study.yaml)."""
    cmd = [sys.executable, str(FIXTURE_SCRIPT)]
    if out_dir is not None:
        cmd.append(str(out_dir))
    res = subprocess.run(cmd, cwd=paths.ROOT, check=False)  # noqa: S603
    if res.returncode != 0:
        raise DashboardError(f"fixture generator failed with exit {res.returncode}")


def _fail(e: Exception) -> None:
    console.print(f"[red]dashboard: {e}[/red]", highlight=False)
    raise typer.Exit(1) from e


@dashboard_app.command("build")
def build_cmd(
    fixture: Annotated[
        bool, typer.Option("--fixture", help="Build on dashboard/fixtures/out (FIXTURE banner).")
    ] = False,
    data_dir: Annotated[
        Path | None, typer.Option("--data", help="Build on this data directory instead.")
    ] = None,
) -> None:
    """Validate the data, then build the single self-contained dashboard/dist/index.html."""
    try:
        out = build(data_dir, fixture=fixture)
    except DashboardError as e:
        _fail(e)
        return
    size = out.stat().st_size / 1e6
    console.print(f"dashboard: {out.relative_to(paths.ROOT).as_posix()} ({size:.2f} MB)")


@dashboard_app.command("validate")
def validate_cmd(
    fixture: Annotated[bool, typer.Option("--fixture", help="Validate the fixture.")] = False,
    data_dir: Annotated[
        Path | None, typer.Option("--data", help="Validate this directory.")
    ] = None,
) -> None:
    """Check a data directory against dashboard/schema and the CONTRACT.md cross-file rules."""
    try:
        validate(data_dir, fixture=fixture)
    except DashboardError as e:
        _fail(e)


@dashboard_app.command("fixture")
def fixture_cmd() -> None:
    """Regenerate dashboard/fixtures/out (FIXTURE — NOT REAL DATA)."""
    try:
        make_fixture()
    except DashboardError as e:
        _fail(e)


@dashboard_app.command("export")
def export_cmd() -> None:
    """Export and validate the real facts, aligned series and result tables."""
    from crn.analysis.runner import run
    from crn.export.dashboard_data import export

    try:
        run("scorecard")
        out = export()
    except (DashboardError, ValueError, FileNotFoundError) as e:
        _fail(e)
        return
    console.print(f"dashboard export: {out.relative_to(paths.ROOT).as_posix()}")


def dashboard_stage() -> None:
    """`crn all` stage: validate and export fresh data before building."""
    export_cmd()
    build_cmd(fixture=False, data_dir=None)
