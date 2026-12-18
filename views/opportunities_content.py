"""
OpsTrace AI - Business Opportunities content (Step 9b; estimates added in Step 10b)

Plain Python, no screen code. Turns the change detector's output (detector.run, committed in
Step 9a and not changed here) into what the Business Opportunities page shows: tiles, the
summary line, area counts, table rows, the "how it passed the rules" checklist, filter hints,
links and watch-list groups. It never calculates a business figure and never re-tests anything;
it only merges duplicates, chooses wording and formats numbers. Checked without a browser by
dev/check_opportunities.py.

Step 10b: wording for the impact estimates calculated by impact.py (rules in DESIGN.md 11.2),
the assumptions table, the what-if and the overlap notes (DESIGN.md 9.3.2). Every estimate is
labelled ESTIMATE and kept apart from the ACTUAL evidence. The only arithmetic added here is the
what-if's illustrative scenario level (previous + (1 - share) x change), which is not a business
figure. No causes, no recommendations; never revenue, profit or money saved.
All data is synthetic.
"""

import math
from collections import Counter

import pandas as pd

import detector as det
import lending_metrics as lm
import actions as act                                  # action records (Step 10c)
import realised as rl                                  # realised measurement results (Step 10c)
import ui
from findings import problem_key, record_noun          # a problem's identity: measure + slice (Step 10b); MR-10 noun

PAGE_TITLE = "Business Opportunities"
SCOPE_NOTE = ("Findings show what changed and where. Estimates are potential impact, not results already achieved. "
              "AI Investigation suggests possible causes to check; it does not prove them.")          # Amendment MR-12
AREAS = ["Acquisition", "Underwriting", "Funding", "Customer servicing", "Collections", "Portfolio", "Quality"]
PAGE_NAMES = {"acquisition": "Acquisition & Application", "underwriting": "Underwriting & Decisioning",
              "funding": "Funding", "servicing": "Customer Servicing", "collections": "Collections & Recovery",
              "quality-insights": "Quality Insights"}
# Detector segment dimensions that exist as a filter on the linked page: dimension -> that filter's name.
PAGE_FILTERS = {
    "acquisition": {"Device": "Device", "Traffic source": "Traffic source", "Campaign": "Campaign"},
    "underwriting": {"Traffic source": "Traffic source", "Device": "Device", "Verification type": "Verification type"},
    "funding": {"Payment method": "Payment method", "Loan purpose": "Loan purpose"},
    "servicing": {"Channel": "Channel", "Team": "Team", "Contact reason": "Contact reason"},
    "collections": {"Delinquency bucket": "Delinquency bucket", "Attempt type": "Attempt type",
                    "Event type": "Event type"},
    "quality-insights": {"Team": "Supervisor", "Channel": "Channel", "LOB / campaign": "LOB / Campaign",
                         "CTQ category": "CTQ category", "Risk item": "Risk item"},
}
REASONS = {          # detector reason -> (label, one-sentence explanation)
    "too few cases": ("Too few cases", "Fewer than 30 cases in a window, so the change could easily be chance."),
    "too few events": ("Too few events", "Fewer than 5 events of the rarer outcome in a window, too few for the test."),
    "one-week spike": ("One-week spike", "The change comes mainly from one week and disappears without it."),
    "depends on one week": ("Depends on one week", "Every week moved, but without the largest week the change is "
                                                   "too small to count."),
    "not sustained": ("Not sustained", "Fewer than 3 of the 4 last weeks moved the same way."),
    "could be chance": ("Could be chance", "Big and sustained, but the statistical test says it could be chance "
                                           "(p of 0.01 or more)."),
}


# =============================================================================
# MERGING DUPLICATES (same records under two labels)
# =============================================================================

def fingerprint(item):
    """Two detector items describe the same records when the measure, status and ALL the evidence
    (cases, events, before / after and every weekly value) are identical."""
    return (item["measure"], item["status"], item["cases"], item["events"], round(item["previous"], 12),
            round(item["last"], 12), tuple(None if v is None else round(v, 12) for v in item["weekly"].values()))


def merge(items):
    """One finding per fingerprint, in the original order; each keeps every label it was found under.
    Returns a list of dicts: the first detector item plus "labels" (list of (dimension, value) or [None])."""
    merged, index = [], {}
    for item in items:
        key = fingerprint(item)
        if key in index:
            merged[index[key]]["labels"].append(item["segment"])
        else:
            index[key] = len(merged)
            merged.append(dict(item, labels=[item["segment"]]))
    return merged


def findings(out):
    """The detector output after merging: {"problems", "improvements", "watch"} lists."""
    return {k: merge(out[k]) for k in ("problems", "improvements", "watch")}


# =============================================================================
# WORDING AND NUMBERS
# =============================================================================

def _unit(item):
    name = item["name"].lower()
    return "hours" if "hour" in name else "days"


def fmt(item, value):
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "–"
    if item["kind"] in (det.RATE, det.SNAPSHOT):
        return f"{value:.1%}"
    if item["kind"] == det.COUNT:
        return f"{value:,.1f} a week"
    return f"{value:.2f} {_unit(item)}"


def fmt_change(item):
    c = item["change"]
    if item["kind"] in (det.RATE, det.SNAPSHOT):
        return f"{c * 100:+.1f} pts"
    if item["kind"] == det.COUNT:
        return f"{c:+,.1f} a week"
    return f"{c:+.2f} {_unit(item)}"


def before_after(item):
    return f"{fmt(item, item['previous'])} → {fmt(item, item['last'])}"


def cases_text(item):
    """Cases (and, for rates, events of the rarer outcome) in the previous and last windows."""
    a, b = item["cases"]
    if item["kind"] == det.RATE:
        return f"{a:,} / {b:,} cases · {item['events'][0]:,} / {item['events'][1]:,} events"
    if item["kind"] == det.SNAPSHOT:
        return f"{a:,} / {b:,} loans a week · {item['events'][0]:.0f} / {item['events'][1]:.0f} events"
    if item["kind"] == det.COUNT:
        return f"{a:,} / {b:,} events"
    return f"{a:,} / {b:,} measured"


def cases_last_text(item):
    """Last-4-weeks cases (and events) only, for the compact problems table; both windows are in
    the details checklist."""
    b = item["cases"][1]
    if item["kind"] == det.RATE:
        return f"{b:,} cases · {item['events'][1]:,} events"
    if item["kind"] == det.SNAPSHOT:
        return f"{b:,} loans a week · {item['events'][1]:.0f} events"
    if item["kind"] == det.COUNT:
        return f"{b:,} events"
    return f"{b:,} measured"


def label_text(labels):
    """'Device: Mobile', or both labels of a merged finding joined by '='; None = the whole measure."""
    parts = [f"{d}: {v}" for d, v in (l for l in labels if l)]
    return " = ".join(parts)


def finding_title(item):
    seg = label_text(item["labels"])
    return item["name"] + (f" · {seg}" if seg else "")


# M2-2b (Amendment MR-3, decision Q5): measure names as SHOWN on pages, where they differ from the detector's
# own name. Display only - finding_title() stays the identity used by action records and evidence packs.
DISPLAY_MEASURE_NAMES = {"col_days_to_route": "Days to route to a specialist – all special events"}


def display_title(item):
    """finding_title() as shown on a page: the same text, with the measure's display name where MR-3 gives one."""
    seg = label_text(item["labels"])
    return DISPLAY_MEASURE_NAMES.get(item["measure"], item["name"]) + (f" · {seg}" if seg else "")


# Amendment MR-4 point 3 (M2a-4): the measure names as shown on the Business Opportunities page only, keyed by the
# finding's identity (measure + slice, as MANAGEMENT_WORDING). Display only: finding_title() (finding identity, saved
# actions, evidence pack, AI brief) and display_title() (AI Investigation's picker) are not changed, and nothing is
# renamed in storage. A finding without an entry shows its display_title().
PAGE_TITLES = {
    ("acq_stopped_step_4", None): "Stopped at step 4 – bank & income verification (share of started applications)",
    ("qa_ctq_poor", ("CTQ category", "Negotiation")): "Poor quality ratings · Category: Negotiation",
    ("qa_ctq_poor", ("CTQ category", "Education")): "Poor quality ratings · Category: Education",
    ("qa_ctq_poor", ("LOB / campaign", "Collections")): "Poor quality ratings · Line of business: Collections",
    ("qa_ctq_poor", ("Team", "Marcus Bennett")): "Poor quality ratings · Team: Marcus Bennett",
    ("acq_start_to_complete", ("Device", "Mobile")): "Started → completed (share of started applications) · Device: Mobile",
    ("qa_risk_exception", ("Channel", "Chat")): "Risk exceptions (share of evaluations) · Channel: Chat",
    ("qa_risk_exception", ("Team", "Natalie Brooks")): "Risk exceptions (share of evaluations) · Team: Natalie Brooks",
    ("col_promises_kept", ("Delinquency bucket", "31-60")): "Promises kept · Days past due: 31–60",
    ("fund_reason_bank_details_rejected", None):
        "Failed or cancelled – bank details rejected (share of new loans with a funding outcome)",
    ("svc_complaints_fees_and_charges", ("Contact reason", "Complaint")):
        "Fee-and-charge complaints (share of complaint contacts)",
}


