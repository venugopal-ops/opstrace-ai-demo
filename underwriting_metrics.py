"""
OpsTrace AI - Underwriting & Decisioning calculations (Step 6b)

Calculations ONLY - no screen or chart code. The Underwriting & Decisioning page asks
this file for numbers; views/underwriting_content.py turns them into tiles and chart
series. Checked on its own by dev/check_underwriting.py.

It reuses the reporting periods and helpers of lending_metrics.py and reads only the
synthetic applications file in data/lending/. It never reads any ANSWER_KEY.md.

Every measure uses SUBMITTED applications only (an abandoned application never reaches
underwriting). Definitions (docs/DESIGN.md section 9.5.2):
  - Decisions               applications approved or declined, counted by Decision Date (flow;
                            the same count as the Business Overview "Decisions a week" card)
  - Approval rate           approved / decisions in the period ("of decisions"; NOT the Business
                            Overview approval rate, which is approved / completed applications)
  - Pending now             a point-in-time count: submitted on or before the date and not yet
                            decided on that date. The current period uses the reporting date;
                            the comparison uses the comparison period's last day.
  - Manual review share     decisions in the period that went through manual review / decisions
  - Review turnaround       average Review Turnaround Days of manual reviews ending in the period
                            (the same as the Business Overview card)
  - Time to decision        average days from Submit Date to Decision Date, for decisions in the period
Pending applications are broken down by age (days since submission on the date: 0-2, 3-7,
8-14, 15+) and by the recorded pending reason, using only applications pending on that date.

Filters (Traffic source, Device, Verification type) apply to every measure.
Verification type (column "Verification Needed"):
  - "Income", "Bank", "Identity": the application needed that check (one application can
    need several, e.g. "Income; Bank", and then counts under each);
  - "No verification needed": blank - approved or still pending without extra checks;
  - "Not assessed": declined on credit grounds before verification was considered.

Conventions are those of lending_metrics.py. All data is synthetic.
"""

import pandas as pd

import lending_metrics as lm
from lending_metrics import compare, flow_compare, in_window, share

DECIDED = ["Approved", "Declined"]
CHECKS = ["Income", "Bank", "Identity"]
NO_VERIFICATION = "No verification needed"
NOT_ASSESSED = "Not assessed"
VERIFICATION_TYPES = CHECKS + [NO_VERIFICATION, NOT_ASSESSED]
AGE_BUCKETS = [("0–2 days", 0, 2), ("3–7 days", 3, 7), ("8–14 days", 8, 14), ("15+ days", 15, None)]
NO_REASON = "No reason recorded"
DEVICES = ["Mobile", "Desktop"]


# =============================================================================
# FILTERS
# =============================================================================

def submitted(d):
    a = d["applications"]
    return a[a["Submitted"] == "Yes"]


def filter_options(d):
    """Choices for the three filters: {"source": [...], "device": [...], "verification": [...]}."""
    apps = submitted(d)
    return {"source": sorted(apps["Traffic Source"].unique()),
            "device": [x for x in DEVICES if x in set(apps["Device"])],
            "verification": VERIFICATION_TYPES}


def apply_filters(apps, filters=None):
    """Keep the applications matching {"source", "device", "verification"} (None = all)."""
    f = filters or {}
    keep = pd.Series(True, index=apps.index)
    if f.get("source"):
        keep &= apps["Traffic Source"] == f["source"]
    if f.get("device"):
        keep &= apps["Device"] == f["device"]
    v = f.get("verification")
    needed = apps["Verification Needed"]
    if v in CHECKS:
        keep &= needed.fillna("").str.split("; ").apply(lambda parts: v in parts)
    elif v == NO_VERIFICATION:
        keep &= needed.isna()
    elif v == NOT_ASSESSED:
        keep &= needed == NOT_ASSESSED
    elif v:
        raise ValueError(f"unknown verification type {v!r}")
    return apps[keep]


# =============================================================================
# MEASURES FOR ONE WINDOW / ONE DATE
# =============================================================================

def window_measures(apps, window):
    """Decision measures for one (start, end) window, from already-filtered submitted applications."""
    decided = apps[apps["Application Status"].isin(DECIDED) & in_window(apps["Decision Date"], window)]
    reviews = apps[(apps["Manual Review"] == "Yes") & in_window(apps["Review End Date"], window)]
    days = (decided["Decision Date"] - decided["Submit Date"]).dt.days
    return {
        "decisions": len(decided),
        "approved": int((decided["Application Status"] == "Approved").sum()),
        "declined": int((decided["Application Status"] == "Declined").sum()),
        "manual": int((decided["Manual Review"] == "Yes").sum()),
        "review_turnaround": float(reviews["Review Turnaround Days"].mean()) if len(reviews) else float("nan"),
        "reviews_ended": len(reviews),
        "time_to_decision": float(days.mean()) if len(days) else float("nan"),
    }


