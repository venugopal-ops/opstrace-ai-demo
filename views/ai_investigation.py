"""
OpsTrace AI - AI Investigation page (Step 11: template brief, no AI yet)

Choose one change-detector problem; the page shows its six-step investigation brief
(docs/DESIGN.md 9.4.1 and 11.4). Display only: investigation.evidence_pack() gathers the facts
from existing results (detector, impact.py, overlaps, realised rules), and
views/ai_investigation_content.py turns them into the brief with fixed templates. No AI model is
used. Before a brief is shown, investigation.unsupported_numbers() and investigation.cause_words()
check it; if either finds anything, the brief is not shown. Nothing here reads an answer key.

Step 12d (DESIGN.md 9.4.2): a "Write AI brief (Claude)" button asks ai_brief.generate() for an
AI-written brief. The template stays the default and the fallback (amber note with the reason);
an AI brief that passes every check replaces it, labelled as AI-generated, with a "Show template
brief" toggle. AI briefs are kept in the browser session only. The 8504 test preview can use a
clearly labelled simulated Claude (no API call).

Amendment AI-11 (Stage 1, navigation and header): the side list is replaced by a rail of numbered chips, previous /
next and a dropdown (one value, st.session_state["inv_n"], is shared by all of them and by the link ?finding=N from
Business Opportunities); above the brief sit the finding header (the approved Business Opportunities headline, "Why it
matters" and management focus) and four key-number tiles. The six steps, the chart and the AI button are unchanged.

Amendment AI-12: for Findings #1 and #2 only (enrichment.ENABLED), the template brief carries a little more approved
wording (see views/ai_investigation_enrichment.py), and their step 1 is shown openly above the chart, with the fold-out
keeping step 2. Every other finding is drawn exactly as before.

Amendment AI-13: for the same two findings the section headings are plain English (what may be driving the change, options
to test, potential impact), step 4 shows no repeated tag pill, a hypothesis shows its explanation on its own line and step 6
shows five labelled lines. Display only: the data tags, step titles and fixed disclaimer are unchanged.

Amendment AI-17 (visual polish, this page only): the page title really renders at 22px in the primary text colour (rules scoped to this page's own heading, because
Streamlit drops an inline !important), the step 5 and 6 cards keep their own
height, the step 4 sub-line is gone, Previous and Next share a row on a phone, small secondary text is a lighter grey, the
FOR REVIEW chip is blue and the TEMPLATE BRIEF pill is neutral. No wording, tag, evidence or shared style changes.

Amendment AI-16 (wording only): the page's own titles, sub-headings and pill labels are the same plain English for all 17
findings (enrichment.DISPLAY applies to every finding), and repeated per-line pills are dropped where the card's chip already
carries the single class. Item wording, tags, payloads, STEP_TITLES and every safeguard are unchanged; no style changes.

Amendment AI-15 (presentation only): the same six steps, items and tags, drawn the same way for all 17 findings. Steps 1 and
2 are two open cards (step 2, the four statistical rules, is no longer inside a fold-out); only "Timing coincidences" stays
folded. The back link returns to the finding in Business Opportunities (?evidence=N#details, Amendment MR-14). When live AI is
simply switched off, the note beside the button is the one message (no amber box); amber stays for real failures. A fixed
line under the header says AI suggestions are not established causes. Nothing else changes.

Step 12e (DESIGN.md 11.5 Amendment AI-8; 9.4.2 Amendment AI-9): live requests are off unless the
private .env holds exactly OPSTRACE_LIVE_AI=1 (ai_brief.live_enabled()). The note beside the button
says what pressing it will actually do, checked in the same order as ai_brief.generate(): the test
preview first, then the live switch. The page only reads the switch; it never changes .env or the
environment.
"""

import re

import plotly.graph_objects as go
import streamlit as st

import ai_brief                                       # Step 12d: the AI-written brief (DESIGN.md 11.5)
import detector as det
import investigation as inv
import ui
from findings import get_estimates, get_measures, get_overlaps, get_results, problem_key
from views import ai_investigation_content as content
from views import ai_investigation_enrichment as enrichment      # Amendment AI-12 (Findings #1 and #2 only)
from views import opportunities_content as opp

# The note beside the "Write AI brief (Claude)" button (DESIGN.md 9.4.2, Amendment AI-9)
NOTE_SIMULATED = "Test preview: a simulated Claude writes this brief. No API request is sent and nothing is charged."
NOTE_LIVE_OFF = ("Live AI requests are switched off. Pressing the button shows the template brief below. "
                 "No request is sent and nothing is charged.")
NOTE_LIVE_ON = ("Each AI brief starts with one API request, with up to one retry if needed. "
                "Each attempt may incur charges.")


