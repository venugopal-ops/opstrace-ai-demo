"""
OpsTrace AI - Business Opportunities page (Step 9b)

Shows the change detector's findings (detector.py, Step 9a, unchanged): problems ranked by
priority, a details view for one finding, the watch list and improvements. Display only: every
number comes from detector.run() and detector.evaluate(); views/opportunities_content.py merges
duplicates and chooses wording. Facts and statistical evidence only: no causes, no
recommendations, no money estimates. Nothing here reads an answer key.

The detector always compares the last 4 weeks with the previous 8 weeks, so this page has no
period switch. It runs once and the result is kept (Streamlit cache) for every later visit.
Layout: docs/DESIGN.md section 9.3.1.

Step 10b (DESIGN.md 9.3.2) adds the impact estimates (impact.py, rules in 11.2, unchanged): a
"Full opportunity" column labelled as an estimate, the largest loan-volume tile (one
opportunity, never a total), overlap notes, an "Assumptions and calculation" table and a what-if
that keeps the observed baseline, the hypothetical scenario level and the estimated impact apart.

Step 10c (DESIGN.md 9.3.3, rules in 11.3) adds actions: a "Create action" form in Details and an
"Action tracking" section with status controls, realised results (realised.py) kept apart from
estimates, and backup / reset. Records are saved by actions.py; a damaged file is never overwritten.

MR-2b (DESIGN.md 9.3.1, Amendment MR-2b): an executive opportunity and risk review - summary line and
tiles, the largest single loan-volume estimate, a six-column table (content.agenda_rows) with the approved
wording, and metric notes in Details. Numbers, order, values, estimates and overlaps are unchanged.

BO-M1 (bug fix): the Details picker remembers the finding itself, not its position in the list, and is
rebuilt for each area, so its label always names the finding shown below it.

MR-4 point 1 (M2a-1): under "High priority", "Why this order" and a closed "How priority is decided" fold-out
(fixed approved wording that restates the detector's rules) replace the MR-2b ranking note.

MR-4 point 4 (M2a-2): Details and the what-if word each estimate as the findings table does (own unit, "per 4
weeks"); the what-if's first box reads "Current level (last 4 weeks)"; the assumptions' first row reads "Gap to the
previous level"; a segment with no cases in the last 4 weeks says so. Wording only: every number is unchanged.

MR-4 point 5 (M2a-3): "How it passed the rules" is written in business words with each rule's threshold; the p-value, test
name and both periods' counts sit in a closed "Statistical detail" fold-out; the table's evidence line says "above /
below the previous level in N of 4 recent weeks". Wording only: every figure still comes from the detector.

MR-4 point 3 and its M2a-4 clarification: measure names are shown as the approved business names (content.page_title,
display only; saved actions keep the technical title); the assumptions table shows whole numbers; the segment,
what-if, comparison-sentence and Action tracking wording is aligned. Wording only: no calculation changes.

Amendment MR-5 (final refinement): both comparison periods in the header; a plain-English summary and tile notes;
a calmer "largest estimated opportunity" card; short priority definitions; one-line "why this order"; an
ACTUAL / ESTIMATE legend; clearer table headers (the cases involved move up in the change cell); an "At a glance"
strip in Details. Wording and presentation only: detection, ranking, numbers and estimates are unchanged.

Amendment MR-6 (CEO-level refinement): one card per finding (High findings shown, Medium in a fold-out) with a
"Why it matters" sentence; the earlier six-column table kept under "Compare all findings in a table"; a two-part
"How priority is decided" (the real ranking basis, then management's questions) with the technical rules in a
fold-out; readability sizes; Action tracking before the Watch list. Wording and presentation only.

Amendment MR-7: the whole "How priority is decided" section is one closed fold-out (its technical rules sit inside it,
under their own label); in Details, a finding with no action shows "No management actions created for this
opportunity yet." and the creation form (unchanged) opens only from "+ Add management action" (with Cancel).
"""

from datetime import date

import plotly.graph_objects as go
import streamlit as st

import actions as act
import detector as det
import impact as im
import realised as rl
import ui
from findings import (get_estimates, get_funnel, get_inputs, get_measures, get_overlaps,  # shared (Steps 9c-10c)
                      get_results, problem_key)
from views import opportunities_content as content

CONFIG = {"displayModeBar": False}
WEEKS = det.PREVIOUS_WEEKS + det.LAST_WEEKS


