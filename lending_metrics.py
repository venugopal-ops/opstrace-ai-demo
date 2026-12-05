"""
OpsTrace AI - lending calculations (Step 4, reporting periods added in Step 4b)

This file contains ONLY calculations - no screen or chart code. Pages ask this
file for numbers and pass them to the display components in ui.py. Keeping the
two apart means every figure is calculated once, in one place, and can be
checked on its own (dev/check_lending_metrics.py).

It reads the synthetic lending files in data/lending/. It never reads any
ANSWER_KEY.md. Quality figures use analysis.py's own counting functions, so the
QA scoring definitions are exactly those of Quality Insights.

Reporting periods (docs/DESIGN.md section 9.6). Every calculation receives a
reporting period built by reporting_period():
  - "mtd"     (default for the Business Overview and module pages): month to date
              vs the same elapsed calendar days of the previous month
              (1-22 Nov 2026 vs 1-22 Oct 2026). If the current month is longer than
              the previous one, the comparison stops at the previous month's last day.
  - "rolling" : the last 4 weeks vs the previous 8 weeks (26 Oct - 22 Nov 2026 vs
              31 Aug - 25 Oct 2026). FIXED_ROLLING is used by problem detection,
              Business Opportunities and impact estimates, whatever the page setting.
Flow changes (counts, money) are always worked out on a per-day rate, so periods of
different length are never compared as raw totals.

Conventions for returned values (they match ui.py):
  - rates are fractions (0.326 = 32.6%);
  - "pts" changes are fraction differences (-0.053 = -5.3 points);
  - "relative" changes are fractions (-0.086 = -8.6%);
  - money in dollars, durations in days.

Each comparison is returned as a dict:
  {"previous": value, "last": value, "change": value, "change_kind": "relative" | "pts" | "days" | "count",
   "basis": "total" | "per week" | "rate" | "average" | "balance"}

All data is synthetic. See README.md for the synthetic data notice.
"""

from pathlib import Path

import pandas as pd

import analysis

# =============================================================================
# SETTINGS
# =============================================================================

DATA_DIR = Path("data") / "lending"

START_DATE = pd.Timestamp("2026-05-25")   # Monday of week 1 of the synthetic data
CUTOFF = pd.Timestamp("2026-11-22")       # last day of data (the default reporting date)
WEEKS = 26

MTD = "mtd"
ROLLING = "rolling"
EARLY_MONTH_DAYS = 7                      # fewer days than this in the month -> volatility warning

# The original fixed rolling windows (the same dates as Quality Insights, from analysis.py).
PREVIOUS_8 = (analysis.PREVIOUS_8_START, analysis.PREVIOUS_8_END)
LAST_4 = (analysis.LAST_4_START, analysis.LAST_4_END)

NEW_LOAN = "New (in window)"              # loans.csv "Loan Source" for loans from this period's applications
DIRECT_PAY = "Direct pay to creditors"

# Columns that hold dates, per file (read as dates).
DATE_COLUMNS = {
    "web_sessions": ["Visit Date"],
    "applications": ["Start Date", "Submit Date", "Decision Date", "Review Start Date", "Review End Date"],
    "loans": ["Approval Date", "Acceptance Date", "Outcome Date"],
    "account_status_weekly": ["Week Ending"],
    "collections_activity": ["Attempt Date", "Promise Date"],
    "account_events": ["Event Date", "Routed Date"],
    "interactions": ["Interaction Date"],
    "complaints": ["Complaint Date", "Resolved Date"],
}


# =============================================================================
# REPORTING PERIODS
# =============================================================================

def _fmt(day):
    return f"{day.day} {day:%b %Y}"


def _range_label(window):
    a, b = window
    if a.year == b.year and a.month == b.month:
        return f"{a.day}–{b.day} {b:%b %Y}"
    if a.year == b.year:
        return f"{a.day} {a:%b} – {b.day} {b:%b %Y}"
    return f"{_fmt(a)} – {_fmt(b)}"


