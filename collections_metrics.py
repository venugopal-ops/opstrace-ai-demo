"""
OpsTrace AI - Collections & Recovery calculations (Step 8a)

Calculations ONLY - no screen or chart code. The Collections & Recovery page asks this file
for numbers; views/collections_content.py turns them into tiles, rows and chart series.
Checked on its own by dev/check_collections.py.

It reuses the reporting periods and helpers of lending_metrics.py and reads only the
synthetic files in data/lending/ (collections_activity, account_events,
account_status_weekly). It never reads any ANSWER_KEY.md.

Definitions (docs/DESIGN.md section 9.5.5):
  Collections activity (follows the Delinquency bucket and Attempt type filters):
  - Customers reached   attempts that reached the customer / attempts, by Attempt Date
  - Promise rate        promises to pay / attempts that reached the customer
  - Promises kept       kept / promises whose due date has passed ("Yes" or "No"), by Attempt Date
                        (= Business Overview card; "Not yet due" is left out)
  - Collected           money received from collection activity, counted on the day it was received:
                        a payment taken during an attempt on the attempt date, a kept promise on its
                        promise date (the amount paid equals the amount promised). Counting kept
                        promises on the call date instead would make recent weeks look low, because
                        promises made recently are not yet due. Collection activity only - the data
                        has no full payments history.
  Whole portfolio (weekly snapshots; never filtered by attempt filters):
  - 30+ days past due   average of the weekly snapshots in the period (= Business Overview tile)
  - Accounts cured      active accounts that were past due in one weekly snapshot and current
                        (0 days past due) in the next, counted at the later snapshot; shown per
                        weekly snapshot in the period (the periods hold different numbers of
                        snapshots), like the Overview charge-off card
  - Delinquency buckets accounts and balance by bucket on the latest snapshot on or before each
                        period's last day (point in time)
  Special events (account_events; follows the Event type filter, which applies to this table only):
  - per type: events in the period, share, routed to a specialist, average days to route
    (for assistance requests this equals the Overview "Assistance routing time" card) and
    pending on the reporting date (point in time)

Conventions are those of lending_metrics.py. All data is synthetic.
"""

import pandas as pd

import lending_metrics as lm
from lending_metrics import compare, flow_compare, in_window, share

BUCKETS = ["Current", "1-30", "31-60", "61-90", "90+"]
ATTEMPT_BUCKETS = ["1-30", "31-60", "61-90", "90+"]
ATTEMPT_TYPES = ["Call", "Text", "Email"]
PROMISE = "Promise to pay"


# =============================================================================
# FILTERS
# =============================================================================

def filter_options(d):
    """Choices for the three filters: {"bucket": [...], "attempt": [...], "event": [...]}."""
    ca, ev = d["collections_activity"], d["account_events"]
    return {"bucket": [b for b in ATTEMPT_BUCKETS if b in set(ca["Delinquency Bucket"])],
            "attempt": [t for t in ATTEMPT_TYPES if t in set(ca["Attempt Type"])],
            "event": sorted(ev["Event Type"].unique())}


def attempts(d, filters=None):
    """Collection attempts matching the Delinquency bucket and Attempt type filters."""
    f, ca = filters or {}, d["collections_activity"]
    keep = pd.Series(True, index=ca.index)
    if f.get("bucket"):
        keep &= ca["Delinquency Bucket"] == f["bucket"]
    if f.get("attempt"):
        keep &= ca["Attempt Type"] == f["attempt"]
    return ca[keep]


def events(d, filters=None):
    """Account events matching the Event type filter (the special-events table only)."""
    f, ev = filters or {}, d["account_events"]
    return ev[ev["Event Type"] == f["event"]] if f.get("event") else ev


# =============================================================================
# MEASURES FOR ONE WINDOW
# =============================================================================

def received_date(ca):
    """The day each payment was received: the attempt date for a payment taken during the attempt,
    the promise date for a kept promise (NaT for rows with nothing paid)."""
    paid = ca["Amount Paid"] > 0
    return ca["Attempt Date"].where(ca["Outcome"] != PROMISE, ca["Promise Date"]).where(paid)