@st.cache_data(show_spinner=False)
def get_segments(measure_key):
    """Every segment of one measure, evaluated with the detector's own rules (for the details view)."""
    d, qa = get_inputs()
    m = {x.key: x for x in det.catalogue(d, qa)}[measure_key]
    records = m.build()
    records = records[records["week"].isin(WEEKS)]
    return [(dim, [(label, det.evaluate(records[mask], m.kind, m.better)) for label, mask in fn(records).items()])
            for dim, fn in m.dims]


f = content.findings(get_results())
estimates, overlaps = get_estimates(), get_overlaps()             # Step 10b: from impact.py, calculated once
numbers = content.rank_numbers(f["problems"])                      # overall rank, kept under an area filter
titles = {problem_key(p): content.page_title(p) for p in f["problems"]}      # as shown here (MR-4 point 3, M2a-4)
HYPOTHETICAL = '<span class="ot-kind" style="color:#C9CDE6">hypothetical</span>'

# Step 10c: the saved actions (a damaged file is reported and every save button is disabled)
try:
    action_list, actions_error = act.load(), None
except act.ActionsFileError as error:
    action_list, actions_error = [], str(error)
can_save = actions_error is None
problems_by_key = {problem_key(p): p for p in f["problems"]}
realised_results = rl.measure_all(f["problems"], action_list, get_measures(), key=problem_key)


def save_actions(new_list, message):
    """Save with actions.py (safe save) and refresh the page with a short confirmation."""
    act.save(new_list)
    st.session_state["opp_action_msg"] = message
    st.rerun()


def set_add_form(flag_key, is_open):
    """Open or close one finding's 'Add management action' form (Amendment MR-7); nothing is saved here."""
    st.session_state[flag_key] = is_open


def action_table(items):
    ui.compact_table(*content.action_rows(items, numbers, titles, estimates, realised_results, overlaps,
                                          problems_by_key))

# ---- 1. Header, summary line, tiles ------------------------------------------------------
ui.page_header(content.PAGE_TITLE, content.HEADER_PERIODS)                                  # MR-5: both periods
# MR-5: summary and tiles from the counts; the largest single loan-volume estimate (never a sum)
st.markdown(f'<div class="ot-panel" style="font-size:14.5px;margin-bottom:12px"><b>{ui._e(content.exec_summary(f))}</b>'
            f'</div>', unsafe_allow_html=True)
ui.kpi_row([ui.kpi(label, value, "count", note=note) for label, value, note in content.summary_tiles(f)], columns=4)
callout = content.largest_callout(f["problems"], estimates, overlaps, numbers)
if callout:                                                        # one opportunity, never a sum (DESIGN.md 9.3.2)
    st.markdown(f'<div class="ot-opp"><div class="ot-opp-top">{ui._e(content.CALLOUT_TITLE)} '
                f'{ui.kind_label("estimate")}</div><div class="ot-opp-fig">{ui._e(callout[0])}</div>'
                f'<div class="ot-opp-cap">{ui._e(callout[1])}</div>'
                f'<div class="ot-opp-find">{ui._e(callout[2])}</div>'
                f'<div class="ot-muted ot-opp-note">{ui._e(callout[3])}</div></div>', unsafe_allow_html=True)
