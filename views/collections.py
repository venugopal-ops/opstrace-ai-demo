"""
OpsTrace AI - Collections & Recovery page (Step 8a)

Delinquency, collection effectiveness, promises to pay and special events for the selected
reporting period (Month to date by default, Last 4 weeks as the alternative). Delinquency bucket
and Attempt type filters apply to collection attempts; the Event type filter applies to the
special-events table; portfolio figures always cover all accounts. Display only: every figure
comes from collections_metrics.py, and views/collections_content.py turns those figures into
tiles, rows and chart series. Nothing here reads an answer key.

Layout (docs/DESIGN.md section 9.5.5): header with period selector, filter bar, six KPI tiles,
delinquency buckets and special events, two weekly charts.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import collections_metrics as cm
import lending_metrics as lm
import ui
from views import collections_content as content

CONFIG = {"displayModeBar": False}


@st.cache_data(show_spinner=False)
def get_data():
    return lm.load_data()


@st.cache_data(show_spinner="Calculating figures...")
def get_collections(mode, bucket, attempt, event):
    return cm.collections(get_data(), lm.reporting_period(mode), {"bucket": bucket, "attempt": attempt, "event": event})


d = get_data()

# ---- 1. Header: title, period, selector, badge; then the filter bar -----------------------
left, right = st.columns([0.74, 0.26], vertical_alignment="center")
with right:
    mode = ui.period_selector()
period = lm.reporting_period(mode)
with left:
    ui.page_header(content.PAGE_TITLE, content.header_period(period))
if period["warning"]:
    ui.notice(period["warning"])

options = cm.filter_options(d)
filters = ui.filter_bar(content.filters_spec(options), "coll")
c = get_collections(mode, filters["bucket"], filters["attempt"], filters["event"])
note = content.filter_note(filters, options)
if note:
    st.markdown(f'<div class="ot-filter-note">{ui._e(note)}</div>', unsafe_allow_html=True)

if not content.has_data(c):
    ui.notice("No collection attempts match these filters in this period. Choose a different combination.")
    st.stop()

# ---- 2. KPI tiles ----------------------------------------------------------------------
ui.kpi_row(content.kpi_tiles(c))

# ---- 3. Delinquency buckets | special events ------------------------------------------------
compared_on = c["bucket_compared_with"]
c1, c2 = st.columns([0.38, 0.62])          # the six-column events table needs the width at 1280px
with c1:
    ui.section_title("Past-due accounts", content.buckets_subtitle(c))
    labels, accounts, text, shares = content.bucket_series(c)
    fig = go.Figure(go.Bar(x=accounts, y=labels, orientation="h", customdata=shares, marker_line_width=0,
                           text=text, textposition="outside", cliponaxis=False,
                           textfont=dict(color=ui.INK, size=12.5),
                           hovertemplate=("<b>%{y} past due</b><br>%{x:,} accounts (%{customdata[0]:.1%} of active)"
                                          f"<br>On {compared_on.day} {compared_on:%b}: %{{customdata[1]:.1%}} of active"
                                          "<extra></extra>")))
    fig.update_layout(bargap=0.45, hovermode="closest", barcornerradius=4)
    fig.update_yaxes(autorange="reversed", automargin=True, gridcolor="rgba(0,0,0,0)",
                     tickfont=dict(color=ui.INK_2, size=12.5))
    fig.update_xaxes(showgrid=True, range=[0, max(accounts, default=1) * 1.7])
    # Same height as the events table beside it (header + about 57px per two-line row), so the
    # two panels end level.
    height = max(230, 40 + 57 * len(c["events"]))
    st.plotly_chart(ui.style_chart(fig, height=height), width="stretch", config=CONFIG)
with c2:
    ui.section_title("Special events", content.events_subtitle(c))
    ui.compact_table(*content.event_rows(c))

# ---- 4. Weekly amount collected and promises kept (the page ends here) ----------------------
st.markdown('<div style="height:14px"></div>', unsafe_allow_html=True)
comparison, current = content.chart_periods(period)
w = c["weekly"]
mid = w["Week Start"] + pd.Timedelta(days=3)          # each week plotted at its middle, as on other pages
c1, c2 = st.columns(2)
with c1:
    fig = go.Figure(go.Bar(x=mid, y=w["Collected"], name="Collected", marker_line_width=0, customdata=w["Week Start"],
                           hovertemplate="Week of %{customdata|%d %b %Y}<br>$%{y:,.0f} received<extra></extra>"))
    fig = ui.style_chart(fig, "Collected per week (by date received)", previous=comparison, last=current)
    fig.update_yaxes(tickprefix="$", tickformat="~s")
    st.plotly_chart(fig, width="stretch", config=CONFIG)
with c2:
    fig = go.Figure(go.Scatter(x=mid, y=w["Promises kept"], mode="lines+markers", name="Promises kept",
                               customdata=list(zip(w["Week Start"], w["Kept"], w["Resolved promises"])),
                               hovertemplate="Week of %{customdata[0]|%d %b %Y}<br>%{y:.1%} kept "
                                             "(%{customdata[1]:,} of %{customdata[2]:,} due)<extra></extra>"))
    st.plotly_chart(ui.style_chart(fig, "Promises kept (% of promises due), by week of the promise",
                                   previous=comparison, last=current, percent=True), width="stretch", config=CONFIG)
comparison_text, current_text = content.chart_key(period)
st.markdown(f'<div class="ot-period-key"><span><i style="background:rgba(125,132,168,.35)"></i>{comparison_text}</span>'
            f'<span><i style="background:rgba(139,92,246,.45)"></i>{current_text}</span></div>', unsafe_allow_html=True)
