"""Above-the-fold committee answer and pairwise return heatmap."""

from __future__ import annotations

from html import escape
from itertools import combinations
from statistics import fmean

import plotly.graph_objects as go
import streamlit as st

from crn.interactive.ui.common import (
    FREQUENCIES,
    NAN,
    Filters,
    call,
    chart,
    interval,
    name,
    number,
)


def _headline(filters: Filters, models: list[dict]) -> None:
    sensitivities = [
        model.get("stats", {}).get("model", {}).get("betas", {}).get("r_usdinr", {})
        for model in models
    ]
    beta = sensitivities[0]
    value = beta.get("point")
    if value is None:
        st.info(
            "The selected returns cannot support a sensitivity estimate. "
            "Try a wider range or a finer frequency."
        )
        return

    oil = name(filters.oils[0])
    equity = name(filters.index)
    change = "fell" if value < 0 else "rose" if value > 0 else "was flat"
    association = (
        "The interval includes zero, so the direction is uncertain."
        if beta["ci_lo"] <= 0 <= beta["ci_hi"]
        else f"In this sample, {equity} returns {change} as the rupee weakened."
    )
    adjusted = " and Broad USD" if filters.adjust else ""
    alternative = ""
    if len(sensitivities) > 1 and sensitivities[1].get("point") is not None:
        other = sensitivities[1]
        alternative = (
            f"<p>Holding Brent INR{adjusted} fixed, the estimate is "
            f"<strong>{number(other['point'], signed=True)}%</strong> "
            f"(95% likely range {interval(other, suffix='%')} · n = {other['n']:,}).</p>"
        )
    st.html(
        f'<section class="ic-answer" aria-label="Committee answer">'
        f"<h2>{escape(equity)} sensitivity to a weaker rupee</h2>"
        f'<div class="ic-estimate">{number(value, signed=True)}%</div>'
        f"<p>Estimated {escape(equity)} return per 1% rupee weakening, holding "
        f"{escape(oil)}{adjusted} fixed.</p>"
        f"<p><strong>95% likely range</strong> {interval(beta, suffix='%')} · "
        f"n = {beta['n']:,} · {escape(FREQUENCIES[filters.freq])}</p>"
        f"<p>{escape(association)} This is a historical association.</p>{alternative}</section>"
    )


def _metrics(filters: Filters, models: list[dict]) -> None:
    snapshot = call("get_market_snapshot", **filters.dates)
    st.subheader("Key metrics")
    levels = snapshot.get("data") or {}
    items = [filters.index, "usdinr", *filters.oils]
    for col, series in zip(st.columns(len(items)), items, strict=True):
        with col:
            observation = levels.get(series, {})
            change = observation.get("simple_change_pct")
            unit = {"brent_usd": "$", "brent_inr": "₹"}.get(series, "")
            value = observation.get("latest_level")
            st.metric(
                name(series),
                f"{unit}{number(value)}" if value is not None else NAN,
                f"{number(change, signed=True)}% over range" if change is not None else None,
                delta_color="off",
                delta_arrow="off",
            )
    st.caption("Latest daily aligned levels and simple changes between the first and last close.")
    for oil, model in zip(filters.oils, models, strict=True):
        metrics = st.columns(3)
        rolling = call(
            "run_rolling_correlation", x=oil, y=filters.index, window=60, **filters.returns
        )
        points = rolling.get("data") or []
        latest_date = points[-1]["date"] if points else ""
        period_end = snapshot.get("metadata", {}).get("observed_end_date")
        recent = points[-1]["rho"] if points and latest_date == period_end else None
        average = fmean(point["rho"] for point in points) if points else None
        metrics[0].metric(
            f"{name(oil)} correlation · 60 periods",
            number(recent),
            f"Window average {number(average)}" if average is not None else None,
            delta_color="off",
            delta_arrow="off",
        )
        betas = model.get("stats", {}).get("model", {}).get("betas", {})
        for column, series in zip(metrics[1:], (oil, "usdinr"), strict=True):
            estimate = betas.get(f"r_{series}", {})
            value = estimate.get("point")
            column.metric(
                f"{name(series)} sensitivity"
                + (f" · with {name(oil)}" if series == "usdinr" and len(filters.oils) > 1 else ""),
                f"{number(value, signed=True)}%" if value is not None else NAN,
                f"95% range {interval(estimate, suffix='%')}" if value is not None else None,
                delta_color="off",
                delta_arrow="off",
            )


