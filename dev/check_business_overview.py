"""
OpsTrace AI - Business Overview content checks (developer tool, Step 5)

Checks views/business_overview_content.py in BOTH reporting modes, without a browser:
every tile, funnel step, brief message and card shows the lending_metrics figure it
should, with the right basis label and colour direction; the in-progress pill is
separate and matches an independent count; links point to real pages; the early-month
warning rule is wired into the page. It also prints the exact text each tile should
show, so the live page can be compared with it.

It never opens an answer key and writes nothing.

Run from the project folder:
    .\\.venv\\Scripts\\python.exe -B dev/check_business_overview.py
"""

import math
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import acquisition_metrics as am  # noqa: E402
import analysis  # noqa: E402
import detector as det  # noqa: E402
import lending_metrics as lm  # noqa: E402
import ui  # noqa: E402
from views import business_overview_content as content  # noqa: E402
from views import opportunities_content as findings_text  # noqa: E402

results = []


def check(group, name, ok, detail=""):
    results.append((group, bool(ok), name, detail))


def same(a, b):
    return a == b or (isinstance(a, float) and isinstance(b, float) and math.isclose(a, b, rel_tol=0, abs_tol=1e-12))


def tile_text(t):
    """The text a KPI tile shows (value + unit, change, context), as ui.kpi_row renders it."""
    value = ui.fmt_value(t["value"], t["kind"], t["decimals"]) + (f" {t['unit']}" if t["unit"] else "")
    arrow = "" if t["change"] in (None, 0) else ("▲ " if t["change"] > 0 else "▼ ")
    change = "no change" if t["change"] == 0 else arrow + ui.fmt_change(t["change"], t["change_kind"])
    context = t["note"] or (f"vs {ui.fmt_value(t['previous'], t['kind'], t['decimals'])}" if t["previous"] is not None else "")
    return f"{t['label']}: {value} | {change} {context}" + (f" | {t['pill']}" if t.get("pill") else "")


d = lm.load_data()
app_src = (ROOT / "app.py").read_text(encoding="utf-8")
# Page addresses in app.py: url_path="..." (real pages) and the address argument of soon(...) placeholders.
pages = set(re.findall(r'url_path="([^"]+)"', app_src)) | set(re.findall(r'"([a-z-]+)",\s*":material/', app_src))
in_progress_independent = int(((pd.read_csv(ROOT / "data" / "lending" / "loans.csv")["Loan Source"] == "New (in window)")
                               & (pd.read_csv(ROOT / "data" / "lending" / "loans.csv")["Funding Status"] == "In progress")).sum())
expected_text = {}
# Step 9c: the change detector's findings (fixed windows: last 4 weeks vs previous 8)
d_det = dict(d, campaigns=am.load_campaigns())
problems = findings_text.findings(det.run(d_det, analysis.load_data()))["problems"]
statuses, area_counts = content.area_status(problems)
labels_by_mode = {}
spark_by_mode = {}            # Phase 1A: the trend chart is history, identical in both periods

