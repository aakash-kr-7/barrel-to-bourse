"""Communication layer: fact-part sentinels, commentary gates, generated docs [D-113..D-119].

Synthetic-registry tests run everywhere. Tests marked ``needs_registry`` read the real
frozen registry and the tracked documents (read-only) and skip on a fresh clone.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

from crn import facts as F
from crn import paths, templating
from crn.ai import commentary as C
from crn.report import errors_table, explain, render
from crn.verify import numcheck

HEAD = C.HEADLINE
CORR = "q1.corr.daily.usdinr__n500_tri.pearson"

needs_registry = pytest.mark.skipif(
    not paths.FACTS_JSON.exists(), reason="frozen fact registry not built on this machine"
)


@pytest.fixture
def store() -> F.FactStore:
    head = F.build_fact(
        HEAD,
        -1.14,
        unit="pct per pct",
        kind="beta",
        method="ols/hac_nw8",
        source_table="t",
        pass_id="P05",
        ci_low=-1.44,
        ci_high=-0.84,
        n=2524,
    )
    corr = F.build_fact(
        CORR,
        -0.33,
        unit="r",
        kind="correlation",
        method="pearson/fisher_z",
        source_table="t",
        pass_id="P05",
        ci_low=-0.36,
        ci_high=-0.29,
        n=2524,
    )
    return F.FactStore({head.id: head, corr.id: corr})


# --- fact-part sentinels (D-114) -------------------------------------------------------------


def test_ci_and_n_render_with_part_sentinels(store: F.FactStore) -> None:
    src = f'{{{{ f("{HEAD}") }}}} ({{{{ ci("{HEAD}") }}}}; n {{{{ nobs("{HEAD}") }}}})'
    plain = templating.render_string(src, store)
    assert plain == "-1.14 (95% CI -1.44 to -0.84; n 2,524)"
    custom = templating.render_string(f'{{{{ ci("{HEAD}", "likely range") }}}}', store)
    assert custom == "likely range -1.44 to -0.84"
    bare = templating.render_string(f'{{{{ ci("{HEAD}", "") }}}}', store)
    assert bare == "-1.44 to -0.84"
    checked = templating.render_string(src, store, check_mode=True)
    assert f"⟦F:{HEAD}#ci_low⟧-1.44⟦/F⟧" in checked
    res = numcheck.scan_text(checked, store=store)
    assert res.ok, (res.violations, res.sentinel_errors)


def test_wrong_part_value_is_a_sentinel_error(store: F.FactStore) -> None:
    text = f"95% CI ⟦F:{HEAD}#ci_low⟧-1.50⟦/F⟧ to ⟦F:{HEAD}#ci_high⟧-0.84⟦/F⟧\n"
    res = numcheck.scan_text(text, store=store)
    assert not res.ok and res.sentinel_errors


def test_unknown_part_is_a_sentinel_error(store: F.FactStore) -> None:
    res = numcheck.scan_text(f"⟦F:{HEAD}#median⟧-1.14⟦/F⟧\n", store=store)
    assert res.sentinel_errors


def test_hidden_html_is_not_scanned() -> None:
    html = (
        "<html><head><style>@page { margin: 13mm }</style>"
        "<script>const x = 42;</script></head><body><!-- v 7 -->ok</body></html>\n"
    )
    assert numcheck.scan_text(html, filename="brief.html").ok
    assert not numcheck.scan_text("<p>margin 13mm</p>\n", filename="brief.html").ok


# --- commentary gates (D-116) ----------------------------------------------------------------


def _status() -> dict[str, object]:
    return {"rule": C.rule_for("NO-ACTION", False)}


def _response(takeaways: list[str], recommendation: str) -> str:
    items: list[dict[str, object]] = []
    for t in takeaways:
        ids = sorted({k for kind, k in C.TOKEN_RE.findall(t) if kind != "name"})
        items.append({"takeaway": t, "fact_ids": ids})
    items.append({"recommendation": recommendation})
    return json.dumps(items)


GOOD_TAKEAWAYS = [
    f"It is the rupee, not crude: crude's association changes sign with the type of shock. "
    f'The {{{{ name("n500") }}}} moved {{{{ f("{HEAD}") }}}}% per one per cent of rupee weakening '
    f'({{{{ ci("{HEAD}") }}}}), a descriptive association.',
    f'The daily rupee correlation was {{{{ f("{CORR}") }}}}.',
    f'Its interval was {{{{ ci("{CORR}") }}}}.',
    "The decision tests on unseen data did not pass their gates.",
]
GOOD_REC = "No action; monitor rupee-led stress."


def _check(
    takeaways: list[str], rec: str, store: F.FactStore, ids: set[str] | None = None
) -> list[str]:
    draft = C.parse(_response(takeaways, rec))
    return C.check(draft, store, ids or {HEAD, CORR}, _status())


def test_clean_draft_passes_all_gates(store: F.FactStore) -> None:
    assert _check(GOOD_TAKEAWAYS, GOOD_REC, store) == []


def test_gate_a_digit_outside_token(store: F.FactStore) -> None:
    bad = [*GOOD_TAKEAWAYS[:3], "Losses rose by 2 points."]
    assert any(e.startswith("(a)") for e in _check(bad, GOOD_REC, store))


def test_gate_b_unknown_token(store: F.FactStore) -> None:
    bad = [*GOOD_TAKEAWAYS[:3], 'A made-up figure {{ f("q9.fake.daily.none") }}.']
    assert any(e.startswith("(b)") for e in _check(bad, GOOD_REC, store))


def test_gate_c_action_stronger_than_gates(store: F.FactStore) -> None:
    errs = _check(GOOD_TAKEAWAYS, "Hedge the portfolio with Nifty futures now.", store)
    assert any(e.startswith("(c)") for e in errs)


def test_gate_d_causal_wording(store: F.FactStore) -> None:
    bad = [*GOOD_TAKEAWAYS[:3], "The rupee drives Indian equities."]
    assert any(e.startswith("(d)") for e in _check(bad, GOOD_REC, store))


def test_gate_d_headline_needs_interval_and_descriptive(store: F.FactStore) -> None:
    bad = [f'The Nifty 500 moved {{{{ f("{HEAD}") }}}}% per one per cent.', *GOOD_TAKEAWAYS[1:]]
    assert any("descriptive" in e for e in _check(bad, GOOD_REC, store))


def test_gate_d_not_crude_needs_sign_clause(store: F.FactStore) -> None:
    bad = ["It is the rupee, not crude.", *GOOD_TAKEAWAYS[1:]]
    assert any("not crude" in e for e in _check(bad, GOOD_REC, store))


def test_gate_e_render_failure(store: F.FactStore) -> None:
    ghost = "q9.ghost.daily.none"
    bad = [*GOOD_TAKEAWAYS[:3], f'A catalogued but unregistered fact {{{{ f("{ghost}") }}}}.']
    errs = _check(bad, GOOD_REC, store, ids={HEAD, CORR, ghost})
    assert any(e.startswith("(e)") for e in errs)


def test_retry_accepts_third_attempt_then_stops(store: F.FactStore) -> None:
    bad = _response([*GOOD_TAKEAWAYS[:3], "Up 2 points."], GOOD_REC)
    good = _response(GOOD_TAKEAWAYS, GOOD_REC)
    out = C.evaluate([bad, bad, good], store, {HEAD, CORR}, _status())
    assert out.accepted_attempt == 2 and out.retries == 2
    late = C.evaluate([bad, bad, bad, good], store, {HEAD, CORR}, _status())
    assert late.accepted_attempt is None and len(late.errors) == C.MAX_RETRIES + 1


def test_malformed_response_is_a_format_error(store: F.FactStore) -> None:
    out = C.evaluate(["not json"], store, {HEAD, CORR}, _status())
    assert out.accepted_attempt is None and out.errors[0][0].startswith("format")


# --- error-catch table (D-119) ---------------------------------------------------------------

LOG = """# AI error log

