"""
OpsTrace AI - Funding page (Step 7a)

From accepted offer to money paid out, for the selected reporting period (Month to date by
default, Last 4 weeks as the alternative), with Disbursement method and Loan purpose
filters that apply to this page only. Display only: every figure comes from
funding_metrics.py, and views/funding_content.py turns those figures into tiles and chart
series. Nothing here reads an answer key.

Layout (docs/DESIGN.md section 9.5.3): header with period selector, filter bar, six KPI
tiles, days to fund by method and failures by reason, two weekly charts.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import funding_metrics as fm
import lending_metrics as lm
import ui
from views import funding_content as content

CONFIG = {"displayModeBar": False}


@st.cache_data(show_spinner=False)
def get_data():
    return lm.load_data()


@st.cache_data(show_spinner="Calculating figures...")
def get_funding(mode, method, purpose):
    return fm.funding(get_data(), lm.reporting_period(mode), {"method": method, "purpose": purpose})


def hbar(labels, values, hover, customdata, height, title):
    """A single-series horizontal bar chart, largest at the top."""
    fig = go.Figure(go.Bar(x=values, y=labels, orientation="h", customdata=customdata, hovertemplate=hover,
                           marker_line_width=0))
    fig.update_layout(bargap=0.45, hovermode="closest")
    fig.update_yaxes(autorange="reversed", automargin=True, gridcolor="rgba(0,0,0,0)")
    fig.update_xaxes(showgrid=True)
    return ui.style_chart(fig, title, height=height)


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

filters = ui.filter_bar(content.filters_spec(fm.filter_options(d)), "fund")
f = get_funding(mode, filters["method"], filters["purpose"])
note = content.filter_note(filters)
if note:
    st.markdown(f'<div class="ot-filter-note">{ui._e(note)}</div>', unsafe_allow_html=True)

if not content.has_data(f):
    ui.notice("No loans match these filters in this period. Choose a different combination.")
    st.stop()

# ---- 2. KPI tiles ----------------------------------------------------------------------
ui.kpi_row(content.kpi_tiles(f))
st.markdown(f'<div class="ot-filter-note" style="color:#7D84A8;margin:-4px 0 10px">{ui._e(content.SUCCESS_NOTE)}</div>',
            unsafe_allow_html=True)                          # Amendment MR-1: what Funding success counts

# ---- 3. Days to fund by method | failures and cancellations by reason ----------------------
c1, c2 = st.columns(2)
with c1:
    ui.section_title("Days to fund by payment method", f["period"]["label"])
    methods, days, previous, counts = content.method_series(f)
    labels = content.method_labels(f)
    # Display only: blue bars for the current period with the average written at the end,
    # and a small grey marker for the comparison period's average.
    fig = go.Figure()
    fig.add_bar(x=days, y=labels, orientation="h", name="Current period", width=0.46,
                marker=dict(color=ui.BLUE, line_width=0),
                customdata=list(zip(methods, counts, previous)),
                hovertemplate="<b>%{customdata[0]}</b><br>%{x:.1f} days on average · %{customdata[1]:,} loans funded"
                              "<br>Comparison period: %{customdata[2]:.1f} days<extra></extra>")
    fig.add_scatter(x=previous, y=labels, mode="markers", name="Comparison period",
                    marker=dict(symbol="line-ns", size=20, line=dict(width=2.5, color=ui.INK_2)),
                    customdata=methods, hovertemplate="<b>%{customdata}</b><br>Comparison period: %{x:.1f} days"
                                                      "<extra></extra>")
    fig = ui.style_chart(fig, height=230)
    longest = max([v for v in days + previous if v == v] or [1])
    fig.update_layout(hovermode="closest", barcornerradius=4, margin=dict(l=8, r=8, t=30, b=8),
                      legend=dict(x=1, xanchor="right", y=1.02, yanchor="bottom"))
    fig.update_yaxes(autorange="reversed", automargin=True, gridcolor="rgba(0,0,0,0)",
                     tickfont=dict(color=ui.INK_2, size=12.5))
    fig.update_xaxes(range=[0, longest * 1.28], ticksuffix=" d", showgrid=True)
    # Each average is written just beyond its bar or comparison marker, whichever reaches further,
    # so the label never sits on the marker.
    for label, value, before in zip(labels, days, previous):
        fig.add_annotation(x=max(value, before if before == before else 0), y=label, xshift=8, xanchor="left",
                           text=f"<b>{value:.1f} days</b>", showarrow=False, font=dict(color=ui.INK, size=12.5))
    st.plotly_chart(fig, width="stretch", config=CONFIG)
with c2:
    ui.section_title("Failed and cancelled loans", content.failures_subtitle(f))
    labels, now, before = content.failure_series(f)
    fig = hbar(labels, now, "<b>%{y}</b><br>%{x} in the period (%{customdata[0]:.1f} a week)"
                            "<br>Comparison period: %{customdata[1]:.1f} a week<extra></extra>", before, 230, None)
    fig.update_xaxes(tickformat=",d", dtick=1 if max(now, default=0) <= 6 else None)   # whole loans only
    st.plotly_chart(fig, width="stretch", config=CONFIG)

# ---- 4. Weekly amount funded and days to fund (the page ends here) --------------------------
comparison, current = content.chart_periods(period)
w = f["weekly"]
mid = w["Week Start"] + pd.Timedelta(days=3)          # each week plotted at its middle, as on other pages
c1, c2 = st.columns(2)
with c1:
    fig = go.Figure(go.Bar(x=mid, y=w["Amount funded"], name="Amount funded", marker_line_width=0,
                           customdata=list(zip(w["Week Start"], w["Loans funded"])),
                           hovertemplate="Week of %{customdata[0]|%d %b %Y}<br>$%{y:,.0f} funded "
                                         "(%{customdata[1]} loans)<extra></extra>"))
    fig = ui.style_chart(fig, "Amount funded per week", previous=comparison, last=current)
    fig.update_yaxes(tickprefix="$", tickformat="~s")
    st.plotly_chart(fig, width="stretch", config=CONFIG)
with c2:
    fig = go.Figure(go.Scatter(x=mid, y=w["Days to fund"], mode="lines+markers", name="Days to fund",
                               customdata=list(zip(w["Week Start"], w["Loans funded"])),
                               hovertemplate="Week of %{customdata[0]|%d %b %Y}<br>%{y:.1f} days on average "
                                             "(%{customdata[1]} loans)<extra></extra>"))
    fig.update_yaxes(ticksuffix=" d")
    st.plotly_chart(ui.style_chart(fig, "Days to fund (approval to funding), by week funded", previous=comparison,
                                   last=current), width="stretch", config=CONFIG)
comparison_text, current_text = content.chart_key(period)
st.markdown(f'<div class="ot-period-key"><span><i style="background:rgba(125,132,168,.35)"></i>{comparison_text}</span>'
            f'<span><i style="background:rgba(139,92,246,.45)"></i>{current_text}</span></div>', unsafe_allow_html=True)
