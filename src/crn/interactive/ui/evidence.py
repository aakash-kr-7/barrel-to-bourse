"""Rolling evidence, regime contrasts, and timing diagnostics."""

from __future__ import annotations

from typing import Any

import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from crn.interactive.ui.common import (
    FREQUENCIES,
    PALETTE,
    Filters,
    call,
    chart,
    interval,
    name,
    number,
)

REGIMES = {
    "volatility": "High vs low volatility",
    "crude": "Rising vs falling crude",
    "rupee": "Weakening vs strengthening rupee",
}
FILL = ("rgba(20,122,115,.16)", "rgba(152,99,35,.15)", "rgba(67,92,173,.15)")


def _p_value(value: float | None) -> str:
    if value is not None and value < 0.001:
        return "<0.001"
    return number(value, 3)


def _line_band(
    figure: go.Figure,
    rows: list[dict],
    columns: tuple[str, str, str],
    label: str,
    color: int,
    **subplot: Any,
) -> None:
    dates = [row["date"] for row in rows]
    values, lower, upper = ([row[key] for row in rows] for key in columns)
    group = {"legendgroup": label}
    figure.add_trace(
        go.Scatter(
            x=dates,
            y=lower,
            mode="lines",
            line=dict(width=0),
            showlegend=False,
            hoverinfo="skip",
            **group,
        ),
        **subplot,
    )
    figure.add_trace(
        go.Scatter(
            x=dates,
            y=upper,
            mode="lines",
            line=dict(width=0),
            fill="tonexty",
            fillcolor=FILL[color],
            showlegend=False,
            hoverinfo="skip",
            **group,
        ),
        **subplot,
    )
    samples = [[row["n"], low, high] for row, low, high in zip(rows, lower, upper, strict=True)]
    figure.add_trace(
        go.Scatter(
            x=dates,
            y=values,
            mode="lines",
            name=label,
            line=dict(color=PALETTE[color], width=2),
            customdata=samples,
            hovertemplate=(
                "%{x|%d %b %Y}<br>%{y:+.3f}<br>95% likely range "
                "%{customdata[1]:+.3f} to %{customdata[2]:+.3f}<br>n = %{customdata[0]}"
            ),
            **group,
        ),
        **subplot,
    )


def _rolling_chart(filters: Filters, events: list[dict]) -> None:
    st.subheader(f"{filters.window}-period rolling correlation")
    st.caption(
        f"{FREQUENCIES[filters.freq]} returns · {name(filters.index)} · "
        "pointwise 95% likely ranges. Event pins mark dates, and diamonds mark anomalies."
    )
    if filters.adjust:
        st.caption("Rolling correlations show observed pairs before adjusting for Broad USD.")
    figure = make_subplots(
        rows=2, cols=1, shared_xaxes=True, row_heights=[0.17, 0.83], vertical_spacing=0.045
    )
    has_curves = False
    descriptive_flags = False
    for color, oil in enumerate(filters.oils):
        result = call(
            "run_rolling_correlation",
            x=oil,
            y=filters.index,
            window=filters.window,
            **filters.returns,
        )
        rows = result.get("data") or []
        if not rows:
            st.caption(f"{name(oil)} · {result['summary']}")
            continue
        has_curves = True
        descriptive_flags |= not result["stats"]["anomaly_threshold_calibrated"]
        _line_band(figure, rows, ("rho", "ci_lo", "ci_hi"), name(oil), color, row=2, col=1)
        flags = [point for point in rows if point.get("flag")]
        if flags:
            figure.add_trace(
                go.Scatter(
                    x=[point["date"] for point in flags],
                    y=[point["rho"] for point in flags],
                    mode="markers",
                    name=f"{name(oil)} anomaly",
                    legendgroup=name(oil),
                    marker=dict(
                        symbol="diamond",
                        size=8,
                        color=PALETTE[color],
                        line=dict(color="#ffffff", width=1),
                    ),
                    customdata=[point["score"] for point in flags],
                    hovertemplate="%{x|%d %b %Y}<br>r = %{y:+.3f}<br>Score %{customdata:+.2f}",
                ),
                row=2,
                col=1,
            )
    figure.add_trace(
        go.Scatter(
            x=[event["date"] for event in events],
            y=[i % 2 for i in range(len(events))],
            mode="markers",
            name="Event pins",
            showlegend=False,
            marker=dict(
                symbol="circle", size=11, color="#435cad", line=dict(color="white", width=1)
            ),
            customdata=[
                [event["display_label"], event["category"], _review(event)] for event in events
            ],
            hovertemplate="%{customdata[0]}<br>%{x|%d %b %Y}<br>%{customdata[1]}"
            "<br>%{customdata[2]}<extra></extra>",
        ),
        row=1,
        col=1,
    )
    figure.update_yaxes(row=1, col=1, range=[-0.5, 1.5], visible=False)
    figure.update_yaxes(row=2, col=1, title_text="Correlation, r", range=[-1.03, 1.03])
    figure.update_xaxes(
        row=2,
        col=1,
        range=[filters.start.isoformat(), filters.end.isoformat()],
        type="date",
        nticks=8,
    )
    if has_curves or events:
        chart(
            figure,
            "rolling_evidence",
            height=408,
            alt="Rolling correlation lines, uncertainty bands, anomalies and an event-pin strip.",
        )
    if descriptive_flags:
        st.caption(
            "Flags for custom windows or pairs use the daily study threshold as a "
            "descriptive reference."
        )


