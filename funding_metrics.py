"""
OpsTrace AI - Funding calculations (Step 7a)

Calculations ONLY - no screen or chart code. The Funding page asks this file for
numbers; views/funding_content.py turns them into tiles and chart series. Checked on
its own by dev/check_funding.py.

It reuses the reporting periods and helpers of lending_metrics.py and reads only the
synthetic files in data/lending/ (loans and applications). It never reads any ANSWER_KEY.md.

New loans only (loans.csv "Loan Source" = "New (in window)"); the file holds accepted
offers only. Definitions (docs/DESIGN.md section 9.5.3):
  - Offers accepted     of the approvals decided in the period AND at least 5 days before
                        the period's last day, the share that became a loan (customers accept
                        within 0-5 days, so younger approvals are left out; same rule for
                        both periods). Approval date = application Decision Date.
  - Loans funded        new loans funded, by Outcome Date (= Business Overview tile)
  - New loan funding    funded amount of those loans (= Business Overview tile)
  - Funding success     funded / (funded + failed + cancelled), by Outcome Date (= Overview card)
  - Days to fund        average Days Approval to Funding of loans funded in the period
  - In progress now     a point-in-time count: accepted on or before the date and not yet
                        funded, failed or cancelled on it (reporting date vs the comparison
                        period's last day)
Filters: Disbursement method and Loan purpose. The disbursement method is chosen when an
offer is accepted, so approvals that were never accepted have none: with a disbursement
filter, Offers accepted cannot be measured and is returned as None.

Conventions are those of lending_metrics.py. All data is synthetic.
"""

import pandas as pd

import lending_metrics as lm
from lending_metrics import compare, flow_compare, in_window, share

ACCEPT_DAYS = 5                       # customers accept within 0-5 days of approval
FINISHED = ["Funded", "Failed", "Cancelled"]
METHODS = ["Same-day debit card", "Bank transfer (ACH)", "Direct pay to creditors"]


# =============================================================================
# FILTERS
# =============================================================================

def new_loans(d):
    return d["loans"][d["loans"]["Loan Source"] == lm.NEW_LOAN]


def filter_options(d):
    """Choices for the two filters: {"method": [...], "purpose": [...]}."""
    loans = new_loans(d)
    return {"method": [m for m in METHODS if m in set(loans["Disbursement Method"])],
            "purpose": sorted(loans["Loan Purpose"].unique())}


def apply_filters(table, filters=None):
    """Keep rows matching {"method", "purpose"} (None = all). Tables without a
    Disbursement Method column (applications) ignore the method filter."""
    f = filters or {}
    keep = pd.Series(True, index=table.index)
    if f.get("method") and "Disbursement Method" in table:
        keep &= table["Disbursement Method"] == f["method"]
    if f.get("purpose"):
        keep &= table["Loan Purpose"] == f["purpose"]
    return table[keep]


# =============================================================================
# MEASURES FOR ONE WINDOW / ONE DATE
# =============================================================================

def acceptance_window(window):
    """The approvals counted for Offers accepted: decided from the window's first day
    to ACCEPT_DAYS days before its last day."""
    return window[0], window[1] - pd.Timedelta(days=ACCEPT_DAYS)


def window_measures(loans, apps, window, method_filtered=False):
    """Funding measures for one (start, end) window, from already-filtered tables."""
    funded = loans[(loans["Funding Status"] == "Funded") & in_window(loans["Outcome Date"], window)]
    finished = loans[loans["Funding Status"].isin(FINISHED) & in_window(loans["Outcome Date"], window)]
    a_from, a_to = acceptance_window(window)
    approved = apps[(apps["Application Status"] == "Approved") & apps["Decision Date"].between(a_from, a_to)]
    accepted = int(approved["Application_ID"].isin(loans["Application_ID"]).sum())
    return {
        "funded": len(funded),
        "funded_amount": float(funded["Funded Amount"].sum()),
        "finished": len(finished),
        "failed": int((finished["Funding Status"] == "Failed").sum()),
        "cancelled": int((finished["Funding Status"] == "Cancelled").sum()),
        "days_to_fund": float(funded["Days Approval to Funding"].mean()) if len(funded) else float("nan"),
        "approvals": None if method_filtered else len(approved),
        "accepted": None if method_filtered else accepted,
        "acceptance_window": (a_from, a_to),
    }


def in_progress_on(loans, day):
    """New loans in progress on `day`: accepted on or before it, outcome later or not yet."""
    day = pd.Timestamp(day)
    return loans[(loans["Acceptance Date"] <= day) & (loans["Outcome Date"].isna() | (loans["Outcome Date"] > day))]


# =============================================================================
# KPIs
# =============================================================================

