"""
OpsTrace AI - impact estimates (Step 10a)

Answers "what is this problem costing?" for each change-detector problem, following the rules
frozen in docs/DESIGN.md section 11.2 (written down before the first run). Calculations only: no
screen code. Every result carries its full working (lost cases, each funnel rate with its
numerator and denominator, average loan, period) so it can be reproduced by hand.

Estimates are ESTIMATES: never actual results, never revenue, profit or money saved, and never a
statement about causes or fixes. detector.py is unchanged; this file only reads its results and
the lending data (through lending_metrics). It never reads any ANSWER_KEY.md.

All data is synthetic.
"""

import lending_metrics as lm
import detector as det


class EstimateError(Exception):
    """Raised when a problem cannot be estimated under the frozen rules (never a silent zero)."""


LAST_WEEK_COUNT = len(det.LAST_WEEKS)            # 4: estimates are stated per 4 weeks
PERIOD = "per 4 weeks"
VOLUME_LABEL = "Estimated additional funded loan volume"
DOLLAR_AREAS = {"Acquisition", "Underwriting", "Funding"}

# Rule 3: the funnel stages each Acquisition / Underwriting / Funding RATE measure passes through.
# An empty list means the lost cases are already funded loans. A rate measure in these areas that
# is not listed here (and is not a funding failure reason) is an error.
FUNNEL_PATHS = {
    "acq_visit_to_start": ["complete", "approved", "funded"],
    "acq_start_to_complete": ["approved", "funded"],
    **{f"acq_stopped_step_{n}": [f"past_step_{n}", "approved", "funded"] for n in range(1, 6)},
    "uw_approval_rate": ["funded"],
    "fund_success": [],
}
FUNDING_REASON_PREFIX = "fund_reason_"           # "Failed or cancelled: <reason>" - already loans

# Rule 4: the unit of every AVERAGE (time) measure. A time measure not listed here is an error.
TIME_UNITS = {
    "uw_review_turnaround": "days",
    "uw_time_to_decision": "days",
    "fund_days_to_fund": "days",
    "svc_resolution_hours": "hours",
    "col_days_to_route": "days",
}

STAGE_NAMES = {
    "complete": "% complete (submitted of started)",
    "approved": "% approved (of decided)",
    "funded": "% funded (of approved, loans still in progress left out)",
    **{f"past_step_{n}": f"% past step {n} who submit" for n in range(1, 6)},
}


# =============================================================================
# FUNNEL RATES (rule 3 table): one cohort, applications started in the previous 8 weeks
# =============================================================================

def _rate(numerator, denominator, name):
    numerator, denominator = int(numerator), int(denominator)
    if denominator == 0:
        raise EstimateError(f"{name}: no eligible cases in the cohort")
    return {"name": name, "numerator": numerator, "denominator": denominator, "share": numerator / denominator}


def funnel_rates(d=None):
    """Every stage rate with its numerator and denominator, plus the cohort's average funded loan.
    Cohort: applications started in the detector's previous 8 weeks (31 Aug - 25 Oct 2026),
    whole business, outcomes as known at the data cut-off."""
    d = d if d is not None else lm.load_data()
    apps = d["applications"]
    cohort = apps[lm.week_index(apps["Start Date"]).isin(det.PREVIOUS_WEEKS)]
    submitted = cohort["Submitted"] == "Yes"
    rates = {"complete": _rate(submitted.sum(), len(cohort), STAGE_NAMES["complete"])}

    # % past step N who submit: of applications that got past step N (submitted, or stopped later)
    step = cohort["Last Step Reached"].str[0].astype(int)
    for n in range(1, 6):
        past = submitted | (step > n)
        rates[f"past_step_{n}"] = _rate((submitted & past).sum(), past.sum(), STAGE_NAMES[f"past_step_{n}"])

    # % approved: of submitted applications with a decision (pending ones left out)
    status = cohort["Application Status"]
    decided = submitted & status.isin(["Approved", "Declined"])
    rates["approved"] = _rate((decided & (status == "Approved")).sum(), decided.sum(), STAGE_NAMES["approved"])

    # % funded: of approved applications; offers never taken up count as not funded,
    # loans still in progress are left out (outcome not yet known)
    approved_ids = set(cohort.loc[submitted & (status == "Approved"), "Application_ID"])
    loans = d["loans"]
    new = loans[(loans["Loan Source"] == lm.NEW_LOAN) & loans["Application_ID"].isin(approved_ids)]
    in_progress = set(new.loc[new["Funding Status"] == "In progress", "Application_ID"])
    funded_loans = new[new["Funding Status"] == "Funded"]
    eligible = approved_ids - in_progress
    funded_ids = set(funded_loans["Application_ID"]) & eligible
    rates["funded"] = _rate(len(funded_ids), len(eligible), STAGE_NAMES["funded"])

    if funded_loans.empty:
        raise EstimateError("no funded new loans in the cohort for the average loan")
    average = {"name": "Average funded loan (cohort's funded new loans)", "value": float(funded_loans["Funded Amount"].mean()),
               "loans": int(len(funded_loans))}
    return {"rates": rates, "average_loan": average,
            "cohort": "applications started 31 Aug - 25 Oct 2026 (previous 8 weeks), outcomes known on 22 Nov 2026",
            "cohort_size": int(len(cohort))}