def page_title(item):
    """The finding's measure name as shown on Business Opportunities (MR-4 point 3)."""
    return PAGE_TITLES.get(problem_key(item)) or display_title(item)


def reason_key(item):
    """The detector reason, with 'one-week spike' worded 'depends on one week' when every last week moved."""
    if item["reason"] == "one-week spike" and item["weeks_moved"] == len(det.LAST_WEEKS):
        return "depends on one week"
    return item["reason"]


def strength(p):
    if p is None:
        return "–"
    if p < det.STRONG_P:
        return "Very unlikely to be chance"
    if p < det.P_MAX:
        return "Unlikely to be chance"
    return "Could be chance"


def share_text(share):
    """Concentration share: above 100% (other segments moved the other way) reads 'almost all'."""
    return "almost all" if share > 1 else f"{share:.0%}"


def concentration_text(item):
    """'Mainly Device = Mobile (13.1% → 25.5%; almost all of the extra cases)', or '' when spread."""
    if not item["concentration"]:
        return ""
    dim, label, share, prev, last = item["concentration"][0]
    return f"Mainly {dim}: {label} ({fmt(item, prev)} → {fmt(item, last)}; {share_text(share)} of the extra cases)"


def concentration_short(item):
    if not item["concentration"]:
        return "Spread across segments" if item["segment"] is None else "–"
    dim, label, share, _, _ = item["concentration"][0]
    return f"Mainly {label}"


def link(item):
    """The module page, opened in Last 4 weeks (Quality Insights keeps its own fixed windows)."""
    return item["page"] if item["page"] == "quality-insights" else ui.period_link(item["page"], "rolling")


def filter_hint(item):
    """What to choose on the linked page to see the same records."""
    page = PAGE_NAMES[item["page"]]
    filters = PAGE_FILTERS.get(item["page"], {})
    targets = [l for l in item["labels"] if l] or ([tuple(item["concentration"][0][:2])] if item["concentration"] else [])
    if not targets:
        return f"Shown for the whole measure on {page}; no filter needed."
    usable = [(filters[d], v) for d, v in targets if d in filters]
    if usable:
        f, v = usable[0]
        return f"On {page}, set the {f} filter to “{v}” to see these records."
    d, v = targets[0]
    return f"“{d}” is not a filter on {page}; the page shows all {d.lower()} values together."


# =============================================================================
# TILES, SUMMARY, AREAS, TABLES, CHECKLIST
# =============================================================================

def tiles(f):
    """Four tiles: problems, high priority, improvements, watch list (unique, after merging)."""
    return [("Problems found", len(f["problems"])),
            ("High priority", sum(i["priority"] == "High" for i in f["problems"])),
            ("Improvements", len(f["improvements"])),
            ("Watch list", len(f["watch"]))]


def area_counts(items):
    counts = Counter(i["area"] for i in items)
    return [(a, counts[a]) for a in AREAS if counts[a]]


def summary_line(f):
    p = f["problems"]
    areas = area_counts(p)
    high = sum(i["priority"] == "High" for i in p)
    if not p:
        return "No problems meet every rule in the last 4 weeks."
    top = max(n for _, n in areas)
    most = [a for a, n in areas if n == top]
    return (f"{len(p)} problems found across {len(areas)} business areas; {high} are high priority. "
            f"Most affected: {' and '.join(most)} ({top}).")


def problem_rows(items, start=1, estimates=None, overlaps=None, numbers=None):
    """(headers, rows) for ui.compact_table: one line per problem.
    Step 10b (optional): estimates {problem_key: estimate} adds the "Full opportunity" column, with
    the overlap note from overlaps on a second line; numbers {problem_key: overall rank} keeps each
    problem's number the same when an area filter is on. Without them the table is as in Step 9b."""
    headers = ["#", "Finding", "Area", "Before → after", "Last 4 weeks", "Weeks", "Evidence", "Where", "Priority"]
    if estimates is not None:
        headers.insert(4, ESTIMATE_COLUMN)
    rows = []
    for n, i in enumerate(items, start):
        k = problem_key(i)
        row = [str(numbers[k] if numbers else n), ui.Html(f"<b>{ui._e(finding_title(i))}</b>"), i["area"],
               ui.Html(f"<b style='white-space:nowrap'>{ui._e(before_after(i))}</b><br>"
                       f"<span class='ot-sub2'>{ui._e(fmt_change(i))}</span>"),
               cases_last_text(i), f"{i['weeks_moved']} of 4", strength(i["p_value"]), concentration_short(i),
               ui.Html(ui.priority_pill(i["priority"]))]
        if estimates is not None:
            note = overlap_short(k, overlaps, numbers, estimates) if overlaps else ""
            lines = estimate_short(estimates[k]).split(" · ")         # loans count on its own line
            row.insert(4, ui.Html("<span class='ot-kind-estimate'>" + "<br>".join(ui._e(x) for x in lines) + "</span>"
                                  + (f"<br><span class='ot-sub2'>{ui._e(note)}</span>" if note else "")))
        rows.append(row)
    return headers, rows


def watch_groups(items):
    """Watch-list findings grouped by reason: [(label, explanation, items)], in a fixed order."""
    order = ["depends on one week", "one-week spike", "not sustained", "could be chance", "too few events",
             "too few cases"]
    groups = []
    for key in order:
        chosen = [i for i in items if reason_key(i) == key]
        if chosen:
            label, why = REASONS[key]
            groups.append((label, why, chosen))
    return groups


def watch_summary(items):
    """The early-signals fold-out label (Amendment MR-12). The groups, with their counts, are the headings inside."""
    return (f"{len(items)} early signal{'' if len(items) == 1 else 's'} – changes that did not meet every rule"
            if items else "No early signals.")


def watch_rows(items):
    headers = ["Early signal", "Area", "Before → after", "Cases · events", "Weeks"]       # MR-12: not "Finding"
    return headers, [[ui.Html(f"<b>{ui._e(finding_title(i))}</b>"), i["area"], before_after(i), cases_text(i),
                      f"{i['weeks_moved']} of 4"] for i in items]


def checklist(item):
    """The four gates in plain words, with the item's own numbers (all four pass for a problem)."""
    a, b = item["cases"]
    size = f"{fmt_change(item)} ({item['relative']:.0%} relative)"
    if item["kind"] in (det.RATE, det.SNAPSHOT):
        cases = f"{a:,} / {b:,} {'cases' if item['kind'] == det.RATE else 'loans a week'}; " \
                f"{item['events'][0]:.0f} / {item['events'][1]:.0f} events of the rarer outcome"
    else:
        cases = f"{a:,} / {b:,} {'events' if item['kind'] == det.COUNT else 'measured'}"
    return [
        ("Big enough", f"{size}; the rule asks for at least 20%" +
         (" and 2 points" if item["kind"] in (det.RATE, det.SNAPSHOT) else "")),
        ("Enough cases", f"{cases}; the rule asks for at least 30" +
         (" and 5 events" if item["kind"] in (det.RATE, det.SNAPSHOT) else "")),
        ("Sustained", f"{item['weeks_moved']} of 4 last weeks moved the same way; still "
                      f"{fmt(item, item['without_extreme'])} without the largest week"),
        (strength(item["p_value"]), f"p = {item['p_value']:.1e} ({TESTS[item['kind']]}); the rule asks for p below 0.01"),
    ]


TESTS = {det.RATE: "two-proportion z-test", det.AVERAGE: "Welch's t-test", det.COUNT: "Poisson rate test",
         det.SNAPSHOT: "Welch's t-test on weekly shares"}


# Amendment MR-4 point 5 (M2a-3): the rules checklist in business words, and the statistical detail behind it. Page-only:
# checklist() (used by the AI evidence pack) is not touched. Every figure is a value the detector already calculated;
# the rule sentences are fixed approved wording (the detector's gate thresholds: 20%, 2 points, 30 cases, 5 less
# common outcomes, 3 of 4 weeks, p below 0.01), tested against the detector's own constants.
STATISTICAL_DETAIL_TITLE = "Statistical detail"
EVIDENCE_SENTENCE = ("The statistical test meets the required evidence threshold. The test name and p-value are shown "
                     "under “How this was calculated”, in Statistical detail.")          # Amendment MR-13


def _direction(item):
    """('Up' or 'Down', 'above' or 'below' the previous level): the sign of the detector's change."""
    return ("Up", "above") if item["change"] > 0 else ("Down", "below")


