"""
OpsTrace AI - Acquisition & Application page (Step 6a)

Website visits, application starts, completion and drop-off for the selected reporting
period (Month to date by default, Last 4 weeks as the alternative), with Campaign,
Traffic source and Device filters that apply to this page only. Display only: every
figure comes from acquisition_metrics.py, and views/acquisition_content.py turns those
figures into tiles, rows and chart series. Nothing here reads an answer key.

Layout (docs/DESIGN.md section 9.5): header with period selector, filter bar, six KPI
tiles, drop-off by step (Mobile vs Desktop), campaign table, weekly conversion trend.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import acquisition_metrics as am
import lending_metrics as lm
import ui
from views import acquisition_content as content


@st.cache_data(show_spinner=False)
def get_data():
    return lm.load_data(), am.load_campaigns()


@st.cache_data(show_spinner="Calculating figures...")
def get_acquisition(mode, campaign, source, device):
    d, campaigns = get_data()
    return am.acquisition(d, campaigns, lm.reporting_period(mode),
                          {"campaign": campaign, "source": source, "device": device})


d, campaigns = get_data()

# ---- 1. Header: title, period, selector, badge; then the filter bar -----------------------
left, right = st.columns([0.74, 0.26], vertical_alignment="center")
with right:
    mode = ui.period_selector()
period = lm.reporting_period(mode)
with left:
    ui.page_header(content.PAGE_TITLE, content.header_period(period))
if period["warning"]:
    ui.notice(period["warning"])

# Campaign choices follow the traffic source chosen (read before the filters are drawn).
source = st.session_state.get("ot_acq_source")
options = am.filter_options(d, campaigns, None if source == ui.FILTER_ALL else source)
filters = ui.filter_bar(content.filters_spec(options), "acq")
a = get_acquisition(mode, filters["campaign"], filters["source"], filters["device"])
note = content.filter_note(filters, options)
if note:
    st.markdown(f'<div class="ot-filter-note">{ui._e(note)}</div>', unsafe_allow_html=True)

if not content.has_data(a):
    ui.notice("No website visits match these filters in this period. Choose a different combination.")
    st.stop()

# ---- 2. KPI tiles ----------------------------------------------------------------------
ui.kpi_row(content.kpi_tiles(a))
st.markdown(f'<div class="ot-filter-note" style="color:#7D84A8;margin:-4px 0 10px">{ui._e(content.starts_identity(a))}</div>',
            unsafe_allow_html=True)                          # Amendment MR-1: started = submitted + not submitted

# ---- 3. Drop-off by step, then the campaign table ---------------------------------------
ui.section_title("Drop-off by application step", content.dropoff_subtitle(period))
fig = go.Figure()
for device, steps, shares, previous, stopped, started in content.dropoff_series(a):
    fig.add_bar(x=steps, y=shares, name=f"{device} ({started:,} started)", customdata=list(zip(stopped, previous)),
                hovertemplate=(f"<b>{device}</b> · %{{x}}<br>%{{y:.1%}} stopped here (%{{customdata[0]:,}} of "
                               f"{started:,})<br>Comparison period: %{{customdata[1]:.1%}}<extra></extra>"))
fig.update_layout(barmode="group", bargap=0.4, bargroupgap=0.08, barcornerradius=4, hovermode="closest")
fig.update_traces(marker_line_width=0)
st.plotly_chart(ui.style_chart(fig, height=260, percent=True), width="stretch", config={"displayModeBar": False})

ui.section_title("Campaigns", content.campaign_subtitle(period))
ui.compact_table(*content.campaign_rows(a))

# ---- 4. Weekly conversion trend (the page ends here) -------------------------------------
st.markdown('<div style="height:14px"></div>', unsafe_allow_html=True)
comparison, current = content.chart_periods(period)
w = a["weekly"]
c1, c2 = st.columns(2)
for column, (field, base, title) in zip((c1, c2), (("Visit to start", "Visits", "Visit → start, by week of visit"),
                                                   ("Start to complete", "Starts", "Start → complete, by week started"))):
    with column:
        # Each week is plotted at its middle (start + 3 days), as on the Business Overview.
        fig = go.Figure(go.Scatter(x=w["Week Start"] + pd.Timedelta(days=3), y=w[field], mode="lines+markers",
                                   name=title, customdata=list(zip(w["Week Start"], w[base])),
                                   hovertemplate=f"Week of %{{customdata[0]|%d %b %Y}}<br>%{{y:.1%}} of "
                                                 f"%{{customdata[1]:,}} {base.lower()}<extra></extra>"))
        st.plotly_chart(ui.style_chart(fig, title, previous=comparison, last=current, percent=True),
                        width="stretch", config={"displayModeBar": False})
comparison_text, current_text = content.chart_key(period)
st.markdown(f'<div class="ot-period-key"><span><i style="background:rgba(125,132,168,.35)"></i>{comparison_text}</span>'
            f'<span><i style="background:rgba(139,92,246,.45)"></i>{current_text}</span></div>', unsafe_allow_html=True)
