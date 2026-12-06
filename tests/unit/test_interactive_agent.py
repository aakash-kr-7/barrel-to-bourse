"""Provider protocol, evidence guard, guided questions and chat smoke checks."""

from __future__ import annotations

import json
import re
from copy import deepcopy
from types import SimpleNamespace
from typing import Any
from unittest.mock import Mock

import pytest
from google.genai import types as gt
from openai.types.chat import ChatCompletion
from streamlit.testing.v1 import AppTest

from crn import paths
from crn.interactive import agent
from crn.interactive.agent import (
    SYSTEM_PROMPT,
    GeminiBackend,
    OpenAIBackend,
    ProviderSettings,
    Reply,
    ToolCall,
    load_settings,
    run_analyst,
)
from crn.interactive.data_access import load_daily_panel
from crn.interactive.guided import AnalystContext
from crn.interactive.ui.chat import STARTERS
from crn.stats.corr import corr_ci

CONTEXT = AnalystContext("2015-01-02", "2026-11-27")
GUIDED = ProviderSettings("guided")
OPENAI = ProviderSettings("openai", "test-model", "test-placeholder")


@pytest.fixture
def panel() -> Any:
    if not any((paths.FINAL_DIR / f"dataset_daily.{ext}").is_file() for ext in ("parquet", "csv")):
        pytest.skip("Compiled data unavailable")
    return load_daily_panel()


def test_provider_selection_prefers_configured_openai_then_gemini() -> None:
    environment = {
        "OPENAI_API_KEY": "demo",
        "GEMINI_API_KEY": "stub",
        "GEMINI_MODEL": "gemini-test",
    }
    assert load_settings(environ={}).provider == "guided"
    assert load_settings(environ=environment).provider == "openai"
    assert load_settings("gemini", environment).model == "gemini-test"
    assert load_settings("guided", environment).provider == "guided"
    assert load_settings("openai", {"GEMINI_API_KEY": "stub"}).provider == "guided"
    deepseek = load_settings(environ={"DEEPSEEK_API_KEY": "test-placeholder"})
    assert deepseek.provider == "openai" and deepseek.base_url == "https://api.deepseek.com"
    compatible = load_settings(
        environ={
            "OPENAI_API_KEY": "demo",
            "OPENAI_BASE_URL": "https://example.org/api",
            "OPENAI_MODEL": "test",
        }
    )
    assert compatible.model == "test" and compatible.base_url == "https://example.org/api"
    assert "test-placeholder" not in repr(deepseek)


def _record_tool(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, object]]:
    calls: list[tuple[str, object]] = []

    def dispatch(name: str, args: object, **kwargs: Any) -> dict:
        calls.append((name, args))
        if isinstance(args, str):
            args = json.loads(args)
        if isinstance(args, dict) and args.get("start_date") == "bad-date":
            return {"status": "error", "summary": "start_date must be an ISO date.", "stats": {}}
        return {
            "status": "ok",
            "summary": "Research result",
            "stats": {"n": 60},
            "metadata": {"observed_start_date": "2022-03-01", "observed_end_date": "2022-03-31"},
            "data": [
                {"date": "2022-03-31", "rho": -0.21, "ci_lo": -0.44, "ci_hi": 0.05, "n": 60}
                for _ in range(29)
            ],
        }

    monkeypatch.setattr(agent, "execute_tool", dispatch)
    return calls


def _completion(message: dict) -> ChatCompletion:
    return ChatCompletion.model_validate(
        {
            "id": "test",
            "object": "chat.completion",
            "created": 1,
            "model": "test-model",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", **message},
                    "finish_reason": "tool_calls" if message.get("tool_calls") else "stop",
                }
            ],
        }
    )


def _openai_call(id_: str, name: str, **arguments: object) -> dict:
    return {
        "id": id_,
        "type": "function",
        "function": {
            "name": name,
            "arguments": json.dumps(arguments),
        },
    }


