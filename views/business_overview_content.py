"""
OpsTrace AI - Business Overview content (Step 5)

Plain Python, no screen code. Turns figures already calculated by lending_metrics.py
into the content the Business Overview page shows: KPI tiles, funnel, executive brief,
business-area cards, chart periods and labels. It never calculates a business figure;
it only chooses wording, labels and which value goes where. Kept separate from the
page so it can be checked without a browser (dev/check_business_overview.py).

All data is synthetic.
"""

from collections import Counter

import pandas as pd

import lending_metrics as lm                                # maturity rule constants (Amendment MR-1)
import ui
from findings import problem_key                             # a problem's identity, for its rank number
from views import opportunities_content as findings_text     # shared number formatting (Step 9b)

OPPORTUNITY_PLACEHOLDER = "Available when problem detection is added."
NO_PROBLEM_TEXT = "No problem meets every detection rule in the detection window (last 4 weeks vs previous 8 weeks)."
# Step 9c: Attention / Stable labels come from the change detector's FIXED comparison, not from the
# reporting period selected on this page. Wording: Amendment MR-3 (detection window).
LABEL_WINDOW_NOTE = ("Attention / Stable: based on the detection window (last 4 weeks vs previous 8 weeks), "
                     "not the period selected above")
# Each business-area card and the detector area it reflects.
DETECTOR_AREAS = {"Acquisition": "Acquisition", "Underwriting": "Underwriting", "Funding": "Funding",
                  "Portfolio health": "Portfolio", "Collections": "Collections",
                  "Customer servicing": "Customer servicing", "Quality": "Quality"}


def area_status(problems):
    """Card title -> "attention" (at least one detector problem in its area) or "stable".
    Watch-list items do not count. Returns (statuses, problems per detector area)."""
    counts = Counter(p["area"] for p in problems)
    return ({title: ("attention" if counts[area] else "stable") for title, area in DETECTOR_AREAS.items()},
            dict(counts))


def _day(d):
    return f"{d.day} {d:%b}"


def _range(window):
    a, b = window
    return f"{a.day}–{b.day} {b:%b}" if (a.year, a.month) == (b.year, b.month) else f"{_day(a)} – {_day(b)}"


def header_period(period):
    """Header text: the active period and what it is compared with."""
    return f"<b>{period['label']}</b> · {period['comparison_label']}"


def _flow_unit(period):
    return "month to date" if period["mode"] == "mtd" else "a week"


def kpi_tiles(o):
    """The six KPI tiles (ui.kpi dictionaries), in the approved order."""
    k, p = o["kpis"], o["period"]
    unit = _flow_unit(p)
    started, approval, funded = k["applications_started"], k["approval_rate"], k["loans_funded"]
    funding, principal, dpd = k["new_loan_funding"], k["outstanding_principal"], k["past_due_30_plus"]
    return [
        ui.kpi("Applications started", started["last"], "count", started["change"], "relative", True,
               unit=unit, previous=started["previous"]),
        # Amendment MR-1: of decided applications; those awaiting a decision are shown separately
        ui.kpi("Approval rate", approval["last"], "pct", approval["change"], "pts", True, unit=APPROVAL_UNIT,
               previous=approval["previous"], pill=f"{approval['awaiting']:,} awaiting decision"),
        ui.kpi("Loans funded", funded["last"], "count", funded["change"], "relative", True,
               unit=unit, previous=funded["previous"], pill=f"+{o['loans_in_progress']} still in progress"),
        ui.kpi("New loan funding", funding["total_last"], "currency", funding["change"], "relative", True,
               note=_range(p["current"])),
        ui.kpi("Outstanding principal", principal["last"], "currency", principal["change"], "relative", None,
               note=f"as of {_day(principal['as_of'])} · vs {_day(principal['compared_with'])}"),
        ui.kpi("30+ days past due", dpd["last"], "pct", dpd["change"], "pts", False, previous=dpd["previous"]),
    ]


