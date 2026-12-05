"""
OpsTrace AI - shared change-detector results (Step 9c) and their estimates (Step 10b)

Runs the change detector (detector.py, unchanged) once and keeps the result in Streamlit's cache,
so every page that needs findings (Business Opportunities, Business Overview) reads the same
result without running the detector again. The detector always compares the last 4 weeks with
the previous 8 weeks, so the result does not depend on any page's reporting-period setting.

Step 10b adds, also calculated once and kept:
  - the impact estimates for every problem (impact.py, unchanged; rules in DESIGN.md 11.2);
  - the funnel rates the what-if needs (impact.funnel_rates);
  - which problems overlap (DESIGN.md 9.3.2): two problems overlap only when at least one of
    their underlying cases in the last 4 weeks is the same record. This is a record lookup using
    the detector's own record definitions (detector.catalogue); it calculates no business figure.
Step 10c adds get_measures(): the detector's measure list, built once, for realised.py.

All data is synthetic.
"""

import streamlit as st

import acquisition_metrics as am
import analysis
import detector as det
import impact as im
import lending_metrics as lm


@st.cache_data(show_spinner=False)
def get_inputs():
    """The lending tables (with campaign names) and the QA evaluations the detector reads."""
    d = lm.load_data()
    d["campaigns"] = am.load_campaigns()
    return d, analysis.load_data()


@st.cache_data(show_spinner="Running the change detector (first visit only)...")
def get_results():
    """detector.run() on the fixed windows; calculated once, then reused by every page."""
    d, qa = get_inputs()
    return det.run(d, qa)


# ---- Step 10b: estimates and overlaps --------------------------------------------------------

def problem_key(item):
    """One problem's identity: its measure and its slice (None for the whole business)."""
    segment = item.get("segment")
    return item["measure"], (tuple(segment) if segment else None)


@st.cache_data(show_spinner=False)
def get_funnel():
    """impact.funnel_rates(): every funnel rate with its numerator and denominator, and the
    cohort's average funded loan (used by the estimates and by the what-if)."""
    d, _ = get_inputs()
    return im.funnel_rates(d)


@st.cache_data(show_spinner="Calculating estimates (first visit only)...")
def get_estimates():
    """{problem_key: impact.estimate(problem)} - the full opportunity for every detector problem.
    impact.py raises an error for anything its rules do not cover (never a silent zero)."""
    funnel = get_funnel()
    return {problem_key(p): im.estimate(p, funnel) for p in get_results()["problems"]}


# Measures built from the same records (DESIGN.md 9.3.2, rule b). Any other measure is compared
# only with itself (rule a: slices of the same measure).
def record_source(measure):
    if measure == "acq_start_to_complete" or measure.startswith("acq_stopped_step_"):
        return "applications started"
    if measure == "fund_success" or measure.startswith(im.FUNDING_REASON_PREFIX):
        return "finished new loans"
    if measure in ("uw_review_turnaround", "uw_time_to_decision"):   # Amendment MR-2a
        return "submitted applications (review and decision time)"
    return measure


def affected_records(item, measures):
    """The record labels (row index) of one problem's underlying cases in the last 4 weeks:
    the worse-outcome cases for rates and snapshot shares, every measured case otherwise."""
    m = measures[item["measure"]]
    records = m.build()
    records = records[records["week"].isin(det.PREVIOUS_WEEKS + det.LAST_WEEKS)]   # as the detector scans
    if item.get("segment"):
        dim, label = item["segment"]
        records = records[dict(m.dims)[dim](records)[label]]
    records = records[records["week"].isin(det.LAST_WEEKS)]
    if m.kind in (det.RATE, det.SNAPSHOT):
        worse = ~records["hit"].astype(bool) if m.better == det.HIGHER else records["hit"].astype(bool)
        records = records[worse]
    return set(records.index)


@st.cache_resource(show_spinner=False)
def get_measures():
    """{measure key: detector.Measure} from detector.catalogue(), built once and kept in memory
    (cache_resource: each measure holds a recipe for building its records, which cannot be copied).
    Used by the overlap lookup and by realised.py (Step 10c)."""
    d, qa = get_inputs()
    return {m.key: m for m in det.catalogue(d, qa)}


@st.cache_data(show_spinner=False)
def get_overlaps():
    """{problem_key: [problem_keys it overlaps with]} - only pairs built from the same records
    whose affected cases share at least one record (DESIGN.md 9.3.2)."""
    measures = get_measures()
    problems = get_results()["problems"]
    cases = {problem_key(p): affected_records(p, measures) for p in problems}
    keys = [problem_key(p) for p in problems]
    overlaps = {k: [] for k in keys}
    for i, a in enumerate(keys):
        for b in keys[i + 1:]:
            if record_source(a[0]) == record_source(b[0]) and cases[a] & cases[b]:
                overlaps[a].append(b)
                overlaps[b].append(a)
    return overlaps