for mode in (lm.MTD, lm.ROLLING):
    G = f"{'MTD' if mode == lm.MTD else 'ROLLING'}"
    period = lm.reporting_period(mode)
    o = lm.overview(d, period)
    facts = lm.brief_facts(o)
    k = o["kpis"]

    # Header
    check(G, "Header names the active and comparison periods",
          content.header_period(period) == f"<b>{period['label']}</b> · {period['comparison_label']}",
          content.header_period(period))

    # KPI tiles
    tiles = content.kpi_tiles(o)
    check(G, "Six KPI tiles in the approved order", [t["label"] for t in tiles] == [
        "Applications started", "Approval rate", "Loans funded", "New loan funding", "Outstanding principal",
        "30+ days past due"])
    source = [k["applications_started"], k["approval_rate"], k["loans_funded"], k["new_loan_funding"],
              k["outstanding_principal"], k["past_due_30_plus"]]
    values_ok = all(same(t["change"], s["change"]) for t, s in zip(tiles, source)) and \
        same(tiles[0]["value"], k["applications_started"]["last"]) and same(tiles[1]["value"], k["approval_rate"]["last"]) and \
        same(tiles[2]["value"], k["loans_funded"]["last"]) and same(tiles[3]["value"], k["new_loan_funding"]["total_last"]) and \
        same(tiles[4]["value"], k["outstanding_principal"]["last"]) and same(tiles[5]["value"], k["past_due_30_plus"]["last"])
    check(G, "Every tile value and change is the lending_metrics figure", values_ok)
    unit = "month to date" if mode == lm.MTD else "a week"
    check(G, f"Flow tiles say their basis ('{unit}')", tiles[0]["unit"] == unit and tiles[2]["unit"] == unit)
    check(G, "Colour direction: higher better for starts, approval, funded, funding; neither for principal; "
             "lower better for 30+", [t["higher_is_better"] for t in tiles] == [True, True, True, True, None, False])
    check(G, "In-progress pill is separate from the funded number and matches an independent count",
          tiles[2]["pill"] == f"+{in_progress_independent} still in progress" and o["loans_in_progress"] == in_progress_independent
          and tiles[2]["value"] == k["loans_funded"]["last"], tiles[2]["pill"])
    check(G, "Principal tile names its snapshot dates", tiles[4]["note"].startswith("as of 22 Nov · vs "), tiles[4]["note"])
    check(G, "MR-1: approval tile says 'of decided applications' and shows awaiting decisions separately",
          tiles[1]["unit"] == "of decided applications"
          and tiles[1]["pill"] == f"{k['approval_rate']['awaiting']:,} awaiting decision", f"{tiles[1]['unit']} | {tiles[1]['pill']}")
    expected_text[G] = [tile_text(t) for t in tiles]

    # Funnel
    stages, steps, subtitle = content.funnel_parts(o)
    check(G, "Funnel: 5 stage counts and 4 conversions from lending_metrics",
          stages == o["funnel"]["stages"] and steps == [(s["last"], s["change"]) for s in o["funnel"]["steps"]]
          and len(stages) == 5 and len(steps) == 4)
    check(G, "Funnel subtitle names the period", subtitle.startswith(period["label"]), subtitle)
    caps, note = content.funnel_captions(o), content.funnel_footnote(o)
    out_, s4_ = o["funnel"]["outcomes"], o["funnel"]["steps"][3]
    check(G, "MR-1: funnel subtitle says stages are counted by date and percentages are explained",
          "stages counted by date" in subtitle and "percentages explained below" in subtitle, subtitle)
    check(G, "MR-1: step captions - approval 'of decided · N awaiting', funded 'within 10 days'",
          caps == [None, None, f"of decided · {o['funnel']['awaiting']['last']:,} awaiting", "funded within 10 days"], str(caps))
    check(G, "MR-1: footnote explains each percentage and gives the approvals' breakdown with its own figures",
          "not one stage count divided by the previous one" in note and "Approval rate (of decided applications)" in note
          and f"{o['funnel']['awaiting']['last']:,} applications are awaiting a decision" in note
          and f"uses the {s4_['pairs']['last'][1]:,} approvals at least 10 days old" in note
          and f"All {out_['approved']:,} approved this period: {out_['funded']:,} funded · {out_['in_progress']:,} in progress"
          in note, note)

    # Brief
    msgs = content.brief_messages(o, facts, problems)
    check(G, "Brief has the three agreed messages", [m[0] for m in msgs] == ["Business movement", "Biggest concern",
                                                                            "Biggest opportunity"])
    f_ = facts["funded"]
    pct = ui.fmt_change(f_["change"], "relative")
    check(G, "Business movement uses the loans-funded figures",
          msgs[0][1] == f"Loans funded {'down' if f_['change'] < 0 else 'up'} {pct}"
          and f"{f_['previous']:,.0f} → {f_['last']:,.0f}" in msgs[0][2]
          and ui.fmt_change(facts["past_due_30"]["change"], "pts") in msgs[0][2], f"{msgs[0][1]} {msgs[0][2]}")
    drop = facts["largest_drop"]
    check(G, "Biggest concern names the largest funnel drop",
          drop is not None and msgs[1][1] == f"{drop['name']} fell {ui.fmt_change(drop['change'], 'pts')},",   # MR-1: own name
          msgs[1][1])
    no_detection = content.brief_messages(o, facts)
    check(G, "Without detector results, Biggest opportunity is still the placeholder (behaviour before Step 9c)",
          no_detection[2][1] is None and no_detection[2][2] == content.OPPORTUNITY_PLACEHOLDER)
    top = problems[0]
    check(G, "Step 9c: Biggest opportunity is the detector's top-ranked problem, with its own numbers",
          msgs[2][1] == f"{findings_text.finding_title(top)}: {findings_text.before_after(top)}"
          and findings_text.fmt_change(top) in msgs[2][2] and "last 4 weeks vs previous 8" in msgs[2][2]
          and f"top-ranked of {len(problems)} problems" in msgs[2][2], f"{msgs[2][1]} {msgs[2][2]}")
    check(G, "Brief contains no cause, recommendation or estimate wording",
          not any(w in " ".join(str(x) for m in msgs for x in m).lower()
                  for w in ("because", "caused", "should", "recommend", "estimate", "could")))

    # Phase 1A: the three insight cards show the same facts as the brief, unchanged
    mv, cn, op = content.insight_cards(o, facts, problems)
    check(G, "Insight cards: movement / concern / opportunity, in that order",
          [c["label"] for c in (mv, cn, op)] == ["Business movement", "Biggest concern", "Biggest opportunity"])
    sign = "−" if f_["change"] < 0 else "+"
    check(G, "Movement card: big figure, colour and 'last vs previous' are the loans-funded KPI",
          mv["big"] == sign + pct and mv["tone"] == ui.change_tone(f_["change"], True)
          and mv["detail"].startswith(f"{f_['last']:,.0f} vs {f_['previous']:,.0f}"), f"{mv['big']} {mv['detail']}")
    w12 = o["weekly_loans_funded"].tail(content.SPARK_WEEKS)
    check(G, "Trend chart: exactly the last 12 values of the existing weekly loans-funded series",
          [v for _, _, v in mv["spark"]] == [int(v) for v in w12["Loans funded"]] and len(mv["spark"]) == 12)
    check(G, "Trend chart: week labels are the first and last week shown; the latest value is the last week's",
          mv["spark"][0][1] == content._day(w12["Week Start"].iloc[0]) and mv["spark"][-1][1] == content._day(
              w12["Week Start"].iloc[-1]) and mv["spark"][-1][2] == int(w12["Loans funded"].iloc[-1]),
          f"{mv['spark'][0][1]} … {mv['spark'][-1][1]}, latest {mv['spark'][-1][2]}")
    check(G, "Trend chart is labelled as the last 12 weeks of weekly loans funded",
          mv["spark_title"] == "Weekly funding trend" and mv["spark_badge"] == "Last 12 weeks"
          and mv["spark_note"] == "Weekly loans funded · Last 12 weeks")
    spark_by_mode[mode] = mv["spark"]
    check(G, "Concern card: big figure, step name and current conversion are the largest funnel drop",
          cn["big"] == "−" + ui.fmt_change(drop["change"], "pts") and cn["name"] == drop["name"]   # MR-1: own name
          and cn["detail_value"] == ui.fmt_value(drop["last"], "pct"), f"{cn['big']} {cn['name']} {cn['detail_value']}")
    steps_ = o["funnel"]["steps"]
    check(G, "Conversion bars: the four existing conversion rates and changes, only the largest drop highlighted",
          [b["rate"] for b in cn["bars"]] == [s["last"] for s in steps_]
          and [b["change"] for b in cn["bars"]] == [s["change"] for s in steps_]
          and [b["rate_text"] for b in cn["bars"]] == [ui.fmt_value(s["last"], "pct") for s in steps_]
          and [b["hit"] for b in cn["bars"]] == [s is drop for s in steps_] and cn["bars_title"] == "Funnel conversion by stage",
          " | ".join(f"{b['short']} {b['rate_text']} {ui.fmt_change(b['change'], 'pts')}{' *' if b['hit'] else ''}"
                     for b in cn["bars"]))
    check(G, "MR-1: bar labels - short on the bar, full on hover; approval bar 'Approval (of decided)'",
          [b["short"] for b in cn["bars"]] == content.BAR_SHORT
          and all(b["full"].startswith(full) for b, full in zip(cn["bars"], content.BAR_FULL))
          and cn["bars"][2]["short"] == "Approval (of decided)" and cn["bars_caption"] == content.BARS_CAPTION,
          " | ".join(b["short"] for b in cn["bars"]))
    visible = " ".join([subtitle, note, cn["name"], cn["detail"], cn["bars_caption"], msgs[1][1]]
                       + [b["short"] + " " + b["full"] for b in cn["bars"]] + [c for c in caps if c])
    check(G, "MR-1 safeguard: the approval step is never shown as a 'Completed → Approved' conversion",
          "Completed → Approved" not in visible and "Applications completed → Approved" not in visible)
    check(G, "Concern card links to the page that owns the dropped step, in the selected period",
          cn["link"] == ui.period_link(content.STAGE_PAGES[drop["to"]][0], mode), cn["link"])
    check(G, "Opportunity card: the detector's top problem, with its own figures and Opportunities rank",
          op["big"] == findings_text.fmt_change(top) and op["name"] == findings_text.finding_title(top)
          and op["detail_value"] == findings_text.before_after(top)
          and op["badge"] == f"#{findings_text.rank_numbers(problems)[content.problem_key(top)]} of {len(problems)}",
          f"{op['big']} {op['name']} {op['detail_value']} {op['badge']}")
    check(G, "Opportunity: visible detection-window line, and a tooltip explaining the fixed window",
          op["info"] == "Detection window (last 4 weeks vs previous 8 weeks)"                   # MR-3 (M2-2a)
          and "last 4 weeks" in op["tip"] and "previous 8 weeks" in op["tip"] and "period selector" in op["tip"])
    check(G, "Opportunity card: rank badge at the bottom-right, plain top-right arrow, no visible action text "
             "(the whole card is the link; screen readers still hear 'View Opportunities')",
          op.get("badge_footer") is True and op.get("plain_arrow") is True and "action" not in op
          and op["link_label"] == "View Opportunities" and op["link"] == "opportunities"
          and not any(c.get("badge_footer") or c.get("plain_arrow") for c in (mv, cn)))
    check(G, "Movement links to Funding in the selected period; opportunity links to Business Opportunities",
          mv["link"] == ui.period_link("funding", mode) and op["link"] == "opportunities" and "opportunities" in pages)
    check(G, "Insight cards contain no cause, recommendation or estimate wording",
          not any(w in " ".join(str(v) for c in (mv, cn, op) for v in c.values() if isinstance(v, str)).lower()
                  for w in ("because", "caused", "should", "recommend", "estimate", "could")))

    # Cards
    unlabelled = content.area_cards(o)
    check(G, "Without detector results, cards carry no Attention/Stable label (behaviour before Step 9c)",
          all(c["status"] is None for c in unlabelled[0] + unlabelled[1]))
    first, second = content.area_cards(o, statuses)
    cards = first + second
    check(G, "Seven cards, four then three", (len(first), len(second)) == (4, 3))
    check(G, "Step 9c: each card is ATTENTION exactly when the detector found a problem in its area, else STABLE",
          all(c["status"] == ("attention" if area_counts.get(content.DETECTOR_AREAS[c["title"]], 0) else "stable")
              for c in cards),
          ", ".join(f"{c['title']}: {c['status']}" for c in cards))
    labels_by_mode[mode] = [c["status"] for c in cards]
    check(G, "Two measurements per card, each from lending_metrics",
          all(len(c["metrics"]) == 2 for c in cards) and all(
              same(m["value"], o["areas"][area][key]["last"]) and same(m["change"], o["areas"][area][key]["change"])
              for c, (_, _, _, spec) in zip(cards, content.CARDS) for m, (_, area, key, *_r) in zip(c["metrics"], spec)))
    check(G, "Every card links to a real page", all(c["link"].split("?")[0] in pages for c in cards),
          ", ".join(c["link"] for c in cards))
    check(G, "Card links carry the reporting period (Quality Insights keeps its own windows)",
          all(c["link"] == (ui.period_link(c["link"].split("?")[0], mode) if not c["link"].startswith("quality")
                            else "quality-insights") for c in cards))
    check(G, "Quality card link says the Quality Insights page uses the last 4 weeks",
          cards[6]["link_label"] == "Quality Insights (last 4 weeks)")

    # Charts
    comp, cur = content.chart_periods(period)
    check(G, "Chart shading covers exactly the comparison and current periods (end day included)",
          comp == (period["comparison"][0], period["comparison"][1] + pd.Timedelta(days=1))
          and cur == (period["current"][0], period["current"][1] + pd.Timedelta(days=1)))