def button_note():
    """The one note that matches what pressing the button will do - same order as ai_brief.generate():
    the test preview first, then the live switch (read only, never changed)."""
    if ai_brief.simulated_mode():
        return NOTE_SIMULATED
    if ai_brief.live_enabled():
        return NOTE_LIVE_ON
    return NOTE_LIVE_OFF


# Each tag in words, with its own style (the tag text itself keeps the groups clear without colour)
STYLES = """<style>
.inv-step{margin:0 0 12px}.inv-step h3{font-size:15px;margin:0 0 6px;display:flex;gap:8px;align-items:center}
.inv-item{font-size:13.5px;line-height:1.5;margin:0 0 6px;padding:2px 0 2px 10px;border-left:3px solid transparent}
.inv-tag{display:inline-block;font-size:11.5px;font-weight:700;letter-spacing:.04em;padding:1px 7px;border-radius:9px;
 margin-right:6px;vertical-align:1px;white-space:nowrap}
.inv-actual .inv-tag{color:#A9B0CF;border:1px solid rgba(125,132,168,.45)}
.inv-confirmed{border-left:3px solid #34D399}.inv-confirmed .inv-tag{color:#34D399;background:rgba(52,211,153,.12)}
.inv-timing .inv-tag{color:#F5B74E;background:rgba(245,183,78,.12)}
.inv-hypothesis{border-left:3px dotted #9AA3C7}.inv-hypothesis .inv-tag{color:#C3C9E4;border:1px dashed #9AA3C7}
.inv-recommendation .inv-tag{color:#8EA2FF;background:rgba(142,162,255,.14)}
.inv-estimate .inv-tag{color:#B6A4FF;background:rgba(139,92,246,.16)}
.inv-estimate .ot-box{white-space:normal;display:inline;line-height:1.9;
 -webkit-box-decoration-break:clone;box-decoration-break:clone}
.inv-template{font-size:11px;font-weight:700;color:#A9B0CF;border:1px solid rgba(125,132,168,.45);border-radius:10px;
 padding:2px 9px;margin-left:8px;vertical-align:3px}
.inv-ai,.inv-simulated{font-size:11px;font-weight:700;border-radius:10px;padding:2px 9px;margin-left:8px;vertical-align:3px}
.inv-ai{color:#B6A4FF;border:1px solid rgba(139,92,246,.6);background:rgba(139,92,246,.12)}
.inv-simulated{color:#8EA2FF;border:1px dashed rgba(142,162,255,.7);background:rgba(142,162,255,.10)}
.inv-amber{font-size:13px;color:#F5B74E;border:1px solid rgba(245,183,78,.45);background:rgba(245,183,78,.08);
 border-radius:8px;padding:7px 11px;margin:0 0 10px}
/* Amendment AI-11 (Stage 1): the finding header and the key-number tiles; the rail is styled by its key class */
.inv-find{container-type:inline-size;background:linear-gradient(180deg,#121830,#0D1126);border:1px solid rgba(255,255,255,.06);
 border-radius:14px;box-shadow:0 10px 30px rgba(0,0,0,.35);padding:20px 24px;margin:6px 0 12px}
.inv-find-head{display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin-bottom:6px}
.inv-find-num{background:rgba(142,162,255,.14);color:#C3CEFF;border:1px solid rgba(142,162,255,.4);border-radius:6px;
 padding:1px 9px;font-size:13px;font-weight:600}
.inv-find-area{font-size:13px;color:#A9B0CF}
.inv-find-body{display:grid;grid-template-columns:minmax(0,1fr);gap:14px}
@container (min-width:760px){.inv-find-body{grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);column-gap:24px}}
.inv-find-title{font-size:26px;font-weight:700;line-height:1.25;letter-spacing:-.01em;color:#FFFFFF}
.inv-find-measure{font-size:13px;color:#A9B0CF;margin:3px 0 12px}
.inv-find-lbl{font-size:12px;letter-spacing:.06em;text-transform:uppercase;color:#B7BEDD;font-weight:600;margin-bottom:3px}
.inv-find-txt{font-size:14px;line-height:1.55;color:#ECEEFA}
.inv-find-focus{border-left:3px solid #8EA2FF;background:rgba(142,162,255,.08);padding:10px 14px;align-self:start}
.inv-tiles-wrap{container-type:inline-size;margin:0 0 14px}
.inv-tiles{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}
@container (min-width:900px){.inv-tiles{grid-template-columns:repeat(4,minmax(0,1fr));gap:12px}}
.inv-tiles .ot-kpi{min-height:0;padding:16px 18px;background:linear-gradient(180deg,#141A36,#0D1126);
 border:1px solid rgba(255,255,255,.06);border-radius:14px;box-shadow:0 10px 24px rgba(0,0,0,.32)}
.inv-tiles .ot-kpi::after{height:3px;opacity:1;background:#8EA2FF}
.inv-tiles .ot-kpi .ot-val{font-size:34px;font-weight:700;letter-spacing:-.02em;margin:8px 0 6px;color:#FFFFFF}
.inv-tiles .ot-muted{font-size:13.5px;color:#B7BEDD}
.inv-tiles .ot-chg .ot-muted{margin-left:0}
.inv-tiles .ot-chg>span{white-space:normal}
.inv-unit{font-size:15px;font-weight:500;letter-spacing:0;color:#B7BEDD}
.inv-arrow{font-size:.62em;margin-right:6px;vertical-align:.16em}
.inv-tiles .inv-t-before::after,.inv-tiles .inv-tone-muted::after{background:#6B7399}
.inv-tiles .inv-tone-bad::after{background:#FF7C92}.inv-tiles .inv-tone-good::after,.inv-tiles .inv-t-evidence::after{background:#34D399}
.inv-tiles .inv-tone-bad .ot-val{color:#FF7C92}.inv-tiles .inv-tone-good .ot-val,.inv-tiles .inv-t-evidence .ot-val{color:#34D399}
.inv-tiles .inv-tone-muted .ot-val{color:#9AA3C7}
.inv-nav-note{font-size:13px;color:#A9B0CF}
/* Amendment AI-11 (Stage 2): the body sections. Wide: chart left, section 3 right; narrow: one column */
.inv-sec{background:linear-gradient(180deg,#121830,#0D1126);border:1px solid rgba(255,255,255,.06);border-radius:14px;
 box-shadow:0 10px 30px rgba(0,0,0,.35);padding:16px 20px;margin:0 0 12px}
.inv-s1,.inv-s2,.inv-s6{border-left:4px solid rgba(125,132,168,.55)}
.inv-s3{border-left:4px solid #34D399}
.inv-s4{border-left:4px solid #8EA2FF;background:linear-gradient(90deg,rgba(142,162,255,.10),transparent 60%),#0D1126}
.inv-s5{border-left:4px solid #8B5CF6;background:linear-gradient(90deg,rgba(139,92,246,.12),transparent 60%),#0D1126}
.inv-sec-h{font-size:13px;letter-spacing:.06em;text-transform:uppercase;color:#DDE2F7;font-weight:600;margin:0 0 8px;
 display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.inv-sec-n{background:rgba(142,162,255,.14);color:#C3CEFF;border:1px solid rgba(142,162,255,.4);border-radius:6px;
 padding:0 8px;font-size:12px}
.inv-sec-sub{font-size:13px;color:#A9B0CF;margin:-4px 0 8px}
.inv-sec .inv-item{font-size:14px;line-height:1.55}
.inv-sub{background:rgba(255,255,255,.035);padding:10px 12px;margin:0 0 10px}
.inv-sub:last-child{margin-bottom:0}
.inv-sub-conf{border-left:3px solid #34D399;border-radius:0 8px 8px 0;background:rgba(52,211,153,.07)}
.inv-sub-ver{border-left:3px dotted #9AA3C7;border-radius:0 8px 8px 0}
.inv-sub-h{font-size:13px;font-weight:650;color:#ECEEFA;margin:0 0 6px}
.inv-sub .inv-item{border-left:none;padding-left:0}
.inv-two{display:grid;grid-template-columns:repeat(auto-fit,minmax(320px,1fr));gap:12px;margin:0 0 12px;align-items:start}
.inv-two .inv-sec{margin:0}
.st-key-inv_body [data-testid="stHorizontalBlock"]{flex-wrap:wrap!important;gap:16px!important}
.st-key-inv_body [data-testid="stColumn"]:nth-child(1){flex:1.5 1 440px!important;min-width:min(100%,440px)!important}
.st-key-inv_body [data-testid="stColumn"]:nth-child(2){flex:1 1 340px!important;min-width:min(100%,340px)!important}
.st-key-inv_aibar{background:linear-gradient(180deg,#121830,#0D1126);border:1px solid rgba(255,255,255,.06);border-radius:14px;padding:8px 14px;margin:0 0 12px}
.st-key-inv_aibar [data-testid="stHorizontalBlock"]{gap:14px;flex-wrap:wrap!important}
.st-key-inv_aibar [data-testid="stColumn"]:nth-child(1){flex:0 0 auto!important;width:auto!important;min-width:0!important}
.st-key-inv_aibar [data-testid="stColumn"]:nth-child(2){flex:1 1 300px!important;min-width:min(100%,300px)!important}
.inv-aibar-note{font-size:13px;line-height:1.45;color:#A9B0CF}
.inv-two .inv-estimate .ot-box{display:inline-block;max-width:100%;line-height:1.5;padding:4px 10px;margin:0 0 6px}
.inv-disclaimer{font-size:13px;color:#C9CDE6;border-left:3px solid #8EA2FF;background:rgba(142,162,255,.08);
 padding:6px 12px;margin:0 0 12px;border-radius:0 8px 8px 0}
/* Amendment AI-17 (visual polish, this page only): lighter small secondary text, and the phone navigation on one row */
/* Amendment AI-18 (Stage 1): the page title is 28px bold white; a phone puts the template pill under it */
.ot-sec h2:has(.inv-template,.inv-ai,.inv-simulated),.ot-sec h2:has(.inv-template,.inv-ai,.inv-simulated)>span{font-size:28px!important;font-weight:700!important}
.ot-sec h2:has(.inv-template,.inv-ai,.inv-simulated)>span{color:#FFFFFF}
.ot-sec .inv-template{color:#A9B0CF}
.inv-tiles .ot-lbl{color:#A9B0CF}
.st-key-inv_body .ot-period-key{color:#A9B0CF}
@media (max-width:640px){
 .ot-sec h2:has(.inv-template,.inv-ai,.inv-simulated),.ot-sec h2:has(.inv-template,.inv-ai,.inv-simulated)>span{font-size:24px!important}
 .ot-sec h2 .inv-template,.ot-sec h2 .inv-ai,.ot-sec h2 .inv-simulated{display:table;margin:6px 0 0}
 .inv-find{padding:16px 16px}.inv-find-title{font-size:23px}
 .inv-tiles .ot-kpi{padding:14px 14px}.inv-tiles .ot-kpi .ot-val{font-size:26px;white-space:normal}.inv-unit{font-size:13px}
 .inv-sec{padding:14px 14px}.inv-s1,.inv-s2,.inv-s3,.inv-s4,.inv-s5,.inv-s6{border-left-width:3px}
 .st-key-inv_nav [data-testid="stHorizontalBlock"]{flex-wrap:wrap!important;gap:8px!important}
 .st-key-inv_nav [data-testid="stColumn"]:nth-child(-n+2){flex:1 1 calc(50% - 4px)!important;min-width:0!important;width:auto!important}
 .st-key-inv_nav [data-testid="stColumn"]:nth-child(3){flex:1 1 100%!important;min-width:100%!important;width:100%!important}
}
</style>"""
DISCLAIMER = "AI suggestions are not established causes."       # Amendment AI-15: fixed line under the header
TAG_CLASS = {content.ACTUAL: "inv-actual", content.CONFIRMED: "inv-confirmed", content.TIMING: "inv-timing",
             content.HYPOTHESIS: "inv-hypothesis", content.RECOMMENDATION: "inv-recommendation",
             content.ESTIMATE: "inv-estimate"}
