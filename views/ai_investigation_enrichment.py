"""
OpsTrace AI - enrichment of the template brief for Findings #1 and #2 (Amendments AI-12 and AI-13)

Plain Python, no screen code. For the findings in ENABLED only, extras(pack) returns fixed wording that
views/ai_investigation_content.brief() uses to enrich the existing six-step brief:

  * an implication line (step 1, DESIGN.md Amendment AI-5: what the measure means operationally);
  * step 3, in plain English: what the data shows, each hypothesis as a question with an explanation of how far it can be
    tested today (Amendments AI-3 and AI-13);
  * step 4: the options to test, without the repeated "Option to test:" prefix;
  * step 5: the estimate explained in plain words, the "potential opportunity" sentence and an assumptions sentence built
    from the pack's own estimate fields so it stays in step with the "Assumptions and calculation" table on Business
    Opportunities;
  * step 6: five labelled lines (target, data available, measure scope, interpretation limit, attribution limit).

It adds no calculation and no figure: every number in the wording comes from the evidence pack or from the page's existing
constants (the number safeguard checks this). Where a wording rule does not recognise the pack's text, the original text is
kept rather than guessing. It never reads an answer key. All data is synthetic.

For every finding outside ENABLED, extras() returns None and the brief is exactly what it was before.
"""

import re
from datetime import datetime

import findings as fx
from views import opportunities_content as opp

# The only findings that are enriched. The page uses the same set to show step 1 openly and the new headings.
ENABLED = frozenset({("col_days_to_route", None),            # #1 Days to route to a specialist
                     ("acq_stopped_step_4", None)})          # #2 Stopped at step 4 (bank and income verification)

# Amendment AI-5: one fixed operational line per measure (never revenue, profit, savings or loss).
IMPLICATIONS = {
    "col_days_to_route": "requests wait longer before a specialist handles them.",
    "acq_stopped_step_4": "applicants who stop at this step do not submit an application.",
}

# Step 3, what the data shows: (start of the pack's confirmed text, the plain sentence, where its two figures are).
CONFIRMED_WORDING = {
    "col_days_to_route": (
        "Mainly Event type: Assistance request (",
        "Assistance requests account for almost all of the increase in waiting time. Average routing time for these "
        "requests increased from {a} to {b} days.",
        r"\(([\d.]+) days → ([\d.]+) days;"),
    "acq_stopped_step_4": (
        "Mainly Device: Mobile (",
        "Mobile applicants account for almost all of the additional applicants who stopped at this step. The share of "
        "mobile applicants who stopped here rose from {a} to {b}.",
        r"\(([\d.]+%) → ([\d.]+%);"),
}
# A confirmed link to another finding ("Shares cases with #10 ..."): the same fact in plain words, per measure. It is used
# only when the linked finding is the one the wording was written for (matched by its measure name); otherwise the
# original text stays.
SHARED_PATTERN = r"^Shares cases with #(\d+) (.+)$"
SHARED_WORDING = {"acq_stopped_step_4": ("Start → complete · Device: Mobile",
                                         "Some of these same applications are also included in Finding #{n}, which tracks "
                                         "mobile application completion.")}
# Step 5, the overlap item ("Overlaps #10 ... – these estimates share cases; do not add them."): the same warning in plain
# words, with the same matching rule.
OVERLAP_PATTERN = r"^#(\d+) (.+)$"
OVERLAP_WORDING = {"acq_stopped_step_4": ("Start → complete · Device: Mobile",
                                          "Overlap with Finding #{n}: some applications are counted in both estimates. "
                                          "Do not add the estimates.")}

# Step 3, still to verify: (measure, the frozen hypothesis) -> (a question, how far it can be tested today).
HYPOTHESES = {
    ("col_days_to_route", "more requests of this type"):
        ("Did the increase in assistance requests contribute to longer routing times?",
         "Existing evidence: Finding {support} confirms that assistance-request volumes increased. This is consistent "
         "with the hypothesis but does not establish causation."),
    ("col_days_to_route", "routing or specialist capacity not keeping up"):
        ("Did specialist capacity keep pace with the increase in demand?",
         "Not currently testable: Specialist capacity and staffing data are not available."),
    ("acq_stopped_step_4", "a change in the step's design, wording or length"):
        ("Did a change to the step's design, wording or length contribute to more applicants stopping?",
         "Not currently testable: No change log is available."),
    ("acq_stopped_step_4", "a technical issue on some devices or browsers"):
        ("Did a technical issue on some devices or browsers contribute to more applicants stopping?",
         "Partly testable: The device is recorded; browser and error data are not recorded."),
    ("acq_stopped_step_4", "a change in documents or checks required"):
        ("Did a change in the documents or checks required contribute to more applicants stopping?",
         "Not currently testable: Document and check requirements are recorded only for submitted applications."),
}