# Step 9c: labels come from the detector's fixed windows, not from the period selector
D = "Step 9c labels"
check(D, "Every card maps to a detector area, and every detector area with problems has a card",
      set(content.DETECTOR_AREAS) == {c[0] for c in content.CARDS}
      and set(area_counts) <= set(content.DETECTOR_AREAS.values()), str(area_counts))
check(D, "Phase 1A: the KPI row asks for two tiles per row on phones (Business Overview only)",
      "ui.kpi_row(content.kpi_tiles(o), phone_columns=2)" in (ROOT / "views" / "business_overview.py").read_text(encoding="utf-8")
      and not [p.name for p in (ROOT / "views").glob("*.py")
               if p.name != "business_overview.py" and "phone_columns" in p.read_text(encoding="utf-8")])
check(D, "Phase 1A: the funnel asks to be stacked on phones (Business Overview only; not the developer preview)",
      "ui.funnel(stages, steps, subtitle=subtitle, phone_stack=True," in
      (ROOT / "views" / "business_overview.py").read_text(encoding="utf-8")
      and "phone_stack" not in (ROOT / "dev" / "component_preview.py").read_text(encoding="utf-8")
      and not [p.name for p in (ROOT / "views").glob("*.py")
               if p.name != "business_overview.py" and "phone_stack" in p.read_text(encoding="utf-8")])
