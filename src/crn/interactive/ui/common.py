"""Shared filters, cached tool calls and presentation primitives."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import plotly.graph_objects as go
import streamlit as st

from crn import paths
from crn.interactive.data_access import study_config
from crn.interactive.registry import execute_tool

FX_NOTE = (
    "USD/INR is INR per 1 USD; a positive return means the rupee weakens "
    "(USD/INR ↑ = rupee weaker)."
)
FREQUENCIES = {
    "daily": "Daily",
    "weekly": "Weekly",
    "monthly": "Monthly",
    "annual_fy": "Annual · Indian fiscal year",
    "annual_cy": "Annual · calendar year",
}
INDICES = {
    "n500_tri": "Nifty 500 TRI",
    "n50_tri": "Nifty 50 TRI",
    "n500_pri": "Nifty 500 PRI",
    "n50_pri": "Nifty 50 PRI",
}
CRUDE = {
    "Brent USD": ("brent_usd",),
    "Brent INR": ("brent_inr",),
    "Side-by-side": ("brent_usd", "brent_inr"),
}
NAMES = {
    **INDICES,
    "brent_usd": "Brent USD",
    "brent_inr": "Brent INR",
    "usdinr": "USD/INR",
    "usd_broad": "Broad USD",
}
FULL = "Full sample"
CUSTOM = "Custom"
PRESET = "date_preset"
DATES = "date_range"
DEFAULTS = {
    PRESET: FULL,
    "frequency": "daily",
    "equity": "n500_tri",
    "crude": "Brent USD",
    "window": 60,
    "control": False,
}
PALETTE = ("#147a73", "#986323", "#435cad")
NAN = "—"


@dataclass(frozen=True)
class Filters:
    start: dt.date
    end: dt.date
    freq: str
    index: str
    crude: str
    window: int
    adjust: bool

    @property
    def dates(self) -> dict[str, str]:
        return {"start_date": self.start.isoformat(), "end_date": self.end.isoformat()}

    @property
    def returns(self) -> dict[str, str]:
        return {**self.dates, "freq": self.freq}

    @property
    def oils(self) -> tuple[str, ...]:
        return CRUDE[self.crude]

    @property
    def controls(self) -> list[str]:
        return ["usd_broad"] if self.adjust else []


def _presets(first: dt.date, last: dt.date) -> dict[str, tuple[dt.date, dt.date]]:
    cfg = study_config()

    def bounded(start: dt.date, end: dt.date) -> tuple[dt.date, dt.date]:
        return min(last, max(start, first)), min(last, max(end, first))

    return {
        FULL: (first, last),
        "In-sample (2016–2023)": bounded(cfg.sample.analysis_start, cfg.split.dev_end),
        "Post-2023 (2024–2026)": bounded(cfg.split.holdout_start, last),
        "COVID 2020": bounded(dt.date(2020, 1, 1), dt.date(2020, 12, 31)),
        "2022–23 Oil & Rate Shock": bounded(dt.date(2022, 1, 1), dt.date(2023, 12, 31)),
    }


def _apply_preset(presets: dict[str, tuple[dt.date, dt.date]]) -> None:
    selected = st.session_state[PRESET]
    if selected in presets:
        st.session_state[DATES] = presets[selected]


def _custom_range() -> None:
    st.session_state[PRESET] = CUSTOM


def reset(first: dt.date, last: dt.date) -> None:
    st.session_state.update({**DEFAULTS, DATES: (first, last)})


def sidebar(first: dt.date, last: dt.date) -> Filters | None:
    presets = _presets(first, last)
    for key, value in {**DEFAULTS, DATES: presets[FULL]}.items():
        st.session_state.setdefault(key, value)
    with st.sidebar:
        st.header("Analysis controls")
        st.selectbox(
            "Date preset", [*presets, CUSTOM], key=PRESET, on_change=_apply_preset, args=(presets,)
        )
        dates = st.date_input(
            "Date range",
            min_value=first,
            max_value=last,
            key=DATES,
            format="YYYY-MM-DD",
            on_change=_custom_range,
        )
        freq = st.selectbox(
            "Return frequency",
            tuple(FREQUENCIES),
            format_func=FREQUENCIES.__getitem__,
            key="frequency",
        )
        index = st.selectbox(
            "Equity index", tuple(INDICES), format_func=INDICES.__getitem__, key="equity"
        )
        crude = st.selectbox("Crude view", tuple(CRUDE), key="crude")
        window = st.slider("Rolling window · periods", 20, 252, key="window")
        adjust = st.checkbox(
            "Control for Broad USD Index",
            key="control",
            help="Adjusts the return matrix and regression models. Rolling, regime and lead–lag "
            "charts show the observed pairwise relationships.",
        )
    if not isinstance(dates, tuple) or len(dates) != 2:
        return None
    return Filters(*dates, freq, index, crude, window, adjust)


def name(series: str) -> str:
    return NAMES.get(series.removeprefix("r_"), series)


def number(value: float | None, digits: int = 2, signed: bool = False) -> str:
    if value is None:
        return NAN
    sign = "+" if signed else ""
    return f"{value:{sign},.{digits}f}"


def interval(estimate: dict[str, Any], scale: float = 1, suffix: str = "") -> str:
    floor, ceiling = estimate.get("ci_lo"), estimate.get("ci_hi")
    if floor is None or ceiling is None:
        return "Unavailable"
    return f"{number(floor * scale, signed=True)} to {number(ceiling * scale, signed=True)}{suffix}"


def _revision(path: Path) -> tuple[str, int, int]:
    try:
        stat = path.stat()
    except FileNotFoundError:
        return path.name, 0, 0
    return path.name, stat.st_mtime_ns, stat.st_size


def dataset_revision() -> tuple[tuple[str, int, int], ...]:
    return tuple(
        _revision(paths.FINAL_DIR / file)
        for file in (
            "dataset_daily.parquet",
            "dataset_daily.csv",
            "dataset_daily_native_nse.parquet",
        )
    )


@st.cache_data(show_spinner=False, max_entries=160)
def _tool(
    name: str,
    revision: tuple[tuple[str, int, int], ...],
    arguments: dict[str, Any],
) -> dict[str, Any]:
    return execute_tool(name, arguments, max_items=None)


def call(tool_name: str, **arguments: Any) -> dict[str, Any]:
    return _tool(tool_name, dataset_revision(), arguments)


def chart(figure: go.Figure, key: str, *, height: int = 360, alt: str) -> None:
    figure.update_layout(
        template="plotly_white",
        height=height,
        margin=dict(l=6, r=14, t=14, b=8),
        font=dict(family="Inter, Segoe UI, sans-serif", color="#26364d", size=12),
        paper_bgcolor="#ffffff",
        plot_bgcolor="#ffffff",
        hovermode="closest",
        legend=dict(orientation="h", y=-0.18, x=0, font=dict(size=11)),
    )
    figure.update_xaxes(automargin=True, gridcolor="#e9edf2")
    figure.update_yaxes(automargin=True, gridcolor="#e9edf2", zerolinecolor="#9ba9bc")
    st.plotly_chart(
        figure,
        key=key,
        theme=None,
        alt=alt,
        config={"displaylogo": False, "responsive": True, "scrollZoom": False},
    )


STYLE = """
<style>
.ic-jump { display: flex; flex-wrap: wrap; gap: .35rem 1rem; margin: .5rem 0 1rem; }
.ic-jump a { font-size: .875rem; }
.stApp { --ic-ink:#142540; --ic-teal:#147a73; }
.stAppDeployButton, [data-testid="stAppDeployButton"] { display:none; }
[data-testid="stMainBlockContainer"] { max-width: 1320px; padding-top: 2.2rem; }
[data-testid="stSidebar"] [data-testid="stVerticalBlock"] { gap: .8rem; }
.ic-mode, .ic-fx {
  border-radius: .55rem; padding: .55rem .78rem; line-height:1.45;
  color:#243b53; background:#eef3f8; border:1px solid #d7e1ec;
  font-size:.88rem; margin:0;
}
.ic-fx { background:#edf7f5; border-color:#c6e1dc; color:#164e49; }
.ic-tag { font-weight:700; color:#095e58; }
.ic-answer {
  background:linear-gradient(112deg,#142540,#203e56); color:#f8fbff;
  border-radius:.8rem; padding:1.15rem 1.4rem; margin:.12rem 0 .15rem;
}
.ic-answer p { margin:.3rem 0 0; color:#e2edf6; }
.ic-answer .ic-estimate {font-size:clamp(1.6rem,4vw,2.55rem); font-weight:760; line-height:1.12;}
.ic-answer h2 {color:#f8fbff; font-size:1.02rem; padding:0; margin:0 0 .35rem;}
[data-testid="stMetric"] {border:1px solid #a9bac54d; padding:.65rem .8rem; border-radius:.6rem;}
[data-testid="stMetricValue"] {font-size:clamp(1.12rem,1.8vw,1.6rem);}
[data-testid="stMetricLabel"] p {white-space:normal;}
[role="tablist"] {scrollbar-width:thin;}
@media (max-width: 650px) {
  [data-testid="stMainBlockContainer"] {padding-top:4rem;}
  [data-testid="stMainBlockContainer"] h1 {font-size:2rem; line-height:1.15;}
  .ic-answer {padding:1rem;}
}
</style>
"""
