"""
OpsTrace AI - Acquisition & Application calculations (Step 6a)

Calculations ONLY - no screen or chart code. The Acquisition & Application page asks
this file for numbers; views/acquisition_content.py turns them into tiles, rows and
chart series. Checked on its own by dev/check_acquisition.py.

It reuses the reporting periods and helpers of lending_metrics.py (same periods, same
fair comparison of flows), reads the synthetic files in data/lending/ (plus
campaigns.csv for campaign names) and never reads any ANSWER_KEY.md.

Definitions (docs/DESIGN.md section 9.5):
  - Website visits           sessions whose Visit Date is in the period (flow)
  - Visit -> start %         of those visits, the share that started an application
                             (session cohort: numerator and denominator are the same visits)
  - Applications started     applications whose Start Date is in the period (flow)
  - Start -> complete %      of the applications started in the period, the share submitted
                             (application cohort)
  - Applications completed   applications whose Submit Date is in the period (flow; the
                             same count as the Business Overview funnel)
  - Abandoned applications   applications started in the period and never submitted (flow).
                             Shown as a count: as a rate it would be exactly 1 - start -> complete.
  - Drop-off by step         of the applications started in the period, the share that stopped
                             at each of the five form steps without submitting, by device
Filters (Campaign, Traffic source, Device) are applied to visits and applications alike.
Every rate uses the filtered visits or filtered starts as its denominator.

Conventions are those of lending_metrics.py (rates as fractions, "pts" changes as
fraction differences, flows compared on a per-day rate).

All data is synthetic. See README.md for the synthetic data notice.
"""

from pathlib import Path

import pandas as pd

import lending_metrics as lm
from lending_metrics import compare, flow_compare, in_window, share

NO_CAMPAIGN = "none"                              # filter value / table key for visits with no campaign
NO_CAMPAIGN_NAME = "No campaign (direct / organic)"
STEPS = ["1 Loan amount", "2 Personal details", "3 Employment & income", "4 Bank & income verification",
         "5 Review & submit"]
DEVICES = ["Mobile", "Desktop"]


# =============================================================================
# LOADING AND FILTERS
# =============================================================================

def load_campaigns(data_dir=lm.DATA_DIR):
    """campaigns.csv: Campaign_ID, Campaign Name, Source, Start Date, End Date, Landing Page."""
    return pd.read_csv(Path(data_dir) / "campaigns.csv", encoding="utf-8-sig")


def filter_options(d, campaigns, source=None):
    """Choices for the three filters. Campaigns are limited to the chosen traffic source.

    Returns {"campaign": [(value, name)], "source": [names], "device": [names]}.
    """
    sessions = d["web_sessions"]
    if source:
        sessions = sessions[sessions["Traffic Source"] == source]
    used = set(sessions["Campaign_ID"].dropna())
    names = [(cid, name) for cid, name in zip(campaigns["Campaign_ID"], campaigns["Campaign Name"]) if cid in used]
    if sessions["Campaign_ID"].isna().any():
        names.append((NO_CAMPAIGN, NO_CAMPAIGN_NAME))
    return {"campaign": names,
            "source": sorted(d["web_sessions"]["Traffic Source"].unique()),
            "device": [x for x in DEVICES if x in set(d["web_sessions"]["Device"])]}


def apply_filters(table, filters=None):
    """Keep the rows of a sessions or applications table that match the filters.

    filters: {"campaign": Campaign_ID | NO_CAMPAIGN | None, "source": str | None, "device": str | None};
    None (or a missing key) means "all".
    """
    f = filters or {}
    keep = pd.Series(True, index=table.index)
    if f.get("campaign") == NO_CAMPAIGN:
        keep &= table["Campaign_ID"].isna()
    elif f.get("campaign"):
        keep &= table["Campaign_ID"] == f["campaign"]
    if f.get("source"):
        keep &= table["Traffic Source"] == f["source"]
    if f.get("device"):
        keep &= table["Device"] == f["device"]
    return table[keep]


def _filtered(d, filters):
    return apply_filters(d["web_sessions"], filters), apply_filters(d["applications"], filters)


# =============================================================================
# COUNTS FOR ONE WINDOW
# =============================================================================

def window_counts(sessions, apps, window):
    """All acquisition counts for one (start, end) window, from already-filtered tables."""
    visits = sessions[in_window(sessions["Visit Date"], window)]
    started = apps[in_window(apps["Start Date"], window)]
    return {
        "visits": len(visits),
        "visits_started": int((visits["Application Started"] == "Yes").sum()),
        "starts": len(started),
        "starts_submitted": int((started["Submitted"] == "Yes").sum()),
        "starts_abandoned": int((started["Submitted"] == "No").sum()),
        "starts_approved": int((started["Application Status"] == "Approved").sum()),
        "completed": int(((apps["Submitted"] == "Yes") & in_window(apps["Submit Date"], window)).sum()),
    }


# =============================================================================
# KPIs
# =============================================================================