TAG_ICON = {content.TIMING: "⏱ "}


def change_marker(change, higher_is_better, text):
    """Amendment AI-18: the arrow shows the DIRECTION the measure moved; the tone shows whether that move is FAVOURABLE.
    The tone is ui.change_tone() (the rule Business Overview uses): good (green), bad (rose) or muted (grey). A zero, an
    unknown value or a change that rounds to zero in `text` gets no arrow and the muted tone. Display only."""
    if change is None or change != change or change == 0 or not any(ch in "123456789" for ch in text):
        return "", "muted"
    return ("▲" if change > 0 else "▼"), ui.change_tone(change, higher_is_better)


def split_value(text):
    """Amendment AI-18: a tile value such as "3.27 days" is drawn as a big number and a smaller unit. The words are the
    same; text that does not start with a number (for example "Very strong") is returned whole."""
    m = re.match(r"^([+\-]?[\d,]*\.?\d+%?)\s+(.+)$", text)
    return (m.group(1), m.group(2)) if m else (text, "")


def tile_html(label, value, note, css="", arrow=""):
    number, unit = split_value(value)
    unit_html = f' <span class="inv-unit">{ui._e(unit)}</span>' if unit else ""
    arrow_html = f'<span class="inv-arrow" aria-hidden="true">{arrow}</span>' if arrow else ""
    return (f'<div class="ot-kpi {css}"><div class="ot-lbl">{ui._e(label)}</div>'
            f'<div class="ot-val">{arrow_html}{ui._e(number)}{unit_html}</div>'
            f'<div class="ot-chg"><span class="ot-muted">{ui._e(note)}</span></div></div>')