def activity_measures(ca, window):
    """Collections-activity measures for one window, from already-filtered attempts."""
    x = ca[in_window(ca["Attempt Date"], window)]
    reached = x[x["Reached Customer"] == "Yes"]
    resolved = x[x["Promise Kept"].isin(["Yes", "No"])]
    return {
        "attempts": len(x),
        "reached": len(reached),
        "promises": int((reached["Outcome"] == PROMISE).sum()),
        "resolved_promises": len(resolved),
        "kept": int((resolved["Promise Kept"] == "Yes").sum()),
        "collected": float(ca.loc[in_window(received_date(ca), window), "Amount Paid"].sum()),
    }


def cures(d):
    """One row per cure: Loan_ID and the Week Ending of the snapshot where an active account
    that was past due in the previous weekly snapshot is current (0 days past due)."""
    s = d["account_status_weekly"].sort_values(["Loan_ID", "Week Ending"])
    before = s.groupby("Loan_ID")["Days Past Due"].shift()
    cured = (before > 0) & (s["Days Past Due"] == 0) & (s["Account Status"] == "Active")
    return s.loc[cured, ["Loan_ID", "Week Ending"]]


def cures_per_snapshot(d, window):
    """Cures counted at snapshots inside the window, per weekly snapshot in the window."""
    snapshots = d["account_status_weekly"]["Week Ending"].drop_duplicates()
    c = cures(d)
    return share(int(in_window(c["Week Ending"], window).sum()), int(in_window(snapshots, window).sum()))


# =============================================================================
# KPIs
# =============================================================================

def kpis(d, period, filters=None):
    """The six Collections & Recovery KPI comparisons for one period and filter choice.
    30+ days past due and Accounts cured are whole-portfolio figures (not filtered)."""
    ca = attempts(d, filters)
    m = lm.both(lambda w: activity_measures(ca, w), period)
    p, l = m["previous"], m["last"]
    weekly30 = lm.weekly_past_due_share(d, 30)
    dpd30 = compare(lm._snapshot_mean(weekly30, period["comparison"]), lm._snapshot_mean(weekly30, period["current"]),
                    "pts", "average")
    collected = flow_compare(p["collected"], l["collected"], period)
    collected["period"] = period["current"]
    return {
        "past_due_30_plus": dpd30,
        "customers_reached": compare(share(p["reached"], p["attempts"]), share(l["reached"], l["attempts"]), "pts", "rate"),
        "promise_rate": compare(share(p["promises"], p["reached"]), share(l["promises"], l["reached"]), "pts", "rate"),
        "promises_kept": compare(share(p["kept"], p["resolved_promises"]), share(l["kept"], l["resolved_promises"]),
                                 "pts", "rate"),
        "collected": collected,
        "accounts_cured": compare(cures_per_snapshot(d, period["comparison"]), cures_per_snapshot(d, period["current"]),
                                  "count", "per week"),
        "measures": m,
    }


# =============================================================================
# DELINQUENCY BUCKETS (point in time)
# =============================================================================

def buckets_on(d, day):
    """Active accounts and balance by delinquency bucket on the latest snapshot on or before `day`."""
    snap = lm._snapshot_on_or_before(d, pd.Timestamp(day))
    s = d["account_status_weekly"]
    x = s[(s["Week Ending"] == snap) & (s["Account Status"] == "Active")]
    g = x.groupby("Delinquency Bucket")
    return {"snapshot": snap, "accounts": {b: int(g.size().get(b, 0)) for b in BUCKETS},
            "balance": {b: float(g["Balance"].sum().get(b, 0.0)) for b in BUCKETS}, "total": len(x)}


