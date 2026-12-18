"""
OpsTrace AI - Customer Servicing page (Step 7b)

Contacts, resolution, repeat contacts and complaints for the selected reporting period
(Month to date by default, Last 4 weeks as the alternative), with Channel, Team and Contact
reason filters that apply to this page only. Display only: every figure comes from
servicing_metrics.py, and views/servicing_content.py turns those figures into tiles, rows
and chart series. Nothing here reads an answer key.

Layout (docs/DESIGN.md section 9.5.4): header with period selector, filter bar, six KPI
tiles, contacts by reason and complaint categories, two weekly charts.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import lending_metrics as lm
import servicing_metrics as sm
import ui
from views import servicing_content as content

CONFIG = {"displayModeBar": False}


@st.cache_data(show_spinner=False)
def get_data():
    return lm.load_data()


@st.cache_data(show_spinner="Calculating figures...")
def get_servicing(mode, channel, team, reason):
    return sm.servicing(get_data(), lm.reporting_period(mode), {"channel": channel, "team": team, "reason": reason})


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

filters = ui.filter_bar(content.filters_spec(sm.filter_options(d)), "svc")
s = get_servicing(mode, filters["channel"], filters["team"], filters["reason"])
note = content.filter_note(filters)
if note:
    st.markdown(f'<div class="ot-filter-note">{ui._e(note)}</div>', unsafe_allow_html=True)

if not content.has_data(s):
    ui.notice("No contacts match these filters in this period. Choose a different combination.")
    st.stop()

# ---- 2. KPI tiles ----------------------------------------------------------------------
ui.kpi_row(content.kpi_tiles(s))

# ---- 3. Contacts by reason | complaint categories -------------------------------------------
c1, c2 = st.columns([0.42, 0.58])          # the table needs the extra width to stay on one line per row at 1280px
with c1:
    ui.section_title("Contacts by reason", content.reasons_subtitle(s))
    labels, counts, shares = content.reason_series(s)
    few = len(counts) <= content.FEW_REASONS          # e.g. Team = Collections: only "Past-due payment"
    fig = go.Figure(go.Bar(x=counts, y=labels, orientation="h", customdata=shares, marker_line_width=0,
                           text=content.reason_value_labels(s), textposition="outside", cliponaxis=False,
                           textfont=dict(color=ui.INK if few else ui.INK_2, size=12.5 if few else 12),
                           hovertemplate="<b>%{y}</b><br>%{x:,} contacts (%{customdata[0]:.1%} of all)"
                                         "<br>Comparison period: %{customdata[1]:.1%} of all<extra></extra>"))
    fig.update_layout(bargap=0.4, hovermode="closest")
    fig.update_yaxes(autorange="reversed", automargin=True, gridcolor="rgba(0,0,0,0)")
    if few:
        # Compact style for one to three bars: a slim, rounded bar (not one thick slab), room on the
        # right for the fuller label, and the height fitted to the bars and the table beside it.
        # The label sits inside the bar (white on blue, from the left), so it is never cut off by the
        # narrow column; a bar too short for it gets the label outside automatically.
        fig.update_traces(width=0.5, marker_color=ui.BLUE, textposition="auto", insidetextanchor="start",
                          insidetextfont=dict(color="#FFFFFF", size=12.5), outsidetextfont=dict(color=ui.INK, size=12.5))
        fig.update_layout(barcornerradius=6)
        fig.update_yaxes(tickfont=dict(color=ui.INK, size=12.5))
        fig.update_xaxes(showgrid=True, range=[0, max(counts, default=1) * 1.08])
        height = max(40 + 57 * len(s["complaints"]), 50 + 44 * len(counts))
    else:
        # Unchanged: same height as the complaints table beside it (header + about 57px per two-line
        # row, measured in the browser), so the two panels end level.
        fig.update_xaxes(showgrid=True, range=[0, max(counts, default=1) * 1.15])
        height = max(140, 40 + 57 * len(s["complaints"]), 50 + 32 * len(counts))
    st.plotly_chart(ui.style_chart(fig, height=height), width="stretch", config=CONFIG)
with c2:
    ui.section_title("Complaint categories", content.complaints_subtitle(s))
    ui.compact_table(*content.complaint_rows(s))

# ---- 4. Weekly contacts and repeat-contact rate (the page ends here) -------------------------
st.markdown('<div style="height:14px"></div>', unsafe_allow_html=True)
comparison, current = content.chart_periods(period)
w = s["weekly"]
mid = w["Week Start"] + pd.Timedelta(days=3)          # each week plotted at its middle, as on other pages
c1, c2 = st.columns(2)
with c1:
    fig = go.Figure(go.Bar(x=mid, y=w["Contacts"], name="Contacts", marker_line_width=0, customdata=w["Week Start"],
                           hovertemplate="Week of %{customdata|%d %b %Y}<br>%{y:,} contacts<extra></extra>"))
    st.plotly_chart(ui.style_chart(fig, "Contacts per week", previous=comparison, last=current),
                    width="stretch", config=CONFIG)
with c2:
    if w["Tracked"].sum() == 0:
        # e.g. the Collections or Application Support team: repeats are not recorded for these contacts.
        ui.section_title("Repeat contacts within 7 days")
        # A plain muted panel, not the amber notice: this is missing data, not a warning.
        st.markdown(f'<div class="ot-panel ot-muted" style="font-size:13px">{ui._e(content.REPEAT_CHART_NOT_AVAILABLE)}'
                    '</div>', unsafe_allow_html=True)
    else:
        fig = go.Figure(go.Scatter(x=mid, y=w["Repeat rate"], mode="lines+markers", name="Repeat contacts",
                                   customdata=list(zip(w["Week Start"], w["Repeats"], w["Tracked"])),
                                   hovertemplate="Week of %{customdata[0]|%d %b %Y}<br>%{y:.1%} repeat contacts "
                                                 "(%{customdata[1]:,} of %{customdata[2]:,} tracked)<extra></extra>"))
        st.plotly_chart(ui.style_chart(fig, "Repeat contacts within 7 days (% of tracked contacts)",
                                       previous=comparison, last=current, percent=True),
                        width="stretch", config=CONFIG)
comparison_text, current_text = content.chart_key(period)
st.markdown(f'<div class="ot-period-key"><span><i style="background:rgba(125,132,168,.35)"></i>{comparison_text}</span>'
            f'<span><i style="background:rgba(139,92,246,.45)"></i>{current_text}</span></div>', unsafe_allow_html=True)