bo_src = (ROOT / "views" / "business_overview.py").read_text(encoding="utf-8")
check(D, "MR-1: the page passes the step captions to the funnel and draws the footnote under it",
      "captions=content.funnel_captions(o)" in bo_src and "content.funnel_footnote(o)" in bo_src)
check(D, "MR-1: no other page passes funnel captions (opt-in, Business Overview only)",
      not [p.name for p in (ROOT / "views").glob("*.py") if p.name != "business_overview.py"
           and "captions=" in p.read_text(encoding="utf-8")])
check(D, "Phase 1A: the page title is the larger one (Business Overview only; no other page asks for it)",
      'ui.page_header("Business Overview", content.header_period(period), large=True)' in
      (ROOT / "views" / "business_overview.py").read_text(encoding="utf-8")
      and not [p.name for p in (ROOT / "views").glob("*.py")
               if p.name != "business_overview.py" and "large=True" in p.read_text(encoding="utf-8")])
check(D, "Phase 1A: the opportunity tooltip's dates match the detector window shown on Business Opportunities",
      content.WINDOW_DATES in findings_text.LAST_PERIOD and content.WINDOW_DATES in content.WINDOW_TIP,
      f"{content.WINDOW_DATES} | {findings_text.LAST_PERIOD}")
check(D, "Phase 1A: the weekly trend chart is identical in Month to date and Last 4 weeks (history)",
      spark_by_mode[lm.MTD] == spark_by_mode[lm.ROLLING])
