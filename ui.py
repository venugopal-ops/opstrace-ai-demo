"""
OpsTrace AI - shared look and feel (Phase 3a shell + Phase 3b components; Blue & Violet design)

Screen code only (docs/DESIGN.md section 9). This file:
  - styles every page and draws the page header with the "Synthetic data" badge;
  - provides reusable components: KPI row, lending funnel, business-area cards,
    executive brief, section title, compact table, Actual / Estimate / Realised
    styles, and one chart style for Plotly charts.

Rule: components DISPLAY values, they never CALCULATE them. Every number and
every change is worked out elsewhere (the calculation files) and passed in.
Components only format numbers and choose colours.

Value conventions used by all components:
  - percentages are passed as fractions:            0.326  -> "32.6%"
  - percentage-point changes as fraction differences: -0.053 -> "5.3 pts"
  - relative changes as fractions:                  -0.086 -> "8.6%"
  - money in dollars, counts as numbers, durations in days.
"""

import html
import math

import streamlit as st

# Colours from docs/DESIGN.md section 9.1 (Blue & Violet)
BG = "#07080F"
SIDEBAR = "#090B15"
PANEL = "#0E1224"
PANEL_RAISED = "#141A33"
LINE = "rgba(120,132,255,.14)"
LINE_STRONG = "rgba(120,132,255,.28)"
INK = "#ECEEFA"
INK_2 = "#AEB4D0"
INK_3 = "#7D84A8"
BLUE = "#5B7CFF"
VIOLET = "#8B5CF6"
GRADIENT = f"linear-gradient(90deg, {BLUE} 0%, {VIOLET} 100%)"
GOOD = "#34D399"
BAD = "#F2637A"
WARN = "#F5A65B"
SIDEBAR_WIDTH = 244          # px; wide enough for every group heading on one line at 11px

# Page-level styles. Selectors marked "Streamlit" target Streamlit's own page structure
# (data-testid names); if a future Streamlit version renames them, the page still works
# and simply falls back to the plain theme colours.
_CSS = f"""
<style>
/* Page: compact spacing, soft blue/violet glow */
.stApp {{ background: {BG}; background-image: radial-gradient(1100px 380px at 75% -12%, rgba(91,124,255,.10), transparent 60%),
                                              radial-gradient(700px 320px at 0% 100%, rgba(139,92,246,.06), transparent 60%); }}
.block-container {{ padding-top: 3.2rem; padding-bottom: 2rem; }}
[data-testid="stMainBlockContainer"] {{ padding-left: 1.4rem !important; padding-right: 1.4rem !important; max-width: 1600px; }}

/* Headings: smaller and consistent */
h1 {{ font-size: 19px !important; font-weight: 650 !important; padding: 0 !important; }}
h2 {{ font-size: 15px !important; font-weight: 650 !important; }}
h3 {{ font-size: 14px !important; font-weight: 600 !important; }}

/* Sidebar (Streamlit): width, background, group headings on one line */
section[data-testid="stSidebar"] {{ width: {SIDEBAR_WIDTH}px !important; min-width: {SIDEBAR_WIDTH}px !important;
                                    max-width: {SIDEBAR_WIDTH}px !important; background: {SIDEBAR}; border-right: 1px solid {LINE}; }}
[data-testid="stNavSectionHeader"] {{
    font-size: 11px !important; letter-spacing: .01em; text-transform: uppercase; white-space: nowrap;
    color: {INK_3} !important; font-weight: 600; padding: 0 !important; margin-left: -6px; margin-right: -6px;
}}
[data-testid="stNavSectionHeader"] * {{ font-size: 11px !important; letter-spacing: .01em; text-overflow: clip !important; }}
/* Group headings never collapse in OpsTrace AI, so the small collapse arrow is hidden
   (it took 20px and forced the longest heading onto "..."). */
[data-testid="stNavSectionHeader"] [data-testid="stIconMaterial"],
[data-testid="stNavSectionHeader"] > div {{ display: none !important; }}
[data-testid="stNavSectionHeader"] > span {{ flex: 1 1 auto; max-width: none; }}
[data-testid="stSidebarNavLink"] {{ border-radius: 7px; position: relative; }}
[data-testid="stSidebarNavLink"] span {{ font-size: 13px; white-space: nowrap; }}
[data-testid="stSidebarNavLink"][aria-current="page"] {{ background: linear-gradient(90deg, rgba(91,124,255,.22), rgba(139,92,246,.08)) !important; }}
[data-testid="stSidebarNavLink"][aria-current="page"]::before {{ content: ""; position: absolute; left: 0; top: 6px; bottom: 6px;
    width: 3px; border-radius: 3px; background: {GRADIENT}; }}
.ot-sub {{ font-size: 12px; color: {INK_3}; line-height: 1.5; padding: 6px 2px 8px; border-top: 1px solid {LINE}; }}

/* Page header row */
.ot-top {{ display: flex; align-items: center; gap: 12px; margin-bottom: 4px; }}
.ot-top h1 {{ margin: 0 !important; background: {GRADIENT}; -webkit-background-clip: text; background-clip: text; color: transparent !important; }}
/* Large title (page_header large=True; Business Overview only): 27px instead of 19px, kept on one line */
.ot-top.ot-top-lg h1 {{ font-size: 27px !important; white-space: nowrap; word-break: normal; overflow-wrap: normal; }}
.ot-top.ot-top-lg > div:has(h1) {{ flex: none; }}   /* Streamlit wraps the h1 in a div: never squeeze it */
.ot-top .ot-spacer {{ order: 1; }}                    /* every page header: the badge sits right after the period text, not far right */
/* Beside the period selector (columns side by side above 640px): let the column centre the header's real
   height - Streamlit trims 16px off every text block, which left the header 6px lower than the selector */
@media (min-width: 641px) {{
  [data-testid="stMarkdownContainer"]:has(> .ot-top.ot-top-lg) {{ margin-bottom: 0 !important; }}
  .ot-top.ot-top-lg {{ margin-bottom: 0; }}
}}
/* Period switch row (the six pages with Month to date | Last 4 weeks; Amendment UI-1). The two columns were a fixed 74/26
   split, so below about 1150px the switch's column was narrower than its two buttons and "Last 4 weeks" was cut off. The
   switch's column now takes the width its buttons need and the title column the rest (found by the switch's own key). */
@media (min-width: 641px) {{
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-ot_period_widget) {{ flex-wrap: nowrap !important; }}
  [data-testid="stHorizontalBlock"]:has(> [data-testid="stColumn"] .st-key-ot_period_widget) > [data-testid="stColumn"]:not(:has(.st-key-ot_period_widget)) {{ flex: 1 1 0 !important; min-width: 0 !important; }}
  [data-testid="stColumn"]:has(.st-key-ot_period_widget) {{ flex: 0 0 auto !important; min-width: fit-content !important; }}
}}
.ot-period {{ color: {INK_3}; font-size: 13px; }}
.ot-period b {{ color: {INK_2}; font-weight: 600; }}
.ot-spacer {{ flex: 1; }}
.ot-badge {{
    font-size: 12px; font-weight: 600; padding: 3px 11px; border-radius: 999px; white-space: nowrap;
    color: #C9BCFF; background: rgba(139,92,246,.12); border: 1px solid rgba(139,92,246,.35);
}}

/* Streamlit's own KPI tile (st.metric, used by Quality Insights): colours only */
[data-testid="stMetric"] {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 10px; padding: 12px 15px; }}
[data-testid="stMetricLabel"] p {{ font-size: 12px !important; letter-spacing: .04em; text-transform: uppercase; color: {INK_3} !important; }}
[data-testid="stMetricValue"] {{ font-size: 1.6rem !important; font-weight: 650; }}

/* Placeholder card */
.ot-card {{ background: {PANEL}; border: 1px solid {LINE}; border-radius: 10px; padding: 16px 18px; color: {INK_2}; line-height: 1.5; }}
.ot-card b {{ color: {INK}; }}
.ot-card .ot-label {{ font-size: 12px; letter-spacing: .05em; text-transform: uppercase; font-weight: 700; margin-bottom: 6px;
                      background: {GRADIENT}; -webkit-background-clip: text; background-clip: text; color: transparent;
                      display: block; width: fit-content; }}
.ot-top [data-testid="stHeaderActionElements"] {{ display: none; }}
.ot-top h1 span {{ background: {GRADIENT}; -webkit-background-clip: text; background-clip: text; color: transparent !important; }}
</style>
"""


