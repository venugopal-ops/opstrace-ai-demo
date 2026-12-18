"""
OpsTrace AI - change detector (Step 9a)

Finds changes in the data that are big enough, have enough cases, are sustained rather than a
one-week spike, and are unlikely to be chance. Calculations only: no screen code, no wording
beyond plain labels. The rules are frozen in docs/DESIGN.md section 11.1 (written down before
the first run) and are not tuned to produce particular findings.

It reads the synthetic files through lending_metrics.load_data() and analysis.load_data() and
never reads any ANSWER_KEY.md. It reports WHAT changed and WHERE it is concentrated; it never
says why a change happened and never recommends a solution.

Windows: always the last 4 weeks vs the previous 8 weeks (weeks 22-25 vs 14-21, counted from
Monday 25 May 2026), whatever period a page is set to.

Measure types (each has its own statistical test; see DESIGN.md 11.1):
  RATE      share of cases with an outcome       two-proportion z-test (pooled)
  AVERAGE   a measured amount per case           Welch's t-test on the individual values
  COUNT     events with no denominator           exact conditional binomial test (two Poisson rates)
  SNAPSHOT  share on weekly portfolio snapshots  Welch's t-test on the weekly shares (4 vs 8)

All data is synthetic.
"""

import math

import pandas as pd

import analysis as a
import lending_metrics as lm

# =============================================================================
# FROZEN RULES (docs/DESIGN.md section 11.1) - do not change without approval
# =============================================================================

PREVIOUS_WEEKS = list(range(14, 22))     # 31 Aug - 25 Oct 2026
LAST_WEEKS = list(range(22, 26))         # 26 Oct - 22 Nov 2026
MIN_RELATIVE = 0.20                      # gate 1: at least a 20% relative change ...
MIN_POINTS = 0.02                        # ... and, for rates, at least 2 percentage points
MIN_CASES = 30                           # gate 2: cases in each window (snapshots: loans in every snapshot)
MIN_EVENTS = 5                           # gate 2, Amendment 1 (approved after the first run): rates need at
#                                          least 5 cases of the rarer outcome in each window; snapshot rates
#                                          at least 5 such loans per snapshot on average
MIN_WEEKS_MOVED = 3                      # gate 3: at least 3 of the 4 last weeks moved the same way ...
#                                          ... and the change survives removing the most extreme week
P_MAX = 0.01                             # gate 4: p-value below 0.01 (two-sided)
CONCENTRATION_SHARE = 0.50               # a segment holding >= 50% of the extra cases is "mainly there"
HIGH_RELATIVE, MEDIUM_RELATIVE, STRONG_P = 0.50, 0.30, 0.001   # priority bands

RATE, AVERAGE, COUNT, SNAPSHOT = "rate", "average", "count", "snapshot rate"
PROBLEM, IMPROVEMENT, INCONCLUSIVE = "problem", "improvement", "inconclusive"
HIGHER, LOWER = 1, -1                    # which direction is better


# =============================================================================
# STATISTICAL TESTS (plain Python; checked against reference values in dev/check_detector.py)
# =============================================================================

def normal_two_sided(z):
    """Two-sided p-value of a standard normal statistic."""
    return math.erfc(abs(z) / math.sqrt(2))


