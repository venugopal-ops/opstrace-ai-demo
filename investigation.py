"""
OpsTrace AI - investigation evidence pack (Step 11)

For one change-detector problem, gathers everything the six-step investigation brief is allowed to
say (docs/DESIGN.md section 11.4, frozen before the first run) and sorts it into four separate
groups that are never merged: CONFIRMED facts, TIMING ONLY coincidences, HYPOTHESES ("worth
checking") and RECOMMENDATIONS ("option to test", for review).

Calculations and facts only: no screen code and no brief sentences (the template wording lives in
views/ai_investigation_content.py). Every number the brief may show is stored here as text, already
formatted with the same functions as the Business Opportunities page, so unsupported_numbers() can
check a brief against the pack. cause_words() finds cause wording.

It reuses existing results only (detector via findings.py, impact.py estimates, the overlap lookup,
realised.py rules) and changes none of them. It never reads any ANSWER_KEY.md. The hypothesis and
recommendation lists are copied word for word from DESIGN.md 11.4; they describe what each measure
is, not any planted pattern. All data is synthetic.
"""

import re

import pandas as pd

import detector as det
import lending_metrics as lm
import realised as rl
from findings import get_overlap_counts, problem_key, record_noun
from views import opportunities_content as content


class InvestigationError(Exception):
    """A problem the frozen rules do not cover (never an empty or invented list)."""


# =============================================================================
# FROZEN LISTS (DESIGN.md 11.4, word for word) and measure families
# =============================================================================

FAMILIES = {
    "Visit → start": (
        ["a change in traffic mix (sources or campaigns)", "a change to the landing or start page"],
        ["compare start rates by source and campaign", "review recent page changes and test the previous version"]),
    "Application steps": (
        ["a change in the step's design, wording or length", "a technical issue on some devices or browsers",
         "a change in documents or checks required"],
        ["review errors and drop-off at that step by device", "test a simpler version of the step with a small group",
         "check whether a service used at the step changed"]),
    "Approval rate": (
        ["a change in applicant mix", "a change in decision rules or scoring"],
        ["compare approval by source and verification type",
         "review recent rule or model changes with the credit team"]),
    "Decision time": (
        ["more applications needing manual review", "lower reviewer capacity", "slower verification responses"],
        ["compare manual-review share and queue size by week", "review staffing against volume",
         "check verification response times"]),
    "Funding outcome": (
        ["a change in a payment method or provider", "account details captured incorrectly",
         "customers cancelling before funding"],
        ["compare failures by payment method and reason", "review how account details are captured and checked",
         "contact a sample of cancelling customers"]),
    "Days to fund": (
        ["a slower payment method or provider", "delays in final checks"],
        ["compare days to fund by payment method", "map the steps between approval and funding"]),
    "Servicing resolution": (
        ["a new or changed issue agents cannot resolve at first contact", "a change in guidance, tools or staffing"],
        ["review top reasons for repeat contacts", "check recent guidance and tool changes with team leaders"]),
    "Complaints": (
        ["a change in a product feature, fee or communication", "a service failure in one channel or team"],
        ["read a sample of complaints in the category", "compare complaint rates by channel and team"]),
    "Collections contact": (
        ["a change in contact strategy, timing or channel", "a change in the mix of overdue accounts"],
        ["compare outcomes by attempt type and overdue bucket", "review recent strategy or script changes"]),
    "Collections workload": (
        ["more requests of this type", "routing or specialist capacity not keeping up"],
        ["compare volumes and routing times by event type", "review specialist capacity against volume"]),
    "Portfolio past due": (
        ["earlier weakness in collections contact or promises", "a change in the mix of loans"],
        ["compare movement between overdue buckets", "compare past-due rates by loan age and purpose"]),
    "Quality": (
        ["agents unsure of a new or changed procedure", "inconsistent scoring between evaluators"],
        ["review a sample of failed evaluations with the QA lead", "run a calibration session for the item",
         "offer targeted coaching where it is concentrated"]),
}