# Amendment MR-1 (metric reconciliation): wording for the funnel's percentages
APPROVAL_UNIT = "of decided applications"
NOT_ENOUGH_MATURE = "not enough mature approvals yet"


def funnel_parts(o):
    """(stages, steps, subtitle) for ui.funnel. Stage counts are event-date counts; the percentages
    follow defined groups (see funnel_captions and funnel_footnote)."""
    f, p = o["funnel"], o["period"]
    steps = [(s["last"], s["change"]) for s in f["steps"]]
    return f["stages"], steps, f"{p['label']} · stages counted by date · percentages explained below"


def funnel_captions(o):
    """The short caption under each step's percentage (None = no caption)."""
    s4 = o["funnel"]["steps"][3]
    return [None, None, f"of decided · {o['funnel']['awaiting']['last']:,} awaiting",
            "funded within 10 days" if s4["enough"] else NOT_ENOUGH_MATURE]


def _mature_range(o):
    """The decision dates of the approvals old enough for Approved -> Funded (10-day)."""
    p = o["period"]
    end = min(p["current"][1], p["as_of"] - pd.Timedelta(days=lm.MATURITY_DAYS))
    return _range((p["current"][0], end)) if end >= p["current"][0] else None


def funnel_footnote(o):
    """The note under the funnel: what each percentage measures, and where every approval stands."""
    f = o["funnel"]
    s4, out, awaiting = f["steps"][3], f["outcomes"], f["awaiting"]["last"]
    mature_n = s4["pairs"]["last"][1]
    if s4["enough"]:
        funded_text = (f"Approved → Funded (10-day) uses the {mature_n:,} approvals at least {lm.MATURITY_DAYS} days old "
                       f"(decided {_mature_range(o)}), counting those funded within {lm.MATURITY_DAYS} days.")
    else:
        funded_text = (f"Approved → Funded (10-day) is not shown yet: only {mature_n:,} approvals are at least "
                       f"{lm.MATURITY_DAYS} days old ({lm.MIN_MATURE} needed).")
    return ("Percentages are not one stage count divided by the previous one. Visits → Started and Started → "
            "Completed follow the same visits and applications. Approval rate (of decided applications) is "
            f"approved ÷ (approved + declined); {awaiting:,} applications are awaiting a decision and are not "
            f"included. {funded_text} All {out['approved']:,} approved this period: {out['funded']:,} funded · "
            f"{out['in_progress']:,} in progress · {out['failed_or_cancelled'] + out['no_accepted_offer']:,} not funded "
            f"({out['no_accepted_offer']:,} no accepted offer yet, {out['failed_or_cancelled']:,} failed or cancelled).")


def _direction(change):
    return "unchanged" if change == 0 else ("down" if change < 0 else "up")


def opportunity_message(problems):
    """The 'Biggest opportunity' message from the detector's top-ranked problem (facts only).
    problems: the merged, ranked problems (views.opportunities_content.findings)."""
    if not problems:
        return ("Biggest opportunity", None, NO_PROBLEM_TEXT)
    top = problems[0]
    return ("Biggest opportunity", f"{findings_text.finding_title(top)}: {findings_text.before_after(top)}",
            f"({findings_text.fmt_change(top)}; last 4 weeks vs previous 8; top-ranked of {len(problems)} problems).")


def brief_messages(o, facts, problems=None):
    """Three messages: business movement, biggest concern, biggest opportunity.
    Without detector problems (problems=None) the opportunity is the placeholder, as before Step 9c."""
    p = o["period"]
    funded, dpd, drop = facts["funded"], facts["past_due_30"], facts["largest_drop"]
    if p["mode"] == "mtd":
        context = f"({funded['previous']:,.0f} → {funded['last']:,.0f}, month to date vs same days last month)."
    else:
        context = f"({funded['previous']:,.0f} → {funded['last']:,.0f} a week)."
    movement_head = f"Loans funded {_direction(funded['change'])} {ui.fmt_change(funded['change'], 'relative')}" \
        if funded["change"] else "Loans funded unchanged"
    dpd_text = (f"30+ days past due {_direction(dpd['change'])} {ui.fmt_change(dpd['change'], 'pts')}."
                if dpd["change"] else "30+ days past due unchanged.")
    if drop is None:
        concern = ("Biggest concern", "No funnel stage fell", "compared with the comparison period.")
    else:
        concern = ("Biggest concern", f"{drop['name']} fell {ui.fmt_change(drop['change'], 'pts')},",
                   "the largest drop in the funnel.")
    opportunity = ("Biggest opportunity", None, OPPORTUNITY_PLACEHOLDER) if problems is None \
        else opportunity_message(problems)
    return [
        ("Business movement", movement_head, f"{context} {dpd_text}"),
        concern,
        opportunity,
    ]


