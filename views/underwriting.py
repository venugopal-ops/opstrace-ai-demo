"""
OpsTrace AI - Underwriting & Decisioning page (Step 6b)

Decisions, approvals, pending applications and manual-review turnaround for the selected
reporting period (Month to date by default, Last 4 weeks as the alternative), with
Traffic source, Device and Verification type filters that apply to this page only.
Display only: every figure comes from underwriting_metrics.py, and
views/underwriting_content.py turns those figures into tiles and chart series. Nothing
here reads an answer key.

Layout (docs/DESIGN.md section 9.5.2): header with period selector, filter bar, six KPI
tiles, pending applications (by age and by reason), decline reasons, two weekly charts.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import lending_metrics as lm
import ui
import underwriting_metrics as um
from views import underwriting_content as content

CONFIG = {"displayModeBar": False}


@st.cache_data(show_spinner=False)
def get_data():
    return lm.load_data()


@st.cache_data(show_spinner="Calculating figures...")
def get_underwriting(mode, source, device, verification):
    return um.underwriting(get_data(), lm.reporting_period(mode),
                           {"source": source, "device": device, "verification": verification})


def hbar(labels, values, hover, customdata, height):
    """A single-series horizontal bar chart, largest at the top."""
    fig = go.Figure(go.Bar(x=values, y=labels, orientation="h", customdata=customdata, hovertemplate=hover,
                           marker_line_width=0))
    fig.update_layout(bargap=0.45, hovermode="closest")
    fig.update_yaxes(autorange="reversed", automargin=True, gridcolor="rgba(0,0,0,0)")
    fig.update_xaxes(showgrid=True)
    return ui.style_chart(fig, height=height)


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

options = um.filter_options(d)
filters = ui.filter_bar(content.filters_spec(options), "uw")
u = get_underwriting(mode, filters["source"], filters["device"], filters["verification"])
note = content.filter_note(filters, options)
if note:
    st.markdown(f'<div class="ot-filter-note">{ui._e(note)}</div>', unsafe_allow_html=True)

if not content.has_data(u):
    ui.notice("No decisions or pending applications match these filters in this period. Choose a different combination.")
    st.stop()

# ---- 2. KPI tiles ----------------------------------------------------------------------
ui.kpi_row(content.kpi_tiles(u))

# ---- 3. Pending applications: by age and by reason (point in time) ------------------------
ui.section_title("Pending applications", content.pending_subtitle(u))
compared_on = u["kpis"]["pending"]["previous"]["date"]
c1, c2 = st.columns(2)
with c1:
    names, now, before = content.age_series(u)
    fig = go.Figure(go.Bar(x=names, y=now, customdata=before, marker_line_width=0,
                           hovertemplate=(f"<b>%{{x}}</b> since submission<br>%{{y}} pending now<br>"
                                          f"%{{customdata}} on {compared_on.day} {compared_on:%b}<extra></extra>")))
    fig.update_layout(bargap=0.5, hovermode="closest")
    st.plotly_chart(ui.style_chart(fig, "By age (days since submission)", height=240), width="stretch", config=CONFIG)
with c2:
    reasons, now, before = content.reason_series(u)
    st.plotly_chart(hbar(reasons, now, f"<b>%{{y}}</b><br>%{{x}} pending now<br>%{{customdata}} on "
                                       f"{compared_on.day} {compared_on:%b}<extra></extra>", before, 240)
                    .update_layout(title=dict(text="By pending reason", font=dict(size=14, color=ui.INK)),
                                   margin=dict(t=40)),
                    width="stretch", config=CONFIG)

# ---- 4. Decline reasons ----------------------------------------------------------------
ui.section_title("Decline reasons", content.decline_subtitle(u))
reasons, shares, previous, counts = content.decline_series(u)
fig = hbar(reasons, shares, "<b>%{y}</b><br>%{x:.1%} of declines (%{customdata[0]:,})<br>"
                            "Comparison period: %{customdata[1]:.1%}<extra></extra>",
           list(zip(counts, previous)), 230)
fig.update_xaxes(tickformat=".0%")
st.plotly_chart(fig, width="stretch", config=CONFIG)

# ---- 5. Weekly decisions and review turnaround (the page ends here) ------------------------
comparison, current = content.chart_periods(period)
w = u["weekly"]
mid = w["Week Start"] + pd.Timedelta(days=3)          # each week plotted at its middle, as on other pages
c1, c2 = st.columns(2)
with c1:
    fig = go.Figure()
    for status in ("Approved", "Declined"):
        fig.add_bar(x=mid, y=w[status], name=status, customdata=w["Week Start"], marker_line_width=0,
                    hovertemplate=f"Week of %{{customdata|%d %b %Y}}<br>%{{y}} {status.lower()}<extra></extra>")
    fig.update_layout(barmode="stack", bargap=0.25)
    fig = ui.style_chart(fig, "Decisions per week", previous=comparison, last=current)
    # Two series: the legend sits at the top right so it does not run into the title.
    fig.update_layout(legend=dict(x=1, xanchor="right", y=1.02, yanchor="bottom", traceorder="normal"))
    st.plotly_chart(fig, width="stretch", config=CONFIG)
with c2:
    fig = go.Figure(go.Scatter(x=mid, y=w["Review turnaround"], mode="lines+markers", name="Review turnaround",
                               customdata=list(zip(w["Week Start"], w["Reviews ended"])),
                               hovertemplate="Week of %{customdata[0]|%d %b %Y}<br>%{y:.1f} days on average "
                                             "(%{customdata[1]} reviews ended)<extra></extra>"))
    fig.update_yaxes(ticksuffix=" d")
    st.plotly_chart(ui.style_chart(fig, "Manual review turnaround (days), by week ended", previous=comparison,
                                   last=current), width="stretch", config=CONFIG)
comparison_text, current_text = content.chart_key(period)
st.markdown(f'<div class="ot-period-key"><span><i style="background:rgba(125,132,168,.35)"></i>{comparison_text}</span>'
            f'<span><i style="background:rgba(139,92,246,.45)"></i>{current_text}</span></div>', unsafe_allow_html=True)