def _review(event: dict) -> str:
    return {
        "independently_rechecked": "Independently re-checked",
        "independent_recheck_unresolved": "Independent re-check unresolved",
    }.get(event["review"], "Checked in the proposing session")


def _events(result: dict, shown: list[dict]) -> None:
    audit = result.get("stats", {}).get("audit_counts", {})
    if audit:
        st.caption(
            f"{audit['proposed']} proposed · {audit['verified_against_primary_records']} "
            f"claims checked · {audit['timeline_displayed']} shown across the full timeline"
            f" · {len(shown)} pins in this range"
        )
    with st.expander("Event evidence and primary records"):
        if not shown:
            st.write("No timeline pins fall within this range.")
        for event in shown:
            st.write(f"**{event['date']} · {event['display_label']}** · {_review(event)}")
            st.link_button("Primary record", event["verified_source_url"])


def _regime_forest(entries: list[dict], count: int) -> None:
    for statistic, title in (
        ("corr", "Correlation difference"),
        ("beta", "Sensitivity difference"),
    ):
        fig = go.Figure()
        for index, rows in enumerate(entries):
            available = [
                (label, stats["differences"][statistic])
                for label, stats in rows["regimes"]
                if stats.get("differences", {}).get(statistic, {}).get("status") == "ok"
            ]
            if not available:
                continue
            estimates = [estimate for _, estimate in available]
            labels = [f"{label} · {rows['oil']}" if count > 1 else label for label, _ in available]
            fig.add_trace(
                go.Scatter(
                    x=[x for e in estimates for x in (e["ci_lo"], e["ci_hi"], None)],
                    y=[y for label in labels for y in (label, label, None)],
                    mode="lines",
                    line=dict(color=PALETTE[index], width=2),
                    legendgroup=rows["oil"],
                    showlegend=False,
                    hoverinfo="skip",
                )
            )
            fig.add_trace(
                go.Scatter(
                    x=[estimate["point"] for estimate in estimates],
                    y=labels,
                    mode="markers",
                    name=rows["oil"],
                    legendgroup=rows["oil"],
                    marker=dict(color=PALETTE[index], size=10),
                    customdata=[
                        [interval(e), _p_value(e["p_two_sided"]), e["n"]] for e in estimates
                    ],
                    hovertemplate=(
                        "%{y}<br>Difference %{x:+.3f}<br>95% likely range %{customdata[0]}"
                        "<br>p = %{customdata[1]} · n = %{customdata[2]}"
                    ),
                )
            )
        if fig.data:
            fig.add_vline(x=0, line_dash="dot", line_color="#647590")
            fig.update_xaxes(title=title)
            fig.update_yaxes(autorange="reversed")
            chart(
                fig,
                f"regime_{statistic}",
                height=260 + 35 * (count - 1),
                alt=f"Forest plot of daily {title.lower()} and 95% likely ranges across regimes.",
            )