# A hypothesis explanation that points at another finding: the supporting finding's measure and slice.
SUPPORTING = {("col_days_to_route", None): ("col_events_assistance_request", None)}      # #1 -> #4

# Step 4: (measure, the frozen recommendation) -> the option as shown.
OPTIONS = {
    ("col_days_to_route", "compare volumes and routing times by event type"):
        "Compare request volumes and routing times across event types.",
    ("col_days_to_route", "review specialist capacity against volume"):
        "Review specialist capacity against incoming request volumes.",
    ("acq_stopped_step_4", "review errors and drop-off at that step by device"):
        "Review errors and drop-off at this step by device.",
    ("acq_stopped_step_4", "test a simpler version of the step with a small group"):
        "Test a simpler version of the step with a small group.",
    ("acq_stopped_step_4", "check whether a service used at the step changed"):
        "Check whether a service used at the step has changed.",
}

# Step 5, waiting-time estimate (#1): the pack's own text is "... ≈ N case-days (X days longer per case; ...)".
TIME_ESTIMATE = r"≈ ([\d,]+) case-days \(([\d.]+) days longer per case"
OPPORTUNITY = {
    "time": " Potential opportunity: the reduction in waiting time if performance returns to its previous 8-week level.",
    "volume": " Potential opportunity: the additional funded loan volume if the share returned to its previous 8-week level.",
}
NO_OVERLAP = " No overlap with another finding's estimate has been identified."

# Step 6: the labels shown for its five lines, in order.
LABELS = ("TARGET", "DATA AVAILABLE", "MEASURE SCOPE", "INTERPRETATION LIMIT", "ATTRIBUTION LIMIT")
INTERPRETATION = "Two measures moving together does not establish that one caused the other."
NOT_AVAILABLE = "Not currently available."
STOPPED_AT = "Stopped at "                       # #2's measure title starts like this; the rest names the step

# Amendment AI-16: the headings, sub-lines and chips the page shows for ALL 17 findings (display only: the data tags, the
# step titles in ai_investigation_content.STEP_TITLES and every item's wording are unchanged). Steps 1, 2, 4, 5 and 3 get a
# plain-English title; a step title that is not listed here (step 6, "Success measurement") is shown as it is.
DISPLAY = {
    "titles": {1: "What changed", 2: "Why this was flagged", 3: "What the data shows, and what to investigate",
               4: "Options to test", 5: "Potential impact"},
    "confirmed_heading": "What the data confirms", "verify_heading": "Still to verify",
    "chips": {4: "FOR REVIEW", 6: "TO BE MEASURED"},         # the step's own tag pill is replaced by these labels
    "subs": {6: "How success will be measured"},      # AI-17: step 4 has no sub-line (its title and chip already say "for review")
}


def is_enabled(key):
    """True for the findings whose brief is enriched (the page shows step 1 openly and the new headings for them)."""
    return key in ENABLED


def supporting_reference(key):
    """'#4' for the finding that supports this one, or None when this finding has no supporting finding or that finding
    is not among the current problems. It reads the same cached detector results and the same two functions the page
    uses for its own # numbers (opportunities_content.findings and rank_numbers), so there is no second ranking and no
    extra detector run (findings.get_results is cached)."""
    wanted = SUPPORTING.get(key)
    if wanted is None:
        return None
    problems = opp.findings(fx.get_results())["problems"]
    numbers = opp.rank_numbers(problems)
    for p in problems:
        if fx.problem_key(p) == wanted:
            return f"#{numbers[wanted]}"
    return None


def confirmed_text(key, text):
    """The plain sentence for one confirmed item ('text' as written in the brief, with its closing full stop), or None to
    keep the item as it is."""
    body = text[:-1] if text.endswith(".") else text
    rule = CONFIRMED_WORDING.get(key[0])
    if rule and body.startswith(rule[0]):
        m = re.search(rule[2], body)
        if m:
            return rule[1].format(a=m.group(1), b=m.group(2))
        return None
    shared, m = SHARED_WORDING.get(key[0]), re.match(SHARED_PATTERN, body)
    if shared and m and m.group(2) == shared[0]:
        return shared[1].format(n=m.group(1))
    return None