check(D, "Labels are identical in Month to date and Last 4 weeks (they do not follow the period selector)",
      labels_by_mode[lm.MTD] == labels_by_mode[lm.ROLLING])
check(D, "Watch-list items do not make a card ATTENTION (only problems count)",
      content.area_status([])[0] == {t: "stable" for t in content.DETECTOR_AREAS})
check(D, "The note says the labels use the detector's fixed comparison, not the selected period",
      "last 4 weeks vs previous 8 weeks" in content.LABEL_WINDOW_NOTE and "not the period selected" in content.LABEL_WINDOW_NOTE)
overview_src = (ROOT / "views" / "business_overview.py").read_text(encoding="utf-8")
check(D, "The page shows the note, reads the shared detector result and draws the insight cards "
         "(Phase 1A: the opportunity card links to Business Opportunities; no separate link)",
      "content.LABEL_WINDOW_NOTE" in overview_src and "from findings import get_results" in overview_src
      and "ui.insight_cards(content.insight_cards(o, facts, problems))" in overview_src
      and "executive_brief" not in overview_src and "opportunities" in pages)
check(D, "If the detector found no problem, the brief says so plainly (no invented finding)",
      content.opportunity_message([]) == ("Biggest opportunity", None, content.NO_PROBLEM_TEXT))