def reporting_period(mode=MTD, as_of=CUTOFF):
    """Build the reporting period used by every calculation.

    Returns a dict with: mode, as_of, current (start, end), comparison (start, end),
    current_days, comparison_days, flow_basis ("total" for MTD, "per week" for rolling),
    early (True when fewer than 7 days of the month have passed, MTD only),
    label, comparison_label, warning.
    """
    as_of = pd.Timestamp(as_of).normalize()
    if mode == MTD:
        start = as_of.replace(day=1)
        previous_month_end = start - pd.Timedelta(days=1)
        previous_start = previous_month_end.replace(day=1)
        # Same elapsed calendar days, stopping at the previous month's last day (month-end rule).
        previous_end = min(previous_start + pd.Timedelta(days=as_of.day - 1), previous_month_end)
        current, comparison = (start, as_of), (previous_start, previous_end)
        name, flow_basis = "Month to date", "total"
        comparison_label = f"vs {_range_label(comparison)}"
    elif mode == ROLLING:
        current = (as_of - pd.Timedelta(days=27), as_of)
        comparison = (as_of - pd.Timedelta(days=83), as_of - pd.Timedelta(days=28))
        name, flow_basis = "Last 4 weeks", "per week"
        comparison_label = "vs previous 8 weeks"
    else:
        raise ValueError(f"mode must be {MTD!r} or {ROLLING!r}")

    current_days = (current[1] - current[0]).days + 1
    comparison_days = (comparison[1] - comparison[0]).days + 1
    early = mode == MTD and current_days < EARLY_MONTH_DAYS
    return {
        "mode": mode, "as_of": as_of, "current": current, "comparison": comparison,
        "current_days": current_days, "comparison_days": comparison_days, "flow_basis": flow_basis,
        "early": early, "label": f"{name}: {_range_label(current)}", "comparison_label": comparison_label,
        "warning": (f"Early in the month: only {current_days} day(s) of data, so month-to-date figures are "
                    "volatile. The Last 4 weeks view is available.") if early else None,
    }


# Problem detection, Business Opportunities and impact estimates always use this.
FIXED_ROLLING = reporting_period(ROLLING, CUTOFF)


# =============================================================================
# LOADING
# =============================================================================

def load_data(data_dir=DATA_DIR):
    """Read the lending files needed for the Business Overview. Returns {name: table}.
    (Pages should keep the result in memory, e.g. with st.cache_data, because
    account_status_weekly has about 156,000 rows.)"""
    return {name: pd.read_csv(Path(data_dir) / f"{name}.csv", encoding="utf-8-sig", parse_dates=cols)
            for name, cols in DATE_COLUMNS.items()}


# =============================================================================
# SMALL HELPERS
# =============================================================================

def in_window(dates, window):
    """True for dates inside a (start, end) window, both days included."""
    return dates.between(window[0], window[1])


def week_index(dates):
    """Week number 0..25 counted from the Monday 25 May 2026."""
    return (dates - START_DATE).dt.days // 7


def share(part, whole):
    return part / whole if whole else float("nan")


def compare(previous, last, change_kind, basis):
    """Package a previous/last pair with its change and its measurement basis."""
    if change_kind == "relative":
        change = last / previous - 1 if previous else float("nan")
    else:                                    # "pts", "days", "count": a simple difference
        change = last - previous
    return {"previous": previous, "last": last, "change": change, "change_kind": change_kind, "basis": basis}


def flow_compare(previous_total, current_total, period, basis=None):
    """Compare two flow totals (counts or money) fairly.

    The values shown follow the basis: "total" (the period totals) or "per week"
    (total / (days / 7)). The change is ALWAYS worked out on the per-day rate, so
    periods of different length are never compared as raw totals.
    """
    basis = basis or period["flow_basis"]
    prev_days, cur_days = period["comparison_days"], period["current_days"]
    if basis == "total":
        shown = (previous_total, current_total)
    elif basis == "per week":
        shown = (previous_total / (prev_days / 7), current_total / (cur_days / 7))
    else:
        raise ValueError("flow basis must be 'total' or 'per week'")
    per_day_prev, per_day_cur = previous_total / prev_days, current_total / cur_days
    change = per_day_cur / per_day_prev - 1 if per_day_prev else float("nan")
    return {"previous": shown[0], "last": shown[1], "change": change, "change_kind": "relative", "basis": basis,
            "total_previous": previous_total, "total_last": current_total}


def both(func, period):
    """Run func(window) for the comparison and current windows: {"previous": ..., "last": ...}."""
    return {"previous": func(period["comparison"]), "last": func(period["current"])}


def _new_loans(d):
    return d["loans"][d["loans"]["Loan Source"] == NEW_LOAN]


def _funded(d, window):
    loans = _new_loans(d)
    return loans[(loans["Funding Status"] == "Funded") & in_window(loans["Outcome Date"], window)]


