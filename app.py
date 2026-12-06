"""Launch with uv run streamlit run app.py."""

from html import escape

import streamlit as st

from crn.interactive.data_access import load_daily_panel
from crn.interactive.ui import chat, committee, evidence, operations
from crn.interactive.ui.common import (
    FREQUENCIES,
    FX_NOTE,
    INDICES,
    STYLE,
    call,
    reset,
    sidebar,
)

st.set_page_config(page_title="Investment Committee Workbench", layout="wide")
st.html(STYLE)
st.title("Investment Committee Workbench")

try:
    panel = load_daily_panel()
except (FileNotFoundError, ValueError) as error:
    st.error(str(error))
    st.stop()

first, last = panel["date"].min().date(), panel["date"].max().date()
filters = sidebar(first, last)
if filters is None:
    st.info("Choose an end date to complete the range.")
    st.stop()

selection = call("get_data", **filters.returns, columns=[f"r_{filters.index}"])
meta = selection["metadata"]
count = sum(row[f"r_{filters.index}"] is not None for row in selection["data"])
sample = {
    "in_sample": "In-sample",
    "post_2023": "Out-of-sample",
    "full_sample": "Mixed",
    "no_data": "No observations",
}.get(meta["sample_split"], "Mixed")
mode, reset_button = st.columns([5, 1], vertical_alignment="center")
with mode:
    st.html(
        f'<p class="ic-mode"><span class="ic-tag">{sample}</span> · '
        f"{filters.start:%d %b %Y} – {filters.end:%d %b %Y} · n = {count:,} returns · "
        f"{escape(FREQUENCIES[filters.freq])} · {escape(INDICES[filters.index])} · "
        f"{escape(filters.crude)}</p>"
    )
with reset_button:
    st.button("Reset to default", on_click=reset, args=(first, last), width="stretch")
st.html(f'<p class="ic-fx">{escape(FX_NOTE)}</p>')

views = {
    "Committee answer": committee.render,
    "Rolling, regimes & events": evidence.rolling_view,
    "Lead–lag & timing": evidence.timing_view,
    "Hedge & decision": operations.hedge_view,
    "Data & provenance": operations.data_view,
    "AI Analyst": chat.render,
}
for label, tab in zip(
    views, st.tabs(tuple(views), key="workbench_tab", on_change="rerun"), strict=True
):
    if tab.open:
        with tab:
            views[label](filters)