def business_checklist(item):
    """The four gates for a finding: [(heading, sentences)], business wording first, with each rule's threshold.
    Gate 2 names what is counted: cases (shares), cases measured (waiting times), events counted (counts), loans in
    every weekly snapshot (snapshot shares); the minimum of 5 applies only to shares and snapshots."""
    kind, (_, last_cases) = item["kind"], item["cases"]
    up, level = _direction(item)
    relative = f"a relative change of {item['relative']:.0%}"
    if kind in (det.RATE, det.SNAPSHOT):
        size = f"{up} {abs(item['change']) * 100:.1f} percentage points ({before_after(item)}), "
        if item["previous"] > 0.5:                      # the relative change is measured on the opposite outcome
            size += (f"measured on the opposite outcome, which went from {1 - item['previous']:.1%} to "
                     f"{1 - item['last']:.1%}, {relative}.")
        else:
            size += f"{relative}."
        size += " The rule needs at least 20% and 2 percentage points."
        if kind == det.RATE:
            cases = (f"{last_cases:,} cases in the last 4 weeks. The rule needs at least 30 cases, and at least 5 with "
                     f"the less common outcome, in each period.")
        else:
            cases = (f"At least {last_cases:,} loans in every weekly snapshot of the last 4 weeks. The rule needs at "
                     f"least 30 loans in every weekly snapshot and, on average, at least 5 with the less common "
                     f"outcome per snapshot, in each period.")
    elif kind == det.AVERAGE:
        size = (f"{up} {abs(item['change']):,.2f} {_unit(item)} ({before_after(item)}), {relative}. "
                f"The rule needs at least 20%.")
        cases = (f"{last_cases:,} cases measured in the last 4 weeks. The rule needs at least 30 cases measured in "
                 f"each period.")
    else:
        size = f"{up} {abs(item['change']):,.1f} a week ({before_after(item)}), {relative}. The rule needs at least 20%."
        cases = (f"{last_cases:,} events counted in the last 4 weeks. The rule needs at least 30 events counted in "
                 f"each period.")
    sustained = (f"{level.capitalize()} the previous level in {item['weeks_moved']} of {len(det.LAST_WEEKS)} recent "
                 f"weeks; still {fmt(item, item['without_extreme'])} without the largest week. The rule needs at "
                 f"least 3 of 4 weeks and a change that stays big enough without the largest week.")
    return [("Big enough", size), ("Enough cases", cases), ("Sustained", sustained),
            (strength(item["p_value"]), EVIDENCE_SENTENCE)]


def statistical_detail(item):
    """The lines of the closed 'Statistical detail' fold-out: the test and p-value, the p-value rule, and both
    periods' cases and (for shares and snapshots) the less common outcome behind gate 2."""
    kind, (prev_cases, last_cases) = item["kind"], item["cases"]
    lines = [f"Statistical test: {TESTS[kind]}; p = {item['p_value']:.1e}", "The rule asks for p below 0.01"]
    if kind == det.RATE:
        lines += [f"Cases (previous 8 weeks / last 4 weeks): {prev_cases:,} / {last_cases:,}",
                  f"Cases with the less common outcome: {item['events'][0]:,.0f} / {item['events'][1]:,.0f}"]
    elif kind == det.SNAPSHOT:
        lines += [f"Loans in the smallest weekly snapshot (previous 8 weeks / last 4 weeks): "
                  f"{prev_cases:,} / {last_cases:,}",
                  f"Loans with the less common outcome, average per snapshot: "
                  f"{item['events'][0]:,.0f} / {item['events'][1]:,.0f}"]
    elif kind == det.AVERAGE:
        lines.append(f"Cases measured (previous 8 weeks / last 4 weeks): {prev_cases:,} / {last_cases:,}")
    else:
        lines.append(f"Events counted (previous 8 weeks / last 4 weeks): {prev_cases:,} / {last_cases:,}")
    return lines


def weekly_series(item):
    """(week start dates, weekly values, weekly cases) for the 12 detection weeks."""
    weeks = det.PREVIOUS_WEEKS + det.LAST_WEEKS
    return ([lm.START_DATE + pd.Timedelta(weeks=w) for w in weeks], [item["weekly"][w] for w in weeks],
            [item["weekly_cases"][w] for w in weeks])


def chart_windows():
    """Shading for the detail chart (points sit on each week's Monday)."""
    half = pd.Timedelta(days=3.5)
    first, last4, end = (lm.START_DATE + pd.Timedelta(weeks=w) for w in (det.PREVIOUS_WEEKS[0], det.LAST_WEEKS[0],
                                                                         det.LAST_WEEKS[-1]))
    return (first - half, last4 - half), (last4 - half, end + half)


NO_LAST_CASES = "No cases in the last 4 weeks"          # Amendment MR-4 point 4 (M2a-2)
NO_PREVIOUS_CASES = "No cases in the previous 8 weeks"  # MR-4 clarification (M2a-4)


def segment_rows(item, segment_results):
    """(headers, rows) for one dimension's segments: [(label, detector result)] already evaluated."""
    headers = ["Segment", "Before → after", "Change", "Cases · events (previous / last)", "Assessment"]    # MR-12
    rows = []
    for label, r in segment_results:
        r = dict(r, name=item["name"])
        if r["status"] == det.PROBLEM:
            status = "Finding"                                         # MR-12: the segment would be a finding on its own
        elif r["status"] == det.IMPROVEMENT:
            status = "Improvement"
        elif r["status"] == det.INCONCLUSIVE:
            status = f"Early signal: {REASONS[reason_key(r)][0].lower()}"
        elif r["cases"][1] == 0:                          # no detector result: no cases at all in the last window ...
            status = NO_LAST_CASES
        elif r["cases"][0] == 0:                          # ... or none in the previous window (no change to compare)
            status = NO_PREVIOUS_CASES
        else:
            status = "Change too small to list"
        rows.append([ui.Html(f"<b>{ui._e(label)}</b>"), before_after(r),
                     fmt_change(r) if not math.isnan(r["change"]) else "–", cases_text(r), status])
    return headers, rows


# =============================================================================
# STEP 10b: ESTIMATES, ASSUMPTIONS, WHAT-IF, OVERLAPS (wording only; numbers from impact.py)
# =============================================================================

ESTIMATE_COLUMN = "Full opportunity"          # labelled ESTIMATE in the section subtitle; violet estimate text
OVERLAP_NOTE = "These estimates share cases; adding them would double-count."
SCENARIO_NOTE = "Illustrative scenario, not a forecast, target or guaranteed result."
LAST_PERIOD = "Last 4 weeks: 26 Oct–22 Nov 2026"
COHORT_PERIOD = "Cohort: applications started 31 Aug–25 Oct 2026 · outcomes known on 22 Nov 2026"
PRIORITY_ORDER = ("High", "Medium", "Low")


def rank_numbers(problems):
    """{problem_key: overall rank}, in the order the page lists them (high, then medium, then low).
    The number stays the same when an area filter is on, so "Overlaps #10" always means one row."""
    ranked = [p for level in PRIORITY_ORDER for p in problems if p["priority"] == level]
    return {problem_key(p): n for n, p in enumerate(ranked, 1)}


def money(value):
    """Dollars rounded to the nearest $1,000 (rule 7), e.g. "$298k"."""
    thousands = round(value, -3) / 1000
    return "$0" if thousands == 0 else f"${thousands:,.0f}k"


def _time_word(e):
    return e["unit"].split("-", 1)[1]                    # "case-days" -> "days"


def estimate_short(e):
    """One line for the problems table, in the estimate's own unit."""
    v = e["value"]
    if e["type"] == "volume":
        return f"≈ {money(v)} loan volume · ≈ {e['loans']:,.0f} loans"
    if e["type"] == "time":
        return f"≈ {v:,.0f} {e['unit']} waiting"
    if e["type"] == "cases":
        return f"≈ {v:,.0f} more worse-outcome cases"
    if e["type"] == "events":
        return f"≈ {v:,.0f} more events"
    return f"≈ {v:,.0f} more loans past due at any one time"


def estimate_full(e):
    """The estimate with its full label, for Details and the what-if."""
    v = e["value"]
    if e["type"] == "volume":
        return f"{e['label']}: ≈ {money(v)} per 4 weeks (≈ {e['loans']:,.0f} loans)"
    if e["type"] == "time":
        return (f"{e['label']}: ≈ {v:,.0f} {e['unit']} ({e['per_case']:.2f} {_time_word(e)} longer per case; "
                f"{e['note']})")
    return f"{e['label']}: ≈ {v:,.0f} {e['unit']}"


def _lost_working(item):
    """'change x count' for the first assumptions row, by measure kind (DESIGN.md 11.2 rule 2)."""
    change, cases = abs(item["change"]), item["cases"][1]
    if item["kind"] == det.RATE:
        return f"{change * 100:.1f} pts × {cases:,} cases"
    if item["kind"] == det.AVERAGE:
        return f"{change:.2f} {_unit(item)} × {cases:,} cases measured"
    if item["kind"] == det.COUNT:
        return f"{change:,.1f} a week × {len(det.LAST_WEEKS)} weeks"
    loans = [item["weekly_cases"][w] for w in det.LAST_WEEKS]
    return f"{change * 100:.1f} pts × {sum(loans) / len(loans):,.0f} active loans per weekly snapshot"


ASSUMPTIONS_NOTE = "Figures are rounded for display; the calculation uses the unrounded values."   # MR-4 clarification (M2a-4)
NO_FUNNEL_WORKING = "The gap above is the estimate: no funnel steps apply to this measure"