def _active(d):
    s = d["account_status_weekly"]
    return s[s["Account Status"] == "Active"]


def _snapshot_on_or_before(d, day):
    """The latest weekly status snapshot date on or before `day`."""
    endings = d["account_status_weekly"]["Week Ending"]
    return endings[endings <= day].max()


def _snapshot_mean(weekly, window):
    """Average of the weekly snapshots taken (Week Ending) inside the window."""
    return float(weekly.loc[in_window(weekly["Week Ending"], window), "Share"].mean())


# =============================================================================
# FUNNEL (each stage counted by the date that stage happened)
# =============================================================================

FUNNEL_STAGES = ["Website visits", "Applications started", "Applications completed", "Approved", "Funded"]


def funnel_counts(d, window):
    """Counts for the five funnel stages in one window."""
    apps = d["applications"]
    return {
        "Website visits": int(in_window(d["web_sessions"]["Visit Date"], window).sum()),
        "Applications started": int(in_window(apps["Start Date"], window).sum()),
        "Applications completed": int(((apps["Submitted"] == "Yes") & in_window(apps["Submit Date"], window)).sum()),
        "Approved": int(((apps["Application Status"] == "Approved") & in_window(apps["Decision Date"], window)).sum()),
        "Funded": len(_funded(d, window)),
    }


# Conversions between the stages (Amendment MR-1, docs/DESIGN.md 9.2). Stage COUNTS stay event-date
# counts; each conversion follows one defined group, so a conversion is NOT stage count / previous count.
MATURITY_DAYS = 10            # Approved -> Funded: approvals at least this old on the reporting date ...
MIN_MATURE = 30               # ... and at least this many of them, otherwise "not enough mature approvals yet"
DECIDED = ["Approved", "Declined"]
STEP_NAMES = ["Visits → Started", "Started → Completed", "Approval rate (of decided applications)",
              "Approved → Funded (10-day)"]


def visits_started(d, window):
    """(visits in the window whose visit started an application, visits in the window).
    Linked through the visit's Session_ID: every application carries the Session_ID of its visit."""
    visits = d["web_sessions"][in_window(d["web_sessions"]["Visit Date"], window)]
    return int(visits["Session_ID"].isin(d["applications"]["Session_ID"]).sum()), len(visits)


def starts_completed(d, window):
    """(applications started in the window that were submitted, applications started in the window)."""
    started = d["applications"][in_window(d["applications"]["Start Date"], window)]
    return int((started["Submitted"] == "Yes").sum()), len(started)


def decided(d, window):
    """(approved, approved + declined) for decisions dated in the window - the Underwriting definition.
    Applications still awaiting a decision are not included (see awaiting_decision)."""
    apps = d["applications"]
    dec = apps[apps["Application Status"].isin(DECIDED) & in_window(apps["Decision Date"], window)]
    return int((dec["Application Status"] == "Approved").sum()), len(dec)


def awaiting_decision(d, day):
    """Applications submitted on or before `day` and not decided by it (= Underwriting's "Pending now")."""
    apps, day = d["applications"], pd.Timestamp(day)
    return int(((apps["Submitted"] == "Yes") & (apps["Submit Date"] <= day)
                & (apps["Decision Date"].isna() | (apps["Decision Date"] > day))).sum())


def _approvals(d, window):
    apps = d["applications"]
    return apps[(apps["Application Status"] == "Approved") & in_window(apps["Decision Date"], window)]


def mature_funded(d, window, as_of):
    """(funded within MATURITY_DAYS of approval, approvals at least MATURITY_DAYS old on `as_of`)
    for approvals decided in the window. Only outcomes known on `as_of` count."""
    as_of = pd.Timestamp(as_of)
    approvals = _approvals(d, window)
    mature = approvals[approvals["Decision Date"] <= as_of - pd.Timedelta(days=MATURITY_DAYS)]
    loans = _new_loans(d)
    loans = loans[loans["Application_ID"].isin(mature["Application_ID"])]
    funded = ((loans["Funding Status"] == "Funded") & (loans["Outcome Date"] <= as_of)
              & ((loans["Outcome Date"] - loans["Approval Date"]).dt.days <= MATURITY_DAYS))
    return int(funded.sum()), len(mature)