# =============================================================================
# LOST CASES (rule 2) and THE FUNNEL WALK (rule 3)
# =============================================================================

def lost_cases(item):
    """Lost (or extra) cases in the last 4 weeks for one detector problem, by measure kind."""
    if item.get("status") != det.PROBLEM:
        raise EstimateError(f"{item.get('name')}: only detector problems are estimated (status {item.get('status')!r})")
    kind, change = item["kind"], abs(item["change"])
    if kind in (det.RATE, det.AVERAGE):
        return change * item["cases"][1]                 # the measure's own count in the last 4 weeks
    if kind == det.COUNT:
        return change * LAST_WEEK_COUNT                  # events per week x 4
    if kind == det.SNAPSHOT:
        loans = [item["weekly_cases"][w] for w in det.LAST_WEEKS]
        return change * sum(loans) / len(loans)          # a level at any one time, never x 4
    raise EstimateError(f"{item.get('name')}: no estimate rule for measure kind {kind!r}")


def chain(cases, stage_shares, average_loan):
    """The funnel walk: cases x each stage rate once, then x the average loan.
    Returns (loans, loan volume). No rounding here (rule 7: round only for display)."""
    loans = cases
    for share in stage_shares:
        loans *= share
    return loans, loans * average_loan


def funnel_path(item):
    """The rule-3 stages for an Acquisition / Underwriting / Funding rate measure."""
    key = item["measure"]
    if key in FUNNEL_PATHS:
        return FUNNEL_PATHS[key]
    if key.startswith(FUNDING_REASON_PREFIX):
        return []
    raise EstimateError(f"{item.get('name')}: no funnel path for measure {key!r}")


def estimate(item, funnel, share=1.0):
    """The estimate for one problem. share = the part of the gap closed (1.0 = full opportunity);
    it multiplies the lost cases once, before any funnel stage (rule 6)."""
    if not 0 <= share <= 1:
        raise EstimateError(f"what-if share must be between 0 and 1, got {share}")
    full = lost_cases(item)
    cases = full * share
    base = {"name": item["name"], "area": item["area"], "measure": item["measure"], "segment": item.get("segment"),
            "kind": item["kind"], "share": share, "lost_cases_full": full, "lost_cases": cases, "period": PERIOD}

    if item["area"] in DOLLAR_AREAS and item["kind"] == det.RATE:
        stages = [funnel["rates"][s] for s in funnel_path(item)]
        loans, volume = chain(cases, [s["share"] for s in stages], funnel["average_loan"]["value"])
        return dict(base, type="volume", label=VOLUME_LABEL, stages=stages, average_loan=funnel["average_loan"],
                    cohort=funnel["cohort"], loans=loans, value=volume, unit="$")

    if item["kind"] == det.AVERAGE:
        unit = TIME_UNITS.get(item["measure"])
        if unit is None:
            raise EstimateError(f"{item.get('name')}: no time unit for measure {item['measure']!r}")
        return dict(base, type="time", label="Estimated cumulative additional waiting time per 4 weeks",
                    value=cases, unit=f"case-{unit}", per_case=abs(item["change"]) * share,
                    note="waiting added up across cases, not calendar delay")
    if item["kind"] == det.RATE:
        return dict(base, type="cases", label="Estimated additional cases with the worse outcome per 4 weeks",
                    value=cases, unit="cases")
    if item["kind"] == det.COUNT:
        return dict(base, type="events", label="Estimated additional events per 4 weeks", value=cases, unit="events")
    # SNAPSHOT (lost_cases has already rejected any other kind)
    return dict(base, type="level", label="Estimated additional loans past due at any one time",
                value=cases, unit="loans", period="at any one time")


def estimate_all(problems, d=None, share=1.0):
    """Estimates for a list of detector problems (in the same order). Raises on any problem
    that cannot be estimated, so nothing is silently skipped."""
    funnel = funnel_rates(d)
    return [estimate(p, funnel, share) for p in problems], funnel