def test_openai_compatible_multi_tool_loop_and_argument_recovery(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    calls = _record_tool(monkeypatch)
    rounds = iter(
        [
            _completion(
                {
                    "tool_calls": [
                        _openai_call("bad", "run_correlation", start_date="bad-date"),
                        _openai_call("other", "get_data", columns=["date"]),
                    ]
                }
            ),
            _completion(
                {
                    "tool_calls": [
                        _openai_call(
                            "corrected", "run_rolling_correlation", start_date="2022-03-01"
                        )
                    ]
                }
            ),
            _completion({"content": "r = -0.21 (95% CI -0.44 to +0.05; n = 60) [E3]."}),
        ]
    )
    requests = []

    def create(**kwargs: Any) -> ChatCompletion:
        requests.append(deepcopy(kwargs))
        return next(rounds)

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    progress: list[str] = []
    result = run_analyst(
        "March rolling correlation",
        CONTEXT,
        settings=OPENAI,
        on_tool=progress.append,
        backend=OpenAIBackend(client, "test-model", [("user", "Question")]),
    )
    assert (
        [name for name, _ in calls]
        == progress
        == [
            "run_correlation",
            "get_data",
            "run_rolling_correlation",
        ]
    )
    assert result.text == "r = -0.21 (95% CI -0.44 to +0.05; n = 60) [E3]."
    assert len(result.trace) == 3 and result.trace[0].summary_result["status"] == "error"
    assert result.trace[2].arguments == {"start_date": "2022-03-01"}
    assert result.trace[2].n == 60
    summary = result.trace[2].summary_result
    assert summary["metadata"]["observed_end_date"] == "2022-03-31"
    assert len(summary["data"]) == 16 and len(result.trace[2].chart_payload["data"]) == 29
    assert requests[0]["messages"][0]["content"] == SYSTEM_PROMPT
    assert requests[0]["tools"] == agent.OPENAI_TOOLS
    sent = [message for message in requests[2]["messages"] if message["role"] == "tool"]
    assert [message["tool_call_id"] for message in sent] == ["bad", "other", "corrected"]
    assert json.loads(sent[0]["content"])["status"] == "error"


def test_gemini_replays_thought_signature_and_function_response(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _record_tool(monkeypatch)
    model = gt.Content(
        role="model",
        parts=[
            gt.Part(
                thought_signature=b"opaque",
                function_call=gt.FunctionCall(name="run_lead_lag", args={"max_lag": 20}, id="g-1"),
            )
        ],
    )
    client = SimpleNamespace(
        models=SimpleNamespace(
            generate_content=Mock(
                side_effect=[
                    gt.GenerateContentResponse(candidates=[gt.Candidate(content=model)]),
                    gt.GenerateContentResponse(
                        candidates=[
                            gt.Candidate(
                                content=gt.Content(
                                    role="model",
                                    parts=[
                                        gt.Part(
                                            text="The sample contains 60 paired observations [E1]."
                                        )
                                    ],
                                )
                            )
                        ]
                    ),
                ]
            )
        )
    )
    result = run_analyst(
        "What is the lag evidence?",
        CONTEXT,
        settings=ProviderSettings("gemini", "test"),
        backend=GeminiBackend(client, "test", [("user", "Question")]),
    )
    assert "60 paired" in result.text
    assert result.trace[0].chart_payload["kind"] == "run_lead_lag"
    request = client.models.generate_content.call_args.kwargs
    assert request["contents"][1].parts[0].thought_signature == b"opaque"
    tool_response = request["contents"][2].parts[0].function_response
    assert tool_response.name == "run_lead_lag" and tool_response.id == "g-1"
    assert tool_response.response["evidence_id"] == "E1"
    assert request["config"].tools and request["config"].automatic_function_calling.disable


@pytest.mark.parametrize(
    "unsupported",
    [
        "r = +0.99 (95% CI -0.44 to +0.05; n = 60) [E1].",
        "r = -0.21 [E1].",
        "The sample contains 60 observations.",
        "The evidence begins on 2023-01-01 [E1].",
    ],
)
def test_blocks_unsupported_model_drafts(
    monkeypatch: pytest.MonkeyPatch,
    unsupported: str,
) -> None:
    _record_tool(monkeypatch)
    backend = Mock()
    backend.send.side_effect = [
        Reply(calls=(ToolCall("run_rolling_correlation", {}),)),
        Reply(unsupported),
    ]
    answer = run_analyst("Test", CONTEXT, settings=OPENAI, backend=backend)
    assert "could not be verified" in answer.text
    assert answer.trace and unsupported not in answer.text


def test_limits_tool_rounds_and_keeps_evidence(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = _record_tool(monkeypatch)
    backend = Mock()
    backend.send.return_value = Reply(calls=(ToolCall("get_data", {}),))
    answer = run_analyst("Test", CONTEXT, settings=OPENAI, backend=backend)
    assert len(calls) == len(answer.trace) == 6
    assert backend.send.call_count == 7
    assert backend.send.call_args.kwargs["allow_tools"] is False


def test_provider_timeout_returns_guided_result() -> None:
    backend = Mock()
    backend.send.side_effect = TimeoutError
    result = run_analyst("Help", CONTEXT, settings=OPENAI, backend=backend)
    assert result.provider == "guided" and "did not complete" in result.notice


def test_prompt_requires_citations_samples_and_scope() -> None:
    for term in (
        "Always call tools",
        "Never guess",
        "95% confidence interval",
        "n and",
        "rupee weakens",
        "FPI",
        "positioning",
        "intraday volume",
        "post-2023",
        "insufficient",
        "causes, proves or",
        "B vs U",
        "C vs S",
    ):
        assert term in SYSTEM_PROMPT


def test_guided_march_rolling_window_uses_historical_data(panel: Any) -> None:
    answer = run_analyst(STARTERS[0], CONTEXT, settings=GUIDED)
    (entry,) = answer.trace
    assert entry.tool_name == "run_rolling_correlation"
    assert entry.arguments["start_date"] == "2022-03-01"
    assert entry.arguments["end_date"] == "2022-03-31"
    assert entry.arguments["use_history"]
    expected = panel.loc[panel.date.le("2022-03-31")].tail(60)
    value = corr_ci(expected["r_brent_usd"], expected["r_n500_tri"])
    actual = entry.summary_result["stats"]["latest"]
    assert actual["rho"] == pytest.approx(value.point)
    assert actual["ci_lo"] == pytest.approx(value.ci_lo)
    assert "n = 60" in answer.text and f"{value.point:+.3f}" in answer.text
    assert entry.chart_payload["data"][0]["date"] >= "2022-03-01"


def test_guided_hedge_stems_reports_both_audited_comparisons() -> None:
    for question in ("Why not hedge?", "What about hedging?"):
        answer = run_analyst(question, CONTEXT, settings=GUIDED)
        assert answer.trace[0].tool_name == "run_hedge_comparison"
        for term in ("C vs S", "B vs U", "4.09%", "1.36%", "-90.94%", "-2.72"):
            assert term in answer.text


def test_guided_monitoring_stem_and_comparative_frequencies(panel: Any) -> None:
    result = run_analyst("What triggers the monitoring alert?", CONTEXT, settings=GUIDED)
    assert result.trace[0].tool_name == "get_market_snapshot"
    rule = result.trace[0].summary_result["stats"]["monitoring_rule"]
    assert f"{rule['rupee_threshold_pct']:.2f}%" in result.text
    assert f"{rule['brent_inr_threshold_pct']:.2f}%" in result.text
    answer = run_analyst(STARTERS[1], CONTEXT, settings=GUIDED)
    assert [(entry.arguments["freq"], entry.arguments["x"]) for entry in answer.trace] == [
        ("weekly", "brent_usd"),
        ("weekly", "usdinr"),
        ("monthly", "brent_usd"),
        ("monthly", "usdinr"),
    ]
    assert "40 post-2023 monthly periods" in answer.text


@pytest.mark.parametrize(
    "question",
    [
        "Can I compare FPI flows monthly?",
        "Find futures positioning",
        "What was intraday volume?",
    ],
)
def test_scope_is_honest_with_or_without_key(question: str) -> None:
    for settings in (GUIDED, OPENAI):
        result = run_analyst(question, CONTEXT, settings=settings)
        assert "no FPI" in result.text and not result.trace
        assert all(term in result.text for term in ("positioning", "intraday volume"))


def test_guided_starter_chip_and_audit_trace(panel: Any) -> None:
    app = AppTest.from_file(str(paths.ROOT / "app.py"), default_timeout=45).run()
    app.session_state["workbench_tab"] = "AI Analyst"
    app.run()
    app.selectbox(key="analyst_provider").select("guided").run()
    app.button(key="analyst_starter_0").click().run()
    assert not app.exception
    assert any("n = 60" in item.value for item in app.markdown)
    assert app.get("plotly_chart")
    assert any(
        item.label == "Audit trace: functions & parameters executed" for item in app.expander
    )
    assert any("run_rolling_correlation" in item.value for item in app.markdown)
    app.button(key="analyst_starter_2").click().run()
    assert not app.exception
    assert any("B vs U" in item.value for item in app.markdown)


def test_interactive_hygiene_and_reported_counts() -> None:
    readme = paths.ROOT / "README_V2.md"
    ui = paths.ROOT / "src" / "crn" / "interactive"
    checked = [readme, paths.ROOT / "app.py", *ui.rglob("*.py")]
    for path in checked:
        content = path.read_text(encoding="utf-8").replace("\\", "/")
        assert all(
            item not in content
            for item in ("**Trap.**", "fix_queue.md", "build/facts/staging/", "TASKS*.md")
        ), path
    assert not list(paths.ROOT.glob("TASKS*.md"))
    assert re.search(
        r"\b\d+ passed, \d+ skipped, \d+ xfailed\b", readme.read_text(encoding="utf-8")
    )