def pending_on(apps, day):
    """Applications pending on `day`: submitted on or before it and not decided by it.
    Returns the pending rows with an "Age (days)" column (days since submission)."""
    day = pd.Timestamp(day)
    p = apps[(apps["Submit Date"] <= day) & (apps["Decision Date"].isna() | (apps["Decision Date"] > day))].copy()
    p["Age (days)"] = (day - p["Submit Date"]).dt.days
    return p


def pending_breakdown(apps, day):
    """Point-in-time pending count on `day`, by age bucket and by recorded pending reason.
    Both breakdowns use only the applications pending on that day, so each adds up to the total."""
    p = pending_on(apps, day)
    ages = {}
    for name, low, high in AGE_BUCKETS:
        ages[name] = int(((p["Age (days)"] >= low) & ((p["Age (days)"] <= high) if high is not None else True)).sum())
    reasons = p["Pending Reason"].fillna(NO_REASON).value_counts()
    return {"date": pd.Timestamp(day), "total": len(p), "ages": ages,
            "reasons": {k: int(v) for k, v in reasons.sort_values(ascending=False).items()}}


# =============================================================================
# KPIs
# =============================================================================

def kpis(d, period, filters=None):
    """The six Underwriting & Decisioning KPI comparisons for one period and filter choice."""
    apps = apply_filters(submitted(d), filters)
    m = lm.both(lambda w: window_measures(apps, w), period)
    p, l = m["previous"], m["last"]
    pending = {"previous": pending_breakdown(apps, period["comparison"][1]),
               "last": pending_breakdown(apps, period["current"][1])}
    pending_now = compare(pending["previous"]["total"], pending["last"]["total"], "count", "point in time")
    pending_now.update(date=pending["last"]["date"], compared_with=pending["previous"]["date"])
    return {
        "decisions": flow_compare(p["decisions"], l["decisions"], period),
        "approval_rate": compare(share(p["approved"], p["decisions"]), share(l["approved"], l["decisions"]),
                                 "pts", "rate"),
        "pending_now": pending_now,
        "manual_review_share": compare(share(p["manual"], p["decisions"]), share(l["manual"], l["decisions"]),
                                       "pts", "rate"),
        "review_turnaround": compare(p["review_turnaround"], l["review_turnaround"], "days", "average"),
        "time_to_decision": compare(p["time_to_decision"], l["time_to_decision"], "days", "average"),
        "measures": m,
        "pending": pending,
    }


# =============================================================================
# DECLINE REASONS
# =============================================================================

def decline_reasons(d, period, filters=None):
    """Declines in each period by reason: Reason, Declines (current), Share (current), Previous share.
    Largest current share first."""
    apps = apply_filters(submitted(d), filters)
    declined = apps[apps["Application Status"] == "Declined"]

    def counts(window):
        return declined.loc[in_window(declined["Decision Date"], window), "Decision Reason"].value_counts()

    cur, prev = counts(period["current"]), counts(period["comparison"])
    reasons = sorted(set(cur.index) | set(prev.index))
    rows = [{"Reason": r, "Declines": int(cur.get(r, 0)), "Share": share(int(cur.get(r, 0)), int(cur.sum())),
             "Previous share": share(int(prev.get(r, 0)), int(prev.sum()))} for r in reasons]
    table = pd.DataFrame(rows, columns=["Reason", "Declines", "Share", "Previous share"])
    return table.sort_values(["Declines", "Reason"], ascending=[False, True]).reset_index(drop=True)


# =============================================================================
# WEEKLY TRENDS (all 26 weeks; the page shades the selected periods)
# =============================================================================

def weekly(d, filters=None):
    """Per week: approved and declined decisions (by decision week), and the average manual
    review turnaround (by week the review ended)."""
    apps = apply_filters(submitted(d), filters)
    weeks = range(lm.WEEKS)
    decided = apps[apps["Application Status"].isin(DECIDED)]
    wk = lm.week_index(decided["Decision Date"])
    count = lambda status: (decided["Application Status"] == status).groupby(wk).sum().reindex(weeks, fill_value=0)
    reviews = apps[(apps["Manual Review"] == "Yes") & apps["Review End Date"].notna()]
    rw = lm.week_index(reviews["Review End Date"])
    turnaround = reviews["Review Turnaround Days"].groupby(rw).mean().reindex(weeks)
    ended = rw.value_counts().reindex(weeks, fill_value=0)
    return pd.DataFrame({
        "Week Start": [lm.START_DATE + pd.Timedelta(weeks=i) for i in weeks],
        "Approved": count("Approved").to_numpy().astype(int), "Declined": count("Declined").to_numpy().astype(int),
        "Review turnaround": turnaround.to_numpy(), "Reviews ended": ended.to_numpy(),
    })


# =============================================================================
# EVERYTHING THE PAGE NEEDS
# =============================================================================

def underwriting(d, period, filters=None):
    """All Underwriting & Decisioning figures for one period and filter choice."""
    return {
        "period": period,
        "filters": dict(filters or {}),
        "kpis": kpis(d, period, filters),
        "decline_reasons": decline_reasons(d, period, filters),
        "weekly": weekly(d, filters),
    }
