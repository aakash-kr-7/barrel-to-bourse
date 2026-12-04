from dataclasses import replace

import pandas as pd
import pytest
from typer.testing import CliRunner

from crn.cli import app


def test_analysis_exposes_questions():
    cmd = CliRunner().invoke(app, ["analysis", "--help"])
    assert cmd.exit_code == 0, cmd.output
    for question in (
        "q1",
        "q2",
        "q3",
        "q4",
        "q5",
        "regimes",
        "controls",
        "robustness",
        "scorecard",
    ):
        assert question in cmd.output


def test_staging_replaces_only_the_updated_question(tmp_path):
    from crn.analysis.common import Analysis
    from crn.config import load_config
    from crn.facts import merge

    cfg = load_config()
    ctx = Analysis(cfg, results_dir=tmp_path / "results", staging_dir=tmp_path / "staging")
    ctx.begin("q1")
    ctx.fact("q1.test.daily.x.base", 1, source="q1/result.parquet", notes="D-001")
    ctx.commit_facts()
    ctx.begin("q2")
    ctx.fact("q2.test.daily.x.base", 2, source="q2/result.parquet", notes="D-001")
    ctx.commit_facts()
    ctx.begin("q1")
    ctx.fact("q1.test.daily.y.base", 3, source="q1/result.parquet", notes="D-001")
    ctx.commit_facts()
    out = merge(ctx.staging_dir, tmp_path / "facts.json")
    assert set(out) == {"q1.test.daily.y.base", "q2.test.daily.x.base"}


def test_paired_r2_gap_on_hand_case():
    from crn.analysis.robustness import r2_gap

    d = pd.DataFrame(
        {"r_brent_usd": [1, -1, 1, -1], "r_usdinr": [-2, -2, 2, 2], "r_n500_tri": [1, 1, -1, -1]}
    )
    assert r2_gap(d) == pytest.approx(1)


def test_scorecard_never_labels_a_missing_descriptive_fact_pending_for_decision(tmp_path):
    from crn.analysis import scorecard
    from crn.analysis.common import Analysis
    from crn.config import load_config
    from crn.facts import merge

    cfg = load_config()
    ctx = Analysis(
        replace(cfg, bootstrap=replace(cfg.bootstrap, reps=12)),
        results_dir=tmp_path / "results",
        staging_dir=tmp_path / "staging",
        facts_path=tmp_path / "facts.json",
    )
    ctx.staging_dir.mkdir()
    merge(ctx.staging_dir, ctx.facts_path)
    table = scorecard.build(ctx)
    assert table["id"].tolist() == ["H1", "H2", "H3", "H4", "H5", "H6"]
    assert table["status"].tolist() == ["inconclusive"] * 6
    assert table.loc[0, "missing_fact_ids"] == ["h1.r2_diff.daily.n500_tri.fx_minus_oil"]


def test_dashboard_returns_keep_daily_shock_labels_local():
    from crn.export.dashboard_data import daily_payload

    dates = pd.DatetimeIndex(["2016-04-01", "2016-04-04"])
    returns = pd.DataFrame(
        {
            f"r_{name}": [0.1, -0.1]
            for name in (
                "brent_usd",
                "brent_inr",
                "usdinr",
                "n50_tri",
                "n500_tri",
                "n50_overnight",
                "n50_intraday",
                "n500_overnight",
                "n500_intraday",
            )
        },
        index=dates,
    )
    returns["n50_open_valid"] = [True, False]
    returns["n500_open_valid"] = [True, True]
    flags = pd.DataFrame(
        {"oil_trend": [1, -1], "fx_trend": [-1, 1], "vol": [1, 0], "shock_type": [-1, 1]},
        index=dates,
    )
    exported = daily_payload(returns, flags)
    assert exported["columns"]["regime_shock_type"] == [None, None]
    assert exported["columns"]["regime_fx_trend"] == [-1, 1]
    assert exported["columns"]["r_n50_intraday"] == [0.1, None]
    assert "unavailable" in exported["_meta"]["notes"]


def test_replay_places_next_native_open_before_fbil_fix():
    from crn.export.dashboard_decision import _replay_clocks

    rows = [{"date": "2026-11-20"}, {"date": "2026-11-23"}, {"date": "2026-11-24"}]
    trigger = {"fact_id": "decision.holdout.replay_magnitude.primary.episode"}
    clocks = _replay_clocks(rows, "2026-11-20", 1, trigger)
    assert [clock["clock"] for clock in clocks] == [
        "brent_close",
        "nse_open",
        "fbil_fix",
        "session",
    ]
    assert clocks[1]["ts_ist"] == "2026-11-23 · 09:15 IST"
    assert clocks[0]["value"] == trigger
    assert clocks[1]["value"]["value"] is None


def test_narrative_markdown_preserves_fact_sentinels():
    from crn.export.dashboard_narrative import blocks

    sentinel = "⟦F:q1.corr.daily.test.pearson⟧+0.20⟦/F⟧"
    assert blocks(f"## Heading\n\n**{sentinel}**\n\n- A\n- B") == [
        {"type": "h", "level": 2, "text": "Heading"},
        {"type": "p", "text": sentinel},
        {"type": "ul", "items": ["A", "B"]},
    ]