def kpis(d, period, filters=None):
    """The six Funding KPI comparisons for one period and filter choice."""
    f = filters or {}
    loans = apply_filters(new_loans(d), f)
    apps = apply_filters(d["applications"], f)
    m = lm.both(lambda w: window_measures(loans, apps, w, bool(f.get("method"))), period)
    p, l = m["previous"], m["last"]
    if l["approvals"] is None:
        accepted = None
    else:
        accepted = compare(share(p["accepted"], p["approvals"]), share(l["accepted"], l["approvals"]), "pts", "rate")
        accepted.update(approved_to=l["acceptance_window"][1], previous_approved_to=p["acceptance_window"][1])
    funding = flow_compare(p["funded_amount"], l["funded_amount"], period)
    funding["period"] = period["current"]
    progress = compare(len(in_progress_on(loans, period["comparison"][1])), len(in_progress_on(loans, period["current"][1])),
                       "count", "point in time")
    progress.update(date=period["current"][1], compared_with=period["comparison"][1])
    return {
        "offers_accepted": accepted,
        "loans_funded": flow_compare(p["funded"], l["funded"], period),
        "new_loan_funding": funding,
        "funding_success": compare(share(p["funded"], p["finished"]), share(l["funded"], l["finished"]), "pts", "rate"),
        "days_to_fund": compare(p["days_to_fund"], l["days_to_fund"], "days", "average"),
        "in_progress_now": progress,
        "measures": m,
    }


# =============================================================================
# BREAKDOWNS
# =============================================================================

def days_by_method(d, period, filters=None):
    """Average days to fund per disbursement method, for loans funded in each period:
    Method, Funded (current count), Days (current), Previous days."""
    loans = apply_filters(new_loans(d), filters)
    funded = loans[loans["Funding Status"] == "Funded"]
    rows = []
    for method in METHODS:
        f = funded[funded["Disbursement Method"] == method]
        cur = f[in_window(f["Outcome Date"], period["current"])]
        prev = f[in_window(f["Outcome Date"], period["comparison"])]
        if cur.empty and prev.empty:
            continue
        mean = lambda t: float(t["Days Approval to Funding"].mean()) if len(t) else float("nan")
        rows.append({"Method": method, "Funded": len(cur), "Days": mean(cur), "Previous days": mean(prev)})
    return pd.DataFrame(rows, columns=["Method", "Funded", "Days", "Previous days"])


def failure_reasons(d, period, filters=None):
    """Failed and cancelled loans by reason (outcome in the period): Reason, Status,
    Count (current), Previous count, Per week, Previous per week. The two periods can differ
    in length, so they are compared on the per-week columns, never on the raw counts.
    Largest current first."""
    loans = apply_filters(new_loans(d), filters)
    lost = loans[loans["Funding Status"].isin(["Failed", "Cancelled"])]

    def counts(window):
        x = lost[in_window(lost["Outcome Date"], window)]
        return x.groupby(["Failure / Cancellation Reason", "Funding Status"]).size()

    cur, prev = counts(period["current"]), counts(period["comparison"])
    keys = sorted(set(cur.index) | set(prev.index))
    weeks_now, weeks_before = period["current_days"] / 7, period["comparison_days"] / 7
    rows = [{"Reason": r, "Status": s, "Count": int(cur.get((r, s), 0)), "Previous count": int(prev.get((r, s), 0)),
             "Per week": cur.get((r, s), 0) / weeks_now, "Previous per week": prev.get((r, s), 0) / weeks_before}
            for r, s in keys]
    table = pd.DataFrame(rows, columns=["Reason", "Status", "Count", "Previous count", "Per week",
                                        "Previous per week"])
    return table.sort_values(["Count", "Reason"], ascending=[False, True]).reset_index(drop=True)


# =============================================================================
# WEEKLY TRENDS (all 26 weeks; the page shades the selected periods)
# =============================================================================

def weekly(d, filters=None):
    """Per week (by Outcome Date): loans funded, amount funded and average days to fund."""
    loans = apply_filters(new_loans(d), filters)
    funded = loans[loans["Funding Status"] == "Funded"]
    weeks = range(lm.WEEKS)
    wk = lm.week_index(funded["Outcome Date"])
    return pd.DataFrame({
        "Week Start": [lm.START_DATE + pd.Timedelta(weeks=i) for i in weeks],
        "Loans funded": wk.value_counts().reindex(weeks, fill_value=0).to_numpy(),
        "Amount funded": funded["Funded Amount"].groupby(wk).sum().reindex(weeks, fill_value=0.0).to_numpy(),
        "Days to fund": funded["Days Approval to Funding"].groupby(wk).mean().reindex(weeks).to_numpy(),
    })


# =============================================================================
# EVERYTHING THE PAGE NEEDS
# =============================================================================

def funding(d, period, filters=None):
    """All Funding figures for one period and filter choice."""
    return {
        "period": period,
        "filters": dict(filters or {}),
        "kpis": kpis(d, period, filters),
        "days_by_method": days_by_method(d, period, filters),
        "failure_reasons": failure_reasons(d, period, filters),
        "weekly": weekly(d, filters),
    }
