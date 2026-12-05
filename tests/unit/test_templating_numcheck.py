from __future__ import annotations

from pathlib import Path

import jinja2
import pytest

from crn import facts as F
from crn import templating
from crn.verify import numcheck

FID = "q1.corr.daily.brent_usd__n50.pearson"


@pytest.fixture
def store() -> F.FactStore:
    fact = F.build_fact(
        FID, 0.123, unit="r", kind="correlation", method="m", source_table="t", pass_id="P05"
    )
    lvl = F.build_fact(
        "kpi.level.latest.n500_pri",
        22850.5,
        unit="pts",
        kind="level",
        method="m",
        source_table="t",
        pass_id="P09",
    )
    return F.FactStore({fact.id: fact, lvl.id: lvl})


# --- templating ----------------------------------------------------------------------------


def test_release_mode_plain(store: F.FactStore) -> None:
    out = templating.render_string('r = {{ f("' + FID + '") }}', store)
    assert out == "r = +0.12"


def test_check_mode_sentinels(store: F.FactStore) -> None:
    out = templating.render_string('r = {{ f("' + FID + '") }}', store, check_mode=True)
    assert out == f"r = ⟦F:{FID}⟧+0.12⟦/F⟧"


def test_fv_raw_value_for_logic(store: F.FactStore) -> None:
    src = '{% if fv("' + FID + '") > 0 %}positive{% else %}negative{% endif %}'
    assert templating.render_string(src, store, check_mode=True) == "positive"


def test_unknown_fact_raises(store: F.FactStore) -> None:
    with pytest.raises(F.FactNotFoundError):
        templating.render_string('{{ f("q9.x.daily.none") }}', store)


def test_undefined_variable_raises(store: F.FactStore) -> None:
    with pytest.raises(jinja2.UndefinedError):
        templating.render_string("{{ nothing }}", store)


def test_render_file(tmp_path: Path, store: F.FactStore) -> None:
    tpl = tmp_path / "brief.md.j2"
    tpl.write_text('Nifty 500 level {{ f("kpi.level.latest.n500_pri") }}\n', encoding="utf-8")
    out = templating.render_file(tpl, tmp_path / "out" / "brief.md", store, check_mode=True)
    text = out.read_text(encoding="utf-8")
    assert "⟦F:kpi.level.latest.n500_pri⟧22,850.50⟦/F⟧" in text
    assert numcheck.scan_path(out, store=store).ok


# --- numcheck ------------------------------------------------------------------------------


def test_self_test_passes() -> None:
    ok, msg = numcheck.self_test()
    assert ok, msg


def test_planted_bare_number_fails() -> None:
    res = numcheck.scan_text("The beta is 0.42 since 2016-04-01.\n")
    assert not res.ok
    assert [v.token for v in res.violations] == ["0.42"]
    assert res.violations[0].line == 1


def test_number_inside_sentinel_passes(store: F.FactStore) -> None:
    rendered = templating.render_string('beta {{ f("' + FID + '") }}', store, check_mode=True)
    assert numcheck.scan_text(rendered, store=store).ok


@pytest.mark.parametrize(
    "text",
    [
        "Data run from 2016-04-01 to 2026-12-01.",
        "Every year from 2015 to 2027 is allowed.",
        "We use 60-day and 180-day windows and 5-session outcomes, 20d lags.",
        "The spike sits at lag +1 and lag -1; k=1 and k = -3 are lag indices.",
        "## 3.2 Lead-lag",
        "1. First step",
        "See §4.2 and [D-014] / [R-007] and CR-P05-01.",
        "Nifty 50 and NIFTY 500 TRI, N50 vs N500.",
        "FY17 to FY26 are financial years; Q5 answers H2.",
        "Source: https://fred.stlouisfed.org/series/DCOILBRENTEU?id=123",
    ],
)
def test_whitelisted_passes(text: str) -> None:
    res = numcheck.scan_text(text + "\n")
    assert res.ok, [str(v) for v in res.violations]


@pytest.mark.parametrize(
    ("text", "token"),
    [
        ("Correlation was 0.35 in 2022.", "0.35"),
        ("Brent hit $138.21 in April.", "138.21"),
        ("A 2014 crash.", "2014"),
        ("A 2028 forecast.", "2028"),
        ("USD 5m limit.", "5"),
        ("n = 10 years.", "10"),
        ("Section 20231 ref.", "20231"),
        ("Fell -23.2% that month.", "-23.2%"),
    ],
)
def test_bare_numbers_fail(text: str, token: str) -> None:
    res = numcheck.scan_text(text)
    assert token in [v.token for v in res.violations]


def test_code_blocks_skipped_only_in_methodology() -> None:
    text = "Intro.\n```python\nx = 0.5 * 12\n```\n"
    assert numcheck.scan_text(text, filename="docs/methodology.md").ok
    assert not numcheck.scan_text(text, filename="brief/brief.md").ok


def test_html_tags_ignored() -> None:
    html = '<div style="width: 100px" data-n="7">Text with ⟦F:a.b.c.d⟧+0.10⟦/F⟧</div>'
    assert numcheck.scan_text(html, filename="x.html").ok


def test_unknown_sentinel_id_flagged(store: F.FactStore) -> None:
    res = numcheck.scan_text("⟦F:q9.nope.daily.x⟧+0.10⟦/F⟧", store=store)
    assert not res.ok and "unknown fact id" in res.sentinel_errors[0]


def test_tampered_sentinel_text_flagged(store: F.FactStore) -> None:
    res = numcheck.scan_text(f"⟦F:{FID}⟧+0.99⟦/F⟧", store=store)
    assert not res.ok and "registry says" in res.sentinel_errors[0]


def test_unbalanced_sentinel_flagged() -> None:
    res = numcheck.scan_text("⟦F:a.b.c.d⟧ missing close")
    assert res.sentinel_errors


def test_scan_directory(tmp_path: Path) -> None:
    (tmp_path / "a.md").write_text("clean text from 2016-04-01\n", encoding="utf-8")
    (tmp_path / "b.md").write_text("bad 0.77\n", encoding="utf-8")
    (tmp_path / "c.png").write_bytes(b"\x89PNG 123")
    res = numcheck.scan_path(tmp_path)
    assert res.files_scanned == 2
    assert [v.token for v in res.violations] == ["0.77"]


def test_numcheck_accepts_only_correct_rounded_beta() -> None:
    beta = F.build_fact(
        "q5.beta.daily.n500_tri.usdinr_two_factor",
        -1.14,
        unit="beta",
        kind="beta",
        method="m",
        source_table="t",
        pass_id="P05",
    )
    store = F.FactStore({beta.id: beta})
    clean = f"About ⟦F:{beta.id}#round1⟧-1.1⟦/F⟧"
    assert numcheck.scan_text(clean, store=store).ok
    assert not numcheck.scan_text(clean.replace("-1.1", "-1.2"), store=store).ok