def approval_outcomes(d, window):
    """Where every approval decided in the window stands at the data cut-off:
    {"approved", "funded", "in_progress", "failed_or_cancelled", "no_accepted_offer"} (they add up)."""
    approvals = _approvals(d, window)
    loans = _new_loans(d)
    loans = loans[loans["Application_ID"].isin(approvals["Application_ID"])]
    status = loans["Funding Status"]
    return {"approved": len(approvals), "funded": int((status == "Funded").sum()),
            "in_progress": int((status == "In progress").sum()),
            "failed_or_cancelled": int(status.isin(["Failed", "Cancelled"]).sum()),
            "no_accepted_offer": len(approvals) - int(loans["Application_ID"].nunique())}


def funnel(d, period=FIXED_ROLLING):
    """Current-period stage counts (event-date totals) and the conversion between stages, with
    change vs the comparison period. Each conversion follows one defined group (Amendment MR-1):
      1 Visits -> Started        of visits in the period, the share whose visit started an application
      2 Started -> Completed     of applications started in the period, the share submitted
      3 Approval rate (of decided applications)   approved / (approved + declined), decisions in the period
      4 Approved -> Funded (10-day)   of approvals at least 10 days old on the reporting date, the share
                                 funded within 10 days; fewer than 30 such approvals -> not shown (NaN)
    Each step: a comparison dict plus "from", "to", "name", "pairs" ({"previous": (numerator, denominator),
    "last": (numerator, denominator)}) and "enough" (always True for steps 1-3; for step 4, False below
    the 30-approval minimum).

    Returns {"stages": [(name, count)], "steps": [...], "counts": {...}, "outcomes": {...},
             "awaiting": {"last", "previous", "date", "compared_with"}}
    """
    counts = both(lambda w: funnel_counts(d, w), period)
    as_of = period["as_of"]
    measures = [lambda w: visits_started(d, w), lambda w: starts_completed(d, w), lambda w: decided(d, w),
                lambda w: mature_funded(d, w, as_of)]
    steps = []
    for i, (measure, before, after) in enumerate(zip(measures, FUNNEL_STAGES, FUNNEL_STAGES[1:])):
        pairs = both(measure, period)
        enough = i < 3 or pairs["last"][1] >= MIN_MATURE
        last = share(*pairs["last"]) if enough else float("nan")
        c = compare(share(*pairs["previous"]), last, "pts", "rate")
        c.update({"from": before, "to": after, "name": STEP_NAMES[i], "pairs": pairs, "enough": enough})
        steps.append(c)
    awaiting = {"last": awaiting_decision(d, period["current"][1]),
                "previous": awaiting_decision(d, period["comparison"][1]),
                "date": period["current"][1], "compared_with": period["comparison"][1]}
    return {"stages": [(s, counts["last"][s]) for s in FUNNEL_STAGES], "steps": steps, "counts": counts,
            "outcomes": approval_outcomes(d, period["current"]), "awaiting": awaiting}


# =============================================================================
# KPIs
# =============================================================================

def kpis(d, period=FIXED_ROLLING):
    """The six Business Overview KPIs (DESIGN.md sections 9.2 and 9.6)."""
    counts = both(lambda w: funnel_counts(d, w), period)
    amount = both(lambda w: float(_funded(d, w)["Funded Amount"].sum()), period)

    started = flow_compare(counts["previous"]["Applications started"], counts["last"]["Applications started"], period)
    funded = flow_compare(counts["previous"]["Funded"], counts["last"]["Funded"], period)
    # Approval rate of decided applications (Amendment MR-1; the Underwriting definition). Applications
    # awaiting a decision are not in it; they are shown separately ("awaiting").
    approval = compare(share(*decided(d, period["comparison"])), share(*decided(d, period["current"])), "pts", "rate")
    approval["awaiting"] = awaiting_decision(d, period["current"][1])
    approval["awaiting_previous"] = awaiting_decision(d, period["comparison"][1])

    # New loan funding: the headline value is always the current period's total; the change
    # is on the per-day rate. In the rolling view the previous/last values are weekly rates
    # (as approved in Step 4); in month to date they are the period totals.
    funding = flow_compare(amount["previous"], amount["last"], period)
    funding["period"] = period["current"]

    # Outstanding principal: latest weekly snapshot on or before the end of each period.
    active = _active(d)
    on, before = _snapshot_on_or_before(d, period["current"][1]), _snapshot_on_or_before(d, period["comparison"][1])
    balance = lambda day: float(active.loc[active["Week Ending"] == day, "Balance"].sum())
    principal = compare(balance(before), balance(on), "relative", "balance")
    principal.update(as_of=on, compared_with=before)

    weekly30 = weekly_past_due_share(d, 30)
    dpd30 = compare(_snapshot_mean(weekly30, period["comparison"]), _snapshot_mean(weekly30, period["current"]),
                    "pts", "average")
    dpd30["note"] = "average of the weekly snapshots in each period"

    return {
        "applications_started": started,
        "approval_rate": approval,
        "loans_funded": funded,
        "new_loan_funding": funding,
        "outstanding_principal": principal,
        "past_due_30_plus": dpd30,
    }