def _regimes(filters: Filters) -> None:
    st.subheader("Do relationships change in different regimes?")
    st.caption(
        "Daily returns in the selected dates. Each regime is set using information "
        "available by the prior session. Differences are the first group minus the second."
    )
    entries = []
    for oil in filters.oils:
        group = []
        cols = st.columns(3)
        for (kind, label), column in zip(REGIMES.items(), cols, strict=True):
            result = call(
                "run_regime_comparison", x=oil, y=filters.index, regime_by=kind, **filters.dates
            )
            stats = result["stats"]
            group.append((label, stats))
            with column, st.container(border=True):
                st.markdown(f"**{label}**")
                if len(filters.oils) > 1:
                    st.caption(name(oil))
                differences = stats.get("differences", {})
                if not differences:
                    st.caption(result["summary"])
                    continue
                for stat, stat_label in (("corr", "Correlation"), ("beta", "Sensitivity")):
                    estimate = differences[stat]
                    st.write(
                        f"{stat_label} difference **{number(estimate['point'], signed=True)}**"
                    )
                    st.caption(
                        f"95% likely range {interval(estimate)} · "
                        f"p = {_p_value(estimate['p_two_sided'])} · n = {estimate['n']:,}"
                    )
                conditions = [
                    {
                        "Regime": condition,
                        "r": cell["correlation"]["point"],
                        "Sensitivity": cell["beta"]["point"],
                        "n": cell["n"],
                    }
                    for condition, cell in stats["regimes"].items()
                ]
                st.dataframe(conditions, hide_index=True)
        entries.append({"oil": name(oil), "regimes": group})
    _regime_forest(entries, len(filters.oils))


def rolling_view(filters: Filters) -> None:
    events = call("search_events", **filters.dates)
    shown = [event for event in events.get("data") or [] if event["shown_on_timeline"]]
    _rolling_chart(filters, shown)
    _events(events, shown)
    with st.spinner("Comparing daily regimes…"):
        _regimes(filters)


def _three_clocks() -> None:
    st.subheader("Three clocks")
    readings = [
        (
            "11:30–12:30 IST",
            "USD/INR fixing window",
            "The RBI and FBIL methods sample within this window.",
        ),
        ("15:30 IST", "NSE cash close", "The closing Nifty levels enter the common-date panel."),
        (
            "Later in Europe",
            "EIA Brent closing spot",
            "The exact London assessment time is unverified.",
        ),
    ]
    for col, (time, label, note) in zip(st.columns(3), readings, strict=True):
        with col, st.container(border=True):
            st.markdown(f"**{time}**")
            st.write(label)
            st.caption(note)
    st.caption(
        "k = 0 pairs the same calendar date. At k = +1, Brent is from the prior "
        "common session relative to Nifty. At k = −1, Brent is from the following "
        "common session. These relationships do not establish a causal lead or a "
        "tradable signal."
    )


