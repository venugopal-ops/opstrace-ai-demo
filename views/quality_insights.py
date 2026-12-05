"""
OpsTrace AI - Quality Insights page (Step 2 QA trend dashboard; moved in Phase 3a; restyled in Step 8b)

This file is the web page only. Every number comes from analysis.py, exactly as before the
Step 8b restyle: the same filter_data, compare_windows and weekly_trend calls with the same
arguments. views/quality_insights_content.py only chooses wording and layout for those figures.
It reads the linked synthetic QA file, data/lending/qa_evaluations.csv (via analysis.py), whose
reviews are linked to synthetic conversations, synthetic loans or applications, and fictional
evaluators. It never reads any ANSWER_KEY.md.

The page keeps its own fixed windows (Last 4 weeks vs previous 8 weeks); the app-wide
reporting-period setting does not apply to it. Step 8b changed presentation only: filters moved
from the sidebar into the page's filter row, the six figures are Blue & Violet tiles, and the
charts use the shared chart style. Checked by dev/check_quality_page.py.
"""

import plotly.graph_objects as go
import streamlit as st

import analysis as a
import ui
from views import quality_insights_content as content

CONFIG = {"displayModeBar": False}


@st.cache_data
def get_data():
    return a.load_data()


df = get_data()
ALL_WEEKS = sorted(df["Week Start"].unique())

# ---- 1. Header and synthetic-data notice ---------------------------------------------------
ui.page_header(content.PAGE_TITLE, content.header_period())
st.markdown(f'<div class="ot-panel ot-muted" style="font-size:12.5px;margin-bottom:10px">'
            f'{ui._e(content.SYNTHETIC_NOTICE)}</div>', unsafe_allow_html=True)

# ---- 2. Filter row (the same filters as before, moved out of the sidebar) ---------------------
f1, f2, f3, f4, f5, f6 = st.columns(6)
with f1:
    supervisors = st.multiselect("Supervisor", sorted(df["Supervisor Name"].unique()), key="qa_supervisors",
                                 placeholder="All supervisors", label_visibility="collapsed")
# The agent list narrows to the chosen supervisors' teams. Remove any agent chosen earlier who no
# longer belongs to the list.
agent_options = sorted(a.filter_data(df, supervisors=supervisors)["Agent Name"].unique())
if "qa_agents" in st.session_state:
    st.session_state["qa_agents"] = [x for x in st.session_state["qa_agents"] if x in agent_options]
with f2:
    agents = st.multiselect("Agent", agent_options, key="qa_agents", placeholder="All agents",
                            label_visibility="collapsed")
with f3:
    lobs = st.multiselect("LOB / Campaign", sorted(df["LOB / Campaign"].unique()), key="qa_lobs",
                          placeholder="All LOBs", label_visibility="collapsed")
with f4:
    channels = st.multiselect("Channel", sorted(df["Channel"].unique()), key="qa_channels",
                              placeholder="All channels", label_visibility="collapsed")
with f5:
    ctq_choice = st.selectbox("CTQ category", [content.ALL_CTQ] + a.CTQ_CATEGORIES, key="qa_ctq",
                              label_visibility="collapsed")
with f6:
    risk_choice = st.selectbox("Risk item", [content.ALL_RISK] + a.RISK_ITEMS, key="qa_risk",
                               label_visibility="collapsed")

ctq_category = None if ctq_choice == content.ALL_CTQ else ctq_choice
risk_item = None if risk_choice == content.ALL_RISK else risk_choice

filtered = a.filter_data(df, supervisors, agents, lobs, channels)
st.markdown(f'<div class="ot-filter-note">{ui._e(content.filter_note(len(filtered), len(df)))}</div>',
            unsafe_allow_html=True)

if filtered.empty:
    ui.notice("No evaluations match these filters. Try removing a filter.")
    st.stop()

comparison = a.compare_windows(filtered, ctq_category, risk_item)
trend = a.weekly_trend(filtered, ctq_category, risk_item, ALL_WEEKS)

# ---- 3. Six tiles, small-sample notes, and the counts behind them ------------------------------
ui.kpi_row(content.kpi_tiles(comparison))
for note in content.low_volume_notes(comparison):
    ui.notice(note)
ui.section_title("Counts behind the figures", "both windows")
ui.compact_table(*content.counts_rows(comparison, ctq_category, risk_item))
st.markdown(f'<div class="ot-filter-note" style="color:#7D84A8;margin:6px 0 0">{ui._e(content.SCORE_NOTE)}</div>',
            unsafe_allow_html=True)