# =============================================================================
# PHASE 1A (revised): THE THREE INSIGHT CARDS at the top of the page
# Presentation only: every value is selected from `o`, `facts` or the detector's problems,
# exactly as the brief above uses them. Nothing is calculated here.
# =============================================================================

SPARK_WEEKS = 12            # the trend shows the last 12 weekly totals of the existing weekly chart
SPARK_TITLE = "Weekly funding trend"
SPARK_BADGE = "Last 12 weeks"
SPARK_NOTE = "Weekly loans funded · Last 12 weeks"
BARS_TITLE = "Funnel conversion by stage"
# Conversion bar labels, one per funnel step (Amendment MR-1): short on the bar, full on hover.
# The approval step is a rate of decided applications, never labelled as a Completed -> Approved conversion.
BAR_SHORT = ["Visits → Started", "Started → Completed", "Approval (of decided)", "Approved → Funded (10-day)"]
BAR_FULL = ["Visits → Started (same visits)", "Started → Completed (same applications)",
            "Approval rate (of decided applications)",
            "Approved → Funded, funded within 10 days, of approvals at least 10 days old"]
BARS_CAPTION = ("Approval rate excludes applications awaiting a decision · Approved → Funded: approvals at "
                "least 10 days old, funded within 10 days")
# The detail line under the Biggest concern, by step (the step's own measure, not a stage-count ratio)
CONCERN_DETAIL = ["of visits started · largest drop in the funnel", "of starts completed · largest drop in the funnel",
                  "of decided applications · largest drop in the funnel",
                  "funded within 10 days · largest drop in the funnel"]
WINDOW_INFO = "Detection window (last 4 weeks vs previous 8 weeks)"          # Amendment MR-3
# Where the Biggest opportunity card leads (named after the page it opens). Not shown as text on the card
# (the whole card is the link, with a plain top-right arrow); screen readers announce it.
OPPORTUNITY_ACTION = "View Opportunities"
# Which page owns the stage a funnel step leads INTO (where the Biggest concern card links to)
STAGE_PAGES = {"Applications started": ("acquisition", "Open Acquisition"),
               "Applications completed": ("acquisition", "Open Acquisition"),
               "Approved": ("underwriting", "Open Underwriting"),
               "Funded": ("funding", "Open Funding")}
# The detector's fixed last-4-weeks window, as Business Opportunities shows it (findings_text.LAST_PERIOD);
# dev/check_business_overview.py confirms the two stay the same.
WINDOW_DATES = "26 Oct–22 Nov 2026"
WINDOW_TIP = (f"Detection window (last 4 weeks vs previous 8 weeks): the change detector's fixed comparison of "
              f"the last 4 weeks ({WINDOW_DATES}) with the previous 8 weeks. "
              "It does not follow the period selector above.")


def signed(change, kind):
    """The size of a change with its direction as a sign, e.g. "−46%" or "+5.3 pts".
    'No change' when it is zero or rounds to zero at the shown precision."""
    text = ui.fmt_change(change, kind)
    if change == 0 or not any(ch in "123456789" for ch in text):
        return "No change"
    return ("+" if change > 0 else "−") + text


def _compared_with(period):
    """What the selected period is compared with, e.g. "same days last month"."""
    return "same days last month" if period["mode"] == "mtd" else "previous 8 weeks"