# Styles for the shared components. A plain string (not an f-string), so CSS braces
# need no doubling. Colours are the same DESIGN.md 9.1 values as above.
_COMPONENT_CSS = """
<style>
/* Shared */
.ot-good { color: #34D399; } .ot-bad { color: #F2637A; } .ot-muted { color: #7D84A8; }
.ot-lbl { font-size: 12px; letter-spacing: .04em; text-transform: uppercase; color: #7D84A8; font-weight: 600; }
.ot-panel { background: #0E1224; border: 1px solid rgba(120,132,255,.14); border-radius: 10px; padding: 12px 14px; }

/* Notice (e.g. early-month warning) */
.ot-notice { margin: 2px 0 10px; padding: 9px 14px; border-radius: 10px; font-size: 13px; color: #F5C894;
             background: rgba(245,166,91,.10); border: 1px solid rgba(245,166,91,.40); }

/* Filter bar note (page filters) */
.ot-filter-note { font-size: 12px; color: #8EA2FF; margin: -6px 0 10px; }

/* Period legend under the charts */
.ot-period-key { display: flex; gap: 18px; font-size: 12px; color: #7D84A8; margin: -4px 0 12px; }
.ot-period-key i { display: inline-block; width: 10px; height: 10px; border-radius: 2px; vertical-align: -1px; margin-right: 6px; }

/* Section title */
.ot-sec { display: flex; align-items: baseline; gap: 10px; margin: 4px 0 4px; }
.ot-sec h2 { margin: 0 !important; padding: 0 !important; font-size: 14px !important; font-weight: 650 !important; }
.ot-sec span { font-size: 13px; color: #7D84A8; }

/* Executive brief: three clearly separated messages */
.ot-brief { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); margin: 4px 0 12px; border-radius: 10px;
            background: linear-gradient(90deg, rgba(91,124,255,.11), rgba(139,92,246,.05)); border: 1px solid rgba(120,132,255,.28); }
.ot-brief.ot-has-link { grid-template-columns: repeat(3, minmax(0, 1fr)) auto; }
.ot-brief > div { padding: 13px 20px; }
.ot-brief > div + div { border-left: 1px solid rgba(120,132,255,.28); }
.ot-brief .ot-lbl { margin-bottom: 5px; font-weight: 700; display: inline-block;
                    background: linear-gradient(90deg, #5B7CFF, #8B5CF6); -webkit-background-clip: text; background-clip: text; color: transparent; }
.ot-brief p { margin: 0; font-size: 13px; color: #AEB4D0; line-height: 1.5; }
.ot-brief p b { color: #ECEEFA; font-weight: 600; }
.ot-brief p.ot-pending { color: #7D84A8; font-style: italic; }
.ot-brief a { align-self: center; padding: 0 20px; font-size: 13px; font-weight: 600; color: #8EA2FF; text-decoration: none; white-space: nowrap; }

/* KPI row */
.ot-kpis { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 12px; margin-bottom: 12px; }
.ot-kpi { background: #0E1224; border: 1px solid rgba(120,132,255,.14); border-radius: 10px; padding: 10px 13px 11px;
          min-width: 0; position: relative; overflow: hidden; }
.ot-kpi::after { content: ""; position: absolute; left: 0; right: 0; top: 0; height: 2px; background: linear-gradient(90deg, #5B7CFF, #8B5CF6); opacity: .5; }
.ot-kpi .ot-val { font-size: 24px; font-weight: 650; margin: 4px 0 2px; letter-spacing: -.01em;
                  font-variant-numeric: tabular-nums; white-space: nowrap; color: #ECEEFA; }
/* The unit (e.g. "month to date") stays on the number's line when it fits, and moves under it when it does not. */
.ot-kpi .ot-val small { font-size: 12px; color: #7D84A8; font-weight: 400; margin-left: 4px; letter-spacing: 0;
                        display: inline-block; white-space: nowrap; }
.ot-kpi .ot-val:has(small) { white-space: normal; }
.ot-chg { font-size: 12.5px; font-variant-numeric: tabular-nums; line-height: 1.45; }
.ot-chg > span { white-space: nowrap; }
.ot-chg .ot-muted { margin-left: 6px; }
.ot-kpi-pill { display: inline-block; margin-top: 6px; font-size: 12px; font-weight: 600; color: #C3CEFF; white-space: nowrap;
               background: rgba(91,124,255,.14); border: 1px solid rgba(91,124,255,.40); border-radius: 999px; padding: 2px 9px; }

/* Funnel */
.ot-funnel { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr) 76px) minmax(0, 1fr); align-items: stretch; }
.ot-funnel > div { min-width: 0; }
.ot-stage { background: #141A33; border: 1px solid rgba(120,132,255,.14); border-radius: 9px; padding: 9px 8px; text-align: center;
            display: flex; flex-direction: column; justify-content: center; }
.ot-stage .ot-num { font-size: 20px; font-weight: 650; font-variant-numeric: tabular-nums; color: #ECEEFA; }
.ot-stage .ot-nm { font-size: 13px; color: #AEB4D0; line-height: 1.3; }
.ot-conv { align-self: center; text-align: center; font-size: 12px; color: #7D84A8; line-height: 1.4; }
.ot-conv .ot-pct { font-size: 14px; font-weight: 650; color: #ECEEFA; }
.ot-conv .ot-arr { color: #8EA2FF; font-size: 14px; line-height: 1; }
.ot-conv .ot-conv-cap { font-size: 10.5px; color: #7D84A8; line-height: 1.25; margin-top: 2px; }   /* optional step caption */
.ot-panel h3 { margin: 0 0 8px !important; padding: 0 !important; font-size: 14px !important; font-weight: 600 !important; }
.ot-panel h3 span { font-weight: 400; color: #7D84A8; font-size: 13px; margin-left: 6px; }

/* Business-area cards: four, then three */
.ot-areas { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; margin-bottom: 12px; }
.ot-areas.ot-3 { grid-template-columns: repeat(3, minmax(0, 1fr)); }
.ot-area { background: #0E1224; border: 1px solid rgba(120,132,255,.14); border-radius: 10px; padding: 11px 14px 10px;
           display: flex; flex-direction: column; min-width: 0; }
.ot-area .ot-hd { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }
.ot-area .ot-hd b { font-size: 14px; font-weight: 600; color: #ECEEFA; }
.ot-tagpill { margin-left: auto; font-size: 11px; font-weight: 700; letter-spacing: .05em; padding: 2px 8px; border-radius: 999px; }
.ot-attention { color: #F5A65B; background: rgba(245,166,91,.14); }
.ot-stable { color: #34D399; background: rgba(52,211,153,.12); }
.ot-m { display: flex; justify-content: space-between; gap: 10px; align-items: center; padding: 7px 0; min-height: 46px;
        border-top: 1px solid rgba(120,132,255,.14); font-size: 13px; }
.ot-m .ot-n { color: #AEB4D0; min-width: 0; line-height: 1.35; }
.ot-m .ot-r { text-align: right; white-space: nowrap; }
.ot-m .ot-v { display: block; font-weight: 650; font-size: 15px; line-height: 1.25; font-variant-numeric: tabular-nums; color: #ECEEFA; }
.ot-m .ot-c { display: block; font-size: 12px; line-height: 1.3; font-variant-numeric: tabular-nums; }
.ot-area a { font-size: 12px; font-weight: 600; color: #8EA2FF; text-decoration: none; margin-top: 5px; }

/* Actual / Estimate / Realised */
.ot-kind { font-size: 11px; letter-spacing: .06em; text-transform: uppercase; font-weight: 700; }
.ot-kind-actual { color: #7D84A8; } .ot-kind-estimate { color: #B6A4FF; } .ot-kind-realised { color: #34D399; }
.ot-box { display: inline-block; border-radius: 7px; padding: 4px 10px; line-height: 1.4; color: #AEB4D0; white-space: nowrap; }
.ot-box b { color: #ECEEFA; }
.ot-box-actual { background: #141A33; border: 1px solid rgba(120,132,255,.14); }
.ot-box-estimate { border: 1px dashed #6F5BD6; background: rgba(139,92,246,.10); }
.ot-box-realised { border: 1px solid rgba(52,211,153,.45); background: rgba(52,211,153,.08); }
.ot-legend { display: flex; gap: 24px; flex-wrap: wrap; font-size: 12px; color: #7D84A8; margin: 8px 0; }
.ot-legend b { color: #AEB4D0; }
.ot-sw { display: inline-block; width: 12px; height: 12px; border-radius: 3px; vertical-align: -2px; margin-right: 6px; }

/* Compact table */
.ot-table { width: 100%; border-collapse: collapse; font-size: 13px; background: #0E1224; border-radius: 10px; overflow: hidden; }
.ot-table th { text-align: left; font-weight: 600; color: #7D84A8; font-size: 12px; letter-spacing: .04em;
               text-transform: uppercase; padding: 11px 12px 8px; white-space: nowrap; }
.ot-table td { padding: 10px 12px; border-top: 1px solid rgba(120,132,255,.14); vertical-align: middle; line-height: 1.4; color: #AEB4D0; }
.ot-table td b { color: #ECEEFA; }
.ot-table td .ot-sub2 { color: #7D84A8; font-size: 12px; }
.ot-pill { font-size: 12px; font-weight: 700; padding: 3px 9px; border-radius: 5px; white-space: nowrap; display: inline-block; }
.ot-pill-high { background: rgba(242,99,122,.14); color: #F2637A; }
.ot-pill-medium { background: rgba(245,166,91,.14); color: #F5A65B; }
.ot-pill-low { background: rgba(182,164,255,.12); color: #B6A4FF; }

/* Insight cards (Business Overview, Phase 1A revised): three clickable cards, big movement first */
.ot-insights { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 14px; margin: 6px 0 16px; }
[data-testid="stElementContainer"]:has(.ot-insights) { position: relative; z-index: 20; overflow: visible; }  /* tooltip above the KPI row */
.ot-insight { position: relative; display: flex; flex-direction: column; padding: 17px 20px 15px;
              border-radius: 14px; background: #11152B; border: 1px solid rgba(120,132,255,.20);
              text-decoration: none !important; color: inherit !important;
              transition: transform .15s ease, border-color .15s ease, background .15s ease; }
.ot-insight::before { content: ""; position: absolute; left: 0; top: 14px; bottom: 14px; width: 3px;
                      border-radius: 0 3px 3px 0; background: var(--ot-tone); }
.ot-insight:hover, .ot-insight:focus-visible { transform: translateY(-2px); border-color: var(--ot-tone); background: #151A34; }
.ot-insight:focus-visible { outline: 2px solid #8EA2FF !important; outline-offset: 2px; }
.ot-insight .ot-i-top { display: flex; justify-content: space-between; align-items: center; font-size: 11px;
                        letter-spacing: .08em; text-transform: uppercase; color: #8B93BE; font-weight: 600; }
.ot-insight .ot-i-go { font-size: 11.5px; letter-spacing: 0; text-transform: none; color: #5E6590; transition: color .15s; white-space: nowrap; }
.ot-insight .ot-i-go span { opacity: 0; transition: opacity .15s; margin-right: 4px; }
.ot-insight:hover .ot-i-go, .ot-insight:focus-visible .ot-i-go { color: #8EA2FF; }
.ot-insight:hover .ot-i-go span, .ot-insight:focus-visible .ot-i-go span { opacity: 1; }
.ot-insight .ot-i-row { display: flex; justify-content: space-between; align-items: flex-end; gap: 10px; margin: 12px 0 4px; }
.ot-insight .ot-i-big { font-size: 36px; font-weight: 650; line-height: 1.05; color: var(--ot-tone); white-space: nowrap; }
.ot-insight .ot-i-name { font-size: 15px; color: #ECEEFA; font-weight: 600; line-height: 1.35; }
.ot-insight .ot-i-det { font-size: 12.5px; color: #9AA1C2; margin-top: 5px; line-height: 1.5; }
.ot-insight .ot-i-det b { color: #D5D9EE; font-weight: 600; }
.ot-insight .ot-i-sub { font-size: 11.5px; color: #6C739A; margin-top: auto; padding-top: 10px; }
.ot-insight .ot-i-badge { font-size: 11px; padding: 2px 8px; border-radius: 20px; background: rgba(139,92,246,.16); color: #C4B5FD;
                          font-weight: 600; white-space: nowrap; margin-bottom: 6px; }
.ot-insight .ot-i-foot { position: relative; }
.ot-insight .ot-i-foot .ot-i-info { position: static; }                  /* tooltip opens below the whole footer */
.ot-insight .ot-i-foot .ot-i-tip { top: calc(100% + 8px); }              /* (so it never covers the badge) */
.ot-insight .ot-i-footrow { display: flex; justify-content: flex-end; align-items: center; margin-top: 8px; }  /* badge right */
.ot-insight .ot-i-footrow .ot-i-badge { margin-bottom: 0; }
.ot-insight .ot-i-info { position: relative; display: inline-block; cursor: help; }
.ot-insight .ot-i-tip { position: absolute; top: 150%; left: 0; width: 240px; z-index: 5; background: #1D2140;
                        border: 1px solid #343A66; color: #C9CDE4; font-size: 11.5px; line-height: 1.45; padding: 8px 10px;
                        border-radius: 8px; opacity: 0; pointer-events: none; transition: opacity .15s; }
.ot-insight .ot-i-info:hover .ot-i-tip, .ot-insight:focus-visible .ot-i-tip { opacity: 1; }
.ot-insight .ot-i-viz { margin-top: 14px; }
.ot-insight .ot-i-vh { display: flex; justify-content: space-between; align-items: center; gap: 8px; margin-bottom: 8px;
                       font-size: 12.5px; color: #DDE1F3; font-weight: 600; }
.ot-insight .ot-i-pill { font-size: 11px; font-weight: 600; color: #AFC0FF; border: 1px solid rgba(142,162,255,.45);
                         background: rgba(91,124,255,.12); border-radius: 6px; padding: 1px 8px; white-space: nowrap; }
.ot-insight .ot-i-vnote { font-size: 11px; font-weight: 500; color: #6C739A; white-space: nowrap; }
.ot-insight .ot-i-chart { display: block; width: 100%; max-width: 460px; height: auto; overflow: visible; }
.ot-insight .ot-i-cap { font-size: 11.5px; color: #6C739A; margin-top: 6px; }
.ot-insight .ot-i-bar { display: grid; grid-template-columns: 156px minmax(24px, 1fr) 44px 66px; align-items: center;
                        gap: 8px; padding: 5px 8px; margin: 0 -8px; border-radius: 7px; font-size: 12px; color: #AEB4D0; }
.ot-insight .ot-i-bl { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.ot-insight .ot-i-track { height: 8px; border-radius: 4px; background: rgba(120,132,255,.16); overflow: hidden; }
.ot-insight .ot-i-track i { display: block; height: 100%; border-radius: 4px; background: linear-gradient(90deg, #7C8CFF, #9B7BFF); }
.ot-insight .ot-i-bv { text-align: right; color: #ECEEFA; font-weight: 600; }
.ot-insight .ot-i-bc { text-align: right; font-size: 11.5px; white-space: nowrap; }
.ot-insight .ot-i-bar.ot-hit { background: rgba(245,166,91,.13); color: #F6D3B0; font-weight: 600; }
.ot-insight .ot-i-bar.ot-hit .ot-i-track i { background: var(--ot-tone); }
@media (max-width: 520px) {
  .ot-insight .ot-i-bar { grid-template-columns: 136px minmax(20px, 1fr) 40px 60px; font-size: 11px; gap: 6px; }
  /* Large page title (page_header large=True; Business Overview only), on phones: the reporting period
     always on its own last line; the Synthetic data badge beside the title when it fits, otherwise on
     its own line between them */
  .ot-top.ot-top-lg { flex-wrap: wrap; row-gap: 6px; }
  .ot-top.ot-top-lg .ot-spacer { display: none; }
  .ot-top.ot-top-lg .ot-badge { order: 2; }
  .ot-top.ot-top-lg .ot-period { order: 3; flex-basis: 100%; }
  /* KPI rows that ask for it (kpi_row phone_columns=2; Business Overview only): two tiles per row on phones */
  .ot-kpis.ot-kpis-phone2 { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }
  .ot-kpis.ot-kpis-phone2 .ot-kpi-pill { white-space: normal; }
  /* Funnels that ask for it (funnel phone_stack=True; Business Overview only): stages stacked vertically,
     name left and count right; the conversion between stages on its own line with a downward arrow */
  .ot-funnel.ot-funnel-stack { grid-template-columns: 1fr; }
  .ot-funnel.ot-funnel-stack .ot-stage { flex-direction: row-reverse; justify-content: space-between; align-items: center;
                                         gap: 10px; text-align: left; padding: 9px 12px; }
  .ot-funnel.ot-funnel-stack .ot-stage .ot-num { font-size: 18px; }
  .ot-funnel.ot-funnel-stack .ot-conv { display: flex; justify-content: center; align-items: center; gap: 8px; padding: 5px 0; }
  .ot-funnel.ot-funnel-stack .ot-conv .ot-arr { display: inline-block; transform: rotate(90deg); }
}

/* Very narrow windows only (below 1100px): fewer columns rather than squeezed cards.
   At 1280px and wider the approved layout is kept: 6 KPIs, 5 funnel stages, 4 + 3 cards. */
@media (max-width: 1100px) {
  .ot-kpis { grid-template-columns: repeat(3, minmax(0, 1fr)); }
  .ot-areas, .ot-areas.ot-3 { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .ot-areas > .ot-area:last-child:nth-child(odd) { grid-column: 1 / -1; justify-self: center; width: calc(50% - 6px); }
  .ot-funnel { grid-template-columns: repeat(4, minmax(0, 1fr) 64px) minmax(0, 1fr); }
  .ot-brief, .ot-brief.ot-has-link { grid-template-columns: 1fr; }
  .ot-insights { grid-template-columns: 1fr; }
  .ot-insight .ot-i-big { font-size: 30px; }
  .ot-brief > div + div { border-left: 0; border-top: 1px solid rgba(120,132,255,.28); }
}
</style>
"""