# Page-only styles: wide tables scroll sideways inside their own box on a phone (instead of moving the whole
# page), the tile notes may wrap, the three blocks (opportunity card, filters, findings) are visibly separate,
# and on a phone the highlighted estimate boxes wrap instead of running off the screen.
MUTED = "#A9B0CF"                       # secondary text on the dark panels (about 8.6:1 contrast)
st.markdown('<style>[data-testid="stMarkdownContainer"]:has(> table.ot-table) { overflow-x: auto; } '
            '.ot-chg, .ot-chg > span { white-space: normal; } '
            # Amendment MR-6 typography (this page only): 14px table text, 13px secondary text in a lighter grey,
            # 17px section headings, 28px tile values and slightly roomier rows
            '.ot-table { font-size: 14px; } .ot-table td { padding-top: 12px; padding-bottom: 12px; } '
            f'.ot-table td .ot-sub2, .ot-muted, .ot-filter-note {{ color: {MUTED} !important; }} '
            '.ot-table td .ot-sub2 { font-size: 13px; } .ot-filter-note { font-size: 13px; } '
            '.ot-sec { margin-top: 10px; } .ot-sec h2 { font-size: 18px !important; } .ot-sec span { font-size: 13.5px; } '
            '.ot-kpi { min-height: 96px; } .ot-kpi .ot-val { font-size: 28px; } '
            '.ot-kpi .ot-muted { font-size: 13px; line-height: 1.4; } '
            '.ot-kpi .ot-chg .ot-muted { margin-left: 0; } '          # no change figure here: no indent (ui.py unchanged)
            '.ot-opp { border: 1px solid rgba(139,92,246,.32); border-left: 4px solid #8B5CF6; border-radius: 10px; '
            'background: linear-gradient(90deg, rgba(139,92,246,.12), rgba(14,18,36,0)); padding: 14px 20px; '
            'margin: 4px 0 22px; } '
            '.ot-opp-top { font-size: 12px; font-weight: 650; letter-spacing: .06em; text-transform: uppercase; '
            'color: #C9CDE6; } '
            '.ot-opp-fig { font-size: 36px; font-weight: 700; color: #B6A4FF; line-height: 1.15; margin: 4px 0 0; } '
            '.ot-opp-cap { font-size: 14px; color: #AEB4D0; } '
            '.ot-opp-find { font-size: 15px; font-weight: 600; margin: 8px 0 4px; } '
            '.ot-opp-note { font-size: 13px; } '
            '.ot-block { border-top: 1px solid rgba(120,132,255,.18); margin: 10px 0 6px; padding-top: 14px; '
            f'font-size: 12px; font-weight: 650; letter-spacing: .06em; text-transform: uppercase; color: {MUTED}; }} '
            f'.ot-legend-line {{ font-size: 13px; color: {MUTED}; margin: 10px 0 14px; }} '
            '.ot-def { font-size: 14px; color: #C9CDE6; margin: 2px 0 12px; } '
            # finding cards (Amendment MR-6): one card per finding. The body is one column; when the card itself is at
            # least 1000px wide (a container query, so it follows the card, not the window) it becomes two columns:
            # why it matters and management focus on the left, the three boxes on the right. No sideways scrolling.
            '.ot-cards { display: flex; flex-direction: column; gap: 12px; margin: 4px 0 12px; } '
            '.ot-card { background: #0E1224; border: 1px solid rgba(120,132,255,.18); border-radius: 12px; '
            'padding: 14px 18px; container-type: inline-size; } '
            '.ot-card-head { display: flex; align-items: center; gap: 10px; margin-bottom: 4px; flex-wrap: wrap; } '
            '.ot-card-num { background: rgba(142,162,255,.14); color: #C3CEFF; border: 1px solid rgba(142,162,255,.4); '
            'border-radius: 6px; padding: 1px 9px; font-size: 13px; font-weight: 600; } '
            '.ot-card-link { margin-left: auto; font-size: 13px; font-weight: 600; color: #8EA2FF; '
            'text-decoration: none; white-space: nowrap; } '
            '.ot-card-pri { font-size: 12px; letter-spacing: .06em; text-transform: uppercase; color: #F5A65B; '
            'font-weight: 600; } '
            '.ot-card-title { font-size: 16px; font-weight: 650; line-height: 1.35; color: #ECEEFA; } '
            f'.ot-card-metric {{ font-size: 13px; color: {MUTED}; margin: 2px 0 10px; }} '
            '.ot-card-body { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; '
            'border-top: 1px solid rgba(120,132,255,.14); padding-top: 10px; } '
            '.ot-card-why { grid-area: why; } .ot-card-grid { grid-area: boxes; } .ot-card-focus { grid-area: focus; } '
            '.ot-card-body { grid-template-areas: "why" "boxes" "focus"; } '
            '@container (min-width: 1000px) { .ot-card-body { grid-template-columns: minmax(0, 1fr) minmax(0, 1.65fr); '
            'grid-template-areas: "why boxes" "focus boxes"; align-items: start; column-gap: 18px; } } '
            f'.ot-card-lbl {{ font-size: 12px; letter-spacing: .06em; text-transform: uppercase; color: {MUTED}; '
            'font-weight: 600; margin-bottom: 3px; } '
            '.ot-card-whytxt, .ot-card-focustxt { font-size: 14px; line-height: 1.5; color: #ECEEFA; } '
            '.ot-card-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px; } '
            '.ot-card-box { background: #141A33; border-radius: 8px; padding: 10px 12px; min-width: 0; } '
            '.ot-card-big { font-size: 18px; font-weight: 650; color: #ECEEFA; line-height: 1.3; margin-top: 2px; } '
            '.ot-card-big.ot-kind-estimate { color: #B6A4FF; font-size: 20px; } '
            '.ot-card-est { font-size: 14px; line-height: 1.4; } '
            '.ot-card-delta { font-size: 14px; color: #ECEEFA; } '
            f'.ot-card-small {{ font-size: 13px; color: {MUTED}; margin-top: 4px; line-height: 1.45; }} '
            '.ot-card-where { font-size: 14px; color: #ECEEFA; line-height: 1.4; display: block; } '
            '.ot-card-where::first-letter { text-transform: uppercase; } '
            '.ot-card-focus { border-left: 3px solid #8EA2FF; background: rgba(142,162,255,.08); padding: 8px 12px; } '
            # major sections: a subtle divider above, headings 18px
            '.ot-rule { border-top: 1px solid rgba(120,132,255,.18); margin: 20px 0 8px; } '            '@media (max-width: 640px) { .ot-box { white-space: normal; } }</style>', unsafe_allow_html=True)