# M2-2a: Amendment MR-3 labels on the area cards and the detection-window wording (labels only)
T = "MR-3 terminology (M2-2a)"
o_roll = lm.overview(d, lm.reporting_period(lm.ROLLING))
first_cards, second_cards = content.area_cards(o_roll)
card_labels = {c["title"]: [m["name"] for m in c["metrics"]] for c in first_cards + second_cards}
check(T, "Area-card labels follow MR-3",
      card_labels["Acquisition"][1] == "Mobile stop rate at bank & income verification"
      and card_labels["Underwriting"][1] == "Manual review turnaround"
      and card_labels["Funding"][1] == "Days to fund – direct pay to creditors"
      and card_labels["Collections"][1] == "Days to route – assistance requests"
      and card_labels["Quality"] == ["Poor quality ratings", "Risk exceptions (share of evaluations)"],
      str(card_labels))
old_labels = {"Mobile drop-off", "Review turnaround", "Direct-pay funding time", "Assistance routing time",
              "Poor skill ratings", "Compliance exceptions"}
check(T, "No area card still uses an old label", not old_labels & {n for ns in card_labels.values() for n in ns})
mobile = next(m for m in first_cards[0]["metrics"] if m["name"].startswith("Mobile stop rate"))
check(T, "The mobile measure carries its hover note; other measures carry none",
      mobile["hint"] == "of mobile applications reaching that step"
      and all(m.get("hint") is None for c in first_cards + second_cards for m in c["metrics"] if m is not mobile))
check(T, "Card values are the same measures as before (keys unchanged: labels only)",
      [m["value"] for m in first_cards[0]["metrics"]] == [o_roll["areas"]["acquisition"]["visits_per_week"]["last"],
                                                          o_roll["areas"]["acquisition"]["mobile_drop_off"]["last"]]
      and second_cards[2]["metrics"][1]["value"] == o_roll["areas"]["quality"]["compliance_exceptions"]["last"])
window_texts = [content.WINDOW_INFO, content.WINDOW_TIP, content.LABEL_WINDOW_NOTE, content.NO_PROBLEM_TEXT]
check(T, "Detection-window wording in the info line, tooltip, area-card note and empty message",
      all("detection window (last 4 weeks vs previous 8 weeks)" in t.lower() for t in window_texts)
      and content.WINDOW_DATES in content.WINDOW_TIP)
ui_src = (ROOT / "ui.py").read_text(encoding="utf-8")
check(T, "ui.area_cards shows a measure's hint only as a hover title (presentation only)",
      'title="{_e(m["hint"])}"' in ui_src and "hint=None" in ui_src)

# Early-month warning: rule + wiring
E = "Early-month warning"
early = lm.reporting_period(lm.MTD, "2026-11-03")
page_src = (ROOT / "views" / "business_overview.py").read_text(encoding="utf-8")
check(E, "A 3 Nov reporting date produces the volatility warning", early["early"] and early["warning"] is not None,
      early["warning"])