def kpis(d, period, filters=None):
    """The six Acquisition & Application KPI comparisons for one period and filter choice."""
    sessions, apps = _filtered(d, filters)
    c = lm.both(lambda w: window_counts(sessions, apps, w), period)
    p, l = c["previous"], c["last"]
    return {
        "website_visits": flow_compare(p["visits"], l["visits"], period),
        "visit_to_start": compare(share(p["visits_started"], p["visits"]), share(l["visits_started"], l["visits"]),
                                  "pts", "rate"),
        "applications_started": flow_compare(p["starts"], l["starts"], period),
        "start_to_complete": compare(share(p["starts_submitted"], p["starts"]),
                                     share(l["starts_submitted"], l["starts"]), "pts", "rate"),
        "applications_completed": flow_compare(p["completed"], l["completed"], period),
        "abandoned_applications": flow_compare(p["starts_abandoned"], l["starts_abandoned"], period),
        "counts": c,
    }


# =============================================================================
# DROP-OFF BY STEP
# =============================================================================

def dropoff_by_step(d, period, filters=None):
    """Of the applications started in each period, the share that stopped at each step
    without submitting, per device. One row per (device, step):
    Device, Step, Stopped (current count), Started (current count), Share, Previous share."""
    _, apps = _filtered(d, filters)
    rows = []
    for device in DEVICES:
        dev = apps[apps["Device"] == device]
        cur = dev[in_window(dev["Start Date"], period["current"])]
        prev = dev[in_window(dev["Start Date"], period["comparison"])]
        if cur.empty and prev.empty:
            continue                               # device filtered out
        for step in STEPS:
            stopped = lambda t: int(((t["Submitted"] == "No") & (t["Last Step Reached"] == step)).sum())
            rows.append({"Device": device, "Step": step, "Stopped": stopped(cur), "Started": len(cur),
                         "Share": share(stopped(cur), len(cur)), "Previous share": share(stopped(prev), len(prev))})
    return pd.DataFrame(rows, columns=["Device", "Step", "Stopped", "Started", "Share", "Previous share"])


# =============================================================================
# CAMPAIGN TABLE
# =============================================================================

def campaign_table(d, campaigns, period, filters=None):
    """Current-period totals per campaign (visits with no campaign as one row), largest first.
    Columns: key, Campaign, Source, Visits, Starts, Visit to start, Start to complete, Approved,
    Previous visit to start."""
    sessions, apps = _filtered(d, filters)
    names = dict(zip(campaigns["Campaign_ID"], campaigns["Campaign Name"]))
    key = lambda t: t["Campaign_ID"].fillna(NO_CAMPAIGN)
    rows = []
    for k, visits in sessions.groupby(key(sessions)):
        a = apps[key(apps) == k]
        cur = window_counts(visits, a, period["current"])
        if cur["visits"] == 0 and cur["starts"] == 0:
            continue                               # campaign not running in this period
        prev = window_counts(visits, a, period["comparison"])
        rows.append({
            "key": k, "Campaign": names.get(k, NO_CAMPAIGN_NAME), "Source": visits["Traffic Source"].iloc[0],
            "Visits": cur["visits"], "Starts": cur["starts"],
            "Visit to start": share(cur["visits_started"], cur["visits"]),
            "Start to complete": share(cur["starts_submitted"], cur["starts"]),
            "Approved": cur["starts_approved"],
            "Previous visit to start": share(prev["visits_started"], prev["visits"]),
        })
    table = pd.DataFrame(rows, columns=["key", "Campaign", "Source", "Visits", "Starts", "Visit to start",
                                        "Start to complete", "Approved", "Previous visit to start"])
    return table.sort_values(["Visits", "Campaign"], ascending=[False, True]).reset_index(drop=True)


# =============================================================================
# WEEKLY CONVERSION TREND (all 26 weeks; the page shades the selected periods)
# =============================================================================

def weekly_conversion(d, filters=None):
    """Per week: visits, visit -> start % (by visit week), starts, start -> complete % (by start week)."""
    sessions, apps = _filtered(d, filters)
    weeks = range(lm.WEEKS)
    vw, aw = lm.week_index(sessions["Visit Date"]), lm.week_index(apps["Start Date"])
    visits = vw.value_counts().reindex(weeks, fill_value=0)
    visits_started = (sessions["Application Started"] == "Yes").groupby(vw).sum().reindex(weeks, fill_value=0)
    starts = aw.value_counts().reindex(weeks, fill_value=0)
    submitted = (apps["Submitted"] == "Yes").groupby(aw).sum().reindex(weeks, fill_value=0)
    rate = lambda part, whole: [share(p_, w_) for p_, w_ in zip(part, whole)]
    return pd.DataFrame({
        "Week Start": [lm.START_DATE + pd.Timedelta(weeks=i) for i in weeks],
        "Visits": visits.to_numpy(), "Visit to start": rate(visits_started, visits),
        "Starts": starts.to_numpy(), "Start to complete": rate(submitted, starts),
    })


# =============================================================================
# EVERYTHING THE PAGE NEEDS
# =============================================================================

def acquisition(d, campaigns, period, filters=None):
    """All Acquisition & Application figures for one period and filter choice."""
    return {
        "period": period,
        "filters": dict(filters or {}),
        "kpis": kpis(d, period, filters),
        "dropoff": dropoff_by_step(d, period, filters),
        "campaigns": campaign_table(d, campaigns, period, filters),
        "weekly": weekly_conversion(d, filters),
    }