# ---- 2. Area filter (chips) ----------------------------------------------------------------
st.markdown('<div class="ot-block">Filter findings by business area</div>', unsafe_allow_html=True)
areas = content.area_counts(f["problems"])
options = [f"All areas ({len(f['problems'])})"] + [f"{a} ({n})" for a, n in areas]
chosen = st.pills("Area", options, default=options[0], key="opp_area", label_visibility="collapsed")
area = None if not chosen or chosen == options[0] else chosen.rsplit(" (", 1)[0]
problems = [i for i in f["problems"] if area is None or i["area"] == area]

# ---- 3. Ranked problems: high priority first, the rest one click away ------------------------
high = [i for i in problems if i["priority"] == "High"]
medium = [i for i in problems if i["priority"] == "Medium"]
low = [i for i in problems if i["priority"] == "Low"]
st.markdown('<div class="ot-block">Findings</div>', unsafe_allow_html=True)
st.markdown(f'<div class="ot-legend-line">{ui.kind_label("actual")} = {ui._e(content.LEGEND_ACTUAL)} · '
            f'{ui.kind_label("estimate")} = {ui._e(content.LEGEND_ESTIMATE)}</div>', unsafe_allow_html=True)   # MR-5
st.markdown(f'<div class="ot-sec"><h2>High priority ({len(high)})</h2></div>'
            f'<div class="ot-def">{ui._e(content.PRIORITY_DEFINITIONS["High"])}</div>', unsafe_allow_html=True)
ranked = high + medium + low
if high:                                                           # MR-6: one card per High finding, in rank order
    st.markdown(content.finding_cards(high, estimates, overlaps, numbers), unsafe_allow_html=True)
else:
    st.markdown('<div class="ot-filter-note" style="color:#7D84A8">No high-priority problems in this area.</div>',
                unsafe_allow_html=True)
for label, group, start in (("medium", medium, len(high) + 1), ("low", low, len(high) + len(medium) + 1)):
    if group:
        with st.expander(f"{len(group)} more problem{'s' if len(group) != 1 else ''} ({label} priority)"):
            if label == "medium":
                st.markdown(f'<div class="ot-def">{ui._e(content.PRIORITY_DEFINITIONS["Medium"])}</div>',
                            unsafe_allow_html=True)
            st.markdown(content.finding_cards(group, estimates, overlaps, numbers), unsafe_allow_html=True)
if ranked:                                                         # the earlier six-column table, same data, closed
    with st.expander("Compare all findings in a table"):
        ui.compact_table(*content.agenda_rows(ranked, estimates, overlaps, numbers))

# ---- 3b. How priority is decided: part 1 (the real ranking), part 2 (management's questions), technical rules ----
st.markdown('<div class="ot-rule"></div>', unsafe_allow_html=True)
with st.expander(content.PRIORITY_TITLE):                          # Amendment MR-7: the whole section, closed by default
    st.markdown(f'<div style="font-size:14px;margin:4px 0 4px"><b>{ui._e(content.PRIORITY_INTRO_TITLE)}</b></div>'
                f'<div style="font-size:14px;color:#C9CDE6;margin:0 0 8px">{ui._e(content.PRIORITY_INTRO)}</div>'
                + "".join(f"<div style='font-size:14px;margin:0 0 6px'>• <b>{ui._e(a)}:</b> {ui._e(b)}</div>"
                          for a, b in content.PRIORITY_BASIS)
                + f'<div style="font-size:14px;margin:14px 0 4px"><b>{ui._e(content.WEIGH_TITLE)}</b></div>'
                f'<div style="font-size:14px;color:#C9CDE6;margin:0 0 8px">{ui._e(content.WEIGH_INTRO)}</div>'
                + "".join(f"<div style='font-size:14px;margin:0 0 6px'>• <b>{ui._e(a)}:</b> {ui._e(b)}</div>"
                          for a, b in content.WEIGH), unsafe_allow_html=True)
    # the seven technical bullets: Streamlit cannot nest fold-outs, so they sit here under their own label
    st.markdown('<div style="font-size:14px;margin:14px 0 4px"><b>Technical rules</b></div>'
                '<div style="font-size:14px">' + "".join(f"<div style='margin:0 0 6px'>• {ui._e(x)}</div>"
                                                         for x in content.PRIORITY_RULES) + "</div>",
                unsafe_allow_html=True)