def apply_styles():
    """Add the shared Blue & Violet styles to the current page, and a short data note
    in the sidebar (it appears under the menu)."""
    st.markdown(_CSS, unsafe_allow_html=True)
    st.markdown(_COMPONENT_CSS, unsafe_allow_html=True)
    st.sidebar.markdown('<div class="ot-sub">Lending Operations Intelligence<br>'
                        'Data through 22 Nov 2026 · all data is synthetic</div>',
                        unsafe_allow_html=True)


def page_header(title, period=None, large=False):
    """Page title, optional reporting period and the synthetic-data badge, on one row.
    large: optional; True = a larger title (27px instead of 19px) that never breaks mid-word; on
           phone screens the period moves under it (and the badge too if it doesn't fit beside it).
           Only pages that pass it change."""
    period_html = f'<span class="ot-period">{period}</span>' if period else ""
    st.markdown(
        f'<div class="ot-top{" ot-top-lg" if large else ""}"><h1>{title}</h1>{period_html}'
        '<span class="ot-spacer"></span><span class="ot-badge">Synthetic data</span></div>',
        unsafe_allow_html=True,
    )


# =============================================================================
# FORMATTING HELPERS (display only: they turn a supplied number into text)
# =============================================================================

def _e(text):
    """Make plain text safe to place inside HTML (e.g. '&' becomes '&amp;')."""
    return html.escape(str(text))


