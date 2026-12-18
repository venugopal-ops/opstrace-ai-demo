"""
OpsTrace AI - Collections & Recovery content (Step 8a)

Plain Python, no screen code. Turns figures already calculated by collections_metrics.py into
what the Collections & Recovery page shows: filter choices, KPI tiles, chart series, table rows
and labels. It never calculates a business figure; it only chooses wording, labels and which
value goes where. Checked without a browser by dev/check_collections.py.

Facts only: no findings, causes, recommendations, Attention labels or estimates
(those arrive with problem detection, Step 9).

All data is synthetic.
"""

import math

import ui
from views.business_overview_content import chart_key, chart_periods, header_period  # noqa: F401  (shared)

PAGE_TITLE = "Collections & Recovery"
PORTFOLIO_NOTE = "30+ days past due, accounts cured and the bucket chart always cover all accounts"


def _day(d):
    return f"{d.day} {d:%b}"


def _range(window):
    a, b = window
    return f"{a.day}–{b.day} {b:%b}" if (a.year, a.month) == (b.year, b.month) else f"{_day(a)} – {_day(b)}"


def _nan(v):
    return v is None or (isinstance(v, float) and math.isnan(v))


def _nowrap(html):
    return f'<span style="white-space:nowrap">{html}</span>'


def filters_spec(options):
    """Filter-bar definition for ui.filter_bar: Delinquency bucket, Attempt type, Event type."""
    return [
        ("bucket", "All delinquency buckets", [(b, f"{b} days past due") for b in options["bucket"]]),
        ("attempt", "All attempt types", [(t, t) for t in options["attempt"]]),
        ("event", "All event types", [(e, e) for e in options["event"]]),
    ]


def kpi_tiles(c):
    """The six KPI tiles (ui.kpi dictionaries), in the agreed order."""
    k, p = c["kpis"], c["period"]
    dpd, reached, promise = k["past_due_30_plus"], k["customers_reached"], k["promise_rate"]
    kept, collected, cured = k["promises_kept"], k["collected"], k["accounts_cured"]
    return [
        ui.kpi("30+ days past due", dpd["last"], "pct", dpd["change"], "pts", False, previous=dpd["previous"]),
        ui.kpi("Customers reached", reached["last"], "pct", reached["change"], "pts", True, unit="of attempts",
               previous=reached["previous"]),
        ui.kpi("Promise rate", promise["last"], "pct", promise["change"], "pts", True, unit="of reached",
               previous=promise["previous"]),
        ui.kpi("Promises kept", kept["last"], "pct", kept["change"], "pts", True, unit="of due",
               previous=kept["previous"]),
        ui.kpi("Collected", collected["total_last"], "currency", collected["change"], "relative", True,
               note=_range(p["current"])),
        ui.kpi("Accounts cured", cured["last"], "count", cured["change"], "count", True, unit="a week",
               previous=cured["previous"], decimals=0),
    ]


def has_data(c):
    """False when the attempt filters leave no attempts in the current period."""
    return c["kpis"]["measures"]["last"]["attempts"] > 0


def bucket_series(c):
    """The four past-due buckets (Current is named in the subtitle instead, as its bar would dwarf
    the others): (labels, accounts, value labels, hover (share now, share on the comparison date))."""
    t = c["buckets"][c["buckets"]["Bucket"] != "Current"]
    labels = [f"{b} days" for b in t["Bucket"]]
    text = [f"<b>{n:,}</b>  ·  {ui.fmt_value(bal, 'currency')}" for n, bal in zip(t["Accounts"], t["Balance"])]
    return labels, list(t["Accounts"]), text, list(zip(t["Share"], t["Previous share"]))


def buckets_subtitle(c):
    t = c["buckets"]
    current = int(t.loc[t["Bucket"] == "Current", "Accounts"].iloc[0])
    return f"on {_day(c['bucket_snapshot'])} · {current:,} current"     # short: one line at 1280px


def event_rows(c):
    """(headers, rows) for ui.compact_table. Share shows its change in points against the
    comparison period's share underneath (muted: neither direction is better)."""
    headers = ["Event type", "Events", "Share", "Routed", "Days to route", "Pending"]
    rows = []
    for r in c["events"].itertuples(index=False):
        share_now, share_before, routed, days = r[2], r[3], r[4], r[5]
        if _nan(share_before) or _nan(share_now):
            sub = '<span class="ot-sub2">no comparison</span>'
        else:
            sub = _nowrap(ui.change_html(share_now - share_before, "pts", None))
        rows.append([ui.Html(_nowrap(f"<b>{ui._e(r[0])}</b>")), f"{r[1]:,}",
                     ui.Html(f"<b>{'–' if _nan(share_now) else ui.fmt_value(share_now, 'pct')}</b><br>{sub}"),
                     "–" if _nan(routed) else ui.fmt_value(routed, "pct", 0),
                     "–" if _nan(days) else ui.Html(_nowrap(ui.fmt_value(days, "days"))), f"{r[6]:,}"])
    return headers, rows


def events_subtitle(c):
    t = c["events"]
    return f"raised in the period: {int(t['Events'].sum()):,} · waiting to be routed: {int(t['Pending now'].sum()):,}"


def filter_note(filters, options):
    """Short muted text naming the active filters and what they apply to, or None."""
    names = dict(filters_spec(options)[0][2])
    attempt_parts = [names.get(filters["bucket"]) if filters.get("bucket") else None, filters.get("attempt")]
    attempt_parts = [p for p in attempt_parts if p]
    parts = []
    if attempt_parts:
        parts.append(" · ".join(attempt_parts) + " (collection attempts)")
    if filters.get("event"):
        parts.append(f"{filters['event']} (special events table)")
    if not parts:
        return None
    return "Filtered: " + "; ".join(parts) + f" — this page only. {PORTFOLIO_NOTE}."
