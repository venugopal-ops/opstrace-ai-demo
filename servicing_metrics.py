"""
OpsTrace AI - Customer Servicing calculations (Step 7b)

Calculations ONLY - no screen or chart code. The Customer Servicing page asks this file
for numbers; views/servicing_content.py turns them into tiles, rows and chart series.
Checked on its own by dev/check_servicing.py.

It reuses the reporting periods and helpers of lending_metrics.py and reads only the
synthetic interactions and complaints files in data/lending/. It never reads any ANSWER_KEY.md.

Definitions (docs/DESIGN.md section 9.5.4), all after the page filters:
  - Contacts                  contacts (interactions) by Interaction Date (flow)
  - First-contact resolution  "Resolved first contact" / contacts, for the Customer Servicing and
                              Application Support teams only (Collections contacts end in payment
                              outcomes such as "Payment arranged", never "Resolved")
  - Repeat contacts           repeat within 7 days / contacts where repeats are TRACKED (the column
                              is blank for every Collections and Application Support contact).
                              Same definition as the Business Overview card (changed in Step 7b).
  - Resolution time           average Resolution Time (hours) of the contacts in the period
  - Complaints per 1,000      complaints by Complaint Date / contacts x 1,000 (= Overview card)
  - Open complaints now       a point-in-time count: raised on or before the date and not resolved
                              by it (reporting date vs the comparison period's last day)
Filters (Channel, Team, Contact reason) are applied to contacts; complaints are filtered through
the contact they were raised in (every complaint links to one contact, same date and channel).

Conventions are those of lending_metrics.py. All data is synthetic.
"""

import pandas as pd

import lending_metrics as lm
from lending_metrics import compare, flow_compare, in_window, share

FCR_TEAMS = ["Customer Servicing", "Application Support"]
TOP_REASONS = 8                                   # the chart shows the 8 largest reasons + "Other reasons"
OTHER_REASONS = "Other reasons"


# =============================================================================
# FILTERS
# =============================================================================

def filter_options(d):
    """Choices for the three filters: {"channel": [...], "team": [...], "reason": [...]}."""
    ix = d["interactions"]
    return {"channel": ["Voice", "Chat", "Email"] if set(ix["Channel"]) == {"Voice", "Chat", "Email"}
            else sorted(ix["Channel"].unique()),
            "team": sorted(ix["Team"].unique()),
            "reason": sorted(ix["Contact Reason"].unique())}


def apply_filters(ix, filters=None):
    """Keep the contacts matching {"channel", "team", "reason"} (None = all)."""
    f = filters or {}
    keep = pd.Series(True, index=ix.index)
    for key, column in (("channel", "Channel"), ("team", "Team"), ("reason", "Contact Reason")):
        if f.get(key):
            keep &= ix[column] == f[key]
    return ix[keep]


def filtered(d, filters=None):
    """(contacts, complaints) after the filters; complaints follow their linked contact."""
    ix = apply_filters(d["interactions"], filters)
    cp = d["complaints"]
    return ix, cp[cp["Interaction_ID"].isin(ix["Interaction_ID"])]


# =============================================================================
# MEASURES FOR ONE WINDOW / ONE DATE
# =============================================================================

def window_measures(ix, cp, window):
    """Servicing measures for one (start, end) window, from already-filtered tables."""
    x = ix[in_window(ix["Interaction Date"], window)]
    fcr = x[x["Team"].isin(FCR_TEAMS)]
    tracked = x[x["Repeat Contact (7 days)"].notna()]
    return {
        "contacts": len(x),
        "fcr_contacts": len(fcr),
        "resolved_first": int((fcr["Resolution Status"] == "Resolved first contact").sum()),
        "tracked": len(tracked),
        "repeats": int((tracked["Repeat Contact (7 days)"] == "Yes").sum()),
        "resolution_hours": float(x["Resolution Time (hours)"].mean()) if len(x) else float("nan"),
        "complaints": int(in_window(cp["Complaint Date"], window).sum()),
    }


def open_on(cp, day):
    """Complaints open on `day`: raised on or before it and not resolved by it."""
    day = pd.Timestamp(day)
    return cp[(cp["Complaint Date"] <= day) & (cp["Resolved Date"].isna() | (cp["Resolved Date"] > day))]


# =============================================================================
# KPIs
# =============================================================================

def kpis(d, period, filters=None):
    """The six Customer Servicing KPI comparisons for one period and filter choice.
    First-contact resolution and repeat contacts are None when the filters leave no
    contacts they apply to (e.g. the Collections team)."""
    ix, cp = filtered(d, filters)
    m = lm.both(lambda w: window_measures(ix, cp, w), period)
    p, l = m["previous"], m["last"]

    def rate(num, den):
        if not l[den] and not p[den]:
            return None
        return compare(share(p[num], p[den]), share(l[num], l[den]), "pts", "rate")

    per_1000 = lambda s: share(s["complaints"], s["contacts"]) * 1000
    opened = compare(len(open_on(cp, period["comparison"][1])), len(open_on(cp, period["current"][1])),
                     "count", "point in time")
    opened.update(date=period["current"][1], compared_with=period["comparison"][1])
    return {
        "contacts": flow_compare(p["contacts"], l["contacts"], period),
        "first_contact_resolution": rate("resolved_first", "fcr_contacts"),
        "repeat_contacts": rate("repeats", "tracked"),
        "resolution_hours": compare(p["resolution_hours"], l["resolution_hours"], "hours", "average"),
        "complaints_per_1000": compare(per_1000(p), per_1000(l), "count", "rate"),
        "open_complaints_now": opened,
        "measures": m,
    }