def assumption_rows(item, e):
    """(headers, rows) for the "Assumptions and calculation" table: every step, with its numbers.
    MR-4 clarification (M2a-4): figures are shown as whole numbers (money to the nearest $1,000, as elsewhere on the
    page; rates keep one decimal; the average funded loan stays in whole dollars). The calculation is unchanged."""
    headers = ["Step", "Working", "Result"]
    rows = [["Gap to the previous level (last 4 weeks)", _lost_working(item), f"≈ {e['lost_cases_full']:,.0f}"]]
    if e["type"] == "volume":
        for s in e["stages"]:
            rows.append([s["name"], f"{s['numerator']:,} / {s['denominator']:,}", f"{s['share']:.1%}"])
        a = e["average_loan"]
        rows.append([a["name"], f"{a['loans']:,} funded loans", f"${a['value']:,.0f}"])
        funnel = " × each rate above" if e["stages"] else ""              # no funnel rate applies to the funding reasons
        rows.append(["Result (ESTIMATE)",
                     f"≈ {e['lost_cases_full']:,.0f} additional cases with the worse outcome (the gap above){funnel} "
                     f"= ≈ {e['loans']:,.0f} loans; × ${a['value']:,.0f}", f"≈ {money(e['value'])} per 4 weeks"])
        rows.append(["Periods", f"{LAST_PERIOD} · {COHORT_PERIOD}", ""])
    else:
        rows.append(["Result (ESTIMATE)", NO_FUNNEL_WORKING,
                     estimate_phrase(item, e) + (f" ({e['note']})" if e.get("note") else "")])
        rows.append(["Periods", LAST_PERIOD if e["period"] == "per 4 weeks" else f"{LAST_PERIOD} (a level at any one time)", ""])
    return headers, rows


def what_if_parts(item, full, partial, share):
    """The what-if's three separately labelled figures and its explanation lines.
    full / partial: impact.estimate() at 100% and at the chosen share."""
    level = item["previous"] + (1 - share) * item["change"]       # illustrative scenario level
    if share == 1:
        compare = "Equals the full opportunity."
    elif share == 0:
        compare = "Closing 0% of the gap means no change, so the estimate is 0."
    else:                                                          # MR-4 (M2a-2): the full opportunity in the table's wording
        compare = (f"Smaller than the full opportunity of {estimate_phrase(item, full)}: it assumes only "     # M2a-4: no brackets
                   f"{share:.0%} of the gap is closed.")
    impact, small = whatif_estimate(item, partial)
    return {"baseline": fmt(item, item["last"]),
            "baseline_note": f"previous 8 weeks: {fmt(item, item['previous'])}",           # M2a-4: the title says last 4 weeks
            "scenario": fmt(item, level),
            "scenario_note": f"if {share:.0%} of the gap were closed",
            "impact": impact,                                      # MR-4 (M2a-2): the table's wording, own unit
            "impact_note": (small + "\n" if small else "") + f"{partial['label']}"
                           + (f"; {partial['note']}" if partial.get("note") else ""),
            "compare": compare,
            "note": SCENARIO_NOTE}


def units_differ(a, b, estimates):
    """True when the two problems' estimates are measured in different units (Amendment MR-10): the pair still
    shares cases, but its estimates can never be combined and the wording says so precisely."""
    if estimates is None or a not in estimates or b not in estimates:
        return False
    return estimates[a]["unit"] != estimates[b]["unit"]


DIFFERENT_UNIT_SENTENCE = ("These findings share {n:,} underlying {noun} and should be reviewed together. Their impact "
                           "estimates use different measurement units and should not be combined.")      # MR-10
DIFFERENT_UNIT_HEADING = "Overlap – review together."


def different_unit_sentence(count, measure):
    """The Details / AI Investigation sentence for an overlap between estimates in different units. The number is the
    counted shared cases (findings.get_overlap_counts), never typed in."""
    return DIFFERENT_UNIT_SENTENCE.format(n=count, noun=record_noun(measure))


def overlap_short(key, overlaps, numbers, estimates=None):
    """Table note, e.g. "Overlaps #10 – do not add"; "" when it shares no case with another problem. Where the two
    estimates use different units (needs estimates), that pair reads "Shares events with #4 – different units; do not
    combine" instead (Amendment MR-10)."""
    others = overlaps.get(key, [])
    same = sorted(numbers[o] for o in others if not units_differ(key, o, estimates))
    different = sorted(numbers[o] for o in others if units_differ(key, o, estimates))
    parts = []
    if same:
        parts.append(f"Overlaps {', '.join(f'#{n}' for n in same)} – do not add")
    if different:
        parts.append(f"Shares {record_noun(key[0], short=True)} with {', '.join(f'#{n}' for n in different)}"
                     " – different units; do not combine")
    return "; ".join(parts)


def overlap_list(key, overlaps, numbers, titles, estimates=None, different=False):
    """[(number, title)] of the problems that share cases with this one, for Details. With estimates, only the pairs
    whose estimates use the same units (different=False) or only those that use different units (different=True)."""
    return sorted((numbers[o], titles[o]) for o in overlaps.get(key, [])
                  if estimates is None or units_differ(key, o, estimates) == different)


def largest_volume(problems, estimates):
    """(value, title) of the single largest loan-volume estimate, or None. Never a sum."""
    volume = [(estimates[problem_key(p)]["value"], finding_title(p)) for p in problems
              if estimates[problem_key(p)]["type"] == "volume"]
    return max(volume) if volume else None


# =============================================================================
# STEP 10c: ACTIONS AND REALISED RESULTS (wording only; records from actions.py, results from realised.py)
# =============================================================================

ACTION_HELP = {
    "owner": "Use a role or a fictional name (the data is synthetic; no real personal details).",
    "implemented": "Implementation date: after 22 Nov 2026 and not in the future.",
    "backup": "Download backup saves an exact copy of the actions file.",
    "reset": "Reset keeps the current file as a dated backup in the same folder; nothing is deleted. "
             "To restore, copy a backup back to actions.json.",
}
NOT_IMPLEMENTED = "— (not implemented)"
STATUS_STYLE = {act.PROPOSED: ("#9AA3C7", "rgba(154,163,199,.14)"),
                act.APPROVED: ("#8EA2FF", "rgba(142,162,255,.14)"),
                act.IMPLEMENTED: ("#B6A4FF", "rgba(139,92,246,.18)")}


def action_counts_text(actions, load_error=False):
    """'3 actions: 1 proposed · 1 approved · 1 implemented' - counts only, never sums.
    load_error: the actions file could not be read (the page shows the reason below)."""
    if load_error:
        return "Actions could not be loaded (see the message below)."
    if not actions:
        return "No actions yet."
    c = act.counts(actions)
    return (f"{len(actions)} action{'s' if len(actions) != 1 else ''}: "
            + " · ".join(f"{c[s]} {s.lower()}" for s in act.STATUSES))


def action_opportunity(a, numbers, titles):
    """'#2 · Stopped at step 4 (...)', or a clear note when the opportunity is no longer listed."""
    k = act.opportunity_key(a)
    if k in numbers:
        return f"#{numbers[k]} · {titles[k]}"
    return f"{a['title']} (no longer among the current findings)"


def status_pill(status):
    color, background = STATUS_STYLE[status]
    return (f'<span class="ot-pill" style="color:{color};background:{background};border:1px solid {color}55">'
            f'{ui._e(status.upper())}</span>')


def action_dates(a):
    parts = [f"Created {date_text(a['created'])}"]
    if a["approved"]:
        parts.append(f"Approved {date_text(a['approved'])}")
    if a["implemented"]:
        parts.append(f"Implemented {date_text(a['implemented'])}")
    return parts


def date_text(iso):
    return pd.Timestamp(iso).strftime("%d %b %Y")


def realised_parts(result, problem):
    """The Realised cell: {"state", "text", "disclaimer"}. result: realised.measure() for the
    action's opportunity, or None when the action is not Implemented. The disclaimer goes with
    every realised outcome; a limitation or "not yet" never shows a figure."""
    if result is None:
        return {"state": "none", "text": NOT_IMPLEMENTED, "disclaimer": ""}
    if result["status"] != rl.MEASURED:
        return {"state": "pending" if result["status"] == rl.NOT_YET else "limited", "text": result["message"],
                "disclaimer": rl.DISCLAIMER}
    item = dict(problem, change=result["change"])
    text = (f"{fmt(item, result['after'])} ({fmt_change(item)} vs {fmt(item, result['baseline'])}) · "
            f"{result['cases']:,} cases · {result['direction']}")
    return {"state": "measured", "text": text, "disclaimer": rl.DISCLAIMER}


def action_note(a, actions, overlaps, estimates=None):
    """Same opportunity: 'shares one realised result with action #x'; overlapping opportunities:
    'shares cases with action #x – do not add'; where the two estimates use different units (needs estimates):
    'shares account events with action #x – different units, do not combine' (Amendment MR-10); '' otherwise."""
    k = act.opportunity_key(a)
    same = [b["id"] for b in actions if b["id"] != a["id"] and act.opportunity_key(b) == k]
    linked = [b["id"] for b in actions
              if act.opportunity_key(b) in overlaps.get(k, []) and not units_differ(k, act.opportunity_key(b), estimates)]
    linked_units = [b["id"] for b in actions
                    if act.opportunity_key(b) in overlaps.get(k, []) and units_differ(k, act.opportunity_key(b), estimates)]
    notes = []
    if same:
        notes.append(f"shares one realised result with action {', '.join(f'#{n}' for n in same)}")
    if linked:
        notes.append(f"shares cases with action {', '.join(f'#{n}' for n in linked)} – do not add")
    if linked_units:
        notes.append(f"shares {record_noun(k[0])} with action {', '.join(f'#{n}' for n in linked_units)}"
                     " – different units, do not combine")
    return "; ".join(notes)


ACTION_ESTIMATE_HEADER = "Estimated impact (full gap)"       # MR-4 point 6 (M2a-4)