check(E, "The page shows the warning whenever the period has one", 'ui.notice(period["warning"])' in page_src)
check(E, "No channel filter on the page (agreed)", "channel" not in page_src.lower().replace("channel filter", ""))

# ----------------------------------------------------------------------------------------------------
# Header layout: the Synthetic data badge follows the reporting-period text on every dashboard page
# (the Business Overview arrangement, applied to every page that uses the shared header)
import os  # noqa: E402
import tempfile  # noqa: E402
os.environ.setdefault("OPSTRACE_ACTIONS_FILE", str(Path(tempfile.mkdtemp(prefix="hdr_layout_")) / "actions.json"))
from streamlit.testing.v1 import AppTest  # noqa: E402

HL = "Header layout (badge after the period, every dashboard page)"
HEADER_PAGES = ["business_overview", "acquisition", "underwriting", "funding", "servicing", "collections",
                "quality_insights", "opportunities"]
ui_css = (ROOT / "ui.py").read_text(encoding="utf-8")
check(HL, "H1: one CSS rule orders every page header's spacer after the badge (so the badge follows the period text); the "
          "old Business-Overview-only rule is gone",
      ".ot-top .ot-spacer {{ order: 1; }}" in ui_css and ".ot-top.ot-top-lg .ot-spacer {{ order: 1; }}" not in ui_css)
check(HL, "H2: the large title, its no-squeeze rule and the phone wrapping stay with Business Overview only (large=True)",
      ".ot-top.ot-top-lg h1 {{ font-size: 27px !important;" in ui_css and ".ot-top.ot-top-lg > div:has(h1) {{ flex: none; }}" in ui_css
      and ".ot-top.ot-top-lg .ot-badge { order: 2; }" in ui_css and ".ot-top.ot-top-lg .ot-period { order: 3; flex-basis: 100%; }" in ui_css)
order_bad = []
for name in HEADER_PAGES:
    at = AppTest.from_file(str(ROOT / "views" / f"{name}.py"), default_timeout=600).run()
    head = next((m.value for m in at.markdown if 'class="ot-top' in m.value and "ot-badge" in m.value), "")
    i_h1, i_period, i_spacer, i_badge = (head.find(x) for x in ("<h1>", 'class="ot-period"', 'class="ot-spacer"', 'class="ot-badge"'))
    ok = (not at.exception and 0 <= i_h1 < i_period < i_spacer < i_badge and head.count("ot-badge") == 1
          and "Synthetic data" in head[i_badge:])
    if not ok:
        order_bad.append(name)
check(HL, "H3: on all 8 dashboard pages the header reads title, reporting period, then the Synthetic data badge (with the "
          "shared spacer), and every page renders without error",
      not order_bad and len(HEADER_PAGES) == 8, f"failing: {order_bad}")
check(HL, "H4: only Business Overview asks for the large title; the other pages use the same header function, so they share "
          "one arrangement",
      'ui.page_header("Business Overview", content.header_period(period), large=True)' in
      (ROOT / "views" / "business_overview.py").read_text(encoding="utf-8")
      and all("ui.page_header(" in (ROOT / "views" / f"{n}.py").read_text(encoding="utf-8") and "large=True" not in
              (ROOT / "views" / f"{n}.py").read_text(encoding="utf-8") for n in HEADER_PAGES[1:]))

# Report
current = None
for group, ok, name, detail in results:
    if group != current:
        print(f"\n{group}")
        current = group
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
print("\nExpected KPI tile text (for comparing with the live page):")
for g, lines in expected_text.items():
    print(f"  {g}:")
    for line in lines:
        print(f"    {line}")
passed = sum(ok for _, ok, _, _ in results)
print(f"\n{passed} of {len(results)} checks passed")
print("OVERALL: " + ("ALL CHECKS PASSED" if passed == len(results) else "SOME CHECKS FAILED"))
sys.exit(0 if passed == len(results) else 1)
