"""Audited decisions, hypothetical alert inputs, and local data provenance."""

from __future__ import annotations

import csv
import hashlib
import io
import json
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import requests
import streamlit as st

from crn import paths
from crn.ingest.fetch_public import fetch_public
from crn.interactive.data_access import study_config
from crn.interactive.tools import HOLDOUT, preview_monitoring
from crn.interactive.ui.common import (
    FREQUENCIES,
    Filters,
    call,
    chart,
    interval,
    name,
    number,
)

STRATEGIES = {
    "U": "Unhedged",
    "B": "Standing full-beta",
    "S": "Static",
    "C": "Stress-switched",
}


def _comparison(f: Filters) -> None:
    portfolio = f.index.replace("_pri", "_tri")
    st.subheader("Hedge experiments")
    st.caption(
        f"{name(portfolio)} · native daily NSE returns · base trading costs. "
        "The hedge is modeled using the Nifty 50 price index as a futures proxy."
    )
    if portfolio != f.index:
        st.caption(
            f"The audited hedge portfolio uses total returns for the selected index family. "
            f"The equity filter is currently {name(f.index)}."
        )
    result = call("run_hedge_comparison", index=portfolio, **f.dates)
    if result["status"] != "ok":
        st.info(result["summary"])
        return
    meta, stats = result["metadata"], result["stats"]
    subset = meta["evidence"] == "exploratory_holdout_subset"
    st.caption(
        f"{meta['eval_start']} to {meta['eval_end']} · {stats['n']:,} sessions · "
        f"{'Exploratory subset of 2024–26' if subset else '2024–26 out-of-sample holdout'}"
    )
    for warning in result["warnings"]:
        st.caption(warning)

    standing, tactical = stats["standing_b_vs_u"], stats["tactical_c_vs_s"]
    left, right = st.columns(2)
    for column, label, comparison in (
        (left, "Standing full-beta vs unhedged", standing),
        (right, "Stress-switched vs static", tactical),
    ):
        with column, st.container(border=True):
            st.markdown(f"**{label}**")
            estimate = comparison["cvar_difference_pp"]
            baseline, strategy = comparison["comparator"], comparison["strategy"]
            st.metric(
                "Five-session tail loss",
                f"{baseline['cvar5_5d_pct']:.2f}% → {strategy['cvar5_5d_pct']:.2f}%",
                delta_color="off",
            )
            st.write(f"Change **{number(estimate['point'], signed=True)} percentage points**")
            st.caption(
                f"95% likely range {interval(estimate)} percentage points · n = {estimate['n']:,}"
            )
            if comparison is standing:
                st.write(
                    f"Variance change **{number(standing['variance_change_pct'], signed=True)}%**"
                )
                st.caption(standing["tradeoff"])
            else:
                st.write(
                    "**Audited rule** · " + ("Switch" if tactical["switch"] else "Keep static")
                )
                st.caption(tactical["reason"])
                if subset:
                    st.caption(
                        "The range-specific estimate is exploratory. The switch decision "
                        "uses the full audited holdout."
                    )

    hedge = {
        "U": standing["comparator"],
        "B": standing["strategy"],
        "S": tactical["comparator"],
        "C": tactical["strategy"],
    }
    figure = go.Figure(
        go.Bar(
            x=[STRATEGIES[key] for key in hedge],
            y=[metrics["cvar5_5d_pct"] for metrics in hedge.values()],
            marker_color=["#a9b9ce", "#147a73", "#8798b3", "#986323"],
            hovertemplate="%{x}<br>Average tail loss %{y:.2f}% of NAV<extra></extra>",
        )
    )
    figure.update_yaxes(title="Five-session tail loss, % of NAV", rangemode="tozero")
    chart(
        figure,
        "hedge_tail_loss",
        height=280,
        alt="Five-session tail loss for unhedged, full-beta, static and stress-switched hedges.",
    )
    st.dataframe(
        [
            {
                "Strategy": STRATEGIES[key],
                "Code": key,
                "Annual net return (%)": m["ann_return_pct"],
                "Annual volatility (%)": m["ann_vol_pct"],
                "Annual trading cost (% NAV)": m["cost_drag_pct_pa"],
                "Tail loss (% NAV)": m["cvar5_5d_pct"],
            }
            for key, m in hedge.items()
        ],
        hide_index=True,
        column_config={
            column: st.column_config.NumberColumn(format="%.2f")
            for column in (
                "Annual net return (%)",
                "Annual volatility (%)",
                "Annual trading cost (% NAV)",
                "Tail loss (% NAV)",
            )
        },
    )
    st.caption(
        "Tail loss is the average loss in the worst 5% of five-session outcomes. "
        "The study models taxes and trading costs. Live futures basis, carry, and actual "
        "execution are outside the test. Standing protection and tactical timing answer "
        "different investment questions."
    )