def action_estimate_html(key, estimate):
    """The Estimated impact cell: the Details wording of the opportunity's estimate (own unit, 'per 4 weeks', with
    the small line when there is one), violet ESTIMATE text. The finding is identified by its saved key only."""
    stub = {"measure": key[0], "segment": key[1]}
    small = impact_parts(stub, estimate)[1]
    return (f"<span class='ot-kind-estimate'>{ui._e(estimate_phrase(stub, estimate))}</span>"
            + (f"<br><span class='ot-sub2'>{ui._e(small)}</span>" if small else ""))


def action_rows(actions, numbers, titles, estimates, realised_results, overlaps, problems):
    """(headers, rows) for the Action tracking table. Estimated impact (ESTIMATE, violet) and
    Realised (REALISED, green, or not-yet / limitation text) are always separate cells.
    problems: {problem_key: problem}; realised_results: {problem_key: realised.measure()}."""
    headers = ["Action", "Finding", "Description", "Owner", "Status", "Dates", ACTION_ESTIMATE_HEADER, "Realised",
               "Note"]
    rows = []
    for a in actions:
        k = act.opportunity_key(a)
        estimate = estimates.get(k)
        est_html = action_estimate_html(k, estimate) if estimate else "–"
        result = realised_results.get(k) if a["status"] == act.IMPLEMENTED else None
        r = realised_parts(result, problems.get(k, {"kind": None, "name": ""}))
        if r["state"] == "measured":
            real_html = ui.value_box(r["text"], "realised") + " " + ui.kind_label("realised")
        else:
            real_html = f"<span class='ot-muted'>{ui._e(r['text'])}</span>"
        if r["disclaimer"]:
            real_html += f"<br><span class='ot-sub2'>{ui._e(r['disclaimer'])}</span>"
        rows.append([f"#{a['id']}", action_opportunity(a, numbers, titles), a["description"], a["owner"],
                     ui.Html(status_pill(a["status"])), ui.Html("<br>".join(ui._e(x) for x in action_dates(a))),
                     ui.Html(est_html), ui.Html(real_html), action_note(a, actions, overlaps, estimates) or "–"])
    return headers, rows


# =============================================================================
# MR-2b: EXECUTIVE OPPORTUNITY AND RISK REVIEW (approved wording; DESIGN.md 9.3.1, Amendment MR-2b)
# =============================================================================
# One entry per problem, keyed by its identity (findings.problem_key: measure + slice). Approved
# by the project owner on 2 Dec 2026; change only with a new approval (dev/check_opportunities.py
# keeps an independent copy). Wording only: every number still comes from the detector and impact.py.
#   headline - what is happening, in plain English (the technical finding_title stays underneath)
#   focus    - what deserves management attention and why; no causes, no promised outcomes
#   sample   - what the last-4-weeks cases are; small=True marks a small sample in the row
#   unit     - count estimates only: what the estimate counts; per - time estimates: "per <per>"
#   where    - the affected segment (shown after the business area); source = the detector's
#              concentration segment or the finding's own slice
#   tag, note, limits - optional row tag, line under the estimate, and Details limitations
_QUALITY_RATINGS = ("Counts rated items within quality reviews (one review contains several ratings), "
                    "not unique customers or conversations.")
_NEW_LOANS = ("Covers new loans with a funding outcome (Funded, Failed or Cancelled) only; "
              "existing-portfolio loans are excluded.")
_RISK_REVIEWS = ("Counts quality reviews flagged with a risk exception; there is no breakdown of these flags "
                 "by item.")
MANAGEMENT_WORDING = {
    ("col_days_to_route", None): dict(
        headline="Customer requests and notices are taking longer to reach a specialist",
        focus="Examine how assistance requests are routed to specialists, as they account for almost all of "
              "the increase in routing time",
        sample="routed requests and notices", where="assistance requests", source=("Event type", "Assistance request"),
        limits=["Covers customer requests and notices routed to a specialist (assistance requests, disputes, "
                "debt-management company, bankruptcy and deceased notices), not collections cases in general."]),
    ("acq_stopped_step_4", None): dict(
        headline="A higher share of applicants are stopping at bank and income verification",
        focus="Review the mobile bank and income verification journey to understand where applicants are "
              "stopping (see #10)",
        sample="started applications", where="mobile", source=("Device", "Mobile")),
    ("uw_review_turnaround", None): dict(
        headline="Manual reviews are taking longer",
        focus="Examine manual-review turnaround for income-check applications and its contribution to overall "
              "decision time (see #8)",
        sample="completed reviews", where="income-check applications", source=("Verification type", "Income check")),
    ("col_events_assistance_request", None): dict(
        headline="Customer assistance requests have increased", tag="Customer-need signal",
        focus="Ensure hardship support capacity is keeping pace with the increased demand for assistance",
        sample="requests", unit="more assistance requests than the previous level",
        note="Customer-need signal, not a target to reduce",
        where="requests made during collections contacts", source=("Source", "Collections contact")),
    ("qa_ctq_poor", ("CTQ category", "Negotiation")): dict(
        headline="A higher share of negotiation quality ratings are poor",
        focus="Review negotiation ratings in quality reviews by team and channel; related to #9 and #12, which "
              "share ratings",
        sample="ratings", unit="more poor ratings", where="negotiation ratings",
        source=("CTQ category", "Negotiation"), limits=[_QUALITY_RATINGS]),
    ("qa_ctq_poor", ("CTQ category", "Education")): dict(
        headline="A higher share of customer-education quality ratings are poor",
        focus="Review customer-education ratings in quality reviews by team and channel; related to #9 and #12, "
              "which share ratings",
        sample="ratings", unit="more poor ratings", where="customer-education ratings",
        source=("CTQ category", "Education"), limits=[_QUALITY_RATINGS]),
    ("fund_success", None): dict(
        headline="A smaller share of new loans with a funding outcome are being successfully funded",
        focus="Examine failed and cancelled ACH funding attempts and their contribution to the decline in "
              "funding success (see #16)",
        sample="new loans with a funding outcome", where="ACH bank-transfer payments",
        source=("Payment method", "Bank transfer (ACH)"), limits=[_NEW_LOANS]),
    ("uw_time_to_decision", None): dict(
        headline="Credit decisions are taking longer",
        focus="Examine decision time for income-check applications alongside manual-review turnaround (#3)",
        sample="decisions", where="income-check applications", source=("Verification type", "Income check")),
    ("qa_ctq_poor", ("LOB / campaign", "Collections")): dict(
        headline="A higher share of quality ratings in collections are poor",
        focus="Review quality ratings in collections by category and team; related to #5, #6 and #12, which "
              "share ratings",
        sample="ratings", unit="more poor ratings", where="collections line of business",
        source=("LOB / campaign", "Collections"), limits=[_QUALITY_RATINGS]),
    ("acq_start_to_complete", ("Device", "Mobile")): dict(
        headline="A smaller share of mobile applicants are completing their applications",
        focus="Review where mobile applicants leave the application, alongside the verification-step finding (#2)",
        sample="mobile applications", where="mobile applicants", source=("Device", "Mobile")),
    ("fund_days_to_fund", ("Loan purpose", "Debt consolidation")): dict(
        headline="Funded debt-consolidation loans are taking longer from approval to funding",
        focus="Examine the approval-to-funding steps for debt-consolidation loans, where funded customers waited "
              "longer for their funds",
        sample="funded loans", per="funded loan", where="debt-consolidation loans",
        source=("Loan purpose", "Debt consolidation"),
        limits=["Counts funded loans only; debt-consolidation loans still waiting to be funded are excluded."]),
    ("qa_ctq_poor", ("Team", "Marcus Bennett")): dict(
        headline="A higher share of quality ratings are poor in one team",
        focus="Review this team's quality ratings as a team-level pattern, not a judgement of individuals",
        sample="ratings", unit="more poor ratings", where="one team (Marcus Bennett)",
        source=("Team", "Marcus Bennett"), limits=[_QUALITY_RATINGS]),
    ("qa_risk_exception", ("Channel", "Chat")): dict(
        headline="A higher share of chat quality reviews are flagged with a risk exception",
        focus="Review risk-exception flags in chat quality reviews to understand which situations are being "
              "flagged (see #14)",
        sample="quality reviews", unit="more quality reviews with a risk exception", where="chat channel",
        source=("Channel", "Chat"), limits=[_RISK_REVIEWS]),
    ("qa_risk_exception", ("Team", "Natalie Brooks")): dict(
        headline="A higher share of quality reviews in one team are flagged with a risk exception",
        focus="Review this team's risk-exception flags as a team-level pattern, not a judgement of individuals "
              "(see #13)",
        sample="quality reviews", unit="more quality reviews with a risk exception", where="one team (Natalie Brooks)",
        source=("Team", "Natalie Brooks"), limits=[_RISK_REVIEWS]),
    ("col_promises_kept", ("Delinquency bucket", "31-60")): dict(
        headline="Customers 31–60 days past due are keeping a smaller share of payment promises",
        focus="Review payment-promise performance for customers 31–60 days past due, taking the small sample "
              "(41 promises) into account",
        sample="promises", small=True, unit="more broken promises", where="customers 31–60 days past due",
        source=("Delinquency bucket", "31-60")),
    ("fund_reason_bank_details_rejected", None): dict(
        headline='A higher share of new loans with a funding outcome are failing or cancelled with '
                 '"bank details rejected"',
        focus="Examine loans with rejected bank details, mostly ACH payments, and how they relate to the "
              "funding-success decline (#7)",
        sample="new loans with a funding outcome", where="ACH bank-transfer payments",
        source=("Payment method", "Bank transfer (ACH)"), limits=[_NEW_LOANS]),
    ("svc_complaints_fees_and_charges", ("Contact reason", "Complaint")): dict(
        headline="A larger share of complaint contacts are about fees and charges",
        focus="Review recent fee-and-charge complaints to understand what customers are raising",
        sample="complaint contacts", unit="more fee-and-charge complaints", where="complaint contacts",
        source=("Contact reason", "Complaint")),
}
# Amendment MR-5 (final refinement): table headers, comparison periods and the ACTUAL / ESTIMATE legend.
AGENDA_HEADERS = ["#", "Priority", "Finding", "Actual change vs baseline", "Estimated impact (4 weeks)", "Business area",
                  "Management focus"]          # MR-14: "Priority" added after "#"