# Each detector measure (detector.catalogue keys) and its family. Exact keys first, then prefixes.
FAMILY_OF = {
    "acq_visit_to_start": "Visit → start", "acq_start_to_complete": "Application steps",
    "uw_approval_rate": "Approval rate", "uw_review_turnaround": "Decision time", "uw_time_to_decision": "Decision time",
    "fund_success": "Funding outcome", "fund_days_to_fund": "Days to fund",
    "svc_resolved_first_time": "Servicing resolution", "svc_repeat_contacts": "Servicing resolution",
    "svc_resolution_hours": "Servicing resolution", "svc_complaints_per_contact": "Complaints",
    "col_reached": "Collections contact", "col_promise_rate": "Collections contact",
    "col_promises_kept": "Collections contact", "col_days_to_route": "Collections workload",
    "qa_ctq_poor": "Quality", "qa_risk_fail": "Quality", "qa_risk_exception": "Quality",
}
FAMILY_PREFIXES = [("acq_stopped_step_", "Application steps"), ("fund_reason_", "Funding outcome"),
                   ("svc_complaints_", "Complaints"), ("col_events_", "Collections workload"),
                   ("port_past_due_", "Portfolio past due")]

CAUSE_WORDS = ("because", "caused by", "due to", "led to")
TIMING_LABEL = "Timing only"
TIMING_NOT_PROOF = "this is timing only, not proof of cause"
FIRST_WEEK_NOTE = ("Most problems first moved in this week, the first week of the comparison window, "
                   "so this coincidence says little.")
TIMING_SHOWN = 3
LAST_PERIOD = "last 4 weeks (26 Oct–22 Nov 2026)"
PREVIOUS_PERIOD = "previous 8 weeks (31 Aug–25 Oct 2026)"


def family_of(measure):
    """The 11.4 family of a detector measure; an unknown measure raises InvestigationError."""
    if measure in FAMILY_OF:
        return FAMILY_OF[measure]
    for prefix, family in FAMILY_PREFIXES:
        if measure.startswith(prefix):
            return family
    raise InvestigationError(f"Measure {measure!r} has no investigation family in DESIGN.md 11.4; "
                             f"no hypotheses or recommendations can be given.")


# =============================================================================
# TIMING ONLY: first moved week (DESIGN.md 11.4, the detector's "moved the same way" test)
# =============================================================================

def first_moved_week(item):
    """The first of the last 4 weeks whose weekly value is on the problem's side of its previous
    8-week level (the detector's existing gate-3 test). None if no week moved that way."""
    direction = 1 if item["change"] > 0 else -1
    for w in det.LAST_WEEKS:
        value = item["weekly"].get(w)
        if value is not None and (value - item["previous"]) * direction > 0:
            return w
    return None


def week_text(week):
    return f"{(lm.START_DATE + pd.Timedelta(weeks=week)):%d %b %Y}"


# =============================================================================
# THE EVIDENCE PACK
# =============================================================================