def _comparison(period):
    """The same, as a label, e.g. "vs same days last month"."""
    return f"vs {_compared_with(period)}"


def insight_cards(o, facts, problems):
    """The three insight cards (Business movement, Biggest concern, Biggest opportunity) as
    dictionaries for ui.insight_cards. Same facts as brief_messages(), arranged for the cards."""
    p, mode = o["period"], o["period"]["mode"]

    # 1. Business movement: loans funded (selected period), plus the existing weekly series as history
    funded = facts["funded"]
    weekly = o["weekly_loans_funded"].tail(SPARK_WEEKS)
    movement = {
        "label": "Business movement", "big": signed(funded["change"], "relative"),
        "tone": ui.change_tone(funded["change"], True), "name": "Loans funded",
        "detail": f"{funded['last']:,.0f} vs {funded['previous']:,.0f}" + ("" if mode == "mtd" else " a week"),
        "note": _compared_with(p),
        "spark": [(f"Week of {_day(d)}", _day(d), int(v)) for d, v in zip(weekly["Week Start"], weekly["Loans funded"])],
        "spark_title": SPARK_TITLE, "spark_badge": SPARK_BADGE, "spark_note": SPARK_NOTE,
        "link": ui.period_link("funding", mode), "link_label": "Open Funding",
    }

    # 2. Biggest concern: the funnel step that fell the most, with all four existing conversion rates
    drop = facts["largest_drop"]
    if drop is None:
        concern = {"label": "Biggest concern", "big": None, "tone": "muted", "name": "No funnel stage fell",
                   "detail": "", "note": _comparison(p), "link": ui.period_link("acquisition", mode),
                   "link_label": "Open Acquisition"}
    else:
        page, page_label = STAGE_PAGES[drop["to"]]
        steps = o["funnel"]["steps"]
        awaiting = o["funnel"]["awaiting"]["last"]
        bars = []
        for i, s in enumerate(steps):
            ok = s.get("enough", True)
            full = BAR_FULL[i] + (f" · {awaiting:,} awaiting decision" if i == 2 else "")
            bars.append({"short": BAR_SHORT[i],
                         "full": f"{full}: " + (f"{ui.fmt_value(s['last'], 'pct')} ({signed(s['change'], 'pts')})"
                                                if ok else NOT_ENOUGH_MATURE),
                         "rate": s["last"] if ok else 0.0, "rate_text": ui.fmt_value(s["last"], "pct") if ok else "–",
                         "change": s["change"] if ok else None, "hit": s is drop})
        concern = {
            "label": "Biggest concern", "big": signed(drop["change"], "pts"), "tone": "concern",
            "name": drop["name"],                                   # the step's own name (Amendment MR-1)
            "detail_value": ui.fmt_value(drop["last"], "pct"),
            "detail": CONCERN_DETAIL[steps.index(drop)], "note": _comparison(p),
            "bars": bars, "bars_title": BARS_TITLE, "bars_caption": BARS_CAPTION,
            "link": ui.period_link(page, mode), "link_label": page_label,
        }

    # 3. Biggest opportunity: the detector's top-ranked problem (fixed window, explained in the tooltip)
    if not problems:
        opportunity = {"label": "Biggest opportunity", "big": None, "tone": "muted", "name": NO_PROBLEM_TEXT,
                       "detail": "", "link": "opportunities", "link_label": OPPORTUNITY_ACTION, "plain_arrow": True}
    else:
        top = problems[0]
        number = findings_text.rank_numbers(problems)[problem_key(top)]
        opportunity = {
            "label": "Biggest opportunity", "big": findings_text.fmt_change(top), "tone": "opportunity",
            "name": findings_text.finding_title(top), "detail_value": findings_text.before_after(top),
            "badge": f"#{number} of {len(problems)}", "info": WINDOW_INFO, "tip": WINDOW_TIP,
            "link": "opportunities", "link_label": OPPORTUNITY_ACTION, "badge_footer": True, "plain_arrow": True,
        }
    return [movement, concern, opportunity]