def lines_html(parts):
    """Amendment AI-14: the text parts of one item laid out by their line breaks. The first line continues straight after
    the estimate box; each later line is its own paragraph; consecutive lines that start with "- " become one bullet list.
    Every piece of text is escaped, exactly as in the single-line path; a bold part must not hold a line break."""
    lines = "".join(f"<b>{ui._e(t)}</b>" if bold else ui._e(t) for t, bold in parts).split("\n")
    out, i = [lines[0]], 1
    while i < len(lines):
        if lines[i].startswith("- "):
            bullets = []
            while i < len(lines) and lines[i].startswith("- "):
                bullets.append(lines[i][2:])
                i += 1
            out.append('<ul style="margin:4px 0 0;padding-left:20px">' + "".join(f"<li>{b}</li>" for b in bullets) + "</ul>")
        else:
            out.append(f'<span style="display:block;margin-top:8px">{lines[i]}</span>')
            i += 1
    return "".join(out)


def item_html(it, label=None, show_tag=True, note_line=False):
    """One item. The defaults draw it exactly as before. Amendment AI-13 (Findings #1 and #2 only): label replaces the
    tag in the pill, show_tag=False draws no pill, and note_line=True puts a hypothesis's explanation (its second text
    part) on its own line under the question."""
    parts, note = it["parts"], ""
    if note_line and it["tag"] == content.HYPOTHESIS and len(parts) > 1:
        note = ('<span class="inv-note" style="display:block;margin-top:4px;color:#A9B0CF">'
                + "".join(ui._e(t) for t, _ in parts[1:]) + "</span>")
        parts = parts[:1]
    text = "".join(f"<b>{ui._e(t)}</b>" if bold else ui._e(t) for t, bold in parts)
    if it["tag"] == content.ESTIMATE and it["parts"][0][1]:              # the estimate itself: dashed violet box
        first, rest = it["parts"][0][0], "".join(t for t, _ in it["parts"][1:])
        # Amendment AI-14: only an estimate item whose text holds line breaks (Finding #2) is laid out as paragraphs and
        # bullets; every other estimate item takes the original single-line path below, unchanged.
        text = ui.value_box(first, "estimate") + (lines_html(it["parts"][1:]) if "\n" in rest else ui._e(rest))
    pill = (f'<span class="inv-tag">{TAG_ICON.get(it["tag"], "")}{ui._e(label or it["tag"])}</span>' if show_tag else "")
    return f'<div class="inv-item {TAG_CLASS[it["tag"]]}">{pill}{text}{note}</div>'