def _heatmap(filters: Filters) -> None:
    suffix = "tri" if filters.index.endswith("tri") else "pri"
    pairs = ["brent_usd", "usdinr", "brent_inr", f"n50_{suffix}", f"n500_{suffix}", "usd_broad"]
    data = call("run_correlation_matrix", series_list=pairs, **filters.returns).get("data")
    st.subheader("Return correlations")
    if filters.freq.startswith("annual"):
        st.warning(
            "Annual samples are small. With about 10 returns, |r| > 0.63 is a rough "
            "5% significance benchmark. Use the interval and n for each pair."
        )
    if not data or all(value is None for row in data["point"] for value in row):
        st.info("This range has too few overlapping returns for a correlation matrix.")
        return

    labels = [name(series) for series in pairs]
    points, lower, upper, counts = (data[key] for key in ("point", "ci_lo", "ci_hi", "n"))
    adjusted = [[False] * len(pairs) for _ in pairs]
    if filters.adjust:
        for i, j in combinations(range(len(pairs) - 1), 2):
            result = call(
                "run_correlation",
                x=pairs[i],
                y=pairs[j],
                controls=filters.controls,
                **filters.returns,
            )
            stats = result["stats"]
            estimate = stats.get("correlation", {})
            for values, value in (
                (points, estimate.get("point")),
                (lower, estimate.get("ci_lo")),
                (upper, estimate.get("ci_hi")),
                (counts, stats.get("n", 0)),
                (adjusted, True),
            ):
                values[i][j] = values[j][i] = value
        st.caption("Off-diagonal pairs control for Broad USD, except comparisons with Broad USD.")

    hover = []
    for i, row in enumerate(points):
        hover.append(
            [
                f"{labels[i]} × {labels[j]}<br>"
                f"r = {number(point, signed=True)} · n = {counts[i][j]:,}<br>"
                f"95% likely range {interval({'ci_lo': lower[i][j], 'ci_hi': upper[i][j]})}<br>"
                f"{'Adjusted for Broad USD' if adjusted[i][j] else 'Pairwise correlation'}"
                for j, point in enumerate(row)
            ]
        )
    figure = go.Figure(
        go.Heatmap(
            z=points,
            x=labels,
            y=labels,
            text=hover,
            hovertemplate="%{text}<extra></extra>",
            hoverongaps=False,
            zmin=-1,
            zmax=1,
            xgap=3,
            ygap=3,
            colorscale=[[0, "#965921"], [0.5, "#f2f5f8"], [1, "#14776e"]],
            colorbar=dict(title="r", thickness=12, tickvals=[-1, -0.5, 0, 0.5, 1]),
        )
    )
    figure.update_yaxes(autorange="reversed")
    figure.update_xaxes(tickangle=-32, side="bottom")
    chart(
        figure,
        "committee_heatmap",
        height=408,
        alt="Heatmap of six aligned return series. A data table follows.",
    )
    with st.expander("Read the correlation values"):
        st.dataframe(
            [
                {
                    "First series": labels[i],
                    "Second series": labels[j],
                    "r": points[i][j],
                    "95% likely range": interval({"ci_lo": lower[i][j], "ci_hi": upper[i][j]}),
                    "n": counts[i][j],
                }
                for i, j in combinations(range(len(pairs)), 2)
            ],
            hide_index=True,
        )


def render(filters: Filters) -> None:
    with st.spinner("Calculating the committee answer…"):
        models = [
            call(
                "run_regression",
                target=filters.index,
                predictors=[oil, "usdinr", *filters.controls],
                bootstrap_model_intervals=False,
                **filters.returns,
            )
            for oil in filters.oils
        ]
        _headline(filters, models)
        _metrics(filters, models)
        _heatmap(filters)