# ---- 4. Details for one finding ---------------------------------------------------------------
if problems:
    st.markdown('<div class="ot-rule"></div>', unsafe_allow_html=True)
    ui.section_title("Details", "supporting evidence: weekly trend, how it passed the rules, and where it is concentrated")
    # BO-M1: the choices are the findings themselves (not positions), and the picker has its own memory
    # for each area, so a filter change always builds a fresh picker. The finding last shown stays
    # selected when it is in the new area; otherwise the area's top-ranked finding is shown.
    by_key = {problem_key(i): i for i in ranked}
    choices = list(by_key)
    last_shown = st.session_state.get("opp_detail_finding")
    chosen = st.selectbox("Finding", choices, index=choices.index(last_shown) if last_shown in by_key else 0,
                          format_func=lambda k: f"#{numbers[k]} · {content.page_title(by_key[k])}",
                          key=f"opp_detail_{area or 'all'}", label_visibility="collapsed")
    st.session_state["opp_detail_finding"] = chosen
    item = by_key[chosen]
    # MR-5: "At a glance" from approved strings only (headline, change, where, management focus), then the fixed note
    st.markdown(f'<div class="ot-panel" style="font-size:13.5px;margin:6px 0 4px"><div class="ot-lbl" '
                f'style="margin-bottom:6px">At a glance</div><b>{ui._e(content.headline(item))}</b><br>'
                f'{ui.kind_label("actual")} <b>{ui._e(content.change_text(item))}</b> · '
                f'{ui._e(content.where_text(item))}<br><span class="ot-muted">Management focus:</span> '
                f'{ui._e(content.management_focus(item) or "–")}</div>'
                f'<div class="ot-filter-note" style="color:#7D84A8;margin:0 0 10px">{ui._e(content.DETAILS_NOTE)} '
                f'<a href="ai-investigation?finding={numbers[problem_key(item)]}" target="_self" '
                f'style="color:#8EA2FF;text-decoration:none;font-weight:600">Investigate in AI Investigation →</a></div>',
                unsafe_allow_html=True)
    c1, c2 = st.columns([0.56, 0.44])
    with c1:
        dates, values, cases = content.weekly_series(item)
        fig = go.Figure(go.Scatter(
            x=dates, y=values, mode="lines+markers", name=item["name"], connectgaps=False,
            customdata=cases, hovertemplate="Week of %{x|%d %b %Y}<br>%{y" + (":.1%" if item["kind"] in (det.RATE, det.SNAPSHOT)
                                                                              else ":.2f") + "}<br>%{customdata:,} cases<extra></extra>"))
        previous, last = content.chart_windows()
        fig = ui.style_chart(fig, content.page_title(item), height=270, previous=previous, last=last,   # MR-4, M2a-4
                             percent=item["kind"] in (det.RATE, det.SNAPSHOT))
        if item["kind"] in (det.RATE, det.SNAPSHOT):
            fig.update_yaxes(tickformat=".1%")
        st.plotly_chart(fig, width="stretch", config=CONFIG)
        st.markdown(f'<div class="ot-period-key"><span><i style="background:rgba(125,132,168,.35)"></i>'
                    f'{content.CHART_KEY_PREVIOUS}</span><span><i style="background:rgba(139,92,246,.45)"></i>'
                    f'{content.CHART_KEY_LAST}</span></div>', unsafe_allow_html=True)
    with c2:
        checks = "".join(f'<div style="margin:0 0 9px"><span class="ot-good">&#10003;</span> <b>{ui._e(name)}</b>'
                         f'<br><span class="ot-muted" style="font-size:12.5px">{ui._e(detail)}</span></div>'
                         for name, detail in content.business_checklist(item))      # MR-4 (M2a-3)
        where = content.concentration_text(item)
        st.markdown(
            f'<div class="ot-panel" style="font-size:13px"><div class="ot-lbl" style="margin-bottom:8px">How it passed the '
            f'rules {ui.kind_label("actual")}</div>{checks}'
            f'<div style="border-top:1px solid rgba(120,132,255,.14);padding-top:9px;margin-top:4px">'
            f'<b>{ui._e(content.before_after(item))}</b> ({ui._e(content.fmt_change(item))}) · '
            f'{ui._e(item["area"])} · priority {ui.priority_pill(item["priority"])}<br>'
            + (f'<span>{ui._e(where)}</span><br>' if where else "")
            + f'<span class="ot-muted">{ui._e(content.filter_hint(item))}</span><br>'
            f'<a href="{ui._e(content.link(item))}" target="_self" style="color:#8EA2FF;font-weight:600;text-decoration:none">'
            f'Open {ui._e(content.PAGE_NAMES[item["page"]])}'
            f'{" (last 4 weeks)" if item["page"] != "quality-insights" else ""} &rarr;</a></div></div>',
            unsafe_allow_html=True)
        with st.expander(content.STATISTICAL_DETAIL_TITLE):                     # MR-4 (M2a-3): closed by default
            st.markdown('<div style="font-size:13px">' + "".join(f"<div style='margin:0 0 6px'>• {ui._e(x)}</div>"
                                                                 for x in content.statistical_detail(item)) + "</div>",
                        unsafe_allow_html=True)

    # Step 10b: estimated impact, assumptions, overlaps and what-if (DESIGN.md 9.3.2)
    key = problem_key(item)
    full = estimates[key]
    st.markdown(f'<div class="ot-sec" style="margin-top:8px"><h2>Estimated impact</h2><span>full opportunity: the '
                f'gain if the measure returned to its previous 8-week level · {ui.kind_label("estimate")}</span></div>',
                unsafe_allow_html=True)
    est_main, est_small = content.details_estimate(item, full)       # MR-4 (M2a-2): the table's wording, "per 4 weeks"
    est_notes = "<br>".join(f'<span class="ot-muted" style="font-size:12.5px">{ui._e(x)}</span>'
                            for x in ([est_small] if est_small else []) + [full["label"]])
    st.markdown(f'<div style="font-size:13.5px;margin-bottom:8px">{ui.value_box(est_main, "estimate")}'
                f'<br>{est_notes}</div>', unsafe_allow_html=True)
    shared = content.overlap_list(key, overlaps, numbers, titles)
    if shared:
        st.markdown('<div class="ot-panel" style="font-size:13px;margin-bottom:8px"><b>Overlap – do not add.</b> '
                    f'{ui._e(content.OVERLAP_NOTE)}<br>'
                    + "<br>".join(f"#{n} · {ui._e(t)}" for n, t in shared) + "</div>", unsafe_allow_html=True)
    with st.expander("Assumptions and calculation"):
        ui.compact_table(*content.assumption_rows(item, full))
        st.markdown(f'<div class="ot-filter-note" style="color:#7D84A8">{ui._e(content.ASSUMPTIONS_NOTE)}</div>',
                    unsafe_allow_html=True)                            # MR-4 clarification (M2a-4)
    limits = content.metric_notes(item)                            # MR-2b: metric limitations
    if limits:
        with st.expander("Metric notes and limitations"):
            st.markdown('<div style="font-size:13px">' + "".join(f"<div style='margin:0 0 6px'>• {ui._e(x)}</div>"
                                                                 for x in limits) + "</div>", unsafe_allow_html=True)

    st.markdown('<div class="ot-sec" style="margin-top:8px"><h2>What-if</h2><span>choose the share of the gap '
                'closed; the estimate is recalculated</span></div>', unsafe_allow_html=True)
    pct = st.slider("Share of the gap closed (%)", 0, 100, 50, step=5, key=f"opp_whatif_{key}")
    share = pct / 100
    w = content.what_if_parts(item, full, im.estimate(item, get_funnel(), share), share)
    b1, b2, b3 = st.columns(3)
    for col, title, label, value, note, box in (
            (b1, "Current level (last 4 weeks)", ui.kind_label("actual"), w["baseline"], w["baseline_note"], ""),   # MR-4
            (b2, "Scenario level", HYPOTHETICAL, w["scenario"], w["scenario_note"], ""),
            (b3, "Estimated impact", ui.kind_label("estimate"), w["impact"], w["impact_note"], "ot-box-estimate")):
        with col:
            st.markdown(f'<div class="ot-panel {box}" style="font-size:13px;min-height:96px"><div class="ot-lbl" '
                        f'style="margin-bottom:6px">{title} {label}</div><b style="font-size:15px">{ui._e(value)}</b>'
                        + (f'<br><span class="ot-muted">{ui._e(note).replace(chr(10), "<br>")}</span>' if note else "")
                        + "</div>",
                        unsafe_allow_html=True)
    st.markdown(f'<div class="ot-filter-note" style="color:#7D84A8;margin:6px 0 4px">{ui._e(w["compare"])} '
                f'{ui._e(w["note"])}</div>', unsafe_allow_html=True)

    # Step 10c: actions for this opportunity, and the form to create one (DESIGN.md 9.3.3)
    st.markdown('<div class="ot-sec" style="margin-top:8px"><h2>Actions for this opportunity</h2><span>status is '
                'set by people; realised results are measured automatically from the data after implementation'
                '</span></div>',
                unsafe_allow_html=True)
    linked = [a for a in action_list if act.opportunity_key(a) == key]
    if linked:
        action_table(linked)
    else:
        st.markdown('<div class="ot-filter-note" style="color:#A9B0CF">No management actions created for this '
                    'opportunity yet.</div>', unsafe_allow_html=True)             # Amendment MR-7
    # Amendment MR-7: the creation form is behind "+ Add management action" (open or closed is remembered for each
    # finding). The form itself is unchanged: it keeps what was typed when an entry is refused; after a successful
    # create it closes and a new (empty) form is used next time by changing its name.
    add_open = f"opp_add_open_{numbers[key]}"
    created = False
    if st.session_state.get(add_open):
        with st.form(f"opp_new_action_{key}_{st.session_state.get('opp_form_n', 0)}", clear_on_submit=False):
            fc1, fc2 = st.columns([0.62, 0.38])
            description = fc1.text_input("Action description", max_chars=act.DESCRIPTION_LIMITS[1])
            owner = fc2.text_input("Owner (role or fictional name)", max_chars=act.OWNER_LIMITS[1],
                                   help=content.ACTION_HELP["owner"])
            notes_new = st.text_area("Notes (optional)", max_chars=act.NOTES_MAX, height=68)
            created = st.form_submit_button("Create action (starts as Proposed)", disabled=not can_save)
        st.button("Cancel", key=f"opp_add_cancel_{numbers[key]}", on_click=set_add_form, args=(add_open, False))
    else:
        st.button("+ Add management action", key=f"opp_add_btn_{numbers[key]}", on_click=set_add_form,
                  args=(add_open, True))
    if created:
        try:
            new_list = act.create(action_list, key, content.finding_title(item), description, owner, notes_new)
            st.session_state["opp_form_n"] = st.session_state.get("opp_form_n", 0) + 1   # fresh form next time
            st.session_state[add_open] = False                                           # the form closes after a create
            save_actions(new_list, f"Action created for #{numbers[key]} · {content.page_title(item)}.")   # shown name only
        except act.ActionError as error:
            st.error(str(error))                                                         # the form stays open

    # Segment-level evidence: every segment of this measure, one dimension at a time
    segments = get_segments(item["measure"])
    dims = [dim for dim, _ in segments]
    default_dim = (item["concentration"][0][0] if item["concentration"]
                   else (item["segment"][0] if item["segment"] else dims[0]))
    st.markdown('<div class="ot-sec" style="margin-top:8px"><h2>Segment evidence</h2><span>the same measure in each '
                'segment, with the detector\'s result for that segment</span></div>', unsafe_allow_html=True)
    dim = st.segmented_control("Segment", dims, default=default_dim, key=f"opp_dim_{item['measure']}",
                               label_visibility="collapsed") or default_dim
    ui.compact_table(*content.segment_rows(item, dict(segments)[dim]))