### AIERR-001: First
- **Pass:** P05
- **Which model made the error:** Model A in P05
- **Which model or test caught it:** a test in P09
- **What the error was:** wrong | sign
- **How it was detected:** unit test
- **Impact if uncaught:** wrong headline
- **Fix (commit):** fixed

### AIERR-002: Second
- **Pass:** P06
- **Which model made the error:** Model B
- **Which model or test caught it:** review
- **What the error was:** typo
- **How it was detected:** reading
- **Impact if uncaught:** none
- **Fix (commit):** fixed
"""


def test_error_table_maps_stages_and_escapes(tmp_path: Path) -> None:
    log = tmp_path / "log.md"
    log.write_text(LOG, encoding="utf-8")
    sel = tmp_path / "sel.yaml"
    sel.write_text("selected:\n  - id: AIERR-001\n    why: x\n", encoding="utf-8")
    text, n = errors_table.build(log, sel)
    assert n == 2
    row = next(line for line in text.splitlines() if line.startswith("| AIERR-001"))
    assert "analytics stage" in row and "replication stage" in row and "P05" not in row
    assert "wrong \\| sign" in row
    sel.write_text("selected:\n  - id: AIERR-009\n    why: x\n", encoding="utf-8")
    with pytest.raises(ValueError):
        errors_table.build(log, sel)


# --- rendering (D-113) -----------------------------------------------------------------------


def test_render_all_writes_release_and_check_copies(tmp_path: Path, store: F.FactStore) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "headline.md").write_text(
        f'Slope {{{{ f("{HEAD}") }}}} ({{{{ ci("{HEAD}") }}}}).\n', encoding="utf-8"
    )
    res = render.render_all(store, root=tmp_path, only=("headline.md",))
    assert res.ok
    out = (tmp_path / "docs" / "rendered" / "headline.md").read_text(encoding="utf-8")
    assert out.startswith("<!-- Generated") and "-1.14 (95% CI -1.44 to -0.84)" in out
    assert "⟦F:" in (tmp_path / "build" / "rendered_check" / "headline.md").read_text("utf-8")


def test_render_all_fails_on_bare_number(tmp_path: Path, store: F.FactStore) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "headline.md").write_text("Slope -1.14.\n", encoding="utf-8")
    assert not render.render_all(store, root=tmp_path, only=("headline.md",)).ok


# --- explain sheet (D-113) -------------------------------------------------------------------


def test_interval_text_never_has_digits(store: F.FactStore) -> None:
    for fid in (HEAD, CORR):
        assert not re.search(r"\d", explain.interval_text(store.fact(fid)).replace("D-053", ""))


def test_card_value_line_uses_tokens(store: F.FactStore) -> None:
    line = explain._value_line(store.fact(HEAD))
    assert f'f("{HEAD}")' in line and f'ci("{HEAD}")' in line and f'nobs("{HEAD}")' in line


# --- tracked documents against the real registry ---------------------------------------------


@needs_registry
def test_glossary_ids_are_registered() -> None:
    st = F.FactStore.load()
    gl = explain.load_glossary()
    missing = [fid for fid in gl if fid not in st]
    assert not missing, missing
    assert sum(1 for g in gl.values() if g.get("polish")) >= 25


@needs_registry
def test_shock_gate_cards_have_readable_number_safe_labels() -> None:
    facts = F.FactStore.load()
    keys = [
        "decision.holdout.shock_rd_excl_largest.n500.primary",
        "decision.holdout.shock_rd_loyo.n500.y2024",
        "decision.holdout.shock_rd_q90.n500.primary",
        "decision.holdout.shock_rd_q975.n500.primary",
    ]
    for card in explain.cards(facts, keys, {}):
        assert "risk difference" in card.label.lower()
        assert numcheck.scan_text(card.label).ok


@needs_registry
def test_slide_spec_tokens_render_and_figures_exist() -> None:
    st = F.FactStore.load()
    src = paths.ROOT / "slides" / "SLIDE_SPEC.md"
    env = templating.make_env(st, check_mode=True, template_dirs=[src.parent])
    text = env.get_template(src.name).render()
    assert numcheck.SENTINEL_RE.search(text)
    main = re.findall(r"^### (\d+)\. ", text, re.M)
    assert 9 <= len(main) <= 11
    seconds = [int(s) for s in re.findall(r"\*\*Seconds:\*\* (\d+)", text)]
    assert len(seconds) == len(main) and sum(seconds) <= 600
    static_dir = paths.ROOT / "build" / "figures" / "static"
    if not static_dir.exists():
        pytest.skip("static figures not rendered: run `crn docs figures`")
    for name in set(re.findall(r"build/figures/static/([a-z_0-9]+\.png)", text)):
        assert (static_dir / name).exists(), name


@needs_registry
def test_qa_bank_shape() -> None:
    text = (paths.ROOT / "docs" / "rendered" / "qa_bank.md").read_text(encoding="utf-8")
    items = re.findall(r"### \d+\. .*?\n\n\*\*Answer\.\*\* (.*?)\n\n\*\*Trap\.\*\* ", text, re.S)
    assert len(items) >= 40
    long = [len(a.split()) for a in items if len(a.split()) > 60]
    assert not long, long
    for group in ("## Data", "## Methods", "## Insight", "## AI", "## Product"):
        assert group in text


@needs_registry
def test_brief_prints_on_one_page() -> None:
    from crn.report import brief

    result = brief.print_test()
    if result.skipped:
        pytest.skip(result.message)
    assert result.ok, result.message


def test_error_table_neutralizes_historical_tool_and_stage_labels() -> None:
    """Historical ledger entries stay untouched while reader labels are neutral."""
    assert errors_table._clean("Claude Opus 5.5 and GPT 6.2 Sol in P08") == (
        "Claude and ChatGPT in event-intelligence stage"
    )
    assert errors_table._clean("GPT Astra and Codex in P23") == (
        "ChatGPT and ChatGPT in later review stage"
    )