def _lead_lag(filters: Filters) -> None:
    st.subheader("Lead–lag on common daily sessions")
    st.caption(
        "The dashed lines mark the family-wise 95% null band across all 41 lags "
        "for each pair. Timing uses the selected dates and daily sessions."
    )
    for color, oil in enumerate(filters.oils):
        result = call("run_lead_lag", x=oil, y=filters.index, max_lag=20, **filters.dates)
        points = result.get("data") or []
        if not points:
            st.info(f"{name(oil)} · {result['summary']}")
            continue
        fig = go.Figure(
            go.Bar(
                x=[point["lag"] for point in points],
                y=[point["point"] for point in points],
                marker_color=[
                    PALETTE[color] if point.get("exceeds_familywise_band") else "#a9b9ce"
                    for point in points
                ],
                name=name(oil),
                customdata=[
                    [
                        interval(point),
                        point["n"],
                        "Exceeds the family-wise band"
                        if point.get("exceeds_familywise_band")
                        else "Inside the family-wise band",
                    ]
                    for point in points
                ],
                hovertemplate=(
                    "Lag %{x:+d}<br>r = %{y:+.3f}<br>95% likely range %{customdata[0]}"
                    "<br>n = %{customdata[1]}<br>%{customdata[2]}"
                ),
            )
        )
        for limit in result["stats"].get("familywise_95_null_band") or []:
            fig.add_hline(y=limit, line_dash="dash", line_color="#986323")
        st.markdown(f"**{name(oil)} → {name(filters.index)}**")
        fig.update_xaxes(
            title="Lag, common sessions", tickvals=[-20, -15, -10, -5, 0, 5, 10, 15, 20]
        )
        fig.update_yaxes(title="Correlation, r")
        chart(fig, f"lag_{oil}", alt=f"Lag correlations for {name(oil)} and {name(filters.index)}.")


def _model_comparison(filters: Filters) -> None:
    st.subheader("Brent in dollars plus FX, or Brent in rupees?")
    st.caption(
        f"{FREQUENCIES[filters.freq]} returns · {name(filters.index)} · "
        "both models use the same complete observations."
    )
    result = call(
        "run_regression",
        target=filters.index,
        predictors=["brent_usd", "usdinr", *filters.controls],
        rolling_window=filters.window,
        **filters.returns,
    )
    stats = result["stats"]
    if "brent_inr_only" not in stats:
        st.info("The selected sample cannot support both models on the same rows.")
        return
    adjustment = " + Broad USD" if filters.adjust else ""
    model = stats["model"]
    st.dataframe(
        [
            {
                "Model": label + adjustment,
                "Equity variation explained (R²)": number(fit["r2"] * 100) + "%",
                "95% likely range": interval(fit["r2_interval"], 100, "%"),
                "n": fit["n"],
            }
            for label, fit in (
                ("Brent USD + USD/INR", model),
                ("Brent INR", stats["brent_inr_only"]),
            )
        ],
        hide_index=True,
    )
    wald = model["wald_equal"]["r_brent_usd - r_usdinr"]
    st.write(
        f"**Wald test of equal Brent USD and USD/INR sensitivities** · "
        f"p = {_p_value(wald.get('p'))} · "
        f"95% likely range of the difference {interval(wald)} · n = {wald['n']:,}"
    )
    anatomy = stats["brent_inr_anatomy"]
    left, right = st.columns(2)
    left.metric("Brent USD share of Brent INR variance", f"{number(100 * anatomy['share_oil'])}%")
    right.metric("USD/INR share of Brent INR variance", f"{number(100 * anatomy['share_fx'])}%")
    st.caption(
        "Variance shares describe fluctuations in Brent INR. They can reflect covariance "
        "and do not measure how much equity variation each factor explains."
    )
    rows = (result.get("data") or {}).get("rows") or []
    if not rows:
        st.info(f"No {filters.window}-period rolling sensitivity is available for these returns.")
        return
    fig = go.Figure()
    for color, series in enumerate(("r_brent_usd", "r_usdinr")):
        _line_band(fig, rows, (series, f"{series}_lo", f"{series}_hi"), name(series), color)
    fig.update_yaxes(title="Equity return per 1% factor move")
    st.markdown(f"**{filters.window}-period equity sensitivities**")
    chart(fig, "rolling_betas", alt="Rolling Brent USD and USD/INR sensitivities with 95% bands.")


def timing_view(filters: Filters) -> None:
    _three_clocks()
    with st.spinner("Calculating lead–lag and model evidence…"):
        _lead_lag(filters)
        _model_comparison(filters)
