"""Streamlit conversation, local tool evidence, and an inspectable audit trail."""

from __future__ import annotations

from typing import Any

import plotly.graph_objects as go
import streamlit as st

from crn.interactive.agent import Answer, TraceEntry, load_settings, run_analyst
from crn.interactive.guided import AnalystContext
from crn.interactive.ui.common import PALETTE, Filters, chart, interval, name
from crn.interactive.ui.evidence import _line_band

STARTERS = (
    "What was the 60-day correlation between Brent crude and Nifty 500 in March 2022?",
    "Compare weekly vs monthly Brent and USD/INR correlations with Nifty 500.",
    "Why do we say no tactical switch, and how did the standing full-beta hedge perform?",
    "Does Brent or USD/INR lead Nifty 500 across -20 to +20 days?",
)
_PROVIDER_LABELS = {
    "auto": "Auto",
    "openai": "OpenAI / compatible",
    "gemini": "Gemini",
    "guided": "Guided",
}
_TURNS = "analyst_turns"


def _chart_title(entry: TraceEntry) -> str:
    if isinstance(entry.arguments, dict) and {"x", "y"} <= entry.arguments.keys():
        return f"{name(entry.arguments['x'])} × {name(entry.arguments['y'])}"
    return entry.tool_name.replace("_", " ").capitalize()


def _evidence_chart(entry: TraceEntry, key: str) -> bool:
    payload = entry.chart_payload
    if not payload or payload["kind"] == "table":
        return False
    data = payload["data"]
    if not data:
        return False
    label = _chart_title(entry)
    if payload["kind"] == "run_rolling_correlation":
        figure = go.Figure()
        _line_band(figure, data, ("rho", "ci_lo", "ci_hi"), label, 0)
        figure.update_yaxes(title_text="Correlation, r")
        chart(figure, key, height=320, alt=f"Rolling correlation and 95% intervals for {label}.")
    elif payload["kind"] == "run_lead_lag":
        figure = go.Figure(
            go.Bar(
                x=[row["lag"] for row in data],
                y=[row["point"] for row in data],
                marker_color=[
                    PALETTE[0] if row.get("exceeds_familywise_band") else "#a9b9ce" for row in data
                ],
                customdata=[[interval(row), row["n"]] for row in data],
                hovertemplate=(
                    "Lag %{x:+d}<br>r = %{y:+.3f}<br>95% CI %{customdata[0]}"
                    "<br>n = %{customdata[1]}<extra></extra>"
                ),
            )
        )
        for limit in payload["stats"].get("familywise_95_null_band") or []:
            figure.add_hline(y=limit, line_dash="dash", line_color=PALETTE[1])
        figure.update_xaxes(title_text="Lag, common sessions")
        figure.update_yaxes(title_text="Correlation, r")
        chart(figure, key, height=305, alt=f"Lead–lag correlations for {label}.")
    else:
        labels = [name(series) for series in data["series"]]
        hover = [
            [
                [interval({"ci_lo": low, "ci_hi": high}), n]
                for low, high, n in zip(lows, highs, counts, strict=True)
            ]
            for lows, highs, counts in zip(data["ci_lo"], data["ci_hi"], data["n"], strict=True)
        ]
        figure = go.Figure(
            go.Heatmap(
                x=labels,
                y=labels,
                z=data["point"],
                zmin=-1,
                zmax=1,
                zmid=0,
                colorscale=[[0, "#965921"], [0.5, "#f2f5f8"], [1, "#14776e"]],
                hoverongaps=False,
                customdata=hover,
                hovertemplate=(
                    "%{y} × %{x}<br>r = %{z:+.3f}<br>95% CI %{customdata[0]}"
                    "<br>n = %{customdata[1]}<extra></extra>"
                ),
            )
        )
        figure.update_yaxes(autorange="reversed")
        chart(figure, key, height=322, alt="Correlation matrix with pair counts and 95% intervals.")
    return True


def _table_rows(entry: TraceEntry) -> list[dict[str, Any]]:
    payload = entry.chart_payload
    if not payload or payload["kind"] != "table":
        return []
    stats, data = payload["stats"], payload["data"]
    if entry.tool_name == "run_regression":
        return [
            {"Series": name(series), "Sensitivity": e["point"], "95% CI": interval(e), "n": e["n"]}
            for series, e in stats["model"]["betas"].items()
            if series != "const"
        ]
    if entry.tool_name == "run_hedge_comparison":
        return [
            {
                "Comparison": label,
                "Tail-loss change (percentage points)": value["point"],
                "95% CI": interval(value),
                "n": value["n"],
            }
            for key, label in (
                ("standing_b_vs_u", "Standing B vs U"),
                ("tactical_c_vs_s", "Tactical C vs S"),
            )
            if (value := stats[key]["cvar_difference_pp"])
        ]
    if entry.tool_name == "run_regime_comparison":
        return [
            {
                "Difference": label,
                "Estimate": value["point"],
                "95% CI": interval(value),
                "n": value["n"],
                "p": value["p_two_sided"],
            }
            for label, value in stats["differences"].items()
        ]
    if entry.tool_name == "get_market_snapshot":
        return (
            [
                {
                    "Series": name(series),
                    "Latest level": item["latest_level"],
                    "Change (%)": item["simple_change_pct"],
                }
                for series, item in data.items()
            ]
            if data
            else []
        )
    if entry.tool_name == "search_events":
        return [
            {
                "Date": item["date"],
                "Title": item["verified_title"],
                "Review": item["review"],
                "Primary source": item["verified_source_url"],
            }
            for item in data or []
        ]
    return data or [] if entry.tool_name == "get_data" else []


