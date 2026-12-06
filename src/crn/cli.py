"""`crn`: the single entry point (`uv run crn <command>`).

Stages that later passes implement print "implemented in Pxx" and exit 0, so
`crn all` can run end to end at every stage of the build.
"""

from __future__ import annotations

import json
import runpy
import subprocess
import sys
import time
from collections.abc import Callable
from pathlib import Path
from typing import Annotated

import typer
from rich.console import Console
from rich.table import Table

from crn import paths
from crn.analysis.runner import analysis_app
from crn.analysis.runner import run as analysis
from crn.logging_utils import get_logger, now_ist

console = Console()

app = typer.Typer(
    name="crn",
    help="Crude, Rupee and Nifty Correlation Dashboard: build pipeline and verification gates.",
    no_args_is_help=True,
    add_completion=False,
)
verify_app = typer.Typer(help="Verification gates.", no_args_is_help=True)
facts_app = typer.Typer(help="Fact Registry: merge staging files and freeze facts.json.")
app.add_typer(verify_app, name="verify")
app.add_typer(facts_app, name="facts")
app.add_typer(analysis_app, name="analysis")


def _pending(pass_id: str) -> None:
    console.print(f"implemented in {pass_id}")


# ---------------------------------------------------------------------------------
# pipeline stages
# ---------------------------------------------------------------------------------


def data() -> None:
    """Rebuild the raw manifest, parse, validate and stitch every series."""
    import warnings

    from crn.ingest.pipeline import build_data, register_data_facts, write_interim
    from crn.ingest.report import splice_figure, write_report

    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UserWarning)  # openpyxl page-header notices
        build = build_data()
    written = write_interim(build)
    splice_figure(build, paths.FIGURES_DIR / "fx_splice_returns.png")
    report = write_report(build)
    ids = register_data_facts(build)
    console.print(
        f"data: {len(build.series)} series, {len(written)} interim files, "
        f"{len(build.rejects)} rejected rows, {len(ids)} facts staged; "
        f"report {report.relative_to(paths.ROOT).as_posix()}"
    )


data_app = typer.Typer(help="Raw data acquisition and provenance.")
app.add_typer(data_app, name="data")


@data_app.callback(invoke_without_command=True)
def data_main(ctx: typer.Context) -> None:
    if ctx.invoked_subcommand is None:
        data()


@data_app.command("fetch-public")
def fetch_public_cmd() -> None:
    """Fetch original-publisher snapshots for local research."""
    from crn.ingest.fetch_public import fetch_public

    for path in fetch_public():
        console.print(path.name)


@data_app.command("manifest")
def manifest_cmd() -> None:
    """Rebuild data/raw/manifest.csv; fail if any listed raw file changed (immutability)."""
    from crn.ingest.manifest import ManifestError, rebuild_manifest

    try:
        res = rebuild_manifest()
    except ManifestError as e:
        console.print(f"[red]{e}[/red]", highlight=False)
        raise typer.Exit(1) from e
    state = "rewritten" if res.changed else "unchanged"
    console.print(f"manifest: {len(res.rows)} rows verified, {len(res.added)} added, file {state}")


@app.command()
def align() -> None:
    """Align series on common trading dates, audit the calendar, build returns."""
    import warnings

    from crn.align.pipeline import AlignError, run_align

    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", UserWarning)  # openpyxl page-header notices
            b = run_align()
    except AlignError as e:
        console.print(f"[red]align failed[/red]: {e}", highlight=False)
        raise typer.Exit(1) from e
    tot = b.audit.loc[b.audit["year"] == "total"].iloc[0]
    console.print(
        f"align: cutoff {b.cutoff} ({', '.join(b.cutoffs['binding_series'])}); "
        f"{len(b.daily)} aligned rows, {int(b.daily['in_sample'].sum())} in sample; "
        f"union {int(tot['union_rows'])} = aligned {int(tot['aligned_rows'])} + excluded "
        f"{int(tot['excluded_rows'])}; {len(b.union.gaps)} SOURCE_GAPs explained; "
        f"identity max |residual| {b.identity_max:.1e}; {len(b.outliers.log)} outlier-log rows; "
        f"{len(b.written)} files written"
    )