def _render(markup):
    """Draw component HTML. Dollar signs are written as an HTML code, because
    Streamlit would otherwise read text between two '$' signs as a maths formula."""
    st.markdown(markup.replace("$", "&#36;"), unsafe_allow_html=True)


def fmt_value(value, kind="count", decimals=None):
    """Format a value for display.

    kind: "pct" (fraction, 0.326 -> 32.6%), "currency" ($1.72M, $429k),
          "count" (2,348), "days" (3.4 days), "score" (2.36).
    """
    if value is None:
        return "–"
    if kind == "pct":
        return f"{value * 100:.{1 if decimals is None else decimals}f}%"
    if kind == "currency":
        size = abs(value)
        if size >= 10_000_000:
            return f"${value / 1e6:.1f}M"
        if size >= 1_000_000:
            return f"${value / 1e6:.2f}M"
        if size >= 100_000:
            return f"${value / 1e3:.0f}k"
        if size >= 1_000:
            return f"${value / 1e3:.1f}k"
        return f"${value:,.0f}"
    if kind == "days":
        return f"{value:.{1 if decimals is None else decimals}f} days"
    if kind == "hours":
        return f"{value:.{1 if decimals is None else decimals}f} hours"
    if kind == "score":
        return f"{value:.{2 if decimals is None else decimals}f}"
    return f"{value:,.{0 if decimals is None else decimals}f}"


