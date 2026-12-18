"""
OpsTrace AI - Quality Insights content (Step 8b restyle)

Plain Python, no screen code. Turns the figures already calculated by analysis.py
(compare_windows, weekly_trend) into what the restyled Quality Insights page shows: KPI
tiles, the counts table, small-sample notes, chart windows and labels. It never calculates
a figure; it only chooses wording, labels and which value goes where. Checked without a
browser by dev/check_quality_page.py.

The page keeps its own fixed windows (Last 4 weeks vs previous 8 weeks, from analysis.py);
the app-wide reporting-period setting does not apply to it.

All data is synthetic.
"""

import math

import pandas as pd

import analysis as a
import ui

PAGE_TITLE = "Quality Insights"
ALL_CTQ = "All CTQs"            # short: the filter drop-downs are about 150px wide at 1280px
ALL_RISK = "All risk items"
LAST_4_LABEL = f"{a.LAST_4_START.day} {a.LAST_4_START:%b} – {a.LAST_4_END.day} {a.LAST_4_END:%b %Y}"
PREVIOUS_8_LABEL = f"{a.PREVIOUS_8_START.day} {a.PREVIOUS_8_START:%b} – {a.PREVIOUS_8_END.day} {a.PREVIOUS_8_END:%b %Y}"
SYNTHETIC_NOTICE = ("Synthetic data notice: All data is synthetic. Names are fictional. LOBs, contact reasons, "
                    "channels, and risk-item applicability rules are prototype assumptions. They do not represent "
                    "any actual company's policy, process, people, or performance.")
SCORE_NOTE = ("Scores range from 1.00 to 3.00. Final Score is 0 when any applicable risk item fails, so a growing gap "
              "means compliance failures are pulling scores down.")


def _nan(v):
    return v is None or (isinstance(v, float) and math.isnan(v))


def header_period():
    """Header text: the fixed windows (this page does not follow the app-wide period setting)."""
    return f"<b>Last 4 weeks: {LAST_4_LABEL}</b> · vs previous 8 weeks ({PREVIOUS_8_LABEL}) · fixed windows"


def kpi_tiles(comparison):
    """Six KPI tiles (ui.kpi dictionaries): the three QA rates and the three scores, straight
    from analysis.compare_windows. Rates: lower is better. Scores: higher is better; gap: lower."""
    def rate_tile(key, label, unit):
        m = comparison[key]
        last, previous = m["last_4"]["rate"], m["previous_8"]["rate"]
        return ui.kpi(label, None if _nan(last) else last, "pct", None if _nan(m["change"]) else m["change"], "pts",
                      False, unit=unit, previous=None if _nan(previous) else previous)

    s_last, s_prev = comparison["scores"]["last_4"], comparison["scores"]["previous_8"]

    def score_tile(key, label, better):
        last, previous = s_last[key], s_prev[key]
        change = last - previous
        return ui.kpi(label, None if _nan(last) else last, "score", None if _nan(change) else change, "score", better,
                      previous=None if _nan(previous) else previous)

    return [
        rate_tile("ctq_poor", "Poor quality ratings", "of ratings (CTQ)"),             # MR-3 label (Q1)
        rate_tile("risk_fail", "Risk item failures", "of checks"),
        rate_tile("risk_exception", "Risk exceptions", "share of evaluations"),       # MR-3 label (Q2)
        score_tile("avg_evaluation_score", "Evaluation score", True),
        score_tile("avg_final_score", "Final score", True),
        score_tile("score_gap", "Score gap", False),
    ]


def _count(info, label):
    rate = "–" if _nan(info["rate"]) else f"{info['rate']:.1%}"
    return f"{info['count']:,} of {info['denominator']:,} {label} ({rate})"


def counts_rows(comparison, ctq_category=None, risk_item=None):
    """(headers, rows) for ui.compact_table: the counts behind each tile, both windows."""
    names = {
        "ctq_poor": "Poor quality rating rate (CTQ)" + (f" – {ctq_category}" if ctq_category else ""),   # MR-3 (Q1)
        "risk_fail": "Risk Item Failure Rate" + (f" – {risk_item}" if risk_item else ""),
        "risk_exception": "Evaluation-Level Risk Exception Rate",
    }
    rows = []
    for key, name in names.items():
        m = comparison[key]
        rows.append([ui.Html(f"<b>{ui._e(name)}</b>"), _count(m["last_4"], m["denominator_label"]),
                     _count(m["previous_8"], m["denominator_label"])])
    s = comparison["scores"]
    rows.append([ui.Html("<b>Evaluations (score averages)</b>"), f"{s['last_4']['evaluations']:,} evaluations",
                 f"{s['previous_8']['evaluations']:,} evaluations"])
    return ["Measure", f"Last 4 weeks ({LAST_4_LABEL})", f"Previous 8 weeks ({PREVIOUS_8_LABEL})"], rows


def low_volume_notes(comparison):
    """The small-sample notes (same rule and wording as before the restyle)."""
    notes = []
    for key in ("ctq_poor", "risk_fail", "risk_exception"):
        m = comparison[key]
        if m["low_volume"]:
            notes.append(f"Small sample ({m['name']}): fewer than {a.LOW_VOLUME_MIN} {m['denominator_label']} in at "
                         "least one window. Interpret with caution.")
    if comparison["scores"]["low_volume"]:
        notes.append(f"Small sample: fewer than {a.LOW_VOLUME_MIN} evaluations in at least one window. "
                     "Interpret score averages with caution.")
    return notes


def chart_windows():
    """Chart shading, exactly as before the restyle: points sit on each week's Monday, so each
    window runs from half a week before its first Monday to half a week after its last."""
    half = pd.Timedelta(days=3.5)
    return ((a.PREVIOUS_8_START - half, a.LAST_4_START - half),
            (a.LAST_4_START - half, a.LAST_4_END - pd.Timedelta(days=6) + half))


def chart_titles(ctq_category=None, risk_item=None):
    return {"ctq": "Poor quality rating rate (CTQ)" + (f" – {ctq_category}" if ctq_category else ""),   # MR-3 (Q1)
            "risk": "Risk item failure rate" + (f" – {risk_item}" if risk_item else ""),
            "exception": "Evaluation-level risk exception rate",
            "scores": "Average evaluation score vs final score"}


def filter_note(shown, total):
    return (f"Showing {shown:,} of {total:,} evaluations · Risk exceptions always count all six risk items, so the "
            "risk-item filter does not change them · An empty filter means everything is included")
