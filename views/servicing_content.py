"""
OpsTrace AI - Customer Servicing content (Step 7b)

Plain Python, no screen code. Turns figures already calculated by servicing_metrics.py into
what the Customer Servicing page shows: filter choices, KPI tiles, chart series, table rows
and labels. It never calculates a business figure; it only chooses wording, labels and which
value goes where. Checked without a browser by dev/check_servicing.py.

Facts only: no findings, causes, recommendations, Attention labels or estimates
(those arrive with problem detection, Step 9).

All data is synthetic.
"""

import math

import ui
from views.business_overview_content import chart_key, chart_periods, header_period  # noqa: F401  (shared)

PAGE_TITLE = "Customer Servicing"
FCR_NOT_AVAILABLE = "n/a for this team"        # short: one tile line at 1280px
REPEAT_NOT_AVAILABLE = "n/a: not tracked"
REPEAT_CHART_NOT_AVAILABLE = ("Repeat contacts are recorded for the Customer Servicing team only, so there is "
                              "no repeat-contact trend for these contacts.")


def _day(d):
    return f"{d.day} {d:%b}"


def _flow_unit(period):
    return "month to date" if period["mode"] == "mtd" else "a week"


def _nan(v):
    return v is None or (isinstance(v, float) and math.isnan(v))


def filters_spec(options):
    """Filter-bar definition for ui.filter_bar: Channel, Team, Contact reason."""
    return [
        ("channel", "All channels", [(c, c) for c in options["channel"]]),
        ("team", "All teams", [(t, t) for t in options["team"]]),
        ("reason", "All contact reasons", [(r, r) for r in options["reason"]]),
    ]


def kpi_tiles(s):
    """The six KPI tiles (ui.kpi dictionaries), in the agreed order."""
    k, p = s["kpis"], s["period"]
    contacts, fcr, repeat = k["contacts"], k["first_contact_resolution"], k["repeat_contacts"]
    hours, per_1000, opened = k["resolution_hours"], k["complaints_per_1000"], k["open_complaints_now"]

    def rate(label, c, better, unit, missing):
        if c is None:
            return ui.kpi(label, None, "pct", None, "pts", better, note=missing)
        return ui.kpi(label, c["last"], "pct", c["change"], "pts", better, unit=unit, previous=c["previous"])

    return [
        ui.kpi("Contacts", contacts["last"], "count", contacts["change"], "relative", None, unit=_flow_unit(p),
               previous=contacts["previous"], decimals=0),
        rate("Resolved first time", fcr, True, "servicing teams", FCR_NOT_AVAILABLE),
        rate("Repeat contacts", repeat, False, "of tracked", REPEAT_NOT_AVAILABLE),
        ui.kpi("Resolution time", hours["last"], "hours", hours["change"], "hours", False, previous=hours["previous"]),
        ui.kpi("Complaints", per_1000["last"], "count", per_1000["change"], "count", False, unit="per 1,000 contacts",
               previous=per_1000["previous"], decimals=1, change_decimals=1),
        ui.kpi("Open complaints", opened["last"], "count", opened["change"], "count", False,
               unit=f"on {_day(opened['date'])}", note=f"vs {opened['previous']:,} on {_day(opened['compared_with'])}"),
    ]


def has_data(s):
    """False when the chosen filters leave no contacts in the current period."""
    return s["kpis"]["measures"]["last"]["contacts"] > 0


def reason_series(s):
    """(labels, current contacts, hover (share now, share in the comparison period)).
    "Other reasons" says how many reasons it folds in."""
    t = s["reasons"]
    labels = [f"{r} ({n} reasons)" if n > 1 else r for r, n in zip(t["Reason"], t["Reasons"])]
    return labels, list(t["Contacts"]), list(zip(t["Share"], t["Previous share"]))


FEW_REASONS = 3     # at or below this many bars (e.g. Team = Collections: only "Past-due payment"),
                    # the chart uses its compact style with fuller value labels


def reason_value_labels(s):
    """Text written at the end of each reason bar. With only a few bars there is room for the
    share as well (e.g. "409 contacts · 100% of these contacts"); otherwise just the count.
    Wording only: the counts and shares come from servicing_metrics."""
    t = s["reasons"]
    if len(t) <= FEW_REASONS:
        return [f"<b>{n:,} contacts</b>  ·  {ui.fmt_value(sh, 'pct', 0)} of these contacts"
                for n, sh in zip(t["Contacts"], t["Share"])]
    return [f"{n:,}" for n in t["Contacts"]]


def reasons_subtitle(s):
    return f"{s['kpis']['measures']['last']['contacts']:,} contacts in the period"   # short: one line at 1280px


def complaint_rows(s):
    """(headers, rows) for ui.compact_table. Share shows its change in points against the
    comparison period's share underneath (muted: neither direction is better)."""
    headers = ["Category", "Raised", "Share", "Open now", "Days to resolve"]   # short headers: fits at 1280px
    rows = []
    for r in s["complaints"].itertuples(index=False):
        share_now, share_before = r[2], r[3]
        if _nan(share_before) or _nan(share_now):
            sub = '<span class="ot-sub2">no comparison</span>'
        else:
            sub = f'<span style="white-space:nowrap">{ui.change_html(share_now - share_before, "pts", None)}</span>'
        days = r[5]
        rows.append([ui.Html(f"<b>{ui._e(r.Category)}</b>"), f"{r.Complaints:,}",
                     ui.Html(f"<b>{'–' if _nan(share_now) else ui.fmt_value(share_now, 'pct')}</b><br>{sub}"),
                     f"{r[4]:,}", "–" if _nan(days) else ui.Html(f'<span style="white-space:nowrap">'
                                                                    f'{ui.fmt_value(days, "days")}</span>')])
    return headers, rows


def complaints_subtitle(s):
    k = s["kpis"]
    return (f"raised in the period: {k['measures']['last']['complaints']:,} · "
            f"open on {_day(k['open_complaints_now']['date'])}: {k['open_complaints_now']['last']:,}")


def filter_note(filters):
    """Short muted text naming the active filters, or None when nothing is filtered."""
    parts = [p for p in (filters.get("channel"), filters.get("team"), filters.get("reason")) if p]
    return ("Filtered: " + " · ".join(parts) + " — this page only") if parts else None
