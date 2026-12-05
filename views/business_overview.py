"""
OpsTrace AI - Business Overview page (Step 5)

Executive business performance for the selected reporting period (Month to date by
default, Last 4 weeks as the alternative). Display only: every figure comes from
lending_metrics.py, and views/business_overview_content.py turns those figures into
tiles, brief messages and cards. Nothing here reads an answer key.

Layout (docs/DESIGN.md section 9.2): header with period selector, executive brief (shown as
three insight cards since Phase 1A), six KPI tiles, five-stage funnel, two weekly charts,
seven business-area cards.
"""

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import lending_metrics as lm
import ui
from findings import get_results                  # the change detector's result, shared (Step 9c)
from views import business_overview_content as content
from views import opportunities_content as findings_text


@st.cache_data(show_spinner=False)
def get_data():
    return lm.load_data()


@st.cache_data(show_spinner="Calculating figures...")
def get_overview(mode):
    o = lm.overview(get_data(), lm.reporting_period(mode))
    return o, lm.brief_facts(o)


# ---- 1. Header: title, period, selector, badge ----------------------------------------
left, right = st.columns([0.74, 0.26], vertical_alignment="center")
with right:
    mode = ui.period_selector()
o, facts = get_overview(mode)
period = o["period"]
with left:
    ui.page_header("Business Overview", content.header_period(period), large=True)    # larger title (this page only)
if period["warning"]:
    ui.notice(period["warning"])

# Change-detector findings (fixed: last 4 weeks vs previous 8, whatever period is selected above)
problems = findings_text.findings(get_results())["problems"]
statuses, _ = content.area_status(problems)

# ---- 2. Insight cards (Phase 1A): movement, concern, opportunity; each card is a link ------
ui.insight_cards(content.insight_cards(o, facts, problems))

# ---- 3. KPI tiles ----------------------------------------------------------------------
ui.kpi_row(content.kpi_tiles(o), phone_columns=2)    # two tiles per row on phone screens (Business Overview only)

# ---- 4. Funnel -------------------------------------------------------------------------
stages, steps, subtitle = content.funnel_parts(o)
ui.funnel(stages, steps, subtitle=subtitle, phone_stack=True,    # stacked on phone screens (Business Overview only)
          captions=content.funnel_captions(o))                  # Amendment MR-1: what each percentage measures
st.markdown(f'<div class="ot-filter-note" style="color:#7D84A8;margin:-6px 0 14px;font-size:12px;line-height:1.5">'
            f'{ui._e(content.funnel_footnote(o))}</div>', unsafe_allow_html=True)

# ---- 5. Two weekly charts --------------------------------------------------------------
comparison, current = content.chart_periods(period)
c1, c2 = st.columns(2)
with c1:
    w = o["weekly_loans_funded"]
    fig = go.Figure(go.Bar(x=w["Week Start"] + pd.Timedelta(days=3), y=w["Loans funded"], name="Loans funded",
                           customdata=w["Week Start"],
                           hovertemplate="Week of %{customdata|%d %b %Y}<br>%{y} loans funded<extra></extra>"))
    st.plotly_chart(ui.style_chart(fig, "Loans funded per week", previous=comparison, last=current),
                    width="stretch", config={"displayModeBar": False})
with c2:
    w = o["weekly_past_due_30"]
    fig = go.Figure(go.Scatter(x=w["Week Ending"], y=w["Share"], mode="lines+markers", name="30+ days past due",
                               hovertemplate="Snapshot %{x|%d %b %Y}<br>%{y:.1%} of active loans<extra></extra>"))
    st.plotly_chart(ui.style_chart(fig, "30+ days past due (% of active loans)", previous=comparison, last=current,
                                   percent=True), width="stretch", config={"displayModeBar": False})
comparison_text, current_text = content.chart_key(period)
st.markdown(f'<div class="ot-period-key"><span><i style="background:rgba(125,132,168,.35)"></i>{comparison_text}</span>'
            f'<span><i style="background:rgba(139,92,246,.45)"></i>{current_text}</span></div>', unsafe_allow_html=True)

# ---- 6. Performance by business area (the page ends here) --------------------------------
ui.section_title("Performance by business area", period["comparison_label"].replace("vs", "compared with"))
st.markdown(f'<div class="ot-filter-note" style="color:#7D84A8;margin:-2px 0 8px">{ui._e(content.LABEL_WINDOW_NOTE)}</div>',
            unsafe_allow_html=True)
first, second = content.area_cards(o, statuses)
ui.area_cards(first, columns=4)
ui.area_cards(second, columns=3)
