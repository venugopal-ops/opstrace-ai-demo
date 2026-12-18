"""
OpsTrace AI - Funding content (Step 7a)

Plain Python, no screen code. Turns figures already calculated by funding_metrics.py into
what the Funding page shows: filter choices, KPI tiles, chart series and labels. It never
calculates a business figure; it only chooses wording, labels and which value goes where.
Checked without a browser by dev/check_funding.py.

Facts only: no findings, causes, recommendations, Attention labels or estimates
(those arrive with problem detection, Step 9).

All data is synthetic.
"""

import ui
from views.business_overview_content import chart_key, chart_periods, header_period  # noqa: F401  (shared)

PAGE_TITLE = "Funding"
ACCEPT_NOT_AVAILABLE = "n/a: method filtered"      # short enough for one tile line at 1280px


def _day(d):
    return f"{d.day} {d:%b}"


def _range(window):
    a, b = window
    return f"{a.day}–{b.day} {b:%b}" if (a.year, a.month) == (b.year, b.month) else f"{_day(a)} – {_day(b)}"


def _flow_unit(period):
    return "month to date" if period["mode"] == "mtd" else "a week"


def filters_spec(options):
    """Filter-bar definition for ui.filter_bar: Disbursement method, Loan purpose."""
    return [
        ("method", "All payment methods", [(m, m) for m in options["method"]]),
        ("purpose", "All loan purposes", [(p, p) for p in options["purpose"]]),
    ]


# Amendment MR-1: what Funding success counts (calculation unchanged)
SUCCESS_UNIT = "of final outcomes"
SUCCESS_NOTE = ("Funding success counts loans that reached a final outcome in the period (funded, failed or "
                "cancelled). Loans still in progress and offers never accepted are excluded. Business Overview's "
                "Approved → Funded follows approvals instead.")


def kpi_tiles(f):
    """The six KPI tiles (ui.kpi dictionaries), in the agreed order."""
    k, p = f["kpis"], f["period"]
    acc, funded, amount = k["offers_accepted"], k["loans_funded"], k["new_loan_funding"]
    success, days, progress = k["funding_success"], k["days_to_fund"], k["in_progress_now"]
    if acc is None:
        accepted = ui.kpi("Offers accepted", None, "pct", None, "pts", True, note=ACCEPT_NOT_AVAILABLE)
    else:
        accepted = ui.kpi("Offers accepted", acc["last"], "pct", acc["change"], "pts", True,
                          unit=f"approved to {_day(acc['approved_to'])}", previous=acc["previous"])
    return [
        accepted,
        ui.kpi("Loans funded", funded["last"], "count", funded["change"], "relative", True, unit=_flow_unit(p),
               previous=funded["previous"], decimals=0),
        ui.kpi("New loan funding", amount["total_last"], "currency", amount["change"], "relative", True,
               note=_range(p["current"])),
        ui.kpi("Funding success", success["last"], "pct", success["change"], "pts", True, unit=SUCCESS_UNIT,
               previous=success["previous"]),                # Amendment MR-1: of loans with a final outcome
        ui.kpi("Days to fund", days["last"], "days", days["change"], "days", False, previous=days["previous"]),
        ui.kpi("In progress now", progress["last"], "count", progress["change"], "count", None,
               unit=f"on {_day(progress['date'])}",
               note=f"vs {progress['previous']:,} on {_day(progress['compared_with'])}"),
    ]


def has_data(f):
    """False when the chosen filters leave nothing funded, finished or in progress."""
    k = f["kpis"]
    return k["measures"]["last"]["finished"] > 0 or k["in_progress_now"]["last"] > 0


def method_series(f):
    """(methods, current days, previous days, current funded counts)."""
    t = f["days_by_method"]
    return list(t["Method"]), list(t["Days"]), list(t["Previous days"]), list(t["Funded"])


def method_labels(f):
    """Axis labels for the days-by-method chart: the full method name, with the number of
    loans funded in the period underneath (so each average has its context)."""
    _, _, _, counts = method_series(f)
    return [f"{m}<br><span style='color:{ui.INK_3};font-size:11.5px'>{n:,} loan{'s' if n != 1 else ''} funded</span>"
            for m, n in zip(f["days_by_method"]["Method"], counts)]


def failure_series(f):
    """(labels "Reason (failed|cancelled)", current counts, hover pairs (per week now, per week in
    the comparison period)), largest first. The comparison is per week because the two periods
    can differ in length."""
    t = f["failure_reasons"]
    labels = [f"{r} ({s.lower()})" for r, s in zip(t["Reason"], t["Status"])]
    return labels, list(t["Count"]), list(zip(t["Per week"], t["Previous per week"]))


def failures_subtitle(f):
    m = f["kpis"]["measures"]["last"]
    return f"{m['failed']:,} failed · {m['cancelled']:,} cancelled in the period"   # short: one line at 1280px


def method_subtitle(f):
    return f"{f['period']['label']} · average days from approval to funding, loans funded in the period"


def filter_note(filters):
    """Short muted text naming the active filters, or None when nothing is filtered."""
    parts = [p for p in (filters.get("method"), filters.get("purpose")) if p]
    return ("Filtered: " + " · ".join(parts) + " — this page only") if parts else None