@st.cache_data(show_spinner=False)
def segment_weekly(measure_key, dim, label):
    """The detector's weekly values for one segment of a measure (detector.evaluate, unchanged)."""
    m = get_measures()[measure_key]
    records = m.build()
    records = records[records["week"].isin(det.PREVIOUS_WEEKS + det.LAST_WEEKS)]
    return det.evaluate(records[dict(m.dims)[dim](records)[label]], m.kind, m.better)["weekly"]


f = opp.findings(get_results())
problems = f["problems"]
numbers = opp.rank_numbers(problems)
titles = {problem_key(p): opp.finding_title(p) for p in problems}
estimates, overlaps = get_estimates(), get_overlaps()
ranked = sorted(problems, key=lambda p: numbers[problem_key(p)])
st.markdown(STYLES, unsafe_allow_html=True)

# ---- Header (its label is filled in at the end: template brief or AI brief) ----------------------
header_slot = st.empty()


def draw_header(label, css_class, n):
    """Title with the brief label, the periods, the links to the finding in Business Opportunities and to the underlying
    page, and (AI-15) the fixed line that AI suggestions are not established causes. n: the finding's # number."""
    module = (f' · <a href="{ui._e(opp.link(problem))}" target="_self" style="color:#8EA2FF;text-decoration:none">'
              f'Open {ui._e(opp.PAGE_NAMES[problem["page"]])}'
              f'{" (last 4 weeks)" if problem["page"] != "quality-insights" else ""} →</a>')
    header_slot.markdown(
        f'<div class="ot-sec" style="margin:0 0 6px;flex-wrap:wrap"><h2 style="font-size:22px;white-space:nowrap">{content.PAGE_TITLE}'
        f'<span class="{css_class}">{ui._e(label)}</span></h2>'
        f'<span><a href="opportunities?evidence={n}#details" target="_self" style="color:#8EA2FF;text-decoration:none">'
        f'← Back to finding #{n} in Business Opportunities</a>{module}</span></div>'
        f'<div class="ot-filter-note" style="color:#A9B0CF;margin:0 0 10px">{opp.HEADER_PERIODS}</div>'
        f'<div class="inv-disclaimer">{ui._e(DISCLAIMER)}</div>',
        unsafe_allow_html=True)


# ---- Finding rail (Amendment AI-11, Stage 1): one chip per finding, previous / next, and a dropdown -----------------
# One value, st.session_state["inv_n"] (the finding's # number), is the single source of truth. The chips, the buttons,
# the dropdown and the link ?finding=N (from Business Opportunities) all set it; each run copies it back into the
# widgets so they always agree. It is kept for the whole browser session, so leaving and returning keeps the finding.
N = len(ranked)
if "inv_n" not in st.session_state:
    wanted = st.query_params.get("finding", "")
    st.session_state["inv_n"] = int(wanted) if str(wanted).isdigit() and 1 <= int(wanted) <= N else 1