def evidence_pack(problem, problems, estimates, overlaps, numbers, titles):
    """Everything the brief for one problem may say, in separate groups.
    problems: all detector problems (merged, as on Business Opportunities); estimates / overlaps:
    findings.get_estimates() / get_overlaps(); numbers / titles: overall # numbers and titles."""
    key = problem_key(problem)
    family = family_of(problem["measure"])
    hypotheses, recommendations = FAMILIES[family]
    by_key = {problem_key(p): p for p in problems}

    # Confirmed: only facts shown by the data
    confirmed = []
    where = content.concentration_text(problem)
    if where:
        confirmed.append({"type": "concentration", "text": where})
    same_measure = [k for k in by_key if k != key and k[0] == key[0]]
    for k in sorted(same_measure, key=lambda k: numbers[k]):
        confirmed.append({"type": "segment problem", "key": k,
                          "text": f"#{numbers[k]} {titles[k]} is also a problem ({content.before_after(by_key[k])})"})
    # Amendment MR-10: an overlap whose two estimates use different units is worded precisely, with the counted
    # number of shared cases (findings.get_overlap_counts, read only when such a pair exists); others are unchanged.
    different = {k for k in overlaps.get(key, []) if content.units_differ(key, k, estimates)}
    counts = get_overlap_counts() if different else {}
    precise = {k for k in different if (key, k) in counts}
    for k in sorted(overlaps.get(key, []), key=lambda k: numbers[k]):
        if k in precise:
            confirmed.append({"type": "shared cases", "key": k,
                              "text": f"Shares {counts[(key, k)]:,} underlying {record_noun(key[0])} with #{numbers[k]} {titles[k]}"})
        else:
            confirmed.append({"type": "shared cases", "key": k, "text": f"Shares cases with #{numbers[k]} {titles[k]}"})
    confirmed_keys = {c["key"] for c in confirmed if "key" in c}

    # Timing only: same first moved week; not already a confirmed link
    week = first_moved_week(problem)
    same_week = sorted((k for k, p in by_key.items()
                        if k != key and k not in confirmed_keys and week is not None and first_moved_week(p) == week),
                       key=lambda k: numbers[k])
    timing = {"label": TIMING_LABEL, "week": week, "week_text": week_text(week) if week is not None else None,
              "shown": [{"key": k, "text": f"#{numbers[k]} {titles[k]}"} for k in same_week[:TIMING_SHOWN]],
              "more": max(0, len(same_week) - TIMING_SHOWN),
              "more_text": f"{max(0, len(same_week) - TIMING_SHOWN)}",     # the same count, as written in the brief
              "not_proof": TIMING_NOT_PROOF,
              # DESIGN.md 11.4: only when others share the week AND it is the window's first week
              "note": FIRST_WEEK_NOTE if same_week and week == det.LAST_WEEKS[0] else None}

    estimate = estimates[key]
    first, last, day1, day_last = rl.window(rl.DATA_END)    # the window if implemented right after the data end
    figures = {
        "number": f"#{numbers[key]}", "title": titles[key], "area": problem["area"], "priority": problem["priority"],
        "before_after": content.before_after(problem), "change": content.fmt_change(problem),
        "previous": content.fmt(problem, problem["previous"]), "last": content.fmt(problem, problem["last"]),
        "cases": content.cases_text(problem), "weeks_moved": f"{problem['weeks_moved']} of 4",
        "p_value": f"{problem['p_value']:.1e}", "strength": content.strength(problem["p_value"]),
        "last_period": LAST_PERIOD, "previous_period": PREVIOUS_PERIOD,
        "estimate": content.estimate_full(estimate), "estimate_short": content.estimate_short(estimate),
        "target": content.fmt(problem, problem["previous"]),
        "data_end": f"{rl.DATA_END:%d %b %Y}", "example_window": f"{day1:%d %b %Y} – {day_last:%d %b %Y}",
    }
    return {
        "key": key, "family": family, "kind": problem["kind"], "figures": figures,
        "evidence": [{"name": name, "text": text} for name, text in content.checklist(problem)],
        "confirmed": confirmed, "timing": timing,
        "hypotheses": list(hypotheses), "recommendations": list(recommendations),
        "impact": {"estimate": estimate, "text": content.estimate_full(estimate),
                   "overlaps": [dict({"key": k, "text": f"#{numbers[k]} {titles[k]}"},
                                     **({"note": content.different_unit_sentence(counts[(key, k)], key[0])}
                                        if k in precise else {}))
                                for k in sorted(overlaps.get(key, []), key=lambda k: numbers[k])]},
        "success": {"target": figures["target"], "window_rule": "the 4 complete weeks after the implementation week",
                    "status": f"{rl.NOT_YET}: the data ends on {figures['data_end']}",
                    "disclaimer": rl.DISCLAIMER},
    }


# =============================================================================
# SAFEGUARDS: numbers and cause words
# =============================================================================

NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?(?:e[-+]?\d+)?")
STEP_NUMBERS = {"1", "2", "3", "4", "5", "6"}             # the six step headings


def _texts(value):
    """Every piece of text inside the pack (all nested values)."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from _texts(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _texts(v)


def numbers_in(text):
    return [n.rstrip(",") for n in NUMBER.findall(text)]


def allowed_numbers(pack):
    """The numbers a brief may contain: those written as text in the pack, plus the step numbers 1-6.
    (Raw values such as the unrounded estimate are not text, so they are not allowed as written.)"""
    allowed = set(STEP_NUMBERS)
    for text in _texts(pack):
        allowed.update(numbers_in(text))
    return allowed


def unsupported_numbers(text, pack):
    """Numbers in a brief that do not appear in its evidence pack (an empty list means it passes)."""
    allowed = allowed_numbers(pack)
    return sorted({n for n in numbers_in(text) if n not in allowed})


def cause_words(text):
    """Cause wording found in a brief; the fixed 11.3 disclaimer is the only exception."""
    lowered = text.replace(rl.DISCLAIMER, " ").lower()
    return [w for w in CAUSE_WORDS if re.search(rf"\b{re.escape(w)}\b", lowered)]