def fmt_change(change, kind="relative", decimals=None):
    """Format the SIZE of a change (no sign; the arrow shows the direction).

    kind: "relative" (fraction, -0.086 -> 8.6%), "pts" (fraction difference,
          -0.053 -> 5.3 pts), "days" (1.9 days), "count" (65), "currency" ($12k),
          "score" (0.03).
    """
    size = abs(change)
    if kind == "relative":
        if decimals is None:
            decimals = 0 if size >= 0.10 else 1      # 44% but 8.6%
        return f"{size * 100:.{decimals}f}%"
    if kind == "pts":
        return f"{size * 100:.{1 if decimals is None else decimals}f} pts"
    if kind == "days":
        return f"{size:.{1 if decimals is None else decimals}f} days"
    if kind == "hours":
        return f"{size:.{1 if decimals is None else decimals}f} hours"
    if kind == "currency":
        return fmt_value(size, "currency")
    if kind == "score":
        return f"{size:.{2 if decimals is None else decimals}f}"
    return f"{size:,.{0 if decimals is None else decimals}f}"


def change_tone(change, higher_is_better=True):
    """Colour for a change, by business meaning.

    higher_is_better=True  : up is good (green), down is bad (red)   e.g. approval rate
    higher_is_better=False : up is bad (red), down is good (green)   e.g. delinquency
    higher_is_better=None  : neither; shown muted                    e.g. website visits
    A change of zero is always muted.
    """
    if change is None or change == 0 or higher_is_better is None:
        return "muted"
    return "good" if (change > 0) == higher_is_better else "bad"


def change_html(change, kind="relative", higher_is_better=True, decimals=None, tone=None):
    """Arrow + size of change, coloured by business meaning. `tone` can override
    the colour ("good", "bad", "muted") when the caller has a reason to."""
    if change is None:
        return '<span class="ot-muted">–</span>'
    text = fmt_change(change, kind, decimals)
    if change == 0 or not any(ch in "123456789" for ch in text):
        # Zero, or so small it rounds to zero at the shown precision (e.g. "0.0 pts"):
        # an arrow and a colour would suggest a change that is not visible.
        return '<span class="ot-muted">no change</span>'
    arrow = "&#9650;" if change > 0 else "&#9660;"
    tone = tone or change_tone(change, higher_is_better)
    return f'<span class="ot-{tone}">{arrow} {text}</span>'


# =============================================================================
# COMPONENTS
# =============================================================================

PERIOD_OPTIONS = {"Month to date": "mtd", "Last 4 weeks": "rolling"}   # label -> mode (lending_metrics)
PERIOD_STATE_KEY = "ot_period_mode"                                     # remembered for the whole session


PERIOD_QUERY_KEY = "period"                                             # ...?period=mtd in the page address


def period_selector():
    """The shared reporting-period switch (Month to date | Last 4 weeks).

    The choice is remembered for the session, so every page that shows it opens with
    the same period. A page opened from a link (which starts a fresh session) takes the
    period from the address, e.g. "acquisition?period=rolling"; the address is kept up
    to date with the choice, so reloading the page keeps it too.
    Default: Month to date. Returns "mtd" or "rolling".
    """
    modes = set(PERIOD_OPTIONS.values())
    if PERIOD_STATE_KEY not in st.session_state and st.query_params.get(PERIOD_QUERY_KEY) in modes:
        st.session_state[PERIOD_STATE_KEY] = st.query_params[PERIOD_QUERY_KEY]
    current = st.session_state.get(PERIOD_STATE_KEY, "mtd")
    default_label = next(label for label, mode in PERIOD_OPTIONS.items() if mode == current)
    choice = st.segmented_control("Reporting period", list(PERIOD_OPTIONS), default=default_label,
                                  key="ot_period_widget", label_visibility="collapsed")
    mode = PERIOD_OPTIONS[choice or default_label]          # clicking the active option again keeps it
    st.session_state[PERIOD_STATE_KEY] = mode
    if st.query_params.get(PERIOD_QUERY_KEY) != mode:
        st.query_params[PERIOD_QUERY_KEY] = mode
    return mode


def period_link(page, mode):
    """A page address that opens the page in the given reporting period, e.g. "acquisition?period=rolling"."""
    return f"{page}?{PERIOD_QUERY_KEY}={mode}"


FILTER_ALL = "__all__"     # the "all" choice inside a filter drop-down (None would show Streamlit's
                           # empty "Choose an option" instead); filter_bar returns None for it


def filter_bar(filters, key_prefix):
    """A compact row of drop-down filters. Display only: the page applies the choices.

    filters   : list of (name, all_label, options), where options is a list of
                (value, text); the first choice is always all_label (value None).
                e.g. ("device", "All devices", [("Mobile", "Mobile"), ("Desktop", "Desktop")])
    key_prefix: keeps each page's choices apart, e.g. "acq"
    Returns {name: chosen value or None}. A remembered choice that is no longer offered
    (e.g. a campaign outside a newly chosen traffic source) goes back to "all".
    """
    every = FILTER_ALL
    chosen = {}
    for column, (name, all_label, options) in zip(st.columns(len(filters)), filters):
        key = f"ot_{key_prefix}_{name}"
        values = [every] + [value for value, _ in options]
        if st.session_state.get(key, every) not in values:
            st.session_state[key] = every           # set (not delete), so the drop-down also shows "all"
        text = {every: all_label, **dict(options)}
        with column:
            value = st.selectbox(all_label, values, format_func=lambda v, t=text: t[v], key=key,
                                 label_visibility="collapsed")
        chosen[name] = None if value == every else value
    return chosen


def notice(text):
    """A short amber notice, e.g. the early-month volatility warning."""
    _render(f'<div class="ot-notice">{_e(text)}</div>')