def overlap_text(pack):
    """The plain sentence for the step-5 overlap item, or None to keep it as it is. Used only when the estimate overlaps
    with exactly one finding and that finding is the one the wording was written for."""
    rule, overlaps = OVERLAP_WORDING.get(pack["key"][0]), pack["impact"]["overlaps"]
    if not rule or len(overlaps) != 1:
        return None
    m = re.match(OVERLAP_PATTERN, overlaps[0]["text"])
    return rule[1].format(n=m.group(1)) if m and m.group(2) == rule[0] else None


def assumptions_sentence(pack):
    """The assumptions sentence for the estimate, built from the pack's own estimate fields (the same fields the
    'Assumptions and calculation' table on Business Opportunities is built from). None when no sentence is written
    for this kind of estimate yet."""
    e, family = pack["impact"]["estimate"], pack["family"]
    close = "Assumptions: the gap to the previous 8-week level is assumed to close completely"
    if e["type"] == "time":
        word = e["unit"].split("-", 1)[1]                                 # "case-days" -> "days"
        no_funnel = opp.NO_FUNNEL_WORKING.split(": ", 1)[1]               # "no funnel steps apply to this measure"
        return (f"{close}; the estimate is the extra {word} per case multiplied by the cases measured in the last "
                f"4 weeks, and {no_funnel}.")
    if e["type"] == "volume" and family == "Application steps" and e.get("stages"):
        names = [s["name"].lstrip("% ") for s in e["stages"]]             # "% approved (of decided)" -> "approved (of decided)"
        shares = ", ".join(f"the share {n}" for n in names[:-1]) + f" and the share {names[-1]}"
        average = e["average_loan"]["name"]
        cohort, known = opp.COHORT_PERIOD.removeprefix("Cohort: ").split(" · ")
        return (f"{close}, so the extra applicants who stopped at this step in the last 4 weeks are assumed to have gone "
                f"on as the earlier cohort did ({cohort}, with {known}): {shares}, valued at the "
                f"{average[0].lower() + average[1:]}.")
    return None


VERIFICATION_MEASURE = "acq_stopped_step_4"      # the one measure whose loan-volume estimate has the plain explanation below


def verification_lines(pack):
    """Amendment AI-14: the plain-English explanation of #2's loan-volume estimate, as lines (each line is a list of
    (text, bold) parts). It replaces the one-sentence 'Assumptions: ...' text for that estimate only. The two dates are read
    from the same constant the Business Opportunities table uses (COHORT_PERIOD) and only written out in full, so there is no
    second copy of them. None when the estimate is not #2's verification estimate with its three funnel stages and an average
    loan, or when the cohort constant is not in the expected form; the caller then keeps the earlier wording."""
    e = pack["impact"]["estimate"]
    if pack["key"][0] != VERIFICATION_MEASURE or e["type"] != "volume" or len(e.get("stages") or []) != 3 \
            or not e.get("average_loan"):
        return None
    m = re.fullmatch(r"Cohort: applications started (\d+ \w+)–(\d+ \w+) (\d+) · outcomes known on (\d+ \w+ \d+)",
                     opp.COHORT_PERIOD)
    if not m:
        return None
    first, last, year, known = m.groups()
    start = long_date(f"{first} {year}").rsplit(" ", 1)[0]                   # "31 August"
    period = f"{start}–{long_date(f'{last} {year}')}"                         # "31 August–25 October 2026"
    return [
        [(" Potential opportunity:", True),
         (" Estimated additional funded loan volume if the verification drop-off rate returns to its previous 8-week level.",
          False)],
        [("How this is estimated:", True),
         (" We assume the additional applicants who stopped at verification during the last 4 weeks could progress in the "
          "same way as applicants in the previous 8-week period.", False)],
        [("The estimate applies the earlier cohort's conversion rates at each subsequent stage:", False)],
        [("- Percentage of applicants who moved past verification and submitted an application.", False)],
        [("- Percentage of decided applications that were approved.", False)],
        [("- Percentage of approved loans that were funded, excluding loans still in progress.", False)],
        [("The resulting estimated number of additional funded loans is then multiplied by the cohort's average funded loan "
          "amount.", False)],
        [("Reference period:", True),
         (f" Previous 8 weeks: {period}. Outcomes measured as of {long_date(known)}.", False)],
    ]


