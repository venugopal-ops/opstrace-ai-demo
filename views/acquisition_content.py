"""
OpsTrace AI - Acquisition & Application content (Step 6a)

Plain Python, no screen code. Turns figures already calculated by acquisition_metrics.py
into what the Acquisition & Application page shows: filter choices, KPI tiles, the
drop-off chart series, campaign-table rows and chart labels. It never calculates a
business figure; it only chooses wording, labels and which value goes where. Checked
without a browser by dev/check_acquisition.py.

Facts only: no findings, causes, recommendations, Attention labels or estimates
(those arrive with problem detection, Step 9).

All data is synthetic.
"""

import math

import acquisition_metrics as am
import ui
from views.business_overview_content import chart_key, chart_periods, header_period  # noqa: F401  (shared)

PAGE_TITLE = "Acquisition & Application"


def _flow_unit(period):
    return "month to date" if period["mode"] == "mtd" else "a week"


def filters_spec(options):
    """Filter-bar definition for ui.filter_bar: Traffic source, Campaign, Device."""
    return [
        ("source", "All traffic sources", [(s, s) for s in options["source"]]),
        ("campaign", "All campaigns", options["campaign"]),
        ("device", "All devices", [(x, x) for x in options["device"]]),
    ]


def kpi_tiles(a):
    """The six KPI tiles (ui.kpi dictionaries), in the agreed order."""
    k, unit = a["kpis"], _flow_unit(a["period"])
    visits, v2s, starts = k["website_visits"], k["visit_to_start"], k["applications_started"]
    s2c, completed, abandoned = k["start_to_complete"], k["applications_completed"], k["abandoned_applications"]
    flow = lambda label, c, better: ui.kpi(label, c["last"], "count", c["change"], "relative", better, unit=unit,
                                           previous=c["previous"], decimals=0)
    rate = lambda label, c: ui.kpi(label, c["last"], "pct", c["change"], "pts", True, previous=c["previous"])
    return [
        flow("Website visits", visits, None),
        rate("Visit → start", v2s),
        flow("Starts", starts, True),                        # short labels: one line at 1280px
        rate("Start → complete", s2c),
        flow("Completions", completed, True),
        flow(NOT_SUBMITTED, abandoned, False),               # Amendment MR-1 (was "Abandoned starts")
    ]


# Amendment MR-1: the started applications that were not submitted (same count and calculation as before)
NOT_SUBMITTED = "Not submitted"


def starts_identity(a):
    """The note under the tiles: started = submitted + not submitted (same applications), and why
    completions differ. Uses the period totals (rolling tiles show weekly rates)."""
    c = a["kpis"]["counts"]["last"]
    return (f"This period: {c['starts']:,} started = {c['starts_submitted']:,} submitted + "
            f"{c['starts_abandoned']:,} not submitted (the same applications). Completions ({c['completed']:,}) "
            "count applications by submission date instead, so they can include applications started before "
            "the period.")


def has_data(a):
    """False when the chosen filters leave no visits in the current period."""
    return a["kpis"]["counts"]["last"]["visits"] > 0


def dropoff_series(a):
    """One series per device for the grouped bar chart:
    [(device, step labels, current shares, previous shares, stopped counts, started count)]."""
    out = []
    for device, rows in a["dropoff"].groupby("Device", sort=False):
        out.append((device, [s.split(" ", 1)[1] for s in rows["Step"]], list(rows["Share"]),
                    list(rows["Previous share"]), list(rows["Stopped"]), int(rows["Started"].iloc[0])))
    return out


def _pct_or_dash(value):
    return "–" if value is None or (isinstance(value, float) and math.isnan(value)) else ui.fmt_value(value, "pct")


def campaign_rows(a):
    """(headers, rows) for ui.compact_table. The visit -> start cell shows its change vs the
    comparison period underneath, or 'no comparison' for a campaign that was not running."""
    headers = ["Campaign", "Source", "Visits", "Starts", "Visit → start", "Start → complete", "Approved"]
    rows = []
    for r in a["campaigns"].itertuples(index=False):
        rate, prev = r[5], r[8]
        if isinstance(prev, float) and math.isnan(prev):
            sub = '<span class="ot-sub2">no comparison</span>'
        else:
            sub = ui.change_html(rate - prev, "pts", True)
        rows.append([ui.Html(f"<b>{ui._e(r.Campaign)}</b>"), r.Source, f"{r.Visits:,}", f"{r.Starts:,}",
                     ui.Html(f"<b>{_pct_or_dash(rate)}</b><br>{sub}"), _pct_or_dash(r[6]), f"{r.Approved:,}"])
    return headers, rows


def campaign_subtitle(period):
    return f"{period['label']} · totals · approved = of these applications, approved by 22 Nov"


def dropoff_subtitle(period):
    return f"{period['label']} · % of applications started that stopped at each step"


def filter_note(filters, options):
    """Short muted text naming the active filters, or None when nothing is filtered."""
    names = dict(options["campaign"])
    parts = [filters["source"], names.get(filters["campaign"]) if filters.get("campaign") else None,
             filters["device"]]
    parts = [p for p in parts if p]
    return ("Filtered: " + " · ".join(parts) + " — this page only") if parts else None