def section_title(title, subtitle=None):
    """Short section heading with an optional muted subtitle."""
    sub = f"<span>{_e(subtitle)}</span>" if subtitle else ""
    _render(f'<div class="ot-sec"><h2>{_e(title)}</h2>{sub}</div>')


def kpi(label, value, kind="count", change=None, change_kind="relative", higher_is_better=True,
        unit=None, previous=None, note=None, decimals=None, tone=None, pill=None, change_decimals=None):
    """Describe one KPI tile (drawn by kpi_row).

    label            2-4 words, e.g. "Approval rate"
    value, kind      the number and how to format it (see fmt_value)
    change           the change vs the comparison period, already calculated
    change_kind      "relative", "pts", "days", "count", "currency" or "score"
    higher_is_better True / False / None (see change_tone)
    unit             small text after the number, e.g. "a week"
    previous         comparison value, shown as "vs ..." in the same format
    note             short context text instead of "vs ...", e.g. "as of 22 Nov"
    pill             optional short extra fact shown as a separate pill under the change,
                     e.g. "+40 still in progress" (kept apart from the main number)
    change_decimals  optional decimals for the change line (default: the change kind's own)
    """
    return dict(label=label, value=value, kind=kind, change=change, change_kind=change_kind,
                higher_is_better=higher_is_better, unit=unit, previous=previous, note=note,
                decimals=decimals, tone=tone, pill=pill, change_decimals=change_decimals)


def kpi_row(tiles, columns=None, phone_columns=None):
    """Draw a row of compact KPI tiles (6 per row; 3 only on very narrow windows).
    columns: optional number of tiles per row (e.g. 4 on Business Opportunities); default 6.
    phone_columns: optional; 2 = two tiles per row on phone screens (520px or narrower).
                   Only pages that pass it change; without it the row is exactly as before."""
    cells = []
    for t in tiles:
        unit = f"<small>{_e(t['unit'])}</small>" if t["unit"] else ""
        context = t["note"] if t["note"] else (
            f"vs {fmt_value(t['previous'], t['kind'], t['decimals'])}" if t["previous"] is not None else "")
        context_html = f'<span class="ot-muted">{_e(context)}</span>' if context else ""
        change = change_html(t["change"], t["change_kind"], t["higher_is_better"], t.get("change_decimals"),
                             tone=t["tone"]) if t["change"] is not None else ""
        cells.append(
            f'<div class="ot-kpi"><div class="ot-lbl">{_e(t["label"])}</div>'
            f'<div class="ot-val">{fmt_value(t["value"], t["kind"], t["decimals"])}{unit}</div>'
            f'<div class="ot-chg">{change}{context_html}</div>'
            + (f'<span class="ot-kpi-pill">{_e(t["pill"])}</span>' if t.get("pill") else "")
            + '</div>')
    style = f' style="grid-template-columns:repeat({int(columns)},minmax(0,1fr))"' if columns else ""
    phone = " ot-kpis-phone2" if phone_columns == 2 else ""
    _render(f'<div class="ot-kpis{phone}"{style}>{"".join(cells)}</div>')


def funnel(stages, steps, title="Lending funnel", subtitle=None, phone_stack=False, captions=None):
    """Draw the five-stage lending funnel.

    stages: list of (name, count)                       e.g. ("Website visits", 9392)
    steps : one item per gap between stages, each (conversion, change_pts),
            already calculated; conversion as a fraction, change_pts as a fraction
            difference (e.g. (0.578, -0.060)). Higher conversion is better.
    phone_stack: optional; True = stages stacked vertically on phone screens (520px or
                 narrower). Only callers that pass it change; otherwise exactly as before.
    captions   : optional; one short caption per step (or None), shown under that step's percentage,
                 e.g. "of decided". A step whose conversion is missing (NaN) shows "–" and its caption.
                 Only callers that pass it change; otherwise exactly as before.
    """
    if len(steps) != len(stages) - 1:
        raise ValueError("funnel() needs exactly one step between each pair of stages")
    captions = captions or [None] * len(steps)
    parts = []
    for i, (name, count) in enumerate(stages):
        parts.append(f'<div class="ot-stage"><div class="ot-num">{fmt_value(count)}</div>'
                     f'<div class="ot-nm">{_e(name)}</div></div>')
        if i < len(steps):
            conversion, change = steps[i]
            missing = conversion != conversion                         # NaN: not enough data for this step
            cap = f'<div class="ot-conv-cap">{_e(captions[i])}</div>' if captions[i] else ""
            parts.append(f'<div class="ot-conv"><div class="ot-arr">&rarr;</div>'
                         f'<div class="ot-pct">{"–" if missing else fmt_value(conversion, "pct")}</div>'
                         + ("" if missing else f'<div>{change_html(change, "pts", True)}</div>') + f'{cap}</div>')
    sub = f"<span>{_e(subtitle)}</span>" if subtitle else ""
    _render(f'<div class="ot-panel" style="margin-bottom:14px"><h3>{_e(title)}{sub}</h3>'
            f'<div class="ot-funnel{" ot-funnel-stack" if phone_stack else ""}">{"".join(parts)}</div></div>')


def area_metric(name, value, kind="count", change=None, change_kind="relative",
                higher_is_better=True, decimals=None, change_decimals=None, tone=None, hint=None):
    """Describe one measurement inside a business-area card.
    hint: optional short note shown when the pointer rests on the measure's name (presentation only)."""
    return dict(name=name, value=value, kind=kind, change=change, change_kind=change_kind,
                higher_is_better=higher_is_better, decimals=decimals,
                change_decimals=change_decimals, tone=tone, hint=hint)


def area_card(title, metrics, status=None, link=None, link_label="Open page"):
    """Describe one business-area card (drawn by area_cards).

    metrics: 2 (at most 3) area_metric(...) items
    status : "attention", "stable" or None (set by the caller from detected changes)
    link   : the page address, e.g. "acquisition"
    """
    return dict(title=title, metrics=metrics, status=status, link=link, link_label=link_label)


def area_cards(cards, columns=4):
    """Draw business-area cards in a grid (4 or 3 per row; 2 on narrower screens)."""
    out = []
    for c in cards:
        pill = ""
        if c["status"] in ("attention", "stable"):
            pill = f'<span class="ot-tagpill ot-{c["status"]}">{c["status"].upper()}</span>'
        rows = "".join(
            f'<div class="ot-m"><span class="ot-n"'
            + (f' title="{_e(m["hint"])}"' if m.get("hint") else "") + f'>{_e(m["name"])}</span>'
            f'<span class="ot-r"><span class="ot-v">{fmt_value(m["value"], m["kind"], m["decimals"])}</span>'
            f'<span class="ot-c">{change_html(m["change"], m["change_kind"], m["higher_is_better"], m["change_decimals"], m["tone"])}</span></span></div>'
            for m in c["metrics"])
        link = f'<a href="{_e(c["link"])}" target="_self">{_e(c["link_label"])} &rarr;</a>' if c["link"] else ""
        out.append(f'<div class="ot-area"><div class="ot-hd"><b>{_e(c["title"])}</b>{pill}</div>{rows}{link}</div>')
    cls = "ot-areas ot-3" if columns == 3 else "ot-areas"
    _render(f'<div class="{cls}">{"".join(out)}</div>')