@app.command()
def decision(
    phase: Annotated[
        str,
        typer.Option(
            "--phase",
            help=(
                "development (reads data <= split.dev_end only) or holdout. The holdout phase "
                "refuses to run unless the seal is signed (status sealed_frozen), "
                "methodology_frozen.md matches its hash, the protocol-frozen tag exists, "
                "`crn verify code-hash --against-seal` passes, the decision sections of "
                "study.yaml match the seal and CRN_UNSEAL=I_HAVE_H2_SIGNOFF is set."
            ),
        ),
    ] = "development",
    calibrate_only: Annotated[
        bool, typer.Option("--calibrate-only", help="Print the development calibration and exit.")
    ] = False,
) -> None:
    """Run the decision layer (shock study, hedge test, downside model, replay) [D-072]."""
    from crn.config import load_config
    from crn.decision import calibrate as cal_mod
    from crn.decision.data import load as load_decision
    from crn.decision.runner import CalibrationMismatch, run_phase
    from crn.guard import HoldoutSealError

    if phase not in ("development", "holdout"):
        console.print("[red]--phase must be development or holdout[/red]")
        raise typer.Exit(2)
    cfg = load_config()
    if phase == "holdout":
        from crn.verify.codehash import check_against_seal

        ok, msg = check_against_seal()
        if not ok:
            console.print(f"[red]holdout refused[/red]: {msg}", highlight=False)
            raise typer.Exit(1)
    try:
        data = load_decision(phase, cfg=cfg)  # type: ignore[arg-type]
        if calibrate_only:
            console.print_json(json.dumps(cal_mod.compute(data, cfg), default=str))
            return
        res = run_phase(phase, data=data, cfg=cfg)  # type: ignore[arg-type]
    except (HoldoutSealError, CalibrationMismatch) as e:
        console.print(f"[red]decision {phase} refused[/red]: {e}", highlight=False)
        raise typer.Exit(1) from e
    g = res["shock_study"]["gate"]
    console.print(
        f"decision {phase}: eval {res['eval_start'].date()}..{res['eval_end'].date()}; "
        f"shock gate {g['outcome']}; {len(res['fact_ids'])} facts staged; "
        f"results in build/results/decision/{phase}/"
    )


@app.command("decision-report")
def decision_report(
    phase: Annotated[
        str,
        typer.Option(
            "--phase",
            help=(
                "development or holdout. Reads the JSON written by `crn decision --phase` for "
                "the same phase, reloads the data through the same guard, stops if any "
                "recomputed number differs, then writes descriptive tables and facts."
            ),
        ),
    ] = "development",
) -> None:
    """Descriptive tables, model artefact, replay timeline and cost table [D-101]."""
    from crn.decision_report.runner import ReportMismatch
    from crn.decision_report.runner import run as run_report
    from crn.guard import HoldoutSealError

    if phase not in ("development", "holdout"):
        console.print("[red]--phase must be development or holdout[/red]")
        raise typer.Exit(2)
    try:
        rep = run_report(phase)  # type: ignore[arg-type]
    except (HoldoutSealError, ReportMismatch, FileNotFoundError) as e:
        console.print(f"[red]decision-report {phase} refused[/red]: {e}", highlight=False)
        raise typer.Exit(1) from e
    console.print(
        f"decision-report {phase}: {rep['n_checks']} consistency checks, "
        f"{rep['n_failed']} failed; {len(rep['fact_ids'])} facts staged; "
        f"tables in build/results/decision/{phase}/"
    )
    if phase == "holdout":
        from crn import facts as fact_registry
        from crn.decision_report.docs import render as render_docs

        merged = fact_registry.merge()
        for p in render_docs(fact_registry.FactStore.load()):
            console.print(f"rendered {p.relative_to(paths.ROOT).as_posix()}")
        console.print(f"facts.json: {len(merged)} facts after merge")