def delinquency_buckets(d, period):
    """Buckets on the reporting date and on the comparison period's last day:
    Bucket, Accounts, Balance, Share (of active accounts), Previous accounts, Previous share."""
    now, before = buckets_on(d, period["current"][1]), buckets_on(d, period["comparison"][1])
    rows = [{"Bucket": b, "Accounts": now["accounts"][b], "Balance": now["balance"][b],
             "Share": share(now["accounts"][b], now["total"]), "Previous accounts": before["accounts"][b],
             "Previous share": share(before["accounts"][b], before["total"])} for b in BUCKETS]
    table = pd.DataFrame(rows, columns=["Bucket", "Accounts", "Balance", "Share", "Previous accounts", "Previous share"])
    return table, now["snapshot"], before["snapshot"]


# =============================================================================
# SPECIAL EVENTS
# =============================================================================

def pending_on(ev, day):
    """Events waiting to be routed on `day`: raised on or before it, routed later or not yet."""
    day = pd.Timestamp(day)
    return ev[(ev["Event Date"] <= day) & (ev["Routed Date"].isna() | (ev["Routed Date"] > day))]


def special_events(d, period, filters=None):
    """Per event type: Events (in the current period), Share, Previous share (share of the
    comparison period's events - never a raw total, the periods can differ in length), Routed
    (share routed to a specialist), Days to route (average for routed events raised in the
    period), Pending now (on the reporting date). Largest first."""
    ev = events(d, filters)
    cur = ev[in_window(ev["Event Date"], period["current"])]
    prev = ev[in_window(ev["Event Date"], period["comparison"])]
    waiting = pending_on(ev, period["current"][1])
    rows = []
    for t in sorted(set(cur["Event Type"]) | set(waiting["Event Type"])):
        c = cur[cur["Event Type"] == t]
        routed = c[c["Routed to Specialist"] == "Yes"]
        rows.append({"Event type": t, "Events": len(c), "Share": share(len(c), len(cur)),
                     "Previous share": share(int((prev["Event Type"] == t).sum()), len(prev)),
                     "Routed": share(len(routed), len(c)),
                     "Days to route": float(routed["Days to Route"].mean()) if len(routed) else float("nan"),
                     "Pending now": int((waiting["Event Type"] == t).sum())})
    table = pd.DataFrame(rows, columns=["Event type", "Events", "Share", "Previous share", "Routed", "Days to route",
                                        "Pending now"])
    return table.sort_values(["Events", "Pending now", "Event type"], ascending=[False, False, True]).reset_index(drop=True)


# =============================================================================
# WEEKLY TRENDS (all 26 weeks; the page shades the selected periods)
# =============================================================================

def weekly(d, filters=None):
    """Per week: attempts and promises kept (share of resolved) by Attempt Date; amount collected
    by the week it was received (see received_date)."""
    ca = attempts(d, filters)
    weeks = range(lm.WEEKS)
    wk = lm.week_index(ca["Attempt Date"])
    received_wk = lm.week_index(received_date(ca).dropna())
    resolved = ca["Promise Kept"].isin(["Yes", "No"])
    r = resolved.groupby(wk).sum().reindex(weeks, fill_value=0)
    k = (ca["Promise Kept"] == "Yes").groupby(wk).sum().reindex(weeks, fill_value=0)
    return pd.DataFrame({
        "Week Start": [lm.START_DATE + pd.Timedelta(weeks=i) for i in weeks],
        "Attempts": wk.value_counts().reindex(weeks, fill_value=0).to_numpy(),
        "Collected": ca.loc[received_wk.index, "Amount Paid"].groupby(received_wk).sum()
                       .reindex(weeks, fill_value=0.0).to_numpy(),
        "Resolved promises": r.to_numpy().astype(int), "Kept": k.to_numpy().astype(int),
        "Promises kept": [share(int(a), int(b)) for a, b in zip(k, r)],
    })


# =============================================================================
# EVERYTHING THE PAGE NEEDS
# =============================================================================

def collections(d, period, filters=None):
    """All Collections & Recovery figures for one period and filter choice."""
    buckets, snap_now, snap_before = delinquency_buckets(d, period)
    return {
        "period": period,
        "filters": dict(filters or {}),
        "kpis": kpis(d, period, filters),
        "buckets": buckets, "bucket_snapshot": snap_now, "bucket_compared_with": snap_before,
        "events": special_events(d, period, filters),
        "weekly": weekly(d, filters),
    }