def executive_brief(messages, link=None, link_label="View opportunities"):
    """Draw the executive brief: three short messages.

    messages: list of (label, headline, text), e.g.
              ("Business movement", "Loans funded down 44%", "(63 -> 35 a week).")
              A headline of None shows `text` as a muted placeholder, e.g.
              ("Biggest opportunity", None, "Available when problem detection is added.")
    link    : optional page address; shown after the three messages
    """
    def cell(label, headline, text):
        body = (f'<p><b>{_e(headline)}</b> {_e(text)}</p>' if headline is not None
                else f'<p class="ot-pending">{_e(text)}</p>')
        return f'<div><div class="ot-lbl">{_e(label)}</div>{body}</div>'

    cells = "".join(cell(*m) for m in messages)
    if link:
        a = f'<a href="{_e(link)}" target="_self">{_e(link_label)} &rarr;</a>'
        _render(f'<div class="ot-brief ot-has-link">{cells}{a}</div>')
    else:
        _render(f'<div class="ot-brief">{cells}</div>')


INSIGHT_TONES = {"good": "#34D399", "bad": "#F2637A", "muted": "#7D84A8",
                 "concern": "#F5A65B", "opportunity": "#B6A4FF"}


def _scale(values):
    """Round gridline values for a small chart (display only), e.g. 29..75 -> [25, 50, 75]."""
    for step in (1, 2, 5, 10, 25, 50, 100, 250, 500, 1000, 2500, 5000):
        low, high = math.floor(min(values) / step) * step, math.ceil(max(values) / step) * step
        if high == low:
            high = low + step
        if (high - low) / step <= 4:
            return list(range(int(low), int(high) + 1, step))
    return [min(values), max(values)]


def _trend_chart(points, note, unit="loans"):
    """A small weekly line chart inside a card (display only): gridlines with a readable scale,
    first and last week labels, the latest value called out, and each week's exact value on hover.
    points: [(hover label, axis label, value)]."""
    W, H, x0, x1, y0, y1 = 320, 112, 26, 262, 8, 88
    values = [v for _, _, v in points]
    ticks = _scale(values)
    low, high, n = ticks[0], ticks[-1], len(values)
    X = lambda i: x0 + (x1 - x0) * i / max(n - 1, 1)                     # noqa: E731
    Y = lambda v: y1 - (y1 - y0) * (v - low) / ((high - low) or 1)      # noqa: E731
    xy = [(X(i), Y(v)) for i, v in enumerate(values)]
    line = " ".join(f"{x:.1f},{y:.1f}" for x, y in xy)
    grid = "".join(f'<line x1="{x0}" x2="{x1}" y1="{Y(t):.1f}" y2="{Y(t):.1f}" stroke="rgba(120,132,255,.16)" '
                   f'stroke-dasharray="2 3"/><text x="{x0 - 6}" y="{Y(t) + 3.5:.1f}" text-anchor="end" font-size="10" '
                   f'fill="#7D84A8">{t:,}</text>' for t in ticks)
    dots = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="2.4" fill="#8E9BFF"/>' for x, y in xy[:-1])
    hover = "".join(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="8" fill="transparent"><title>{_e(label)}: {v:,} {unit} funded'
                    f'</title></circle>' for (x, y), (label, _, v) in zip(xy, points))
    lx, ly = xy[-1]
    by = min(max(ly - 15, 2), H - 34)
    return (f'<svg class="ot-i-chart" viewBox="0 0 {W} {H}" role="img" aria-label="{_e(note)}" font-family="inherit">'
            '<defs><linearGradient id="otTrendFill" x1="0" y1="0" x2="0" y2="1">'
            '<stop offset="0" stop-color="#7C8CFF" stop-opacity=".32"/><stop offset="1" stop-color="#7C8CFF" stop-opacity="0"/>'
            f'</linearGradient></defs>{grid}'
            f'<polygon points="{line} {x1},{y1} {x0},{y1}" fill="url(#otTrendFill)"/>'
            f'<polyline points="{line}" fill="none" stroke="#8E9BFF" stroke-width="2" stroke-linejoin="round"/>{dots}'
            f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="4.2" fill="var(--ot-tone)" stroke="#11152B" stroke-width="2"/>'
            f'<rect x="270" y="{by:.1f}" width="46" height="30" rx="6" fill="var(--ot-tone)" fill-opacity=".16" '
            f'stroke="var(--ot-tone)"/>'                                            # follows the card's colour
            f'<text x="293" y="{by + 13:.1f}" text-anchor="middle" font-size="12.5" font-weight="700" fill="#FFFFFF">'
            f'{values[-1]:,}</text><text x="293" y="{by + 25:.1f}" text-anchor="middle" font-size="9.5" fill="var(--ot-tone)">'
            f'{_e(unit)}</text>'
            f'<text x="{x0}" y="{H - 4}" font-size="10" fill="#7D84A8">{_e(points[0][1])}</text>'
            f'<text x="{x1}" y="{H - 4}" text-anchor="end" font-size="10" fill="#7D84A8">{_e(points[-1][1])}</text>'
            f'{hover}</svg>')


def _conversion_bars(bars):
    """Labelled horizontal bars, one per funnel step: label, bar (0-100%), rate and change.
    bars: [{"short", "full", "rate", "rate_text", "change", "hit"}]; hit = highlighted row."""
    return "".join(
        f'<div class="ot-i-bar{" ot-hit" if b["hit"] else ""}" title="{_e(b["full"])}">'
        f'<span class="ot-i-bl">{_e(b["short"])}</span>'
        f'<span class="ot-i-track"><i style="width:{max(b["rate"], 0) * 100:.1f}%"></i></span>'
        f'<span class="ot-i-bv">{_e(b["rate_text"])}</span>'
        f'<span class="ot-i-bc">{change_html(b["change"], "pts", True)}</span></div>' for b in bars)