# ---- 5. Action tracking (Step 10c, DESIGN.md 9.3.3; MR-6: before the Watch list) -----------------------------
st.markdown('<div class="ot-rule"></div>', unsafe_allow_html=True)
ui.section_title("Action tracking", content.action_counts_text(action_list, load_error=bool(actions_error)))
if "opp_action_msg" in st.session_state:
    st.success(st.session_state.pop("opp_action_msg"))
if actions_error:
    st.error(actions_error)
if action_list:
    action_table(action_list)
    by_id = {a["id"]: a for a in action_list}
    pc1, pc2 = st.columns([0.55, 0.45])
    with pc1:
        chosen_id = st.selectbox("Action", list(by_id), key="opp_action_pick",
                                 format_func=lambda i: f"#{i} · {by_id[i]['description'][:60]}")   # status: in the table
        chosen = by_id[chosen_id]
        today = date.today()                                   # read from the computer each time
        first_day = act.DATA_END.toordinal() + 1
        can_implement = can_save and chosen["status"] == act.APPROVED and today.toordinal() >= first_day
        day = st.date_input("Implementation date", value=today, min_value=date.fromordinal(first_day),
                            max_value=max(today, date.fromordinal(first_day)), format="DD/MM/YYYY",
                            help=content.ACTION_HELP["implemented"], key=f"opp_impl_date_{chosen_id}")
        bc1, bc2, bc3 = st.columns(3)
        try:
            if bc1.button("Approve", disabled=not can_save or chosen["status"] != act.PROPOSED, width="stretch"):
                save_actions(act.approve(action_list, chosen_id), f"Action #{chosen_id} approved.")
            if bc2.button("Mark implemented", disabled=not can_implement, width="stretch"):
                save_actions(act.implement(action_list, chosen_id, day),
                             f"Action #{chosen_id} marked implemented on {day:%d %b %Y}.")
            if bc3.button("Move back one step", disabled=not can_save or chosen["status"] == act.PROPOSED,
                          width="stretch"):
                save_actions(act.move_back(action_list, chosen_id), f"Action #{chosen_id} moved back one step.")
        except act.ActionError as error:
            st.error(str(error))
    with pc2:
        new_notes = st.text_area("Notes", value=chosen["notes"], max_chars=act.NOTES_MAX, height=96,
                                 key=f"opp_notes_{chosen_id}")
        if st.button("Save notes", disabled=not can_save):
            try:
                save_actions(act.edit_notes(action_list, chosen_id, new_notes), f"Notes saved for action #{chosen_id}.")
            except act.ActionError as error:
                st.error(str(error))
