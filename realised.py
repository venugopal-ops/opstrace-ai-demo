"""
OpsTrace AI - realised measurement (Step 10c)

Answers "after an action was implemented, what did the data actually do?" by the rules frozen in
docs/DESIGN.md section 11.3. Calculations only: no screen code.

  - Once per opportunity: the earliest implementation date among its Implemented actions.
  - Window: the 4 complete detector weeks (Monday-Sunday, counted from 25 May 2026) after the
    week that contains that date.
  - Not measurable yet until the data covers the whole window.
  - Same measure, slice and records as the problem (detector.catalogue), counted with the
    detector's own counting functions (read only, unchanged).
  - Result in the measure's own unit, labelled ACTUAL, always with the disclaimer.
  - A complete window with missing or too few records gives a stated measurement limitation,
    never a zero and never an "improvement".

It never changes an action's status, never uses an estimate (impact.py) and never converts a
result to loans or dollars. It never reads any ANSWER_KEY.md. All data is synthetic.
"""

import math
from datetime import date, timedelta

import pandas as pd

import actions as act
import detector as det
import lending_metrics as lm

WINDOW_WEEKS = 4
DISCLAIMER = "Observed after the action; not proof that the action caused it."
NOT_YET, MEASURED, LIMITED = "Not measurable yet", "Measured", "Measurement limitation"
MIN_CASES = det.MIN_CASES          # the detector's existing "enough cases" level (30), reused, not changed
DATA_END = lm.CUTOFF.date()        # last day of the current data (22 Nov 2026)


def week_of(day):
    """The detector week number of a date (week 0 starts Monday 25 May 2026)."""
    return (pd.Timestamp(day) - lm.START_DATE).days // 7


def week_start(week):
    return (lm.START_DATE + pd.Timedelta(weeks=week)).date()


def window(implemented_on):
    """(first week, last week, first day, last day) of the 4 complete weeks after the week
    that contains the implementation date (DESIGN.md 11.3 rule 4)."""
    first = week_of(implemented_on) + 1
    last = first + WINDOW_WEEKS - 1
    return first, last, week_start(first), week_start(last) + timedelta(days=6)


def start_date(problem_key, actions):
    """The earliest implementation date among the opportunity's Implemented actions, or None
    (rules 2 and 3). Several actions on one opportunity share this one date and one result."""
    days = [date.fromisoformat(a["implemented"]) for a in actions
            if a["status"] == act.IMPLEMENTED and act.opportunity_key(a) == problem_key]
    return min(days) if days else None


def _direction(change, better):
    if change == 0:
        return "no change"
    return "better direction" if change * better > 0 else "worse direction"


def measure(problem, implemented_on, measures, data_end=DATA_END):
    """The realised result for one opportunity (a detector problem) from one start date.
    measures: {measure key: detector.Measure} (detector.catalogue). data_end: the last day of
    the data (passed in by the checks, which use made-up records)."""
    first, last, day1, day_last = window(implemented_on)
    base = {"start": implemented_on, "window": (day1, day_last), "weeks": (first, last),
            "baseline": problem["last"], "previous": problem["previous"], "kind": problem["kind"],
            "better": problem["better"], "disclaimer": DISCLAIMER, "after": None, "change": None,
            "cases": None, "direction": None, "limitation": None}
    if day_last > data_end:
        return dict(base, status=NOT_YET,
                    message=f"{NOT_YET}: needs data through {day_last:%d %b %Y}.")

    m = measures[problem["measure"]]
    weeks = list(range(first, last + 1))
    records = m.build()
    records = records[records["week"].isin(weeks)]
    if problem.get("segment"):
        dim, label = problem["segment"]
        masks = dict(m.dims)[dim](records)
        records = records[masks[label]] if label in masks else records.iloc[0:0]

    weekly = det._weekly(records, m.kind, weeks)
    empty = [w for w in weeks if weekly[w][1] == 0]
    if m.kind == det.SNAPSHOT:
        cases = min(weekly[w][1] for w in weeks)                  # loans in the smallest weekly snapshot
    else:
        cases = len(records)
    if empty or cases < MIN_CASES:
        if empty:
            why = f"no records in the week of {', '.join(f'{week_start(w):%d %b %Y}' for w in empty)}"
        elif m.kind == det.SNAPSHOT:
            why = f"a weekly snapshot has only {cases} loans (at least {MIN_CASES} are needed in every snapshot)"
        else:
            why = f"only {cases} cases in the window (at least {MIN_CASES} are needed)"
        return dict(base, status=LIMITED, cases=cases, limitation=why,
                    message=f"{LIMITED}: {why}. No result is shown; this is not an improvement.")

    after = det._window_value(records, m.kind, weeks, weekly)
    if after is None or (isinstance(after, float) and math.isnan(after)):
        return dict(base, status=LIMITED, cases=cases, limitation="the window value could not be calculated",
                    message=f"{LIMITED}: the window value could not be calculated. No result is shown.")
    change = after - problem["last"]
    return dict(base, status=MEASURED, after=after, change=change, cases=cases,
                direction=_direction(change, problem["better"]), message=MEASURED)


def measure_all(problems, actions, measures, data_end=DATA_END, key=None):
    """{problem key: realised result} for every opportunity with at least one Implemented action.
    key: the function giving a problem's key (findings.problem_key)."""
    out = {}
    for p in problems:
        k = key(p)
        start = start_date(k, actions)
        if start is not None:
            out[k] = measure(p, start, measures, data_end)
    return out