def _simulator() -> None:
    st.subheader("What happens if an alert threshold is crossed?")
    cfg = study_config().hedge
    sessions = int(cfg["stress"]["fx_window"])
    with st.container(border=True):
        left, right = st.columns(2)
        fx = left.number_input(
            f"Hypothetical {sessions}-session USD/INR move (%)",
            -25.0,
            25.0,
            0.0,
            0.1,
            key="scenario_fx",
        )
        fx_trigger = left.number_input(
            "Rupee alert threshold (%)",
            -25.0,
            25.0,
            float(cfg["calibrated"]["fx20_threshold"]),
            0.1,
            format="%.2f",
            key="scenario_fx_limit",
        )
        vix = right.number_input(
            "Hypothetical VIX level", 0.0, 150.0, 20.0, 1.0, key="scenario_vix"
        )
        vix_trigger = right.number_input(
            "VIX alert threshold", 0.0, 150.0, 25.0, 1.0, key="scenario_vix_limit"
        )
        result = preview_monitoring(fx, vix, fx_trigger, vix_trigger)
        status = "Alert triggered" if result["alert"] else "Below both thresholds"
        details = " · ".join(
            f"{label} {'crossed' if result[key] else 'below threshold'}"
            for key, label in (("rupee", "USD/INR"), ("vix", "VIX"))
        )
        st.write(f"**{status}** · {details}")
    st.caption(
        "This illustrative alert triggers if either input meets its threshold. The audited "
        "hedge rule instead combines a trailing rupee move with recent crude shocks. "
        "The preview produces no trade or estimated return."
    )


def _spread(filters: Filters) -> None:
    st.subheader("Nifty 500 vs Nifty 50 return spread")
    basis = filters.index.rsplit("_", 1)[-1]
    broad, large = f"r_n500_{basis}", f"r_n50_{basis}"
    result = call("get_data", **filters.returns, columns=[broad, large])
    pairs = [
        (row["date"], row[broad] - row[large])
        for row in result["data"]
        if row[broad] is not None and row[large] is not None
    ]
    st.caption(
        f"{FREQUENCIES[filters.freq]} · {basis.upper()} · "
        "Nifty 500 minus Nifty 50 on common observations, using log returns × 100."
    )
    for warning in result["warnings"]:
        st.caption(warning)
    if not pairs:
        st.info("No paired returns for this selection.")
        return
    dates, spread = zip(*pairs, strict=True)
    st.metric(
        "Average return spread",
        f"{number(sum(spread) / len(spread), signed=True)} pp",
        f"{len(spread):,} paired observations",
        delta_color="off",
    )
    figure = go.Figure(
        go.Bar(
            x=dates,
            y=spread,
            marker_color="#147a73",
            hovertemplate="%{x}<br>%{y:+.2f} percentage points<extra></extra>",
        )
    )
    figure.update_yaxes(title="Return spread, percentage points")
    chart(
        figure,
        "nifty_return_spread",
        height=260,
        alt="Nifty 500 minus Nifty 50 log returns for the selected periods.",
    )


def _audited_decisions() -> None:
    st.caption("Published out-of-sample tests on the fixed holdout.")
    shock, model = st.columns(2)
    with shock, st.container(border=True):
        st.subheader("Shock study")
        path = HOLDOUT / "shock_study.json"
        if path.is_file():
            result = json.loads(path.read_text(encoding="utf-8"))
            gate = result["gate"]
            values = gate["values"]
            risk = {"ci_lo": values["rd_ci_lo"], "ci_hi": values["rd_ci_hi"]}
            st.metric(
                "Next-week loss-risk difference", f"{number(values['rd_pp'], signed=True)} pp"
            )
            st.caption(
                f"95% likely range {interval(risk)} pp · {values['n_episodes']} trigger episodes · "
                f"{result['eval_start']} to {result['eval_end']}"
            )
            st.write(gate["language"])
        else:
            st.info("The published shock study is unavailable locally.")
    with model, st.container(border=True):
        st.subheader("Downside model")
        path = HOLDOUT / "downside_model.json"
        if path.is_file():
            results = json.loads(path.read_text(encoding="utf-8"))
            st.caption(
                "Nifty total returns · incremental Brier skill over equity volatility alone."
            )
            for index, result in results.items():
                evaluation = result["evaluations"]["holdout"]
                estimate = evaluation["estimates"]["bss_vs_vol"]
                verdict = evaluation["verdict"].replace("_", " ").capitalize()
                st.write(f"**{name(index + '_tri')}** · {verdict}")
                st.caption(
                    f"Brier skill {number(estimate['point'] * 100, signed=True)}% · "
                    f"95% likely range {interval(estimate, scale=100, suffix='%')} · "
                    f"n = {estimate['n']:,}"
                )
        else:
            st.info("The published downside model is unavailable locally.")