HEADER_PERIODS = ("<b>Latest 4 weeks:</b> 26 Oct – 22 Nov 2026 · "
                  "<b>Previous 8 weeks (baseline):</b> 31 Aug – 25 Oct 2026")
CHART_KEY_PREVIOUS = "Previous 8 weeks (baseline): 31 Aug – 25 Oct 2026"
CHART_KEY_LAST = "Latest 4 weeks: 26 Oct – 22 Nov 2026"
LEGEND_ACTUAL = "change observed in operations"
LEGEND_ESTIMATE = "potential business impact over four weeks"
DETAILS_NOTE = "This page highlights observed changes. Use AI Investigation to explore potential causes."
PRIORITY_DEFINITIONS = {                      # Amendment MR-12: plain wording; the exact rules stay in PRIORITY_RULES
    "High": "A large change, worse in each of the last four weeks and very unlikely to be chance. "
            "Requires investigation and management attention.",
    "Medium": "A meaningful change that is either large or consistently worse with very strong evidence. "
              "Warrants review and closer monitoring.",
    "Under observation": "Changes large enough to notice, in either direction, that did not meet every rule to be "
                         "confirmed.",
}
CALLOUT_TITLE = "Largest estimated opportunity"
CALLOUT_CAPTION = "Potential additional funded loan volume per 4 weeks"
VERY_STRONG, STRONG = "Very strong evidence", "Strong evidence"
SUMMARY_PERIOD = "26 Oct – 22 Nov 2026"
HIGH_RULE = ("at least 50% relative change, all 4 recent weeks worse than the previous 8-week level, "
             "and very strong statistical evidence")
# Amendment MR-4 point 1 (M2a-1): why the findings appear in this order, and how priority is decided. Fixed,
# approved wording that restates the detector's existing rules (DESIGN.md 11.1); it calculates nothing and names
# no counts. dev/check_opportunities.py keeps an independent copy and checks it against the detector.
# Amendment MR-6 (CEO-level refinement): the two-part explanation of priority. Part 1 states how the detector really
# orders findings (it restates DESIGN.md 11.1 and the technical bullets below, and calculates nothing); part 2 lists
# management's own judgement questions, which do not affect the automated ranking.
PRIORITY_TITLE = "How priority is decided"
PRIORITY_INTRO_TITLE = "Why this issue comes before others"
PRIORITY_INTRO = ("Management should look first at changes that are large, that have been consistent week after week, "
                  "and that are backed by solid evidence. Within each priority level, findings affecting more cases "
                  "come first. Estimated financial impact is shown separately and does not change the order.")
PRIORITY_BASIS = (
    ("Size of the change", "how far the measure has moved from its previous level. A bigger move is harder to "
                           "dismiss as normal variation."),
    ("Consistency", "whether the change held across the last 4 weeks, not just in one bad week. High priority "
                    "requires all 4 weeks to be on the same side of the previous level."),
    ("Strength of evidence", "how unlikely the change is to be chance, tested statistically. Stronger evidence means "
                             "more confidence that the finding is real."),
    ("Cases involved", "how many customers, applications or events are behind the change each week. Within a "
                       "priority level, findings with more cases come first. For waiting times this counts all "
                       "cases measured; the technical rules give the exact definition."),
)
WEIGH_TITLE = "What management should weigh alongside the order"
WEIGH_INTRO = ("These questions help management interpret and act on the findings. They are management "
               "considerations and do not change the automated ranking.")
WEIGH = (
    ("Business impact", "How much funded volume or time is at stake? See the estimated impact on each card (an "
                        "estimate, not a result)."),
    ("Customer impact", "Are customers waiting longer, getting less help or complaining more? The headline and "
                        "\"Why it matters\" on each card say who is affected."),
    ("Risk and quality exposure", "Do quality reviews flag more issues? Only the quality findings measure this "
                                  "(poor ratings and risk-exception flags)."),
    ("Evidence strength", "How confident can you be? Each card shows the strength of evidence, the weeks the change "
                          "held and the cases involved; small samples are flagged."),
    ("Room to improve", "How far has the measure moved from its previous level? The estimate shows the gain if it "
                        "returned to that level."),
)
PRIORITY_RULES_TITLE = "How priority is decided (technical rules)"
PRIORITY_RULES = (
    "Every finding passed the same four tests: big enough, enough cases, sustained, and unlikely to be chance.",
    "High: a relative change of at least 50% against the previous 8-week level, on the same side of that level in "
    "all 4 recent weeks, and very strong statistical evidence (p below 0.001).",
    "Medium: a relative change of at least 30%, or on the same side of the previous level in all 4 recent weeks "
    "with very strong statistical evidence (p below 0.001).",
    "Low: any other finding that passed the four tests.",
    "For shares, the relative change is measured on the less common outcome: a fall in a success rate counts as "
    "the rise in its failure rate.",
    "Within each priority group, findings involving more cases each week come first: for shares, the extra cases "
    "with the worse outcome each week; for counts, the extra events each week; for waiting times, all cases whose "
    "time was measured each week; for weekly past-due snapshots, the extra loans past due at any one time.",
    "Estimated impact, customer impact and risk severity do not determine the ranking. Each finding's management "
    "focus says why it deserves attention; the largest single loan-volume estimate, when there is one, is shown "
    "separately under the summary tiles at the top of the page.",
)


def _wording(item):
    return MANAGEMENT_WORDING.get(problem_key(item), {})


def headline(item):
    """The approved plain-English headline; the technical finding_title when there is no approved entry."""
    return _wording(item).get("headline") or finding_title(item)


def management_focus(item):
    """The approved management focus, or None when the finding has no approved entry."""
    return _wording(item).get("focus")


def confidence_text(p):
    """The existing strength bands (detector STRONG_P and P_MAX) in management words; None at p >= P_MAX."""
    if p is None or p >= det.P_MAX:
        return None
    return VERY_STRONG if p < det.STRONG_P else STRONG


def change_text(item):
    """'1.34 → 3.27 days (+1.93 days)': the detector's previous and last values and its change (formatting only)."""
    prev = item["previous"]
    short = (fmt(item, prev) if item["kind"] in (det.RATE, det.SNAPSHOT)
             else f"{prev:,.1f}" if item["kind"] == det.COUNT else f"{prev:.2f}")
    return f"{short} → {fmt(item, item['last'])} ({fmt_change(item)})"


def sample_text(item):
    """'74 completed reviews' (last 4 weeks), '41 promises (small sample)', or the generic cases text."""
    w = _wording(item)
    if "sample" not in w:
        return cases_last_text(item)
    return f"{item['cases'][1]:,} {w['sample']}" + (" (small sample)" if w.get("small") else "")


def evidence_parts(item):
    """[(text, emphasised)] for the evidence line: strength · weeks above / below the previous level · sample size
    (Amendment MR-4 point 5: 'above the previous level in 4 of 4 recent weeks')."""
    w, n = item["weeks_moved"], len(det.LAST_WEEKS)
    level = _direction(item)[1]
    return [(confidence_text(item["p_value"]) or strength(item["p_value"]), False),
            (f"{level} the previous level in {w} of {n} recent weeks", w < n),
            (sample_text(item), bool(_wording(item).get("small")))]


def impact_parts(item, e):
    """(main line, small line or "") for the Estimated impact column, from impact.estimate() only."""
    w, v = _wording(item), e["value"]
    if e["type"] == "volume":
        return f"≈ {money(v)} estimated additional funded loan volume (≈ {e['loans']:,.0f} loans)", ""
    if e["type"] == "time":
        return (f"≈ {v:,.0f} extra {e['unit']} of waiting",
                f"{e['per_case']:.2f} {_time_word(e)} longer per {w.get('per', 'case')}")
    if w.get("unit") and e["type"] in ("cases", "events"):
        return f"≈ {v:,.0f} {w['unit']}", w.get("note", "")
    return estimate_short(e), w.get("note", "")


# Amendment MR-4 point 4 (M2a-2): the estimate wording for Details and the what-if, built from the table's own
# wording (impact_parts) so one estimate reads the same everywhere on this page. Page-only: estimate_full and
# estimate_short (used by the AI evidence pack and the AI brief) are not touched. EVENT_WORDING holds the one
# finding whose Details wording differs from its table line (the approved #4 refinement).
EVENT_WORDING = {("col_events_assistance_request", None): ("additional assistance requests",
                                                           "compared with the previous level")}