n_sel = st.session_state["inv_n"]
st.session_state["inv_rail"], st.session_state["inv_drop"] = n_sel, n_sel
st.query_params["finding"] = str(n_sel)
n_high = sum(p["priority"] == "High" for p in ranked)


def _from_rail():
    if st.session_state.get("inv_rail"):                    # clicking the chosen chip again does nothing
        st.session_state["inv_n"] = st.session_state["inv_rail"]


def _from_drop():
    st.session_state["inv_n"] = st.session_state["inv_drop"]


def _step(delta):
    st.session_state["inv_n"] = min(N, max(1, st.session_state["inv_n"] + delta))


# High findings get a red edge, the rest an amber edge (the first n_high chips are the High findings)
st.markdown(f'<style>.st-key-inv_rail button:nth-of-type(-n+{n_high}){{border-color:rgba(242,99,122,.55)!important}}'
            f'.st-key-inv_rail button:nth-of-type(n+{n_high + 1}){{border-color:rgba(245,166,91,.55)!important}}</style>',
            unsafe_allow_html=True)
st.pills("Finding", list(range(1, N + 1)), selection_mode="single", key="inv_rail", label_visibility="collapsed",
         format_func=lambda n: f"#{n}", on_change=_from_rail)
with st.container(key="inv_nav"):                                   # AI-17: a key class for the phone layout (one row)
    c_prev, c_next, c_drop = st.columns([0.13, 0.13, 0.74], vertical_alignment="center")
    c_prev.button("‹ Previous", key="inv_prev", on_click=_step, args=(-1,), disabled=n_sel == 1, width="stretch")
    c_next.button("Next ›", key="inv_next", on_click=_step, args=(1,), disabled=n_sel == N, width="stretch")
    c_drop.selectbox("Go to a finding", list(range(1, N + 1)), key="inv_drop", label_visibility="collapsed",
                     format_func=lambda k: f"#{k} · {opp.headline(ranked[k - 1])}", on_change=_from_drop)
pick = n_sel - 1
problem = ranked[pick]

# ---- Finding header and key numbers (the approved Business Opportunities wording; nothing is recalculated) -------
why = opp.why_it_matters(problem)
st.markdown(
    f'<div class="inv-find"><div class="inv-find-head"><span class="inv-find-num">#{n_sel}</span>'
    f'{ui.priority_pill(problem["priority"])}<span class="inv-find-area">{ui._e(problem["area"])} · {n_sel} of {N}</span>'
    f'</div><div class="inv-find-body"><div><div class="inv-find-title">{ui._e(opp.headline(problem))}</div>'
    f'<div class="inv-find-measure">{ui._e(opp.page_title(problem))}</div>'
    f'<div class="inv-find-lbl">Why it matters</div><div class="inv-find-txt">{ui._e(why or "–")}</div></div>'
    f'<div class="inv-find-focus"><div class="inv-find-lbl">Management focus</div>'
    f'<div class="inv-find-txt">{ui._e(opp.management_focus(problem) or "–")}</div></div></div></div>',
    unsafe_allow_html=True)
strength_word = (opp.confidence_text(problem["p_value"]) or opp.strength(problem["p_value"])).replace(" evidence", "")
change_text = opp.fmt_change(problem)
arrow, tone = change_marker(problem["change"], problem["better"] == det.HIGHER, change_text)       # Amendment AI-18
ui._render('<div class="inv-tiles-wrap"><div class="inv-tiles">'
           + tile_html("Now", opp.fmt(problem, problem["last"]), "latest 4 weeks", "inv-t-now")
           + tile_html("Before", opp.fmt(problem, problem["previous"]), "previous 8 weeks (baseline)", "inv-t-before")
           + tile_html("Change", change_text, f"{problem['weeks_moved']} of {len(det.LAST_WEEKS)} recent weeks",
                       f"inv-t-change inv-tone-{tone}", arrow)
           + tile_html("Evidence", strength_word, opp.sample_text(problem), "inv-t-evidence")
           + '</div></div>')

