"""
OpsTrace AI - Underwriting & Decisioning content (Step 6b)

Plain Python, no screen code. Turns figures already calculated by underwriting_metrics.py
into what the Underwriting & Decisioning page shows: filter choices, KPI tiles, chart
series and labels. It never calculates a business figure; it only chooses wording,
labels and which value goes where. Checked without a browser by dev/check_underwriting.py.

Facts only: no findings, causes, recommendations, Attention labels or estimates
(those arrive with problem detection, Step 9).

All data is synthetic.
"""

import ui
import underwriting_metrics as um
from views.business_overview_content import chart_key, chart_periods, header_period  # noqa: F401  (shared)

PAGE_TITLE = "Underwriting & Decisioning"


def _day(d):
    return f"{d.day} {d:%b}"


def _flow_unit(period):
    return "month to date" if period["mode"] == "mtd" else "a week"


def filters_spec(options):
    """Filter-bar definition for ui.filter_bar: Traffic source, Device, Verification type."""
    return [
        ("source", "All traffic sources", [(s, s) for s in options["source"]]),
        ("device", "All devices", [(x, x) for x in options["device"]]),
        ("verification", "All verification types",
         [(v, f"{v} check" if v in um.CHECKS else v) for v in options["verification"]]),
    ]


def kpi_tiles(u):
    """The six KPI tiles (ui.kpi dictionaries), in the agreed order."""
    k, p = u["kpis"], u["period"]
    dec, rate, pend = k["decisions"], k["approval_rate"], k["pending_now"]
    manual, review, ttd = k["manual_review_share"], k["review_turnaround"], k["time_to_decision"]
    return [
        ui.kpi("Decisions", dec["last"], "count", dec["change"], "relative", None, unit=_flow_unit(p),
               previous=dec["previous"], decimals=0),
        ui.kpi("Approval rate", rate["last"], "pct", rate["change"], "pts", True, unit="of decisions",
               previous=rate["previous"]),
        ui.kpi("Pending now", pend["last"], "count", pend["change"], "count", False, unit=f"on {_day(pend['date'])}",
               note=f"vs {pend['previous']:,} on {_day(pend['compared_with'])}"),
        ui.kpi("Manual reviews", manual["last"], "pct", manual["change"], "pts", None, unit="of decisions",
               previous=manual["previous"]),
        ui.kpi("Manual review turnaround", review["last"], "days", review["change"], "days", False,   # MR-3 label
               previous=review["previous"]),
        ui.kpi("Time to decision", ttd["last"], "days", ttd["change"], "days", False, previous=ttd["previous"]),
    ]


def has_data(u):
    """False when the chosen filters leave no decisions and nothing pending in the current period."""
    k = u["kpis"]
    return k["measures"]["last"]["decisions"] > 0 or k["pending"]["last"]["total"] > 0


def pending_subtitle(u):
    p = u["kpis"]["pending"]
    return (f"on {p['last']['date'].day} {p['last']['date']:%b %Y}, the reporting date · {p['last']['total']:,} "
            f"applications · compared with {p['previous']['total']:,} on {_day(p['previous']['date'])}")


def age_series(u):
    """(bucket names, counts now, counts on the comparison date) - each adds up to its total."""
    p = u["kpis"]["pending"]
    names = [name for name, *_ in um.AGE_BUCKETS]
    return names, [p["last"]["ages"][n] for n in names], [p["previous"]["ages"][n] for n in names]


def reason_series(u):
    """(reasons, counts now, counts on the comparison date), largest now first.
    Only applications pending on each date are counted."""
    p = u["kpis"]["pending"]
    reasons = list(p["last"]["reasons"])
    return reasons, [p["last"]["reasons"][r] for r in reasons], [p["previous"]["reasons"].get(r, 0) for r in reasons]


def decline_series(u):
    """(reasons, current shares, previous shares, current counts), largest first."""
    t = u["decline_reasons"]
    t = t[t["Declines"] > 0]
    return list(t["Reason"]), list(t["Share"]), list(t["Previous share"]), list(t["Declines"])


def decline_subtitle(u):
    declines = u["kpis"]["measures"]["last"]["declined"]
    return f"{u['period']['label']} · % of {declines:,} declines"


def filter_note(filters, options):
    """Short muted text naming the active filters, or None when nothing is filtered."""
    labels = dict(filters_spec(options)[2][2])
    parts = [filters.get("source"), filters.get("device"),
             labels.get(filters["verification"]) if filters.get("verification") else None]
    parts = [p for p in parts if p]
    return ("Filtered: " + " · ".join(parts) + " — this page only") if parts else None