def _beta_cf(a_, b, x):
    """Continued fraction for the regularized incomplete beta function (Lentz's method)."""
    tiny, qab, qap, qam = 1e-300, a_ + b, a_ + 1.0, a_ - 1.0
    c, d = 1.0, 1.0 - qab * x / qap
    d = 1.0 / (d if abs(d) > tiny else tiny)
    h = d
    for m in range(1, 400):
        m2 = 2 * m
        aa = m * (b - m) * x / ((qam + m2) * (a_ + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        h *= d * c
        aa = -(a_ + m) * (qab + m) * x / ((a_ + m2) * (qap + m2))
        d = 1.0 + aa * d
        d = 1.0 / (d if abs(d) > tiny else tiny)
        c = 1.0 + aa / c
        c = c if abs(c) > tiny else tiny
        delta = d * c
        h *= delta
        if abs(delta - 1.0) < 1e-12:
            break
    return h


def beta_incomplete(a_, b, x):
    """Regularized incomplete beta function I_x(a, b)."""
    if x <= 0:
        return 0.0
    if x >= 1:
        return 1.0
    front = math.exp(math.lgamma(a_ + b) - math.lgamma(a_) - math.lgamma(b) + a_ * math.log(x) + b * math.log(1 - x))
    if x < (a_ + 1) / (a_ + b + 2):
        return front * _beta_cf(a_, b, x) / a_
    return 1.0 - front * _beta_cf(b, a_, 1 - x) / b


def t_two_sided(t, df):
    """Two-sided p-value of a Student t statistic with df degrees of freedom."""
    return beta_incomplete(df / 2.0, 0.5, df / (df + t * t))


def binomial_two_sided(k, n, p):
    """Exact two-sided binomial test: the total probability of outcomes no more likely than k."""
    if n == 0:
        return 1.0
    logs = [math.lgamma(n + 1) - math.lgamma(i + 1) - math.lgamma(n - i + 1)
            + (i * math.log(p) if i else 0.0) + ((n - i) * math.log(1 - p) if n - i else 0.0) for i in range(n + 1)]
    observed = logs[k]
    return min(1.0, sum(math.exp(v) for v in logs if v <= observed + 1e-7))


def two_proportion_test(hits_1, n_1, hits_2, n_2):
    """RATE: pooled two-proportion z-test."""
    if not n_1 or not n_2:
        return 1.0
    pooled = (hits_1 + hits_2) / (n_1 + n_2)
    se = math.sqrt(pooled * (1 - pooled) * (1 / n_1 + 1 / n_2))
    if se == 0:
        return 1.0
    return normal_two_sided((hits_2 / n_2 - hits_1 / n_1) / se)


def welch_test(values_1, values_2):
    """AVERAGE and SNAPSHOT: Welch's t-test (unequal variances)."""
    n_1, n_2 = len(values_1), len(values_2)
    if n_1 < 2 or n_2 < 2:
        return 1.0
    m_1, m_2 = sum(values_1) / n_1, sum(values_2) / n_2
    v_1 = sum((v - m_1) ** 2 for v in values_1) / (n_1 - 1)
    v_2 = sum((v - m_2) ** 2 for v in values_2) / (n_2 - 1)
    se2 = v_1 / n_1 + v_2 / n_2
    if se2 == 0:
        return 1.0 if m_1 == m_2 else 0.0
    df = se2 ** 2 / ((v_1 / n_1) ** 2 / (n_1 - 1) + (v_2 / n_2) ** 2 / (n_2 - 1))
    return t_two_sided((m_2 - m_1) / math.sqrt(se2), df)


def poisson_rate_test(count_1, exposure_1, count_2, exposure_2):
    """COUNT: exact conditional test - given the total, is the share in window 2 = its share of time?"""
    return binomial_two_sided(count_2, count_1 + count_2, exposure_2 / (exposure_1 + exposure_2))


# =============================================================================
# EVALUATING ONE SET OF RECORDS
# =============================================================================
# Records: one row per case (RATE: column "hit"; AVERAGE: column "value"; COUNT: one row per
# event; SNAPSHOT: one row per loan-snapshot with column "hit") and a column "week".

def _weekly(records, kind, weeks):
    """Per-week (value, cases) for the given weeks."""
    out = {}
    for w in weeks:
        r = records[records["week"] == w]
        if kind in (RATE, SNAPSHOT):
            out[w] = (float(r["hit"].mean()) if len(r) else None, len(r))
        elif kind == AVERAGE:
            out[w] = (float(r["value"].mean()) if len(r) else None, len(r))
        else:
            out[w] = (float(len(r)), len(r))
    return out


def _window_value(records, kind, weeks, weekly):
    """The value for a set of weeks: pooled for RATE / AVERAGE, per week for COUNT,
    mean of weekly shares for SNAPSHOT."""
    r = records[records["week"].isin(weeks)]
    if kind == RATE:
        return float(r["hit"].mean()) if len(r) else float("nan")
    if kind == AVERAGE:
        return float(r["value"].mean()) if len(r) else float("nan")
    if kind == COUNT:
        return len(r) / len(weeks)
    shares = [weekly[w][0] for w in weeks if weekly[w][0] is not None]
    return sum(shares) / len(shares) if shares else float("nan")


def _relative(kind, previous, change):
    """Size of a change relative to the previous value; for rates, on the rarer outcome."""
    if kind in (RATE, SNAPSHOT):
        base = min(previous, 1 - previous)
    else:
        base = abs(previous)
    if base == 0:
        return math.inf if change else 0.0
    return abs(change) / base


EPSILON = 1e-9     # "at least" includes values equal to the threshold up to floating-point rounding


def _big_enough(kind, previous, last):
    change = last - previous
    if change == 0 or math.isnan(change):
        return False
    if _relative(kind, previous, change) < MIN_RELATIVE - EPSILON:
        return False
    return kind not in (RATE, SNAPSHOT) or abs(change) >= MIN_POINTS - EPSILON


def evaluate(records, kind, better):
    """Apply the four gates to one set of records. Returns a dict with the evidence and the status
    (PROBLEM, IMPROVEMENT, INCONCLUSIVE) or None when the change is too small to list."""
    weeks_all = PREVIOUS_WEEKS + LAST_WEEKS
    records = records[records["week"].isin(weeks_all)]
    weekly = _weekly(records, kind, weeks_all)
    previous = _window_value(records, kind, PREVIOUS_WEEKS, weekly)
    last = _window_value(records, kind, LAST_WEEKS, weekly)
    prev_r, last_r = records[records["week"].isin(PREVIOUS_WEEKS)], records[records["week"].isin(LAST_WEEKS)]
    if kind == SNAPSHOT:
        loans = [weekly[w][1] for w in weeks_all]
        cases = (min(loans[:8]) if loans else 0, min(loans[8:]) if loans else 0)
    else:
        cases = (len(prev_r), len(last_r))
    # Events of the rarer outcome in each window (Amendment 1): rates count them; snapshot rates
    # average them per weekly snapshot.
    if kind == RATE:
        events = tuple(min(int(r["hit"].sum()), len(r) - int(r["hit"].sum())) for r in (prev_r, last_r))
    elif kind == SNAPSHOT:
        def per_snapshot(weeks):
            counts = [min(weekly[w][0] * weekly[w][1], weekly[w][1] - weekly[w][0] * weekly[w][1])
                      for w in weeks if weekly[w][1]]
            return sum(counts) / len(weeks)
        events = (per_snapshot(PREVIOUS_WEEKS), per_snapshot(LAST_WEEKS))
    else:
        events = None
    change = last - previous
    result = {"kind": kind, "better": better, "previous": previous, "last": last, "change": change,
              "relative": _relative(kind, previous, change) if not math.isnan(change) else float("nan"),
              "cases": cases, "events": events, "weekly": {w: weekly[w][0] for w in weeks_all},
              "weekly_cases": {w: weekly[w][1] for w in weeks_all}, "status": None, "reason": None,
              "p_value": None, "weeks_moved": None, "without_extreme": None, "extreme_week": None}

    # Gate 1: big enough
    if not _big_enough(kind, previous, last):
        return result
    direction = 1 if change > 0 else -1

    # Gate 3 inputs: weeks that moved the same way; the change without the most extreme week
    moved = [w for w in LAST_WEEKS if weekly[w][0] is not None and (weekly[w][0] - previous) * direction > 0]
    candidates = [w for w in LAST_WEEKS if weekly[w][0] is not None]
    extreme = max(candidates, key=lambda w: weekly[w][0] * direction) if candidates else None
    remaining = [w for w in LAST_WEEKS if w != extreme]
    without = _window_value(records, kind, remaining, weekly)
    result.update(weeks_moved=len(moved), without_extreme=without, extreme_week=extreme)

    # Gate 4 input: the test for this kind of measure
    if kind == RATE:
        p = two_proportion_test(int(prev_r["hit"].sum()), len(prev_r), int(last_r["hit"].sum()), len(last_r))
    elif kind == AVERAGE:
        p = welch_test(list(prev_r["value"]), list(last_r["value"]))
    elif kind == COUNT:
        p = poisson_rate_test(len(prev_r), len(PREVIOUS_WEEKS), len(last_r), len(LAST_WEEKS))
    else:
        p = welch_test([weekly[w][0] for w in PREVIOUS_WEEKS if weekly[w][0] is not None],
                       [weekly[w][0] for w in LAST_WEEKS if weekly[w][0] is not None])
    result["p_value"] = p

    # Gates 2-4 in order; the first failure is the reason
    if min(cases) < MIN_CASES:
        result.update(status=INCONCLUSIVE, reason="too few cases")
    elif events is not None and min(events) < MIN_EVENTS - EPSILON:
        result.update(status=INCONCLUSIVE, reason="too few events")
    elif not ((without - previous) * direction > 0 and _big_enough(kind, previous, without)):
        result.update(status=INCONCLUSIVE, reason="one-week spike")
    elif len(moved) < MIN_WEEKS_MOVED:
        result.update(status=INCONCLUSIVE, reason="not sustained")
    elif p >= P_MAX:
        result.update(status=INCONCLUSIVE, reason="could be chance")
    else:
        result["status"] = PROBLEM if direction * better < 0 else IMPROVEMENT

    # Extra cases a week (ranking) and priority
    if kind == RATE:
        result["extra_per_week"] = abs(change) * cases[1] / len(LAST_WEEKS)
    elif kind == COUNT:
        result["extra_per_week"] = abs(change)
    elif kind == AVERAGE:
        result["extra_per_week"] = cases[1] / len(LAST_WEEKS)
    else:
        last_loans = [weekly[w][1] for w in LAST_WEEKS]
        result["extra_per_week"] = abs(change) * sum(last_loans) / len(last_loans)
    rel = result["relative"]
    all_weeks = len(moved) == len(LAST_WEEKS)
    if rel >= HIGH_RELATIVE and all_weeks and p < STRONG_P:
        result["priority"] = "High"
    elif rel >= MEDIUM_RELATIVE or (all_weeks and p < STRONG_P):
        result["priority"] = "Medium"
    else:
        result["priority"] = "Low"
    return result


def _extra(result):
    """Signed extra cases in the last window, for the concentration share."""
    if result["kind"] == RATE or result["kind"] == AVERAGE:
        return result["change"] * result["cases"][1]
    if result["kind"] == COUNT:
        return result["change"]
    last_loans = [result["weekly_cases"][w] for w in LAST_WEEKS]            # SNAPSHOT: average loans per snapshot
    return result["change"] * sum(last_loans) / len(last_loans)


# =============================================================================
# MEASURE CATALOGUE (the measures already on the pages, same definitions)
# =============================================================================

def _column_segments(column):
    """Segment function: one segment per value of a column."""
    def segments(records):
        return {str(v): records[column] == v for v in sorted(records[column].dropna().unique())}
    return segments


def _verification_segments(records):
    needed = records["Verification Needed"]
    seg = {f"{c} check": needed.fillna("").str.split("; ").apply(lambda parts, c=c: c in parts)
           for c in ("Income", "Bank", "Identity")}
    seg["No verification needed"] = needed.isna()
    seg["Not assessed"] = needed == "Not assessed"
    return seg


class Measure:
    """One scanned measure: its records (built from the data) and its segment dimensions."""

    def __init__(self, key, area, page, name, kind, better, build, dims):
        self.key, self.area, self.page, self.name = key, area, page, name
        self.kind, self.better, self.build, self.dims = kind, better, build, dims


def _week(dates):
    return lm.week_index(dates)


def catalogue(d, qa):
    """All measures scanned in Step 9a (docs/DESIGN.md 11.1)."""
    names = dict(zip(d["campaigns"]["Campaign_ID"], d["campaigns"]["Campaign Name"])) if "campaigns" in d else {}
    no_campaign = "No campaign (direct / organic)"
    measures = []

    # ---- Acquisition (dims: device, traffic source, campaign) ----
    s = d["web_sessions"].assign(week=lambda t: _week(t["Visit Date"]))
    s["Campaign"] = s["Campaign_ID"].map(names).fillna(no_campaign)
    apps = d["applications"].assign(week=lambda t: _week(t["Start Date"]))
    apps["Campaign"] = apps["Campaign_ID"].map(names).fillna(no_campaign)
    acq_dims = [("Device", _column_segments("Device")), ("Traffic source", _column_segments("Traffic Source")),
                ("Campaign", _column_segments("Campaign"))]
    measures.append(Measure("acq_visit_to_start", "Acquisition", "acquisition", "Visit → start", RATE, HIGHER,
                            lambda: s.assign(hit=s["Application Started"] == "Yes"), acq_dims))
    measures.append(Measure("acq_start_to_complete", "Acquisition", "acquisition", "Start → complete", RATE, HIGHER,
                            lambda: apps.assign(hit=apps["Submitted"] == "Yes"), acq_dims))
    for step in ["1 Loan amount", "2 Personal details", "3 Employment & income", "4 Bank & income verification",
                 "5 Review & submit"]:
        number, label = step.split(" ", 1)
        measures.append(Measure(f"acq_stopped_step_{number}", "Acquisition", "acquisition",
                                f"Stopped at step {number} ({label})", RATE, LOWER,
                                lambda step=step: apps.assign(hit=(apps["Submitted"] == "No")
                                                              & (apps["Last Step Reached"] == step)), acq_dims))

    # ---- Underwriting (dims: traffic source, device, verification type) ----
    sub = d["applications"][d["applications"]["Submitted"] == "Yes"]
    uw_dims = [("Traffic source", _column_segments("Traffic Source")), ("Device", _column_segments("Device")),
               ("Verification type", _verification_segments)]
    decided = sub[sub["Application Status"].isin(["Approved", "Declined"])].assign(
        week=lambda t: _week(t["Decision Date"]))
    measures.append(Measure("uw_approval_rate", "Underwriting", "underwriting", "Approval rate (of decisions)", RATE,
                            HIGHER, lambda: decided.assign(hit=decided["Application Status"] == "Approved"), uw_dims))
    reviews = sub[(sub["Manual Review"] == "Yes") & sub["Review End Date"].notna()].assign(
        week=lambda t: _week(t["Review End Date"]))
    measures.append(Measure("uw_review_turnaround", "Underwriting", "underwriting", "Review turnaround (days)", AVERAGE,
                            LOWER, lambda: reviews.assign(value=reviews["Review Turnaround Days"]), uw_dims))
    measures.append(Measure("uw_time_to_decision", "Underwriting", "underwriting", "Time to decision (days)", AVERAGE,
                            LOWER, lambda: decided.assign(value=(decided["Decision Date"]
                                                                 - decided["Submit Date"]).dt.days), uw_dims))

    # ---- Funding (dims: payment method, loan purpose) ----
    loans = d["loans"][d["loans"]["Loan Source"] == lm.NEW_LOAN]
    finished = loans[loans["Funding Status"].isin(["Funded", "Failed", "Cancelled"])].assign(
        week=lambda t: _week(t["Outcome Date"]))
    fund_dims = [("Payment method", _column_segments("Disbursement Method")),
                 ("Loan purpose", _column_segments("Loan Purpose"))]
    measures.append(Measure("fund_success", "Funding", "funding", "Funding success", RATE, HIGHER,
                            lambda: finished.assign(hit=finished["Funding Status"] == "Funded"), fund_dims))
    for reason in sorted(finished["Failure / Cancellation Reason"].dropna().unique()):
        measures.append(Measure(f"fund_reason_{reason.lower().replace(' ', '_')}", "Funding", "funding",
                                f"Failed or cancelled: {reason}", RATE, LOWER,
                                lambda reason=reason: finished.assign(
                                    hit=finished["Failure / Cancellation Reason"] == reason), fund_dims))
    funded = finished[finished["Funding Status"] == "Funded"]
    measures.append(Measure("fund_days_to_fund", "Funding", "funding", "Days to fund", AVERAGE, LOWER,
                            lambda: funded.assign(value=funded["Days Approval to Funding"]), fund_dims))

    # ---- Customer servicing (dims: channel, team, contact reason) ----
    ix = d["interactions"].assign(week=lambda t: _week(t["Interaction Date"]))
    category = d["complaints"].set_index("Interaction_ID")["Category"]
    ix["Complaint Category"] = ix["Interaction_ID"].map(category)
    svc_dims = [("Channel", _column_segments("Channel")), ("Team", _column_segments("Team")),
                ("Contact reason", _column_segments("Contact Reason"))]
    fcr = ix[ix["Team"].isin(["Customer Servicing", "Application Support"])]
    measures.append(Measure("svc_resolved_first_time", "Customer servicing", "servicing",
                            "Resolved first time (servicing teams)", RATE, HIGHER,
                            lambda: fcr.assign(hit=fcr["Resolution Status"] == "Resolved first contact"), svc_dims))
    tracked = ix[ix["Repeat Contact (7 days)"].notna()]
    measures.append(Measure("svc_repeat_contacts", "Customer servicing", "servicing", "Repeat contacts (of tracked)",
                            RATE, LOWER, lambda: tracked.assign(hit=tracked["Repeat Contact (7 days)"] == "Yes"),
                            svc_dims))
    measures.append(Measure("svc_resolution_hours", "Customer servicing", "servicing", "Resolution time (hours)",
                            AVERAGE, LOWER, lambda: ix.assign(value=ix["Resolution Time (hours)"]), svc_dims))
    measures.append(Measure("svc_complaints_per_contact", "Customer servicing", "servicing", "Complaints per contact",
                            RATE, LOWER, lambda: ix.assign(hit=ix["Complaint Raised"] == "Yes"), svc_dims))
    for cat in sorted(d["complaints"]["Category"].unique()):
        measures.append(Measure(f"svc_complaints_{cat.lower().replace(' ', '_')}", "Customer servicing", "servicing",
                                f"Complaints per contact: {cat}", RATE, LOWER,
                                lambda cat=cat: ix.assign(hit=ix["Complaint Category"] == cat), svc_dims))

    # ---- Collections (dims: delinquency bucket, attempt type) ----
    ca = d["collections_activity"].assign(week=lambda t: _week(t["Attempt Date"]))
    col_dims = [("Delinquency bucket", _column_segments("Delinquency Bucket")),
                ("Attempt type", _column_segments("Attempt Type"))]
    measures.append(Measure("col_reached", "Collections", "collections", "Customers reached", RATE, HIGHER,
                            lambda: ca.assign(hit=ca["Reached Customer"] == "Yes"), col_dims))
    reached = ca[ca["Reached Customer"] == "Yes"]
    measures.append(Measure("col_promise_rate", "Collections", "collections", "Promise rate", RATE, HIGHER,
                            lambda: reached.assign(hit=reached["Outcome"] == "Promise to pay"), col_dims))
    due = ca[ca["Promise Kept"].isin(["Yes", "No"])]
    measures.append(Measure("col_promises_kept", "Collections", "collections", "Promises kept", RATE, HIGHER,
                            lambda: due.assign(hit=due["Promise Kept"] == "Yes"), col_dims))
    ev = d["account_events"].assign(week=lambda t: _week(t["Event Date"]))
    for etype in sorted(ev["Event Type"].unique()):
        measures.append(Measure(f"col_events_{etype.lower().replace(' ', '_')}", "Collections", "collections",
                                f"{etype}s per week", COUNT, LOWER,
                                lambda etype=etype: ev[ev["Event Type"] == etype],
                                [("Source", _column_segments("Source"))]))
    routed = ev[ev["Days to Route"].notna()]
    measures.append(Measure("col_days_to_route", "Collections", "collections", "Days to route to a specialist",
                            AVERAGE, LOWER, lambda: routed.assign(value=routed["Days to Route"]),
                            [("Event type", _column_segments("Event Type"))]))

    # ---- Portfolio (weekly snapshots; dims: origination campaign, origination month) ----
    st = d["account_status_weekly"]
    st = st[st["Account Status"] == "Active"].assign(week=lambda t: _week(t["Week Ending"]))
    st = st[st["week"].isin(PREVIOUS_WEEKS + LAST_WEEKS)]
    new = d["loans"][d["loans"]["Loan Source"] == lm.NEW_LOAN][["Loan_ID", "Application_ID", "Approval Date"]]
    app_campaign = d["applications"].set_index("Application_ID")["Campaign_ID"].map(names).fillna(no_campaign)
    origin = new.assign(Campaign=new["Application_ID"].map(app_campaign),
                        Month=new["Approval Date"].dt.strftime("%b %Y")).set_index("Loan_ID")
    st = st.assign(**{"Origination campaign": st["Loan_ID"].map(origin["Campaign"]).fillna("Existing portfolio"),
                      "Origination month": st["Loan_ID"].map(origin["Month"]).fillna("Existing portfolio")})
    port_dims = [("Origination campaign", _column_segments("Origination campaign")),
                 ("Origination month", _column_segments("Origination month"))]
    for days in (30, 60):
        measures.append(Measure(f"port_past_due_{days}", "Portfolio", "collections", f"{days}+ days past due", SNAPSHOT,
                                LOWER, lambda days=days: st.assign(hit=st["Days Past Due"] > days), port_dims))

    # ---- Quality (analysis.py counting rules; dims: team, channel, LOB / campaign, category / item) ----
    q = qa.assign(week=lambda t: _week(t["Review Date"]), Team=qa["Supervisor Name"])
    base = ["week", "Team", "Channel", "LOB / Campaign"]
    ctq = q.melt(id_vars=base, value_vars=[a.ctq_col(c) for c in a.CTQ_CATEGORIES], var_name="col",
                 value_name="rating").dropna(subset=["rating"])
    ctq["CTQ category"] = ctq["col"].str.replace("CTQ - ", "", regex=False)
    risk = q.melt(id_vars=base, value_vars=[a.risk_col(i) for i in a.RISK_ITEMS], var_name="col", value_name="status")
    risk = risk[risk["status"].isin(["Pass", "Fail"])]
    risk["Risk item"] = risk["col"].str.replace("Risk - ", "", regex=False)
    qa_dims = [("Team", _column_segments("Team")), ("Channel", _column_segments("Channel")),
               ("LOB / campaign", _column_segments("LOB / Campaign"))]
    measures.append(Measure("qa_ctq_poor", "Quality", "quality-insights", "CTQ poor rating rate", RATE, LOWER,
                            lambda: ctq.assign(hit=ctq["rating"] == 1),
                            qa_dims + [("CTQ category", _column_segments("CTQ category"))]))
    measures.append(Measure("qa_risk_fail", "Quality", "quality-insights", "Risk item failure rate", RATE, LOWER,
                            lambda: risk.assign(hit=risk["status"] == "Fail"),
                            qa_dims + [("Risk item", _column_segments("Risk item"))]))
    measures.append(Measure("qa_risk_exception", "Quality", "quality-insights", "Risk exception rate", RATE, LOWER,
                            lambda: q.assign(hit=q["Risk Exception Flag"] == "Yes"), qa_dims))
    return measures


# =============================================================================
# RUNNING THE DETECTOR
# =============================================================================

def scan_measure(m):
    """Evaluate one measure overall and within each segment.
    Returns (items to list, number of evaluations)."""
    records = m.build()
    records = records[records["week"].isin(PREVIOUS_WEEKS + LAST_WEEKS)]
    overall = evaluate(records, m.kind, m.better)
    segments = []
    for dim, seg_fn in m.dims:
        for label, mask in seg_fn(records).items():
            r = evaluate(records[mask], m.kind, m.better)
            segments.append((dim, label, r))

    items = []
    if overall["status"] is not None:
        item = dict(overall, measure=m.key, name=m.name, area=m.area, page=m.page, segment=None, concentration=[])
        if overall["status"] in (PROBLEM, IMPROVEMENT):
            total = _extra(overall)
            best = {}
            for dim, label, r in segments:
                if math.isnan(r["change"]) or total == 0:
                    continue
                share = _extra(r) / total
                if share >= CONCENTRATION_SHARE and r["change"] * overall["change"] > 0 \
                        and share > best.get(dim, (None, 0, None))[1]:
                    best[dim] = (label, share, r)
            item["concentration"] = sorted(([dim, label, share, r["previous"], r["last"]]
                                            for dim, (label, share, r) in best.items()), key=lambda x: -x[2])
        items.append(item)

    overall_direction = (1 if overall["change"] > 0 else -1) if overall["status"] is not None else 0
    for dim, label, r in segments:
        if r["status"] is None:
            continue
        same_way = overall_direction and (1 if r["change"] > 0 else -1) == overall_direction
        if same_way:
            continue                                 # absorbed into the whole measure's item
        if r["status"] == INCONCLUSIVE and r["reason"] == "too few cases":
            continue                                 # small segments are not listed
        items.append(dict(r, measure=m.key, name=m.name, area=m.area, page=m.page, segment=(dim, label),
                          concentration=[]))
    return items, 1 + len(segments)


def run(d=None, qa=None):
    """Scan every measure. Returns {"problems": [...], "improvements": [...], "watch": [...],
    "scanned": number of measure-segment evaluations}. Problems and improvements are ranked by
    priority band, then extra cases a week."""
    d = d if d is not None else lm.load_data()
    if "campaigns" not in d:
        d = dict(d, campaigns=pd.read_csv(lm.DATA_DIR / "campaigns.csv", encoding="utf-8-sig"))
    qa = qa if qa is not None else a.load_data()
    items, scanned = [], 0
    for m in catalogue(d, qa):
        found, n = scan_measure(m)
        scanned += n
        items.extend(found)
    order = {"High": 0, "Medium": 1, "Low": 2}
    rank = lambda i: (order.get(i.get("priority"), 3), -i.get("extra_per_week", 0))
    return {
        "problems": sorted([i for i in items if i["status"] == PROBLEM], key=rank),
        "improvements": sorted([i for i in items if i["status"] == IMPROVEMENT], key=rank),
        "watch": sorted([i for i in items if i["status"] == INCONCLUSIVE], key=lambda i: (i["area"], i["name"])),
        "scanned": scanned,
    }