def loans_in_progress(d):
    """New loans still in progress (accepted, not yet funded, failed or cancelled) at the data cut-off."""
    return int((_new_loans(d)["Funding Status"] == "In progress").sum())


# =============================================================================
# WEEKLY TRENDS (all 26 weeks; pages shade the selected periods)
# =============================================================================

def _week_starts():
    return [START_DATE + pd.Timedelta(weeks=i) for i in range(WEEKS)]


def weekly_loans_funded(d):
    """New loans funded in each of the 26 weeks: DataFrame with Week Start and Loans funded."""
    loans = _new_loans(d)
    funded = loans[loans["Funding Status"] == "Funded"]
    counts = week_index(funded["Outcome Date"]).value_counts().reindex(range(WEEKS), fill_value=0)
    return pd.DataFrame({"Week Start": _week_starts(), "Loans funded": counts.to_numpy()})


def weekly_past_due_share(d, days=30):
    """Share of active loans more than `days` days past due, for each of the 26 weekly snapshots."""
    active = _active(d)
    weekly = (active["Days Past Due"] > days).groupby(active["Week Ending"]).mean().sort_index()
    return pd.DataFrame({"Week Start": weekly.index - pd.Timedelta(days=6), "Week Ending": weekly.index,
                         "Share": weekly.to_numpy()})


# =============================================================================
# BUSINESS-AREA MEASUREMENTS (two per card)
# =============================================================================