# Card layout: (title, page address, link label, [(name, area key, measure key, kind, change kind,
#               higher_is_better, value decimals, change decimals)])
# Labels follow Amendment MR-3 (labels only; every measure key and calculation is unchanged).
CARDS = [
    ("Acquisition", "acquisition", "Open page", [
        ("Visits a week", "acquisition", "visits_per_week", "count", "relative", None, 0, None),
        ("Mobile stop rate at bank & income verification", "acquisition", "mobile_drop_off", "pct", "pts", False,
         None, None)]),
    ("Underwriting", "underwriting", "Open page", [
        ("Decisions a week", "underwriting", "decisions_per_week", "count", "relative", True, 0, None),
        ("Manual review turnaround", "underwriting", "review_turnaround_days", "days", "days", False, None, None)]),
    ("Funding", "funding", "Open page", [
        ("Funding success", "funding", "funding_success", "pct", "pts", True, None, None),
        ("Days to fund – direct pay to creditors", "funding", "direct_pay_funding_days", "days", "days", False,
         None, None)]),
    ("Portfolio health", "collections", "Open page", [
        ("60+ days past due", "portfolio", "past_due_60_plus", "pct", "pts", False, None, None),
        ("Charge-offs a week", "portfolio", "charge_offs_per_week", "count", "count", None, 1, 1)]),
    ("Collections", "collections", "Open page", [
        ("Promises kept", "collections", "promises_kept", "pct", "pts", True, None, None),
        ("Days to route – assistance requests", "collections", "assistance_routing_days", "days", "days", False,
         None, None)]),
    ("Customer servicing", "servicing", "Open page", [
        # Of tracked contacts only (approved change, Step 7b) - the same definition as the Servicing page.
        ("Repeat contacts (of tracked)", "servicing", "repeat_contacts", "pct", "pts", False, None, None),
        ("Complaints per 1,000 contacts", "servicing", "complaints_per_1000", "count", "count", False, 1, 1)]),
    ("Quality", "quality-insights", "Quality Insights (last 4 weeks)", [
        ("Poor quality ratings", "quality", "poor_ratings", "pct", "pts", False, None, None),
        ("Risk exceptions (share of evaluations)", "quality", "compliance_exceptions", "pct", "pts", False, None,
         None)]),
]
# Hover notes for card measurements (Amendment MR-3; shown when the pointer rests on the measure's name)
HINTS = {"Mobile stop rate at bank & income verification": "of mobile applications reaching that step"}


def area_cards(o, statuses=None):
    """The seven business-area cards (ui.area_card dictionaries): four, then three.
    statuses: optional {card title: "attention" | "stable"} from area_status() (Step 9c); without
    it the cards carry no label, as before.
    Links carry the reporting period (e.g. "acquisition?period=rolling"), so the page
    opened from a card shows the same period. Quality Insights keeps its own windows."""
    mode = o["period"]["mode"]
    cards = []
    for title, link, link_label, metrics in CARDS:
        ms = [ui.area_metric(name, o["areas"][area][key]["last"], kind, o["areas"][area][key]["change"],
                             change_kind, better, decimals, change_decimals, hint=HINTS.get(name))
              for name, area, key, kind, change_kind, better, decimals, change_decimals in metrics]
        href = link if link == "quality-insights" else ui.period_link(link, mode)
        cards.append(ui.area_card(title, ms, status=(statuses or {}).get(title), link=href, link_label=link_label))
    return cards[:4], cards[4:]


def chart_periods(period):
    """Shading for the weekly charts: (comparison window, current window), each end day included."""
    one_day = pd.Timedelta(days=1)
    return ((period["comparison"][0], period["comparison"][1] + one_day),
            (period["current"][0], period["current"][1] + one_day))


def chart_key(period):
    """Legend text naming the two shaded periods."""
    if period["mode"] == "mtd":
        return f"Comparison: {_range(period['comparison'])} {period['comparison'][1]:%Y}", \
               f"Current: {_range(period['current'])} {period['current'][1]:%Y}"
    return "Previous 8 weeks", "Last 4 weeks"
