"""
OpsTrace AI - component preview (developer tool, Phase 3b)

Shows every shared screen component from ui.py with SAMPLE values, so the look
can be checked without real calculations. It is not part of the app menu and
reads no data files. The sample values are typed in from the approved mockup.

Run from the project folder (its own port, separate from the app):
    .\\.venv\\Scripts\\python.exe -m streamlit run dev/component_preview.py --server.port 8503
"""

import sys
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))   # so "import ui" finds the project file
import ui  # noqa: E402

st.set_page_config(page_title="OpsTrace AI - component preview", layout="wide")
ui.apply_styles()
ui.page_header("Component preview", "<b>sample values</b> &middot; layout test only, not real results")

# 1. Executive brief ---------------------------------------------------------------
ui.section_title("1. Executive brief")
ui.executive_brief([
    ("Business movement", "Loans funded down 44%", "(63 → 35 a week). 30+ days past due down 0.3 pts."),
    ("Biggest concern", "Approved → Funded fell 17.4 pts,", "the largest drop in the funnel."),
    ("Biggest opportunity", None, "Available when problem detection is added."),
])

# 2. KPI row -------------------------------------------------------------------------
ui.section_title("2. KPI row", "percentages, currency, counts and point changes")
ui.kpi_row([
    ui.kpi("Applications started", 296, "count", -0.086, "relative", True, unit="a week", previous=324),
    ui.kpi("Approval rate", 0.326, "pct", -0.053, "pts", True, previous=0.379),
    ui.kpi("Loans funded", 35, "count", -0.44, "relative", True, unit="a week", previous=63, decimals=0,
           pill="+40 still in progress"),
    ui.kpi("New loan funding", 1_720_000, "currency", -0.48, "relative", True, note="26 Oct – 22 Nov"),
    ui.kpi("Outstanding principal", 65_100_000, "currency", -0.022, "relative", None, note="as of 22 Nov"),
    ui.kpi("30+ days past due", 0.029, "pct", -0.003, "pts", False, previous=0.033),
])

# 3. Funnel --------------------------------------------------------------------------
ui.section_title("3. Lending funnel")
ui.funnel(
    [("Website visits", 9392), ("Applications started", 1183), ("Applications completed", 684),
     ("Approved", 223), ("Funded", 141)],
    [(0.126, -0.008), (0.578, -0.0594), (0.326, -0.053), (0.632, -0.1744)],
    subtitle="last 4 weeks · % of the previous stage",
)

# 4. Business-area cards -------------------------------------------------------------
ui.section_title("4. Business-area cards", "two measurements each")
M = ui.area_metric
ui.area_cards([
    ui.area_card("Acquisition", [M("Visits a week", 2348, "count", -0.029, "relative", None),
                                 M("Mobile drop-off", 0.320, "pct", 0.155, "pts", False)], "attention", "#"),
    ui.area_card("Underwriting", [M("Decisions a week", 158, "count", -0.23, "relative", True, change_decimals=0),
                                  M("Review turnaround", 3.4, "days", 1.9, "days", False)], "attention", "#"),
    ui.area_card("Funding", [M("Payout success", 0.887, "pct", -0.073, "pts", True),
                             M("Direct-pay funding time", 9.7, "days", 4.3, "days", False)], "attention", "#"),
    ui.area_card("Portfolio health", [M("60+ days past due", 0.011, "pct", -0.001, "pts", False),
                                      M("Charge-offs a week", 5.2, "count", -0.2, "count", None, 1, 1)], "stable", "#"),
])
ui.area_cards([
    ui.area_card("Collections", [M("Promises kept", 0.524, "pct", -0.035, "pts", True),
                                 M("Assistance routing time", 4.6, "days", 3.3, "days", False)], "attention", "#"),
    ui.area_card("Customer servicing", [M("Repeat contacts", 0.129, "pct", 0.025, "pts", False),
                                        M("Complaints per 1,000 contacts", 31.9, "count", 7.7, "count", False, 1, 1)],
                 "attention", "#"),
    ui.area_card("Quality", [M("Poor skill ratings", 0.087, "pct", 0.019, "pts", False),
                             M("Compliance exceptions", 0.100, "pct", 0.0, "pts", False)], "attention", "#"),
], columns=3)

# 5. Charts --------------------------------------------------------------------------
ui.section_title("5. Chart style", "grey = comparison period, violet tint = current period")
weeks = list(range(1, 27))
funded = [8, 47, 53, 61, 72, 89, 60, 43, 56, 74, 71, 56, 52, 75, 55, 72, 58, 75, 73, 51, 62, 59, 39, 29, 31, 42]
dpd = [.0264, .0281, .0273, .0272, .0271, .0275, .0282, .030, .031, .0306, .0309, .0337, .0312, .033, .0323,
       .0348, .0338, .0355, .034, .0308, .029, .0308, .0305, .0289, .0279, .0305]
c1, c2 = st.columns(2)
with c1:
    fig = go.Figure(go.Bar(x=weeks, y=funded, name="Loans funded",
                           hovertemplate="Week %{x}<br>%{y} loans funded<extra></extra>"))
    st.plotly_chart(ui.style_chart(fig, "Loans funded per week", previous=(14.5, 22.5), last=(22.5, 26.5)),
                    width="stretch")
with c2:
    fig = go.Figure(go.Scatter(x=weeks, y=dpd, mode="lines+markers", name="30+ days past due",
                               hovertemplate="Week %{x}<br>%{y:.1%} of active loans<extra></extra>"))
    st.plotly_chart(ui.style_chart(fig, "30+ days past due", previous=(14.5, 22.5), last=(22.5, 26.5),
                                   percent=True), width="stretch")

# 6. Actual / Estimate / Realised ---------------------------------------------------
ui.section_title("6. Actual, estimate and realised")
st.markdown(
    f"{ui.kind_label('actual')} {ui.value_box('mobile drop-off', 'actual', '16.5% → 32.0%')} &nbsp; "
    f"{ui.kind_label('estimate')} {ui.value_box('per 4 weeks', 'estimate', '+23 loans')} &nbsp; "
    f"{ui.kind_label('realised')} {ui.value_box('after implementation', 'realised', 'not yet measured')}",
    unsafe_allow_html=True)
ui.kind_legend()

# 7. Compact table -------------------------------------------------------------------
ui.section_title("7. Compact table", "read-only; sorting and row selection come with step 9")
H = ui.Html
ui.compact_table(
    ["#", "Opportunity", "Evidence", "Priority", "Proposed solution", "Full opportunity"],
    [["1", H("<b>Mobile application drop-off</b><div class='ot-sub2'>Acquisition</div>"),
      "16.5% → 32.0%", H(ui.priority_pill("high")), "Fix the mobile bank & income step",
      H(ui.value_box("/ 4 weeks", "estimate", "+23 loans"))],
     ["2", H("<b>Rejected bank payouts</b><div class='ot-sub2'>Funding</div>"),
      "2.1% → 8.6%", H(ui.priority_pill("medium")), "Check bank details when entered",
      H(ui.value_box("/ 4 weeks", "estimate", "+6 loans"))],
     ["3", H("<b>Broken payment promises</b><div class='ot-sub2'>Collections</div>"),
      "60.1% → 31.7%", H(ui.priority_pill("low")), "Review promise terms & coaching",
      H(ui.value_box("/ 4 weeks", "estimate", "+12 kept"))]],
)
