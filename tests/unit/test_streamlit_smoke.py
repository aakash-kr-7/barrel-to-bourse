"""AppTest checks of the shared-filter workbench and its tab entry points."""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from crn import paths
from crn.interactive.ui import operations

APP = str(paths.ROOT / "app.py")
REPORT = "Combined Dashboard & Detailed Analysis"
HEADINGS = [
    "Committee answer & key metrics",
    "Rolling stability, regimes & verified events",
    "Lead–lag, three clocks & factor models",
    "Hedge, shock study & decisions",
    "Data, provenance & refresh",
]


@pytest.fixture
def workbench() -> AppTest:
    if not any((paths.FINAL_DIR / f"dataset_daily.{ext}").is_file() for ext in ("parquet", "csv")):
        pytest.skip("Compiled market data is unavailable")
    return AppTest.from_file(APP, default_timeout=60).run()


def _html(app: AppTest, text: str) -> bool:
    return any(text in element.proto.body for element in app.get("html"))


def _tab(app: AppTest, label: str) -> None:
    app.session_state["workbench_tab"] = label
    app.run()
    assert not app.exception
    assert next(tab for tab in app.get("tab") if tab.label == label).children


def _assert_report(app: AppTest) -> None:
    assert not app.exception
    assert [header.value for header in app.main.header] == HEADINGS
    assert _html(app, 'href="#data-provenance"')
    chart_ids = [element.proto.id for element in app.get("plotly_chart")]
    assert chart_ids and len(chart_ids) == len(set(chart_ids))


def test_landing_updates_with_frequency_dates_and_reset(workbench: AppTest) -> None:
    app = workbench
    assert not app.exception
    assert app.title[0].value == "Investment Committee Workbench"
    assert _html(app, "USD/INR is INR per 1 USD")
    assert _html(app, "Mixed")
    assert any(metric.label == "Brent USD sensitivity" for metric in app.metric)
    _assert_report(app)
    assert len(app.get("plotly_chart")) >= 7
    assert [tab.label for tab in app.get("tab")] == [REPORT, "AI Analyst"]
    for title in ("Nifty 500 vs Nifty 50 return spread", "Shock study", "Downside model"):
        assert any(heading.value == title for heading in app.subheader)
    assert not app.multiselect
    app.selectbox(key="frequency").select("monthly").run()
    assert not app.exception
    _assert_report(app)
    assert _html(app, "Monthly") and _html(app, "95% likely range")
    app.selectbox(key="date_preset").select("Post-2023 (2024–2026)").run()
    assert _html(app, "Out-of-sample")
    prior_answer = next(
        item.proto.body
        for item in app.get("html")
        if "ic-estimate" in item.proto.body and "<section" in item.proto.body
    )
    app.date_input(key="date_range").set_value((date(2024, 1, 1), date(2025, 12, 31))).run()
    assert app.selectbox(key="date_preset").value == "Custom"
    assert _html(app, "31 Dec 2025")
    assert not any(item.proto.body == prior_answer for item in app.get("html"))
    app.selectbox(key="equity").select("n50_pri")
    app.selectbox(key="crude").select("Side-by-side")
    app.checkbox(key="control").check().run()
    assert not app.exception
    _assert_report(app)
    assert _html(app, "Nifty 50 PRI") and _html(app, "Broad USD")
    assert any(metric.label == "Brent INR sensitivity" for metric in app.metric)
    next(button for button in app.button if button.label == "Reset to default").click().run()
    assert not app.exception
    assert app.selectbox(key="frequency").value == "daily"
    assert app.selectbox(key="date_preset").value == "Full sample"
    assert not app.checkbox(key="control").value


def test_combined_scenario_and_guided_starters(workbench: AppTest) -> None:
    app = workbench
    app.date_input(key="date_range").set_value((date(2024, 1, 1), date(2024, 10, 31)))
    app.slider(key="window").set_value(40).run()
    _assert_report(app)
    assert len(app.get("plotly_chart")) >= 7
    app.number_input(key="scenario_fx").set_value(4.0).run()
    _assert_report(app)
    assert any("Alert triggered" in item.value for item in app.markdown)
    _tab(app, "AI Analyst")
    assert not app.main.header
    app.selectbox(key="analyst_provider").select("guided").run()
    for starter in range(4):
        app.button(key=f"analyst_starter_{starter}").click().run()
        assert not app.exception
        assert len(app.chat_message) == 2 * (starter + 1)
        assert any("Audit trace" in expander.label for expander in app.expander)
    _tab(app, REPORT)
    _assert_report(app)


def test_refresh_is_explicit_and_shows_publisher_fingerprint(
    workbench: AppTest, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    file = tmp_path / "EIA_fixture.xls"
    file.write_bytes(b"fixture")
    calls = []

    def fake_fetch(*, include_vix: bool) -> list[Path]:
        calls.append(include_vix)
        return [file]

    monkeypatch.setattr(operations, "fetch_public", fake_fetch)
    app = workbench
    _assert_report(app)
    assert not calls
    assert app.get("file_uploader")
    app.session_state["aligned_data"] = True
    app.run()
    assert not app.exception
    assert app.multiselect
    app.button(key="fetch_public").click().run()
    assert not app.exception
    assert calls == [False]
    assert app.success
    assert any(
        "SHA-256" in item.value.columns and file.name in item.value.get("File", []).tolist()
        for item in app.dataframe
        if "File" in item.value.columns
    )