elif not actions_error:
    st.markdown('<div class="ot-filter-note" style="color:#7D84A8">Create one from an opportunity\'s '
                'Details above.</div>', unsafe_allow_html=True)         # "No actions yet." is the heading's line

if st.session_state.pop("opp_reset_clear", False):
    st.session_state.pop("opp_reset_ok", None)
with st.expander("Backup and reset"):
    st.markdown(f'<div class="ot-filter-note" style="color:#7D84A8">{ui._e(content.ACTION_HELP["backup"])} '
                f'{ui._e(content.ACTION_HELP["reset"])}</div>', unsafe_allow_html=True)
    backup = act.backup_bytes()
    st.download_button("Download backup", data=backup or b"", file_name=f"actions_backup_{date.today():%Y%m%d}.json",
                       mime="application/json", disabled=not backup)
    understood = st.checkbox("I understand: the file is kept as a dated backup", key="opp_reset_ok")
    if st.button("Reset all actions", disabled=not understood or not act.ACTIONS_FILE.exists()):
        kept = act.reset()
        st.session_state["opp_reset_clear"] = True               # untick the box on the next run
        st.session_state["opp_action_msg"] = f"All actions reset. The previous file is kept as {kept.name}."
        st.rerun()
    # M2-1: the actions file in use, shown inside this section (it confirms which file is used,
    # e.g. the scratch file of the test preview); the file path behaviour itself is unchanged.
    st.markdown(f'<div class="ot-filter-note" style="color:#7D84A8">Actions file in use: {ui._e(str(act.ACTIONS_FILE))}'
                f'</div>', unsafe_allow_html=True)

# ---- 6. Watch list and improvements (MR-6: last, after the actions) ---------------------------------------------
st.markdown('<div class="ot-rule"></div>', unsafe_allow_html=True)
ui.section_title("Watch list", content.PRIORITY_DEFINITIONS["Under observation"])        # MR-5
with st.expander(content.watch_summary(f["watch"])):
    for label, why, group in content.watch_groups(f["watch"]):
        st.markdown(f'<div class="ot-sec" style="margin-top:6px"><h2>{ui._e(label)} ({len(group)})</h2>'
                    f'<span>{ui._e(why)}</span></div>', unsafe_allow_html=True)
        ui.compact_table(*content.watch_rows(group))
ui.section_title("Improvements", "changes in the good direction that meet every rule")
if f["improvements"]:
    ui.compact_table(*content.problem_rows(f["improvements"], 1))
else:
    st.markdown('<div class="ot-filter-note" style="color:#7D84A8">None meet every rule in this period.</div>',
                unsafe_allow_html=True)

st.markdown(f'<div class="ot-filter-note" style="color:#7D84A8;margin-top:14px">{ui._e(content.SCOPE_NOTE)}</div>',
            unsafe_allow_html=True)