def _estimate_lead(item, e):
    """(lead, tail, small): the estimate's own wording, what follows 'per 4 weeks', and the small grey line."""
    main, small = impact_parts(item, e)
    own = EVENT_WORDING.get(problem_key(item))
    if e["type"] == "events" and own:
        return f"≈ {e['value']:,.0f} {own[0]}", own[1], small
    return main, "", small


def estimate_phrase(item, e):
    """The estimate in the table's wording with 'per 4 weeks' (a level 'at any one time' keeps its own period)."""
    lead, tail, _ = _estimate_lead(item, e)
    period = "" if e.get("period") == "at any one time" else " per 4 weeks"
    return f"{lead}{period}" + (f" {tail}" if tail else "")


def details_estimate(item, e):
    """(main line, small line) for the Details 'Estimated impact' box: the estimate phrase. Time estimates carry
    their per-case figure and the 'not calendar delay' note in brackets."""
    small = _estimate_lead(item, e)[2]
    if e["type"] == "time":
        return f"{estimate_phrase(item, e)} ({small}; {e['note']})", ""
    return estimate_phrase(item, e), small


def whatif_estimate(item, e):
    """(main line, small line) for the what-if's 'Estimated impact' box at the chosen share: the table's wording."""
    lead, tail, small = _estimate_lead(item, e)
    return lead + (f" {tail}" if tail else ""), small


def where_text(item):
    """'Underwriting · income-check applications (81% of the increase)': business area, segment and, when the
    segment is the detector's main concentration, its share (share_text: 'almost all' above 100%)."""
    w = _wording(item)
    if "where" not in w:
        return f"{item['area']} · {concentration_short(item)}"
    share = ""
    if item["concentration"] and tuple(item["concentration"][0][:2]) == w["source"]:
        share = f" ({share_text(item['concentration'][0][2])} of the increase)"
    return f"{item['area']} · {w['where']}{share}"


def metric_notes(item):
    """Limitations for Details: the finding's own (approved) notes plus notes derived from its evidence."""
    notes = list(_wording(item).get("limits", []))
    if _wording(item).get("small"):
        notes.append(f"Small sample: {sample_text(item).replace(' (small sample)', '')} in the last 4 weeks.")
    if item["kind"] in (det.RATE, det.SNAPSHOT) and not math.isnan(item["relative"]):
        if item["previous"] > 0.5:
            notes.append(f"For rates, the relative change is measured on the less common outcome: the "
                         f"{item['relative']:.0%} here refers to the opposite outcome ({1 - item['previous']:.1%} → "
                         f"{1 - item['last']:.1%}), not to the rate shown.")
        else:
            notes.append(f"For rates, the relative change is measured on the less common outcome, which here is "
                         f"the rate shown ({item['relative']:.0%}).")
    if item["concentration"] and item["concentration"][0][2] > 1:
        notes.append("“Almost all of the increase” means this segment accounts for more than 100% of the change, "
                     "because other segments moved the other way.")                                  # Amendment MR-12
    if item["weeks_moved"] < len(det.LAST_WEEKS):
        notes.append(f"Moved in only {item['weeks_moved']} of the {len(det.LAST_WEEKS)} recent weeks; High priority "
                     f"requires all {len(det.LAST_WEEKS)}, so it is {item['priority']} priority.")
    return notes


def _div(width, html):
    """A table cell with a minimum width (the table scrolls sideways on a phone instead of squeezing words)."""
    return ui.Html(f"<div style='min-width:{width}px'>{html}</div>")


def agenda_rows(items, estimates, overlaps, numbers):
    """(headers, rows) for the seven-column table (MR-14: Priority added after the number): one row per problem, in the given (ranked) order. Every value
    comes from existing functions: rank_numbers, the detector's values and evidence, impact.estimate(), the
    overlap lookup and the approved wording."""
    rows = []
    for i in items:
        k = problem_key(i)
        tag = _wording(i).get("tag")
        what = (f"<b style='font-size:15px'>{ui._e(headline(i))}</b>"
                + (f"<br><span class='ot-pill' style='color:#8EA2FF;background:rgba(142,162,255,.12);"
                   f"border:1px solid #8EA2FF55;font-size:10.5px'>{ui._e(tag)}</span>" if tag else "")
                + f"<br><span class='ot-sub2'>{ui._e(page_title(i))}</span>")                # display only (MR-4, M2a-4)
        parts = evidence_parts(i)                       # strength, weeks, sample (MR-5: the sample moves up, as 'cases')
        evidence = " · ".join(f"<b>{ui._e(t)}</b>" if strong else ui._e(t) for t, strong in parts[:2])
        cases = (f"<b>{ui._e(parts[2][0])}</b>" if parts[2][1] else ui._e(parts[2][0]))
        change = (f"<b>{ui._e(change_text(i))}</b><br><span style='font-size:13px'>Last 4 weeks: {cases}</span>"
                  f"<br><span class='ot-sub2'>{evidence}</span>")
        main, sub = impact_parts(i, estimates[k])
        overlap = overlap_short(k, overlaps, numbers, estimates)
        impact = (f"<span class='ot-kind-estimate'>{ui._e(main)}</span>"
                  + (f"<br><span class='ot-sub2'>{ui._e(sub)}</span>" if sub else "")
                  + (f"<br><span class='ot-sub2'><b>{ui._e(overlap)}</b></span>" if overlap else ""))
        rows.append([str(numbers[k]), _div(62, ui.priority_pill(i["priority"])), _div(180, what), _div(140, change), _div(180, impact),
                     _div(130, ui._e(where_text(i))), _div(180, ui._e(management_focus(i) or "–"))])   # MR-14: min widths trimmed so 7 columns fit at 1440px
    return AGENDA_HEADERS, rows


# Amendment MR-6: "Why it matters" for each finding. Fixed, approved wording (reviewed word for word); every figure is
# filled in from the finding itself (its previous and last values, its change and its case counts), never typed. The
# wording states what is affected and names no cause, benefit or promised outcome. {p} previous value, {l} last value,
# {ps} previous value without its unit, {d} size of the change without its sign, {n} / {m} cases in the last 4 weeks /
# the previous 8 weeks.
WHY_IT_MATTERS = {
    ("col_days_to_route", None):
        "Customers whose request or notice needs a specialist are waiting longer to reach one: {d} longer on average, "
        "across {n} requests and notices in the last 4 weeks. These include assistance requests, disputes, and "
        "bankruptcy and deceased notices.",
    ("acq_stopped_step_4", None):
        "More applicants are stopping at the bank and income verification step ({l} against {p}). This may affect the "
        "number progressing through the application funnel. The estimate shows the loan volume at stake if the share "
        "returned to its previous level.",
    ("uw_review_turnaround", None):
        "Applications that need a manual review are waiting {d} longer for it to finish. This is a specific delay "
        "within the wider credit decision process.",
    ("col_events_assistance_request", None):
        "Customers are asking for assistance more often: {l} against {ps}. This is a sign of customer need, not a "
        "problem to reduce; the question is whether support capacity is keeping up.",
    ("qa_ctq_poor", ("CTQ category", "Negotiation")):
        "Quality reviews rate how customer contacts are handled, and {l} of negotiation ratings are now poor against "
        "{p}. It shares ratings with #9 and #12, so read them together, not added up.",
    ("qa_ctq_poor", ("CTQ category", "Education")):
        "Quality reviews rate how customer contacts are handled, and {l} of customer-education ratings are now poor "
        "against {p}. It shares ratings with #9 and #12, so read them together, not added up.",
    ("fund_success", None):
        "Fewer new loans are being funded successfully ({l} against {p}). This means a smaller share of loans with a "
        "funding outcome are reaching successful funding. It shares loans with #16.",
    ("uw_time_to_decision", None):
        "Customers are waiting {d} longer for a credit decision, across {n} decisions in the last 4 weeks. It is "
        "closely related to the manual-review delay in #3.",
    ("qa_ctq_poor", ("LOB / campaign", "Collections")):
        "Poor ratings in collections quality reviews have risen to {l} from {p}, across {n} ratings, a large sample. "
        "It shares ratings with #5, #6 and #12.",
    ("acq_start_to_complete", ("Device", "Mobile")):
        "Fewer mobile applicants are completing the application they started ({l} against {p}). This identifies a "
        "drop-off before application completion and is closely related to the verification-step finding in #2.",
    ("fund_days_to_fund", ("Loan purpose", "Debt consolidation")):
        "Customers taking a debt-consolidation loan are waiting {d} longer between approval and receiving their "
        "funds. This counts funded loans only.",
    ("qa_ctq_poor", ("Team", "Marcus Bennett")):
        "{l} of one team's quality ratings are now poor against {p}. This is a team-level pattern to understand, not "
        "a judgement of individuals. It shares ratings with #5, #6 and #9.",
    ("qa_risk_exception", ("Channel", "Chat")):
        "{l} of chat quality reviews are now flagged with a risk exception against {p}. A reviewer raises the flag; "
        "the data does not show what was flagged.",
    ("qa_risk_exception", ("Team", "Natalie Brooks")):
        "{l} of one team's quality reviews are now flagged with a risk exception against {p}. This is a team-level "
        "pattern, not a judgement of individuals. The data does not show what was flagged.",
    ("col_promises_kept", ("Delinquency bucket", "31-60")):
        "These customers kept {l} of their payment promises against {p} before. Only {n} promises are involved, so "
        "treat this as an early indication.",
    ("fund_reason_bank_details_rejected", None):
        "{l} of new loans now fail or are cancelled because bank details were rejected, against {p}. It shares loans "
        "with #7, so read them together, not added up.",
    ("svc_complaints_fees_and_charges", ("Contact reason", "Complaint")):
        "Fees and charges now account for {l} of complaint contacts against {p}. This is based on {n} complaint "
        "contacts in the last 4 weeks and {m} in the previous 8, so treat it as an early indication.",
}