def insight_cards(cards):
    """Draw the Business Overview's three insight cards. Each card is one link (mouse and keyboard).

    cards: dictionaries from views.business_overview_content.insight_cards(), with
      label, big (None = muted message only), tone, name, link, link_label and, optionally,
      detail_value / detail, note, spark (+ spark_title / spark_badge / spark_note), bars (+ bars_title,
      bars_caption),
      badge (+ badge_footer: True = at the bottom-right instead of beside the big figure), info (+ tip),
      plain_arrow (True = arrow only at the top-right, no hover label).
    """
    def card(c):
        tone = INSIGHT_TONES[c["tone"]]
        badge = f'<span class="ot-i-badge">{_e(c["badge"])}</span>' if c.get("badge") else ""
        # badge_footer=True: the badge sits in the footer row at the bottom-right (plain text, no link of its own)
        top_badge, foot_badge = ("", badge) if c.get("badge_footer") else (badge, "")
        big = f'<div class="ot-i-row"><div class="ot-i-big">{_e(c["big"])}</div>{top_badge}</div>' if c["big"] else \
              '<div style="height:12px"></div>'
        value = f'<b>{_e(c["detail_value"])}</b>' if c.get("detail_value") else ""
        detail = " ".join(x for x in (value, _e(c.get("detail", ""))) if x)
        if c.get("spark") and c.get("note"):
            detail += f' · {_e(c["note"])}'
        viz = sub = ""
        if c.get("spark"):
            viz = (f'<div class="ot-i-viz"><div class="ot-i-vh"><span>{_e(c["spark_title"])}</span>'
                   f'<span class="ot-i-pill">{_e(c["spark_badge"])}</span></div>{_trend_chart(c["spark"], c["spark_note"])}'
                   f'<div class="ot-i-cap">&#9432; {_e(c["spark_note"])}</div></div>')
        elif c.get("bars"):
            viz = (f'<div class="ot-i-viz"><div class="ot-i-vh"><span>{_e(c["bars_title"])}</span>'
                   f'<span class="ot-i-vnote">{_e(c.get("note", ""))}</span></div>{_conversion_bars(c["bars"])}'
                   + (f'<div class="ot-i-cap">{_e(c["bars_caption"])}</div>' if c.get("bars_caption") else "")
                   + '</div>')
        elif c.get("note"):
            sub = f'<div class="ot-i-sub">{_e(c["note"])}</div>'
        info = (f'<span class="ot-i-info">&#9432; {_e(c["info"])}<span class="ot-i-tip">{_e(c["tip"])}</span></span>'
                if c.get("info") else "")
        if info or foot_badge:
            row = f'<div class="ot-i-footrow">{foot_badge}</div>' if foot_badge else ""
            sub = f'<div class="ot-i-sub ot-i-foot">{f"<div>{info}</div>" if info else ""}{row}</div>'
        # plain_arrow=True: the top-right shows the arrow only (no hover label); the whole card is still the link
        go = ('<span class="ot-i-go">&rarr;</span>' if c.get("plain_arrow") else
              f'<span class="ot-i-go"><span>{_e(c["link_label"])}</span>&rarr;</span>')
        # What a screen reader announces for the whole card (includes the tooltip text)
        aria = " ".join(x for x in (f'{c["label"]}:', c["big"], c["name"] + ".", c.get("detail_value"), c.get("detail"),
                                    c.get("note"), c.get("badge"), c.get("tip"), c["link_label"] + ".") if x)
        return (f'<a class="ot-insight" href="{_e(c["link"])}" target="_self" style="--ot-tone:{tone}" '
                f'aria-label="{_e(aria)}">'
                f'<div class="ot-i-top"><span>{_e(c["label"])}</span>{go}</div>'
                f'{big}<div class="ot-i-name">{_e(c["name"])}</div>'
                + (f'<div class="ot-i-det">{detail}</div>' if detail else "") + f'{viz}{sub}</a>')

    _render('<div class="ot-insights">' + "".join(card(c) for c in cards) + '</div>')


KINDS = ("actual", "estimate", "realised")


def kind_label(kind):
    """Small coloured label: ACTUAL, ESTIMATE or REALISED."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    return f'<span class="ot-kind ot-kind-{kind}">{kind}</span>'


def value_box(text, kind="actual", bold=None):
    """A value inside the style for its kind: solid (actual), dashed blue (estimate)
    or green outline (realised). `bold` is the headline part, `text` the rest."""
    if kind not in KINDS:
        raise ValueError(f"kind must be one of {KINDS}")
    b = f"<b>{_e(bold)}</b> " if bold else ""
    return f'<span class="ot-box ot-box-{kind}">{b}{_e(text)}</span>'


def kind_legend():
    """One-line key explaining Actual, Estimate and Realised."""
    _render(
        '<div class="ot-legend">'
        '<span><span class="ot-sw" style="background:#152844"></span><b>Actual</b> measured from data</span>'
        '<span><span class="ot-sw" style="border:1px dashed #3E669A"></span><b>Estimate</b> from stated assumptions</span>'
        '<span><span class="ot-sw" style="background:rgba(63,191,138,.4)"></span><b>Realised</b> measured after an action</span>'
        "</div>")


def priority_pill(priority):
    """HIGH / MEDIUM / LOW pill for tables."""
    p = str(priority).lower()
    if p not in ("high", "medium", "low"):
        raise ValueError("priority must be high, medium or low")
    return f'<span class="ot-pill ot-pill-{p}">{p.upper()}</span>'


class Html(str):
    """Marks text that is already safe HTML (e.g. from value_box or priority_pill),
    so compact_table does not escape it."""


def compact_table(headers, rows):
    """A compact, read-only table in the Blue & Violet style.

    headers: list of column titles
    rows   : list of rows; each cell is plain text (escaped) or Html(...) (kept as is)
    Sorting, selecting a row and opening details are page-specific and are added
    with the page that needs them (Business Opportunities, step 9).
    """
    head = "".join(f"<th>{_e(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c if isinstance(c, Html) else _e(c)}</td>" for c in r) + "</tr>"
                   for r in rows)
    _render(f'<table class="ot-table"><tr>{head}</tr>{body}</table>')


# =============================================================================
# CHART STYLE (Plotly)
# =============================================================================

# Electric blue for one series; orchid only when a second series is compared.
# Checked for colour-vision deficiency on the card colour (blue + violet is not, so violet
# stays a brand accent, never a series colour).
CHART_COLORS = [BLUE, "#D36AB0"]


def style_chart(fig, title=None, height=250, previous=None, last=None, percent=False):
    """Give a Plotly chart the shared Blue & Violet look. Changes appearance only.

    previous / last: optional (start, end) x-values to shade the comparison period
    (grey) and the current period (violet tint).
    """
    fig.update_layout(
        title=dict(text=title, font=dict(size=14, color=INK)) if title else None,
        height=height, margin=dict(l=8, r=8, t=40 if title else 12, b=8),
        paper_bgcolor=PANEL, plot_bgcolor=PANEL,
        font=dict(family="Segoe UI, Inter, sans-serif", size=12, color=INK_2),
        colorway=CHART_COLORS, hovermode="x unified",
        legend=dict(orientation="h", x=0, y=1.02, yanchor="bottom", font=dict(size=12)),
        hoverlabel=dict(bgcolor="#0B0E1E", bordercolor=LINE_STRONG, font=dict(color=INK, size=12)),
    )
    fig.update_xaxes(showgrid=False, linecolor=LINE, tickfont=dict(color=INK_3, size=11.5))
    fig.update_yaxes(gridcolor=LINE, zeroline=False, tickfont=dict(color=INK_3, size=11.5), rangemode="tozero")
    if percent:
        fig.update_yaxes(tickformat=".0%")
    if previous:
        fig.add_vrect(x0=previous[0], x1=previous[1], fillcolor="rgba(125,132,168,0.12)", line_width=0, layer="below")
    if last:
        fig.add_vrect(x0=last[0], x1=last[1], fillcolor="rgba(139,92,246,0.18)", line_width=0, layer="below")
    return fig