def _show_evidence(answer: Answer, key: str) -> None:
    pairs = []
    for trace in answer.trace:
        args = trace.arguments if isinstance(trace.arguments, dict) else {}
        if trace.tool_name == "run_correlation" and trace.chart_payload:
            cell = trace.chart_payload["stats"]["correlation"]
            pairs.append(
                {
                    "Evidence": trace.evidence_id,
                    "Pair": _chart_title(trace),
                    "Frequency": args.get("freq", "daily"),
                    "Correlation": cell["point"],
                    "95% CI": interval(cell),
                    "n": trace.n,
                }
            )
            continue
        chart_kind = trace.chart_payload and trace.chart_payload["kind"] != "table"
        if chart_kind:
            st.caption(f"{trace.evidence_id} · {_chart_title(trace)}")
            _evidence_chart(trace, f"analyst_{key}_{trace.evidence_id}")
        else:
            rows = _table_rows(trace)
            if rows:
                st.caption(f"{trace.evidence_id} · {_chart_title(trace)}")
                st.dataframe(rows, hide_index=True, height=min(280, 38 + 35 * len(rows)))
    if pairs:
        st.dataframe(pairs, hide_index=True)


def _show_trace(answer: Answer) -> None:
    with st.expander("Audit trace: functions & parameters executed"):
        if not answer.trace:
            st.caption("No dataset calls were needed for this response.")
        for trace in answer.trace:
            result = trace.summary_result
            st.markdown(f"**{trace.evidence_id} · `{trace.tool_name}`** · {result['status']}")
            meta = result.get("metadata", {})
            start = meta.get("observed_start_date") or meta.get("eval_start")
            end = meta.get("observed_end_date") or meta.get("eval_end")
            if trace.tool_name == "search_events" and result.get("data"):
                start, end = result["data"][0]["date"], result["data"][-1]["date"]
            sample = f"n = {trace.n:,}" if trace.n is not None else "Sample unavailable"
            latest = result.get("stats", {}).get("latest")
            if latest:
                sample = f"Window n = {latest['n']:,} · {sample} complete pairs inside the range"
            source = f"{start} to {end}" if start and end else "No observed data range"
            st.caption(f"{sample} · {source}")
            if prehistory := meta.get("history_start_date"):
                st.caption(f"Available warm-up history starts {prehistory}.")
            st.json({"arguments": trace.arguments}, expanded=False)
            st.write(result["summary"])
            st.json(result, expanded=False)


def _assistant(answer: Answer, key: str) -> None:
    if answer.notice:
        st.caption(answer.notice)
    st.markdown(answer.text)
    _show_evidence(answer, key)
    _show_trace(answer)


def render(filters: Filters) -> None:
    st.subheader("AI Analyst")
    with st.sidebar:
        mode = st.selectbox(
            "Analyst provider",
            tuple(_PROVIDER_LABELS),
            format_func=_PROVIDER_LABELS.__getitem__,
            key="analyst_provider",
        )
    settings = load_settings(mode)
    if settings.provider == "guided":
        st.caption("Guided Question Runner · local evidence, no API key needed.")
        st.caption(
            "For free-form chat, copy .env.example to .env and set OPENAI_API_KEY "
            "or GEMINI_API_KEY, then select a provider in the sidebar."
        )
    else:
        st.caption(
            f"{_PROVIDER_LABELS[settings.provider]} · {settings.model}. Your prompts and "
            "compact tool evidence go to the configured provider."
        )
    turns: list[tuple[str, Answer]] = st.session_state.setdefault(_TURNS, [])
    question = None
    for row in (STARTERS[:2], STARTERS[2:]):
        for column, starter in zip(st.columns(2), row, strict=True):
            if column.button(
                starter, width="stretch", key=f"analyst_starter_{STARTERS.index(starter)}"
            ):
                question = starter
    if turns and st.button("Clear conversation", key="analyst_clear"):
        turns.clear()
    for i, (asked, answer) in enumerate(turns):
        with st.chat_message("user"):
            st.markdown(asked)
        with st.chat_message("assistant"):
            _assistant(answer, str(i))
    typed = st.chat_input("Ask about the aligned markets", key="analyst_question", max_chars=2000)
    question = typed or question
    if not question or not question.strip():
        return
    with st.chat_message("user"):
        st.markdown(question)
    with st.chat_message("assistant"):
        with st.status("Checking evidence…", expanded=True) as status:

            def on_tool(tool: str) -> None:
                status.write(f"Running `{tool}`")

            history = [
                item
                for prompt, answer in turns[-3:]
                for item in (
                    ("user", prompt),
                    ("assistant", answer.text),
                )
            ]
            context = AnalystContext(
                filters.start.isoformat(),
                filters.end.isoformat(),
                filters.freq,
                index=filters.index,
                crude=filters.oils[0],
                window=filters.window,
                broad_usd=filters.adjust,
            )
            response = run_analyst(
                question, context, settings=settings, history=history, on_tool=on_tool
            )
            count = len(response.trace)
            status.update(
                label=f"Evidence checked · {count} tool calls", state="complete", expanded=False
            )
        _assistant(response, str(len(turns)))
    turns.append((question, response))