def area_measures(d, period=FIXED_ROLLING):
    """Two headline measurements per business area. Counts are per week in both modes."""
    apps = d["applications"]
    per_week = lambda total, days: total / (days / 7)

    def weekly_flow(count_in):          # per week, change on the per-day rate (same as flow_compare)
        return flow_compare(count_in(period["comparison"]), count_in(period["current"]), period, basis="per week")

    # Acquisition
    sessions = d["web_sessions"]
    visits = weekly_flow(lambda w: float(in_window(sessions["Visit Date"], w).sum()))
    step = apps["Last Step Reached"].str[0].astype(int)
    mobile_reached = apps[(step >= 4) & (apps["Device"] == "Mobile")]

    def mobile_drop(w):
        r = mobile_reached[in_window(mobile_reached["Start Date"], w)]
        dropped = r["Last Step Reached"].str.startswith("4") & (r["Submitted"] == "No")
        return share(int(dropped.sum()), len(r))

    # Underwriting
    decided = apps["Application Status"].isin(["Approved", "Declined"])
    decisions = weekly_flow(lambda w: float((decided & in_window(apps["Decision Date"], w)).sum()))
    manual = apps[apps["Manual Review"] == "Yes"]
    turnaround = lambda w: float(manual.loc[in_window(manual["Review End Date"], w), "Review Turnaround Days"].mean())

    # Funding
    loans = _new_loans(d)
    finished = loans[loans["Funding Status"].isin(["Funded", "Failed", "Cancelled"])]

    def funding_success(w):
        f = finished[in_window(finished["Outcome Date"], w)]
        return share(int((f["Funding Status"] == "Funded").sum()), len(f))

    def direct_pay_days(w):
        f = _funded(d, w)
        return float(f.loc[f["Disbursement Method"] == DIRECT_PAY, "Days Approval to Funding"].mean())

    # Portfolio health (weekly snapshots)
    weekly60 = weekly_past_due_share(d, 60)
    status = d["account_status_weekly"]
    charged = status[status["Account Status"] == "Charged off"]
    snapshots = status["Week Ending"].drop_duplicates()

    def charge_offs_per_week(w):         # per weekly snapshot inside the period
        return share(float(in_window(charged["Week Ending"], w).sum()), int(in_window(snapshots, w).sum()))

    # Collections
    ca = d["collections_activity"]
    resolved = ca[ca["Promise Kept"].isin(["Yes", "No"])]

    def promises_kept(w):
        r = resolved[in_window(resolved["Attempt Date"], w)]
        return share(int((r["Promise Kept"] == "Yes").sum()), len(r))

    ev = d["account_events"]
    assistance = ev[ev["Event Type"] == "Assistance request"]
    routing = lambda w: float(assistance.loc[in_window(assistance["Event Date"], w), "Days to Route"].mean())

    # Customer servicing
    ix, cp = d["interactions"], d["complaints"]

    def repeat_rate(w):
        # Repeat contacts as a share of the contacts where repeats are TRACKED (the column is
        # blank for every Collections and Application Support contact). Approved change in
        # Step 7b: it used to divide by all contacts, which understated the rate.
        x = ix[in_window(ix["Interaction Date"], w) & ix["Repeat Contact (7 days)"].notna()]
        return share(int((x["Repeat Contact (7 days)"] == "Yes").sum()), len(x))

    def complaints_per_1000(w):
        return share(int(in_window(cp["Complaint Date"], w).sum()), int(in_window(ix["Interaction Date"], w).sum())) * 1000

    # Quality: analysis.py's own counting functions, applied to the reporting period's reviews.
    qa = analysis.load_data()

    def quality(w):
        reviews = qa[in_window(qa["Review Date"], w)]
        poor, ratings = analysis.ctq_poor_counts(reviews)
        exceptions, evaluations = analysis.risk_exception_counts(reviews)
        return share(poor, ratings), share(exceptions, evaluations)

    q = both(quality, period)
    pair = lambda func: (func(period["comparison"]), func(period["current"]))

    return {
        "acquisition": {
            "visits_per_week": visits,
            "mobile_drop_off": compare(*pair(mobile_drop), "pts", "rate"),
        },
        "underwriting": {
            "decisions_per_week": decisions,
            "review_turnaround_days": compare(*pair(turnaround), "days", "average"),
        },
        "funding": {
            "funding_success": compare(*pair(funding_success), "pts", "rate"),
            "direct_pay_funding_days": compare(*pair(direct_pay_days), "days", "average"),
        },
        "portfolio": {
            "past_due_60_plus": compare(_snapshot_mean(weekly60, period["comparison"]),
                                        _snapshot_mean(weekly60, period["current"]), "pts", "average"),
            "charge_offs_per_week": compare(*pair(charge_offs_per_week), "count", "per week"),
        },
        "collections": {
            "promises_kept": compare(*pair(promises_kept), "pts", "rate"),
            "assistance_routing_days": compare(*pair(routing), "days", "average"),
        },
        "servicing": {
            "repeat_contacts": compare(*pair(repeat_rate), "pts", "rate"),
            "complaints_per_1000": compare(*pair(complaints_per_1000), "count", "rate"),
        },
        "quality": {
            "poor_ratings": compare(q["previous"][0], q["last"][0], "pts", "rate"),
            "compliance_exceptions": compare(q["previous"][1], q["last"][1], "pts", "rate"),
        },
    }


# =============================================================================
# EXECUTIVE BRIEF FACTS (picked from figures already calculated above)
# =============================================================================

def brief_facts(o):
    """The facts behind the Business Overview's executive brief, for one overview.

    - funded / past_due_30: the loans-funded and 30+ days past due comparisons;
    - largest_drop: the funnel step whose conversion fell the most (in points),
      or None when no step fell.
    No new calculations: it only selects from figures in `o` (see overview()).
    """
    falls = [s for s in o["funnel"]["steps"] if s.get("enough", True) and s["change"] < 0]   # never a step without data
    return {
        "funded": o["kpis"]["loans_funded"],
        "past_due_30": o["kpis"]["past_due_30_plus"],
        "largest_drop": min(falls, key=lambda s: s["change"]) if falls else None,
    }


# =============================================================================
# EVERYTHING THE BUSINESS OVERVIEW NEEDS
# =============================================================================

def overview(d=None, period=None):
    """All Business Overview figures for one reporting period (default: month to date)."""
    d = d if d is not None else load_data()
    period = period or reporting_period(MTD)
    return {
        "period": period,
        "kpis": kpis(d, period),
        "loans_in_progress": loans_in_progress(d),
        "funnel": funnel(d, period),
        "weekly_loans_funded": weekly_loans_funded(d),
        "weekly_past_due_30": weekly_past_due_share(d, 30),
        "areas": area_measures(d, period),
    }