def impact_parts(pack):
    """The parts of the step-5 estimate item: the estimate, its plain-English explanation, the 'potential opportunity'
    sentence, a note that no other estimate overlaps (when none does) and the assumptions. None to keep the original.
    For #2 (Amendment AI-14) the explanation is several lines: a line break is a "\\n" part, a bullet starts with "- "."""
    e, text = pack["impact"]["estimate"], pack["impact"]["text"]
    plain_rest = None
    if e["type"] == "time":
        m = re.search(TIME_ESTIMATE, text)
        if not m:
            return None
        total, per_case = m.group(1), m.group(2)
        parts = [(f"Estimated additional waiting time over four weeks: approximately {total} case-days.", True),
                 (f" That represents {per_case} additional waiting days per case, accumulated across the cases measured. "
                  f"It does not mean that an individual customer waited {total} days.", False),
                 (OPPORTUNITY["time"], False)]
    elif e["type"] == "volume":
        plain = verification_lines(pack)
        if plain:                                                          # AI-14: #2's estimate, in plain English
            parts, plain_rest = [(text + ".", True)] + plain[0], plain[1:]
        else:
            parts = [(text + ".", True), (OPPORTUNITY["volume"], False)]   # the full stop sits inside the estimate box
    else:
        return None
    if not pack["impact"]["overlaps"]:
        parts.append((NO_OVERLAP, False))
    if plain_rest:
        for line in plain_rest:
            parts += [("\n", False)] + line
        return parts
    assumptions = assumptions_sentence(pack)
    if assumptions:
        parts.append((" " + assumptions, False))
    return parts


def long_date(text):
    """'22 Nov 2026' as '22 November 2026' (the same date, written out)."""
    d = datetime.strptime(text, "%d %b %Y")
    return f"{d.day} {d:%B} {d.year}"


def measure_scope(pack):
    """The 'measure scope' line: the approved scope wording where there is one (#1); for #2 the measure's own name in words;
    otherwise an explicit 'not currently available' so the box is never blank."""
    key = pack["key"]
    approved = opp.MANAGEMENT_WORDING.get(key, {}).get("limits", [])
    if approved:
        return " ".join(approved)
    title = pack["figures"]["title"]
    if key[0] == "acq_stopped_step_4" and title.startswith(STOPPED_AT):
        where = title[len(STOPPED_AT):].replace(" & ", " and ")           # "step 4 (Bank & income verification)"
        where = re.sub(r"\((\w)", lambda m: "(" + m.group(1).lower(), where)   # -> "step 4 (bank and income verification)"
        return f"Covers the share of started applications that stopped at {where}."
    return NOT_AVAILABLE


def success_lines(pack):
    """The first four step-6 lines as (label, text); the fixed disclaimer (the fifth line) stays the existing item."""
    s = pack["success"]
    return [(LABELS[0], f"Return to the previous 8-week level ({s['target']}), measured over the four complete weeks "
                        f"following the implementation week."),
            (LABELS[1], f"Outcome measurement is not yet available. Current data ends on "
                        f"{long_date(pack['figures']['data_end'])}."),
            (LABELS[2], measure_scope(pack)),
            (LABELS[3], INTERPRETATION)]


def extras(pack):
    """None for every finding outside ENABLED. Otherwise a dict of fixed wording for the brief: 'implication' (str or
    None), 'hypotheses' and 'options' (one entry or None per item, in the pack's order), 'impact' (the step-5 parts or
    None), 'overlap' (the step-5 overlap sentence or None) and 'success' (the step-6 lines)."""
    key = pack["key"]
    if key not in ENABLED:
        return None
    support = supporting_reference(key)
    hypotheses = []
    for hypothesis in pack["hypotheses"]:
        wording = HYPOTHESES.get((key[0], hypothesis))
        if wording is None or ("{support}" in wording[1] and support is None):
            hypotheses.append(None)                                      # no rewording rather than an invented one
        else:
            hypotheses.append((wording[0], wording[1].format(support=support)))
    return {"implication": IMPLICATIONS.get(key[0]), "hypotheses": hypotheses,
            "options": [OPTIONS.get((key[0], r)) for r in pack["recommendations"]],
            "impact": impact_parts(pack), "overlap": overlap_text(pack), "success": success_lines(pack)}