# =============================================================================
# BREAKDOWNS
# =============================================================================

def contacts_by_reason(d, period, filters=None):
    """Contacts per reason: the TOP_REASONS largest (current period) and one "Other reasons"
    row for the rest, so the rows add up to all contacts. The comparison period is given as a
    SHARE of its contacts (never as a raw total: the periods can differ in length).
    Columns: Reason, Contacts (current), Share (current), Previous share, Reasons (rows folded in)."""
    ix, _ = filtered(d, filters)
    cur = ix.loc[in_window(ix["Interaction Date"], period["current"]), "Contact Reason"].value_counts()
    prev = ix.loc[in_window(ix["Interaction Date"], period["comparison"]), "Contact Reason"].value_counts()
    reasons = sorted(set(cur.index) | set(prev.index), key=lambda r: (-int(cur.get(r, 0)), r))
    top, rest = reasons[:TOP_REASONS], reasons[TOP_REASONS:]
    groups = [(r, [r]) for r in top] + ([(OTHER_REASONS, rest)] if rest else [])
    rows = []
    for name, members in groups:
        now, before = int(sum(cur.get(r, 0) for r in members)), int(sum(prev.get(r, 0) for r in members))
        rows.append({"Reason": name, "Contacts": now, "Share": share(now, int(cur.sum())),
                     "Previous share": share(before, int(prev.sum())), "Reasons": len(members)})
    return pd.DataFrame(rows, columns=["Reason", "Contacts", "Share", "Previous share", "Reasons"])


def complaint_categories(d, period, filters=None):
    """Complaint categories: Category, Complaints (raised in the current period), Share,
    Previous share (share of the comparison period's complaints - a share, never a raw total,
    as the periods can differ in length), Open now (on the reporting date), Days to resolve
    (average for complaints resolved in the current period). Largest current first."""
    _, cp = filtered(d, filters)
    raised = cp[in_window(cp["Complaint Date"], period["current"])]
    before = cp[in_window(cp["Complaint Date"], period["comparison"])]
    still_open = open_on(cp, period["current"][1])
    resolved = cp[(cp["Status"] == "Resolved") & in_window(cp["Resolved Date"], period["current"])]
    cats = sorted(set(raised["Category"]) | set(still_open["Category"]))
    rows = []
    for c in cats:
        r = resolved.loc[resolved["Category"] == c, "Days to Resolve"]
        n = int((raised["Category"] == c).sum())
        rows.append({"Category": c, "Complaints": n, "Share": share(n, len(raised)),
                     "Previous share": share(int((before["Category"] == c).sum()), len(before)),
                     "Open now": int((still_open["Category"] == c).sum()),
                     "Days to resolve": float(r.mean()) if len(r) else float("nan")})
    table = pd.DataFrame(rows, columns=["Category", "Complaints", "Share", "Previous share", "Open now",
                                        "Days to resolve"])
    return table.sort_values(["Complaints", "Open now", "Category"], ascending=[False, False, True]).reset_index(drop=True)


# =============================================================================
# WEEKLY TRENDS (all 26 weeks; the page shades the selected periods)
# =============================================================================

def weekly(d, filters=None):
    """Per week: contacts, and repeat contacts as a share of tracked contacts."""
    ix, _ = filtered(d, filters)
    weeks = range(lm.WEEKS)
    wk = lm.week_index(ix["Interaction Date"])
    tracked = ix["Repeat Contact (7 days)"].notna()
    t = tracked.groupby(wk).sum().reindex(weeks, fill_value=0)
    r = (ix["Repeat Contact (7 days)"] == "Yes").groupby(wk).sum().reindex(weeks, fill_value=0)
    return pd.DataFrame({
        "Week Start": [lm.START_DATE + pd.Timedelta(weeks=i) for i in weeks],
        "Contacts": wk.value_counts().reindex(weeks, fill_value=0).to_numpy(),
        "Tracked": t.to_numpy().astype(int), "Repeats": r.to_numpy().astype(int),
        "Repeat rate": [share(int(a), int(b)) for a, b in zip(r, t)],
    })


# =============================================================================
# EVERYTHING THE PAGE NEEDS
# =============================================================================

def servicing(d, period, filters=None):
    """All Customer Servicing figures for one period and filter choice."""
    return {
        "period": period,
        "filters": dict(filters or {}),
        "kpis": kpis(d, period, filters),
        "reasons": contacts_by_reason(d, period, filters),
        "complaints": complaint_categories(d, period, filters),
        "weekly": weekly(d, filters),
    }