def decision_all() -> None:
    """Run development, then the holdout and report once the seal is signed [D-125].

    Before H2 the seal status is not sealed_frozen and the holdout is skipped with a
    message. After H2, `crn all` runs the holdout phase too and therefore needs
    CRN_UNSEAL=I_HAVE_H2_SIGNOFF in the environment (it fails loudly otherwise).
    """
    from crn.guard import read_seal

    decision(phase="development", calibrate_only=False)
    status = read_seal(paths.HOLDOUT_SEAL_JSON).get("status")
    if status != "sealed_frozen":
        console.print(f"decision holdout skipped: seal status {status!r} (awaiting H2 sign-off)")
        return
    decision(phase="holdout", calibrate_only=False)
    decision_report(phase="holdout")


ai_app = typer.Typer(help="Rebuild verified event context from local evidence.")
app.add_typer(ai_app, name="ai")


@ai_app.callback(invoke_without_command=True)
def ai_main(ctx: typer.Context) -> None:
    """Rebuild the events when invoked without a subcommand."""
    if ctx.invoked_subcommand is None:
        ai()


@ai_app.command("events")
def ai() -> None:
    """Rebuild the event log, facts and display set from the session cache."""
    from crn.ai.events_verify import rebuild

    try:
        reviewed, displayed = rebuild()
    except (ValueError, FileNotFoundError) as exc:
        console.print(f"[red]AI event rebuild failed[/red]: {exc}", highlight=False)
        raise typer.Exit(1) from exc
    console.print(f"ai events: {reviewed} reviewed candidates, {displayed} dashboard events")


@ai_app.command("commentary")
def ai_commentary(
    request: Annotated[
        bool,
        typer.Option("--request", help="Only write the rendered request for a new session."),
    ] = False,
) -> None:
    """Replay the commentary session through the five number-safety gates [D-116]."""
    from crn.ai import commentary as C
    from crn.facts import FactStore

    store = FactStore.load()
    if request:
        path = C.write_request(store)
        console.print(f"commentary request written to {path.relative_to(paths.ROOT).as_posix()}")
        return
    try:
        out = C.run(store)
    except (C.CommentaryError, FileNotFoundError, ValueError) as exc:
        console.print(f"[red]commentary failed[/red]: {exc}", highlight=False)
        raise typer.Exit(1) from exc
    final_errors = C.check_final(store)
    for e in final_errors:
        console.print(f"[red]FINAL[/red] {e}", highlight=False)
    console.print(
        f"commentary: attempt "
        f"{out.accepted_attempt + 1 if out.accepted_attempt is not None else '-'}"
        f" passed all five gates after {out.retries} retr{'y' if out.retries == 1 else 'ies'}; "
        f"final text {'passes' if not final_errors else 'FAILS'} the same gates"
    )
    if final_errors:
        raise typer.Exit(1)


from crn.dashboard_cmd import dashboard_app, dashboard_stage  # noqa: E402 - P04 sub-command

app.add_typer(dashboard_app, name="dashboard")
dashboard = dashboard_stage  # the `crn all` stage


docs_app = typer.Typer(help="Render the number-checked docs, brief and figures from facts.json.")
app.add_typer(docs_app, name="docs")


def _docs_store() -> object:
    from crn.facts import FactStore, verify_lock

    if paths.FACTS_LOCK_JSON.exists() and not verify_lock():
        console.print("[red]docs: facts.json no longer matches facts.lock.json[/red]")
        raise typer.Exit(1)
    return FactStore.load()


@docs_app.callback(invoke_without_command=True)
def docs_main(ctx: typer.Context) -> None:
    """Default: error table, explain sheet, figures, every template, numcheck, print test."""
    if ctx.invoked_subcommand is None:
        docs()


@docs_app.command("errors")
def docs_errors() -> None:
    """Regenerate docs/ai/error_catch_table.md from the AI error log [D-119]."""
    from crn.report import errors_table

    if not paths.AI_ERROR_LOG_MD.exists():
        console.print("docs errors: AI error log is local-only; keeping the tracked table")
        return
    out, n = errors_table.write()
    console.print(f"error-catch table: {out.relative_to(paths.ROOT).as_posix()} ({n} log entries)")