right = st.container()                                               # the six-step brief (regrouped in Stage 2)
with right:
    try:
        pack = inv.evidence_pack(problem, problems, estimates, overlaps, numbers, titles)
        steps = content.brief(pack)
        text = content.brief_text(steps)
        unsupported, causes = inv.unsupported_numbers(text, pack), inv.cause_words(text)
    except inv.InvestigationError as error:
        pack, steps, unsupported, causes = None, None, [], []
        st.error(str(error))
    header_label, header_class, label_line, footer = content.TEMPLATE_LABEL.upper(), "inv-template", None, content.FOOTER
    if steps and (unsupported or causes):                             # safeguards: never show a failing brief
        st.error("This brief was not shown because it failed a safeguard. "
                 + (f"Numbers not in the evidence pack: {', '.join(unsupported)}. " if unsupported else "")
                 + (f"Cause wording: {', '.join(causes)}." if causes else ""))
    elif steps:
        # Step 12d: the AI brief (DESIGN.md 9.4.2 and 11.5). The Step 11 template stays the default and
        # the fallback; AI briefs are kept in this browser session only and never written to files.
        key = problem_key(problem)
        ai_results = st.session_state.setdefault("ai_briefs", {})
        ai_view = st.session_state.setdefault("ai_view", {})
        with st.container(key="inv_aibar"):                          # AI-11 (Stage 3): the control sits in a quiet bar
            b1, b2 = st.columns([0.34, 0.66], vertical_alignment="center")
            if b1.button("Write AI brief (Claude)", key=f"ai_write_{pick}"):
                with st.spinner("Claude is writing the brief…"):
                    result = ai_brief.generate(pack)
                if result["source"] == "ai":                               # the Step 11 safeguards, once more
                    ai_text = content.brief_text(result["steps"])
                    failed = inv.unsupported_numbers(ai_text, pack) + inv.cause_words(ai_text)
                    if failed:
                        result = dict(result, source="template", steps=steps,
                                      reason=f"it failed the page safeguards ({', '.join(failed)})")
                ai_results[key] = result
                ai_view[key] = "ai" if result["source"] == "ai" else "template"
            b2.markdown(f'<div class="inv-aibar-note">{ui._e(button_note())}</div>', unsafe_allow_html=True)
        result = ai_results.get(key)
        # AI-15: when live AI is simply switched off, the note beside the button already says so (one message, no amber);
        # amber stays for every real failure (a failed safeguard, a bad reply, the request limit, a missing key).
        if result and result["source"] == "template" and result["reason"] != ai_brief.SWITCHED_OFF_REASON:
            st.markdown(f'<div class="inv-amber">AI brief not shown: {ui._e(result["reason"])}. Showing the template '
                        f'brief.</div>', unsafe_allow_html=True)
        if result and result["source"] == "ai":
            if ai_view.get(key) == "ai":
                steps = result["steps"]
                simulated = result["simulated"]
                header_label = ai_brief.SIMULATED_LABEL if simulated else ai_brief.AI_LABEL
                header_class = "inv-simulated" if simulated else "inv-ai"
                label_line = ai_brief.SIMULATED_LINE if simulated else ai_brief.AI_LINE
                footer = ai_brief.SIMULATED_FOOTER if simulated else ai_brief.AI_FOOTER
                if st.button("Show template brief", key=f"ai_show_template_{pick}"):
                    ai_view[key] = "template"
                    st.rerun()
            elif st.button("Show AI brief", key=f"ai_show_ai_{pick}"):
                ai_view[key] = "ai"
                st.rerun()
        if label_line:
            st.markdown(f'<div class="ot-filter-note" style="color:#C9CDE6;margin:0 0 8px">{ui._e(label_line)}</div>',
                        unsafe_allow_html=True)
        # Amendment AI-11 (Stage 2): the same six steps and the same items, regrouped for a manager. Nothing is added,
        # dropped or reworded; every item (template or AI brief) is drawn exactly once, with its tag.
        by_no = {s["number"]: s for s in steps}
        chip = lambda text, color="#A9B0CF", edge="rgba(125,132,168,.45)": (
            f'<span class="inv-tag" style="color:{color};border:1px solid {edge};margin:0">{ui._e(text)}</span>')
        chip_for = lambda number, text: (chip(text, "#8EA2FF", "rgba(142,162,255,.5)") if number == 4 else chip(text))   # AI-17

        enriched = enrichment.is_enabled(problem_key(problem))        # Amendments AI-12 / AI-13: Findings #1 and #2 only
        # AI-13: for those two findings the headings are plain English, step 4 has no repeated pill and step 6 shows five
        # labelled lines (the label is found by the line's exact text; a line without one keeps its tag).
        shown = enrichment.DISPLAY             # Amendment AI-16: the same plain-English headings for all 17 findings
        line_label = ({content.item_text(it): it["label"] for s in content.brief(pack) for it in s["items"]
                       if it.get("label")} if enriched else {})

        def items_html(items, labelled=False, tags=True):
            return "".join(item_html(it, label=line_label.get(content.item_text(it)) if labelled else None, show_tag=tags,
                                     note_line=enriched) for it in items)

        _same = object()

        def section(number, title, items, sub=None, chip_text=_same, labelled=False, tags=True):
            tag = by_no[number]["tag"] if chip_text is _same else chip_text
            if shown and number in shown["titles"]:
                title = shown["titles"][number]
            if shown and number in shown["subs"]:
                sub = shown["subs"][number]
            if shown and number in shown["chips"]:
                tag = shown["chips"][number]
            return (f'<div class="inv-sec inv-s{number}"><div class="inv-sec-h"><span class="inv-sec-n">{number}</span>{ui._e(title)}'
                    f'{chip_for(number, tag) if tag else ""}</div>' + (f'<div class="inv-sec-sub">{ui._e(sub)}</div>' if sub else "")
                    + items_html(items, labelled, tags) + "</div>")

        step3 = by_no[3]["items"]
        confirmed_items = [it for it in step3 if it["tag"] == content.CONFIRMED]
        timing_items = [it for it in step3 if it["tag"] == content.TIMING]
        verify_items = [it for it in step3 if it["tag"] not in (content.CONFIRMED, content.TIMING)]   # hypotheses
        # AI-15: steps 1 and 2 are open cards for every finding, in order, above the trend and step 3
        # AI-16: steps 1, 2, 4 and 6 are single-class cards, so the card's chip carries the class and the lines draw no pill
        # (step 3 keeps every pill because its classes are mixed; step 5 keeps ESTIMATE on every line; step 6 keeps the five
        # labels of #1 and #2). Only the labels change; every item keeps its tag.
        st.markdown(section(1, by_no[1]["title"], by_no[1]["items"], tags=False), unsafe_allow_html=True)
        st.markdown(section(2, by_no[2]["title"], by_no[2]["items"], tags=False), unsafe_allow_html=True)
        with st.container(key="inv_body"):
            chart_col, factors_col = st.columns([1.5, 1], gap="medium")
            with chart_col:
                # Evidence trend: the problem, and its main segment when the detector found one
                dates, values, cases = opp.weekly_series(problem)
                fig = go.Figure(go.Scatter(x=dates, y=values, mode="lines+markers", name=titles[problem_key(problem)],
                                           customdata=cases, hovertemplate="Week of %{x|%d %b %Y}<br>%{y" +
                                           (":.1%" if problem["kind"] in (det.RATE, det.SNAPSHOT) else ":.2f") +
                                           "}<br>%{customdata:,} cases<extra></extra>"))
                if problem["concentration"]:
                    dim, label = problem["concentration"][0][0], problem["concentration"][0][1]
                    seg = segment_weekly(problem["measure"], dim, label)
                    weeks = det.PREVIOUS_WEEKS + det.LAST_WEEKS
                    fig.add_trace(go.Scatter(x=dates, y=[seg[w] for w in weeks], mode="lines+markers",
                                             name=f"{dim}: {label}", line={"dash": "dot"}))
                previous, last = opp.chart_windows()
                fig = ui.style_chart(fig, None, height=300, previous=previous, last=last,
                                     percent=problem["kind"] in (det.RATE, det.SNAPSHOT))
                if problem["kind"] in (det.RATE, det.SNAPSHOT):
                    fig.update_yaxes(tickformat=".1%")
                st.markdown('<div class="inv-sec-h" style="margin:0">Trend, last 12 weeks</div>', unsafe_allow_html=True)
                st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
                st.markdown(f'<div class="ot-period-key"><span><i style="background:rgba(125,132,168,.35)"></i>'
                            f'{opp.CHART_KEY_PREVIOUS}</span><span><i style="background:rgba(139,92,246,.45)"></i>'
                            f'{opp.CHART_KEY_LAST}</span></div>', unsafe_allow_html=True)
            with factors_col:
                st.markdown(
                    f'<div class="inv-sec inv-s3"><div class="inv-sec-h"><span class="inv-sec-n">3</span>'
                    f'{ui._e(shown["titles"][3])}</div>'
                    f'<div class="inv-sub inv-sub-conf"><div class="inv-sub-h">3a · '
                    f'{shown["confirmed_heading"]}</div>'
                    f'{items_html(confirmed_items)}</div>'
                    f'<div class="inv-sub inv-sub-ver"><div class="inv-sub-h">3b · '
                    f'{shown["verify_heading"]}</div>'
                    f'{items_html(verify_items)}</div></div>', unsafe_allow_html=True)
        st.markdown(section(4, by_no[4]["title"], by_no[4]["items"], tags=False),
                    unsafe_allow_html=True)
        st.markdown('<div class="inv-two">' + section(5, by_no[5]["title"], by_no[5]["items"])
                    + section(6, by_no[6]["title"], by_no[6]["items"], labelled=enriched, tags=enriched)
                    + "</div>", unsafe_allow_html=True)
        with st.expander("Timing coincidences (part of step 3)"):
            st.markdown('<div class="inv-sec">' + items_html(timing_items) + "</div>", unsafe_allow_html=True)

    st.markdown(f'<div class="ot-filter-note" style="color:#A9B0CF;margin-top:6px">{ui._e(footer)}</div>',
                unsafe_allow_html=True)
draw_header(header_label, header_class, n_sel)