def hedge_view(filters: Filters) -> None:
    _spread(filters)
    _audited_decisions()
    with st.spinner("Loading hedge evidence…"):
        _comparison(filters)
    _simulator()


@st.cache_data(show_spinner=False, max_entries=32)
def _sha256(path: Path, modified: int, size: int) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _digest(path: Path) -> dict[str, str]:
    stat = path.stat()
    return {"File": path.name, "SHA-256": _sha256(path, stat.st_mtime_ns, stat.st_size)}


def _refresh() -> None:
    st.subheader("Data refresh")
    st.caption(
        "Fetch EIA Brent and Federal Reserve H.10 USD/INR / Broad USD vintages. "
        "Downloads are registered as local raw inputs. Rebuild the compiled panel "
        "through the existing ingest and align workflow to apply them to analysis."
    )
    vix = st.checkbox("Include the Cboe VIX personal-use copy", value=False, key="refresh_vix")
    if st.button("Check and fetch public files", key="fetch_public"):
        try:
            with st.spinner("Checking publisher files…"):
                imported = fetch_public(include_vix=vix)
                st.session_state["refresh_files"] = [_digest(path) for path in imported]
            st.success("Public files checked and new vintages registered.")
        except (OSError, ValueError, requests.RequestException) as error:
            st.error(f"Public refresh could not finish. {error}")
    if st.session_state.get("refresh_files"):
        st.dataframe(st.session_state["refresh_files"], hide_index=True)
    st.markdown("**Manual NSE CSV**")
    upload = st.file_uploader(
        "Inspect a manually downloaded NSE CSV",
        type=["csv"],
        help="Use the official NSE Indices download. This preview stays "
        "in the current session and does not change the aligned panel.",
    )
    if upload is not None:
        try:
            header = next(csv.reader(io.StringIO(upload.getvalue().decode("utf-8-sig"))))
            if not header:
                raise ValueError("The CSV header is empty.")
        except (StopIteration, UnicodeError, ValueError, csv.Error):
            st.error("Could not read a UTF-8 CSV header.")
        else:
            st.write(f"{len(header)} columns detected in {upload.name}.")
            st.dataframe({"Column header": header}, hide_index=True)
    st.caption(
        "NSE files are downloaded manually under NSE Indices terms. "
        "Automated NSE fetching is disabled."
    )


def _aligned_data(filters: Filters) -> None:
    st.subheader("Aligned market data")
    st.caption(
        f"{FREQUENCIES[filters.freq]} · raw levels, log returns × 100 and source file/row "
        "references. Lower-frequency provenance identifies the closing level. "
        "Gap days are available on the daily grid."
    )
    result = call("get_data", **filters.returns, include_provenance=True)
    if result.get("data"):
        data = pd.DataFrame(result["data"])
        defaults = [
            "date",
            *filters.oils,
            "usdinr",
            filters.index,
            "gap_days",
            "period",
            "base_date",
            *(f"r_{s}" for s in (*filters.oils, "usdinr", filters.index)),
            *(f"src_{s}" for s in (*filters.oils, "usdinr", filters.index)),
        ]
        selected = st.multiselect(
            "Visible columns",
            data.columns.tolist(),
            default=[s for s in defaults if s in data],
            key=f"visible_{filters.freq}_{filters.index}_{filters.crude}",
        )
        visible = data.loc[:, list(dict.fromkeys(["date", *selected]))]
        st.dataframe(visible, hide_index=True, height=430)
        st.download_button(
            "Download displayed CSV",
            data=visible.to_csv(index=False).encode("utf-8"),
            file_name=f"aligned_{filters.freq}_{filters.start}_{filters.end}.csv",
            mime="text/csv",
            on_click="ignore",
        )
    else:
        st.info(result["summary"])


def data_view(filters: Filters) -> None:
    st.caption("Inspect aligned observations, verify source files, or refresh public inputs.")
    aligned = st.expander("Aligned market data and download", key="aligned_data", on_change="rerun")
    if aligned.open:
        with aligned:
            _aligned_data(filters)
    with st.expander("Source files and SHA-256 fingerprints"):
        compiled = [paths.FINAL_DIR / f"dataset_daily.{ext}" for ext in ("parquet", "csv")]
        files = [path for path in compiled if path.is_file()]
        if paths.RAW_MANIFEST_CSV.is_file():
            files.append(paths.RAW_MANIFEST_CSV)
        if files:
            st.dataframe([_digest(path) for path in files], hide_index=True)
        if paths.FACTS_LOCK_JSON.is_file():
            lock = json.loads(paths.FACTS_LOCK_JSON.read_text(encoding="utf-8"))
            st.code(f"Facts SHA-256  {lock['sha256']}", language=None, wrap_lines=True)
        st.caption("The dataset excludes positioning, intraday volume, and foreign flows / FPI.")
    with st.expander("Public refresh and manual NSE inspection"):
        _refresh()