@docs_app.command("explain")
def docs_explain() -> None:
    """Regenerate docs/explain_every_number.md (template) from facts and the glossary."""
    from crn.report import explain

    out, n = explain.write(_docs_store())  # type: ignore[arg-type]
    console.print(f"explain sheet: {out.relative_to(paths.ROOT).as_posix()} ({n} cards)")


@docs_app.command("figures")
def docs_figures() -> None:
    """Render the static slide and brief figures into build/figures/static/."""
    from crn.export import figures

    written = figures.render_all(_docs_store())  # type: ignore[arg-type]
    console.print(f"figures: {len(written)} written to build/figures/static/")


@docs_app.command("render")
def docs_render() -> None:
    """Render every template (release and check mode) and number-check the result."""
    from crn.report.render import render_all

    res = render_all(_docs_store())  # type: ignore[arg-type]
    nc = res.numcheck
    assert nc is not None
    for v in nc.violations:
        console.print(f"[red]VIOLATION[/red] {v}", highlight=False)
    for e in nc.sentinel_errors:
        console.print(f"[red]SENTINEL[/red] {e}", highlight=False)
    console.print(
        f"docs: {len(res.rendered)} rendered; numcheck {nc.files_scanned} file(s), "
        f"{nc.facts_seen} fact(s), {len(nc.violations)} violation(s), "
        f"{len(nc.sentinel_errors)} sentinel error(s)"
    )
    if not res.ok:
        raise typer.Exit(1)


@docs_app.command("brief")
def docs_brief(
    print_check: Annotated[
        bool, typer.Option("--print-check/--no-print-check", help="A4 one-page print test.")
    ] = True,
) -> None:
    """Render the brief, then build and number-check its one-page PDF."""
    from crn.report import brief
    from crn.report.render import render_all

    res = render_all(_docs_store(), only=("brief_template.html.j2",))  # type: ignore[arg-type]
    assert res.numcheck is not None
    if not res.ok:
        for v in res.numcheck.violations:
            console.print(f"[red]VIOLATION[/red] {v}", highlight=False)
        for e in res.numcheck.sentinel_errors:
            console.print(f"[red]SENTINEL[/red] {e}", highlight=False)
        raise typer.Exit(1)
    console.print("brief: brief/brief.html rendered; numcheck clean")
    if print_check:
        pdf = brief.build_release()
        pages = brief.count_pages(pdf)
        console.print(f"brief: {pdf.relative_to(paths.ROOT).as_posix()} ({pages} A4 page(s))")
        if pages != 1:
            import pdfplumber

            with pdfplumber.open(pdf) as document:
                for page in document.pages[1:]:
                    console.print(page.extract_text() or "[No text]", markup=False)
            raise typer.Exit(1)
        verify_numcheck(pdf)


@docs_app.command("committee-brief")
def docs_committee_brief() -> None:
    """Render the Brent increment committee brief, print it to one A4 page and number-check it."""
    from crn.report import brief
    from crn.report.render import render_all

    res = render_all(_docs_store(), only=("committee_brief.html.j2",))  # type: ignore[arg-type]
    assert res.numcheck is not None
    if not res.ok:
        for v in res.numcheck.violations:
            console.print(f"[red]VIOLATION[/red] {v}", highlight=False)
        for e in res.numcheck.sentinel_errors:
            console.print(f"[red]SENTINEL[/red] {e}", highlight=False)
        raise typer.Exit(1)
    pdf = brief.build_release(
        paths.BRIEF_DIR / "committee_brief.html", "committee_brief.html", "committee_brief"
    )
    pages = brief.count_pages(pdf)
    console.print(f"committee brief: {pdf.relative_to(paths.ROOT).as_posix()} ({pages} A4 page(s))")
    if pages != 1:
        raise typer.Exit(1)
    verify_numcheck(pdf)


def dashboard_screens() -> None:
    """Capture the offline dashboard's screenshots and signed-off print PDF."""
    subprocess.run(
        [sys.executable, str(paths.DASHBOARD_DIR / "scripts/screens.py")],
        cwd=paths.ROOT,
        check=True,
    )