def why_it_matters(item):
    """The approved 'Why it matters' sentence for a finding with its figures filled in from the finding; None when it
    has no approved entry."""
    text = WHY_IT_MATTERS.get(problem_key(item))
    if text is None:
        return None
    return text.format(p=fmt(item, item["previous"]), l=fmt(item, item["last"]), ps=f"{item['previous']:,.1f}",
                       d=fmt_change(item).lstrip("+-−"), n=f"{item['cases'][1]:,}", m=f"{item['cases'][0]:,}")


def card_evidence(item):
    """The compact evidence line for a card: 'Very strong evidence · 4 of 4 weeks' (the weeks emphasised when fewer
    than 4). The full line ('above the previous level in 4 of 4 recent weeks') stays in the comparison table and Details."""
    parts = evidence_parts(item)
    w, n = item["weeks_moved"], len(det.LAST_WEEKS)
    weeks = f"{w} of {n} weeks"
    return f"{ui._e(parts[0][0])} · " + (f"<b>{weeks}</b>" if w < n else weeks)


def split_estimate(main):
    """('≈ 298k', 'estimated additional funded loan volume (≈ 23 loans)'): the leading figure of an estimate line
    shown large, and the rest shown smaller. A line without a leading '≈ figure' is returned whole."""
    parts = main.split(" ", 2)
    return (" ".join(parts[:2]), parts[2]) if main.startswith("≈ ") and len(parts) == 3 else (main, "")


def finding_cards(items, estimates, overlaps, numbers):
    """One HTML card per finding, in the given (ranked) order (Amendment MR-6). The same values as the comparison table
    (agenda_rows): headline, technical measure, why it matters, actual change, estimate with its overlap warning,
    business area and management focus. The body has three parts that the page styles side by side on a wide screen
    (why it matters and management focus on the left, the three boxes on the right) and one under the other on a
    narrow one. A High finding's card does not repeat 'High priority' (its section says so). Returns one HTML string."""
    cards = []
    for i in items:
        k = problem_key(i)
        tag = _wording(i).get("tag")
        main, sub = impact_parts(i, estimates[k])
        overlap = overlap_short(k, overlaps, numbers, estimates)
        parts = evidence_parts(i)
        change, delta = change_text(i).rsplit(" (", 1)
        where = where_text(i)
        area = i["area"]
        rest = where[len(area) + 3:] if where.startswith(f"{area} · ") else where
        cases = f"<b>{ui._e(parts[2][0])}</b>" if parts[2][1] else ui._e(parts[2][0])
        priority = ("" if i["priority"] == "High" else f"<span class='ot-card-pri'>{ui._e(i['priority'])} priority</span>")
        cards.append(
            f"<div class='ot-card'><div class='ot-card-head'><span class='ot-card-num'>#{numbers[k]}</span>{priority}"
            + (f"<span class='ot-pill' style='color:#8EA2FF;background:rgba(142,162,255,.12);"
               f"border:1px solid #8EA2FF55;font-size:12px'>{ui._e(tag)}</span>" if tag else "")
            + f"<a class='ot-card-link' href='?evidence={numbers[k]}#details' target='_self'>View evidence ↓</a>"   # MR-14
            f"<a class='ot-card-link' href='ai-investigation?finding={numbers[k]}' target='_self'>Investigate →</a>"
            f"</div><div class='ot-card-title'>{ui._e(headline(i))}</div>"
            f"<div class='ot-card-metric'>{ui._e(page_title(i))}</div><div class='ot-card-body'>"
            f"<div class='ot-card-why'><div class='ot-card-lbl'>Why it matters</div>"
            f"<div class='ot-card-whytxt'>{ui._e(why_it_matters(i) or '–')}</div></div>"
            f"<div class='ot-card-grid'>"
            f"<div class='ot-card-box'><div class='ot-card-lbl'>Actual change</div>"
            f"<div class='ot-card-big'>{ui._e(change)}</div><div class='ot-card-delta'>{ui._e(delta.rstrip(')'))}</div>"
            f"<div class='ot-card-small'>Last 4 weeks: {cases}</div>"
            f"<div class='ot-card-small'>{card_evidence(i)}</div></div>"
            f"<div class='ot-card-box'><div class='ot-card-lbl'>Estimated impact</div>"
            f"<div class='ot-card-big ot-kind-estimate'>{ui._e(split_estimate(main)[0])}</div>"
            + (f"<div class='ot-card-est ot-kind-estimate'>{ui._e(split_estimate(main)[1])}</div>"
               if split_estimate(main)[1] else "")
            + (f"<div class='ot-card-small'>{ui._e(sub)}</div>" if sub else "")
            + (f"<div class='ot-card-small'><b>{ui._e(overlap)}</b></div>" if overlap else "")
            + f"</div><div class='ot-card-box'><div class='ot-card-lbl'>Business area</div>"
            f"<div class='ot-card-big'>{ui._e(area)}</div><div class='ot-card-where'>{ui._e(rest)}</div></div></div>"
            f"<div class='ot-card-focus'><div class='ot-card-lbl'>Management focus</div>"
            f"<div class='ot-card-focustxt'>{ui._e(management_focus(i) or '–')}</div></div></div></div>")
    return "<div class='ot-cards'>" + "".join(cards) + "</div>"

def exec_summary(f):
    """The summary line, from the counts (never typed-in numbers)."""
    p = f["problems"]
    counts = Counter(i["priority"] for i in p)
    plural = lambda n, word: f"{n} {word}" + ("" if n == 1 else "s")
    verb = lambda n, one, many: one if n == 1 else many
    purpose = {"High": lambda n: verb(n, "requires management attention", "require management attention"),
               "Medium": lambda n: verb(n, "warrants further review", "warrant further review"),
               "Low": lambda n: verb(n, "is low priority", "are low priority")}
    groups = " and ".join(f"{counts[level]} {purpose[level](counts[level])}" for level in PRIORITY_ORDER if counts[level])
    return (f"{plural(len(p), 'operational finding')} identified in the last four weeks. Of these, {groups}. "
            f"Another {len(f['watch'])} early signals are being monitored and need further validation.")   # MR-5 clarification


MEDIUM_CARD_NOTE = "Meaningful operational change that warrants review and closer monitoring."     # the card is unchanged (MR-12)
SCOPE_CAPTION = "Cards count all areas. The area filter below changes the lists only."          # Amendment MR-8
OVERLAP_CAPTION = ("Estimates from different findings may count some of the same cases, so do not add them together. "
                   "Overlaps identified so far are marked on each finding; this may not be a complete list.")   # MR-8


def summary_tiles(f):
    """[(label, value, note)] for the four summary tiles (Amendment MR-8): findings identified, High priority,
    Medium priority, early signals. Every value is counted from the lists; none is typed in. Improvements are
    shown in their own section lower on the page."""
    p = f["problems"]
    n = len(p)
    return [("Findings identified", n, "Operational changes identified in the last four weeks."),
            ("High priority", sum(i["priority"] == "High" for i in p),
             "Significant changes requiring management attention."),
            ("Medium priority", sum(i["priority"] == "Medium" for i in p), MEDIUM_CARD_NOTE),
            ("Early signals", len(f["watch"]),
             f"Awaiting further validation. Separate from the {n} finding{'' if n == 1 else 's'}.")]


def priority_fold_label(count, level):
    """Label of a closed fold-out of findings of one priority, e.g. '10 Medium-priority findings'. count is the
    filtered group's size, so the label follows the area filter (Amendment MR-8)."""
    return f"{count} {level.capitalize()}-priority finding{'' if count == 1 else 's'}"


def largest_callout(problems, estimates, overlaps, numbers):
    """(figure, caption, finding line, disclaimer) for the single largest loan-volume estimate (largest_volume rule),
    or None. Overlapping estimates are named with their own value and never added (Amendment MR-5)."""
    volume = [(estimates[problem_key(p)]["value"], problem_key(p), p) for p in problems
              if estimates[problem_key(p)]["type"] == "volume"]
    if not volume:
        return None
    value, key, item = max(volume, key=lambda x: x[0])
    shared = []
    for o in sorted(overlaps.get(key, []), key=lambda o: numbers[o]):
        e = estimates[o]
        shared.append(f"#{numbers[o]}" + (f" (≈ {money(e['value'])})" if e["type"] == "volume" else ""))
    disclaimer = "Estimated opportunity, not realised revenue, profit or savings."
    if shared:
        which = "Finding" if len(shared) == 1 else "Findings"
        what = "the two estimates" if len(shared) == 1 else "the estimates"
        disclaimer += (f" This estimate overlaps with {which} {', '.join(shared)}; {what} must not be added "
                       f"together.")
    return f"≈ {money(value)}", CALLOUT_CAPTION, f"Finding #{numbers[key]} · {headline(item)}", disclaimer