# ---- 4. Weekly trends (each point is one week, Monday to Sunday) --------------------------------
st.markdown('<div style="height:14px"></div>', unsafe_allow_html=True)
previous, last = content.chart_windows()
titles = content.chart_titles(ctq_category, risk_item)


def rate_chart(rate_column, count_column, denominator_column, denominator_label, title):
    fig = go.Figure(go.Scatter(
        x=trend["Week Start"], y=trend[rate_column], mode="lines+markers", name=rate_column, connectgaps=False,
        customdata=trend[[count_column, denominator_column]],
        hovertemplate=("Week of %{x|%d %b %Y}<br>%{y:.1%}<br>%{customdata[0]} of %{customdata[1]} "
                       + denominator_label + "<extra></extra>")))
    fig = ui.style_chart(fig, title, height=260, previous=previous, last=last, percent=True)
    fig.update_yaxes(tickformat=".1%")
    return fig


def score_chart():
    fig = go.Figure()
    for column in ["Avg Evaluation Score", "Avg Final Score"]:
        fig.add_trace(go.Scatter(
            x=trend["Week Start"], y=trend[column], mode="lines+markers", name=column, connectgaps=False,
            customdata=trend[["Evaluations"]],
            hovertemplate=("Week of %{x|%d %b %Y}<br>%{y:.2f}<br>%{customdata[0]} evaluations<extra>" + column
                           + "</extra>")))
    fig = ui.style_chart(fig, titles["scores"], height=260, previous=previous, last=last)
    fig.update_layout(legend=dict(x=1, xanchor="right", y=1.02, yanchor="bottom"))   # clear of the title
    fig.update_yaxes(rangemode="normal")
    return fig


c1, c2 = st.columns(2)
with c1:
    st.plotly_chart(rate_chart("CTQ Poor Rating Rate", "CTQ Poor Ratings", "CTQ Ratings", "CTQ ratings",
                               titles["ctq"]), width="stretch", config=CONFIG)
with c2:
    st.plotly_chart(rate_chart("Risk Item Failure Rate", "Risk Fails", "Applicable Risk Checks",
                               "applicable risk checks", titles["risk"]), width="stretch", config=CONFIG)
c3, c4 = st.columns(2)
with c3:
    st.plotly_chart(rate_chart("Evaluation-Level Risk Exception Rate", "Risk Exceptions", "Evaluations",
                               "evaluations", titles["exception"]), width="stretch", config=CONFIG)
with c4:
    st.plotly_chart(score_chart(), width="stretch", config=CONFIG)
st.markdown(f'<div class="ot-period-key"><span><i style="background:rgba(125,132,168,.35)"></i>Previous 8 weeks: '
            f'{content.PREVIOUS_8_LABEL}</span><span><i style="background:rgba(139,92,246,.45)"></i>Last 4 weeks: '
            f'{content.LAST_4_LABEL}</span><span>Each point is one week (Monday to Sunday)</span></div>',
            unsafe_allow_html=True)

# ---- 5. How to read this page, and the underlying data -------------------------------------------
with st.expander("How to read this page"):
    st.markdown(
        "- **Poor quality ratings** (CTQ Poor Rating Rate; CTQ = critical-to-quality categories) = "
        "Poor ratings (1) / CTQ ratings given.\n"
        "- **Risk item failures** (Risk Item Failure Rate) = Fail / (Pass + Fail). N/A is excluded.\n"
        "- **Risk exceptions** (Evaluation-Level Risk Exception Rate) = evaluations with at least one "
        "applicable Fail / evaluations.\n"
        "- **Change** is shown in percentage points (pts): 7.4% to 10.1% is +2.7 pts. "
        "For the three rates, red means the rate went up (worse) and green means it went down.\n"
        f"- **Small sample** notes appear when a metric's own denominator is below "
        f"{a.LOW_VOLUME_MIN} in either window.\n"
        "- This page uses its own fixed windows (last 4 weeks vs previous 8 weeks); the reporting-period "
        "setting of the other pages does not apply here.\n"
        "- This page shows *what changed and when*. It does not yet flag changes formally "
        "or suggest causes."
    )

with st.expander(f"Show the underlying evaluations ({len(filtered):,} rows)"):
    st.dataframe(filtered.drop(columns=["Week Start"]), width="stretch", hide_index=True)