@docs_app.command("deck")
def docs_deck() -> None:
    """Build the editable deck, presenter handout and their checked PDFs."""
    module = runpy.run_path(str(paths.SLIDES_DIR / "build_deck.py"))
    result = module["build"]()
    console.print(json.dumps(result, indent=2), highlight=False, markup=False)
    if not (result["slides"] == result["pdf_pages"] == result["thumbnails"]):
        raise typer.Exit(1)
    if result["overflow"] or result["number_violations"] or result["number_errors"]:
        raise typer.Exit(1)


def docs() -> None:
    """The `crn all` stage: errors, explain, figures, render + numcheck, brief print test."""
    docs_errors()
    docs_explain()
    docs_figures()
    docs_render()
    from crn.report import brief

    result = brief.print_test()
    console.print(result.message, highlight=False)
    if not result.ok and not result.skipped:
        raise typer.Exit(1)


@app.command()
def package() -> None:
    """Build the private evaluator package per config/package.yaml."""
    from crn.report.package import build

    try:
        archive, brief, count = build()
    except (ValueError, OSError) as exc:
        console.print(f"package: {exc}", highlight=False, markup=False)
        raise typer.Exit(1) from exc
    console.print(f"package: {archive.name} ({count} entries); standalone {brief.name}")


def package_stage() -> None:
    """A clean source clone can rebuild the product without local release records."""
    if not any(
        p.exists()
        for p in (paths.DECISION_LEDGER_MD, paths.RESEARCH_LEDGER_MD, paths.AI_ERROR_LOG_MD)
    ):
        console.print("package: local release ledgers absent; archive skipped")
        return
    package()


@app.command("verify-shipped")
def verify_shipped() -> None:
    """Reproduce the headline and check compiled-file hashes from the extracted ZIP."""
    runpy.run_path(str(paths.ROOT / "reproduce_headline.py"), run_name="__main__")


@facts_app.callback(invoke_without_command=True)
def facts_main(ctx: typer.Context) -> None:
    """Merge the staging facts into build/facts/facts.json (default action)."""
    if ctx.invoked_subcommand is None:
        facts_merge()


@facts_app.command("merge")
def facts_merge() -> None:
    """Combine build/facts/staging/*.json into facts.json; fail on conflicts."""
    from crn import facts as F

    if not any(paths.FACTS_STAGING_DIR.glob("P*.json")):
        console.print("facts: no staging files yet; nothing to merge")
        return
    merged = F.merge()
    console.print(f"facts.json: {len(merged)} facts from {paths.FACTS_STAGING_DIR}")


@facts_app.command("freeze")
def facts_freeze() -> None:
    """Write facts.lock.json (sha256, n_facts, created_at, config_hash, git_commit)."""
    from crn import facts as F

    lock = F.freeze()
    console.print_json(json.dumps(lock))


@facts_app.command("finalize")
def facts_finalize() -> None:
    """H3 only: merge, validate, score, choose the headline, render it, then freeze."""
    from crn.finalize import FinalizeError, finalize

    try:
        out = finalize()
    except FinalizeError as exc:
        console.print(f"[red]facts finalize failed[/red]: {exc}")
        raise typer.Exit(1) from exc
    head = out["headline"]
    console.print(
        f"headline: branch {head['branch_letter']} {head['branch']}, action "
        f"{head['action_key']}, gate {head['gate']}, key fact {head['key_fact_id']}"
    )
    for p in out["rendered"]:
        console.print(f"rendered {Path(p).relative_to(paths.ROOT).as_posix()}")
    console.print_json(json.dumps(out["lock"]))


# ---------------------------------------------------------------------------------
# verification
# ---------------------------------------------------------------------------------


@verify_app.command("numcheck")
def verify_numcheck(
    target: Annotated[
        Path | None, typer.Argument(help="Rendered check-mode file or directory.")
    ] = None,
    evidence: Annotated[
        Path | None,
        typer.Option("--evidence", help="Check-mode page text for a printed PDF."),
    ] = None,
    self_test: Annotated[
        bool, typer.Option("--self-test", help="Prove a planted bare number fails.")
    ] = False,
    facts_json: Annotated[
        Path | None,
        typer.Option("--facts", help="facts.json to validate sentinel IDs against."),
    ] = None,
) -> None:
    """Fail on any number outside a fact sentinel that the whitelist does not allow."""
    from crn.facts import FactStore
    from crn.report.committee_facts import with_committee_facts
    from crn.verify import numcheck

    ok, msg = numcheck.self_test()
    if not ok:
        console.print(f"[red]numcheck self-test FAILED[/red]: {msg}")
        raise typer.Exit(1)
    if self_test:
        console.print(f"numcheck self-test passed: {msg}")
        if target is None:
            return
    if target is None:
        console.print("give a file or directory to scan (or --self-test)")
        raise typer.Exit(2)
    if not target.exists():
        console.print(f"[red]{target} does not exist[/red]")
        raise typer.Exit(2)
    store = None
    fj = facts_json or (paths.FACTS_JSON if paths.FACTS_JSON.exists() else None)
    if fj is not None:
        store = with_committee_facts(FactStore.load(fj))
    if evidence is None and target.is_file() and target.suffix.lower() == ".pdf":
        companion = target.with_name(target.stem + ".numbers.txt")
        if companion.is_file():
            evidence = companion
    res = numcheck.scan_path(target, store=store, evidence=evidence)
    for v in res.violations:
        console.print(f"[red]VIOLATION[/red] {v}", markup=True, highlight=False)
    for e in res.sentinel_errors:
        console.print(f"[red]SENTINEL[/red] {e}", highlight=False)
    console.print(
        f"numcheck: {res.files_scanned} file(s), {res.facts_seen} fact(s), "
        f"{len(res.violations)} violation(s), {len(res.sentinel_errors)} sentinel error(s)"
    )
    if not res.ok:
        raise typer.Exit(1)


@verify_app.command("ledgers")
def verify_ledgers_cmd() -> None:
    """Check ledger IDs, D-entry fields, links, pass logs and PASS_INDEX."""
    from crn.verify.ledgers import SKIP_MESSAGE, verify_ledgers

    rep = verify_ledgers()
    if rep.skipped:
        console.print(SKIP_MESSAGE)
        return
    for e in rep.errors:
        console.print(f"[red]LEDGER[/red] {e}", highlight=False)
    counts = ", ".join(f"{k}={v}" for k, v in sorted(rep.counts.items()))
    console.print(f"ledgers: {counts}; {len(rep.errors)} error(s)")
    if not rep.ok:
        raise typer.Exit(1)


@verify_app.command("identity")
def verify_identity() -> None:
    """Brent-INR log identity r_brent_inr = r_brent_usd + r_usdinr to 1e-10 on every row."""
    import pandas as pd

    from crn.align.panel import IDENTITY_TOL, IdentityError, check_identity

    path = paths.FINAL_DIR / "dataset_daily.parquet"
    if not path.exists():
        console.print(
            f"[red]identity: {path.relative_to(paths.ROOT).as_posix()} missing; "
            "run `crn align`[/red]"
        )
        raise typer.Exit(1)
    df = pd.read_parquet(path)
    try:
        worst = check_identity(df)
    except IdentityError as e:
        console.print(f"[red]identity FAILED[/red]: {e}", highlight=False)
        raise typer.Exit(1) from e
    n = int(df["r_brent_inr"].notna().sum())
    console.print(f"identity: {n} rows, max |residual| {worst:.2e} <= {IDENTITY_TOL:g}")


@verify_app.command("code-hash")
def verify_code_hash(
    against_seal: Annotated[
        bool, typer.Option("--against-seal", help="Fail unless the hash equals holdout_seal.json.")
    ] = False,
) -> None:
    """SHA-256 over src/crn/stats/ and src/crn/decision/ (sorted paths, LF-normalised) [D-072]."""
    from crn.verify.codehash import check_against_seal, decision_code_sha256

    if not against_seal:
        console.print(decision_code_sha256())
        return
    ok, msg = check_against_seal()
    console.print(msg if ok else f"[red]{msg}[/red]", highlight=False)
    if not ok:
        raise typer.Exit(1)


@verify_app.command("parity")
def verify_parity(
    fixture: Annotated[
        bool, typer.Option("--fixture", help="Verify synthetic fixture facts.")
    ] = False,
    html: Annotated[Path | None, typer.Option(help="Dashboard HTML path.")] = None,
    out: Annotated[Path | None, typer.Option(help="QA report directory.")] = None,
) -> None:
    """Verify dashboard fact labels and JavaScript-vs-Python parity."""
    from crn.verify.parity import HTML, OUT
    from crn.verify.parity import verify_parity as scan

    result = scan(html or HTML, out or OUT, fixture=fixture)
    cases = result["parity_cases"]
    console.print(
        f"parity: {result['n_elements']} elements, {result['n_facts_shown']} facts; "
        f"{sum(case['ok'] for case in cases)}/{len(cases)} cases matched"
    )
    if not result["ok"]:
        console.print(f"parity: failed; see {out or OUT}/parity.json")
        raise typer.Exit(1)


def verify_core() -> None:
    """Gates that need no package or browser QA report: run inside `crn all` [D-127]."""
    verify_ledgers_cmd()
    verify_numcheck(target=None, self_test=True, facts_json=None)
    rendered = paths.BUILD_DIR / "rendered_check"
    if rendered.exists():
        verify_numcheck(target=rendered, self_test=False, facts_json=None)
    else:
        console.print("numcheck: no rendered check-mode output yet (implemented in P11)")
    verify_identity()
    verify_parity()


@verify_app.command("all")
def verify_all() -> None:
    """Run every verification gate, including the release checks [D-127]."""
    verify_core()
    from crn.verify.release import run_all as release_checks

    failed = 0
    for check in release_checks():
        mark = "[green]ok[/green]" if check.ok else "[red]FAIL[/red]"
        console.print(f"release: {check.name}: {mark}", highlight=False)
        for problem in check.problems[:20]:
            console.print(f"  {problem}", highlight=False, markup=False)
        failed += not check.ok
    if failed:
        console.print(f"[red]verify all: {failed} release check(s) failed[/red]")
        raise typer.Exit(1)
    console.print("verify all: every gate passed")


# ---------------------------------------------------------------------------------
# everything
# ---------------------------------------------------------------------------------

STAGES: list[tuple[str, Callable[[], None]]] = [
    ("data", data),
    ("align", align),
    ("analysis", analysis),
    ("decision", decision_all),
    ("ai", ai),
    ("facts", facts_merge),
    ("dashboard", dashboard),
    ("docs", docs),
    ("dashboard screenshots", dashboard_screens),
    ("deck", docs_deck),
    ("verify", verify_core),
    ("brief", docs_brief),
    ("package", package_stage),
]


@app.command("all")
def run_all() -> None:
    """Run every stage in order and record timings in build/logs/."""
    log = get_logger("crn.all")
    started = now_ist()
    timings: list[dict[str, object]] = []
    for name, fn in STAGES:
        console.rule(f"crn {name}")
        t0 = time.perf_counter()
        status = "ok"
        try:
            fn()
        except typer.Exit as e:
            status = "ok" if e.exit_code == 0 else f"failed (exit {e.exit_code})"
        except Exception as e:  # noqa: BLE001 - record and stop
            status = f"failed ({type(e).__name__}: {e})"
        secs = round(time.perf_counter() - t0, 3)
        timings.append({"stage": name, "seconds": secs, "status": status})
        log.info("stage %s: %s in %.3fs", name, status, secs)
        if status != "ok":
            break
    paths.LOGS_DIR.mkdir(parents=True, exist_ok=True)
    out = paths.LOGS_DIR / f"timings_{started.strftime('%Y%m%dT%H%M%S')}.json"
    out.write_text(
        json.dumps({"started_ist": started.isoformat(), "stages": timings}, indent=2) + "\n",
        encoding="utf-8",
    )
    table = Table(title="crn all")
    for col in ("stage", "seconds", "status"):
        table.add_column(col)
    for t in timings:
        table.add_row(str(t["stage"]), f"{t['seconds']:.3f}", str(t["status"]))
    console.print(table)
    console.print(f"timings written to {out.relative_to(paths.ROOT).as_posix()}")
    if any(t["status"] != "ok" for t in timings):
        raise typer.Exit(1)


if __name__ == "__main__":  # pragma: no cover
    app()
