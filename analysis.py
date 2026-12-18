"""
OpsTrace AI - Quality Insights calculations (Step 2 formulas; data switched in Step 3c)

This file contains ONLY calculations - no screen or chart code. The Quality
Insights page asks this file for numbers and displays them. Keeping the two
apart means the numbers can be checked on their own, and later steps reuse
exactly the same calculations.

Data (Step 3c): the page reads the linked QA file, data/lending/qa_evaluations.csv,
whose reviews are linked to synthetic conversations, synthetic loans or
applications, and fictional evaluators. The original QA file,
data/qa_evaluations.csv, is kept unchanged (ORIGINAL_DATA_PATH) so it can still be
checked on its own. The formulas are the same for both files.

Note: switching files changes the page's figures (for example, the Poor rating
rate in the last 4 weeks moves from 10.4% to 8.7%). That is because a different
synthetic dataset is being measured - it is NOT a change in business performance.

This file never reads any ANSWER_KEY.md.

All data is synthetic. See README.md for the synthetic data notice.
"""

from pathlib import Path

import pandas as pd


# =============================================================================
# SETTINGS
# =============================================================================

DATA_PATH = Path("data") / "lending" / "qa_evaluations.csv"   # used by the app (Step 3c)
ORIGINAL_DATA_PATH = Path("data") / "qa_evaluations.csv"     # original QA file, kept for independent checks

# Fixed comparison windows (as agreed).
LAST_4_START = pd.Timestamp("2026-10-26")
LAST_4_END = pd.Timestamp("2026-11-22")
PREVIOUS_8_START = pd.Timestamp("2026-08-31")
PREVIOUS_8_END = pd.Timestamp("2026-10-25")

LAST_4 = "Last 4 weeks"
PREVIOUS_8 = "Previous 8 weeks"
EARLIER = "Earlier"

# Low-volume warning: shown when a metric's denominator is below this number
# in either comparison window.
LOW_VOLUME_MIN = 30

CTQ_CATEGORIES = [
    "Active Listening",
    "Product Knowledge",
    "Issue Diagnosis & Resolution",
    "Positive Experience",
    "Education",
    "Negotiation",
]
RISK_ITEMS = [
    "Consumer Authentication",
    "Demographics Verification",
    "Payment Related Misses",
    "Account Documentation",
    "Disposition Codes",
    "Do-not-Contact",
]

# The three headline metrics: display name and what their denominator counts.
METRICS = {
    "ctq_poor": {
        "name": "CTQ Poor Rating Rate",
        "denominator": "CTQ ratings",
    },
    "risk_fail": {
        "name": "Risk Item Failure Rate",
        "denominator": "applicable risk checks",
    },
    "risk_exception": {
        "name": "Evaluation-Level Risk Exception Rate",
        "denominator": "evaluations",
    },
}


def ctq_col(category):
    return "CTQ - " + category


def risk_col(item):
    return "Risk - " + item


def rate(count, denominator):
    """A share such as 0.075 (= 7.5%). Empty groups give 'not a number'."""
    return count / denominator if denominator else float("nan")


# =============================================================================
# LOADING AND FILTERING
# =============================================================================

def load_data(path=DATA_PATH):
    """Read the CSV and add two helper columns: Week Start and Window."""
    df = pd.read_csv(path, encoding="utf-8-sig", parse_dates=["Review Date"])
    # Week Start = the Monday of each review's week.
    df["Week Start"] = df["Review Date"] - pd.to_timedelta(df["Review Date"].dt.day_of_week, unit="D")
    df["Window"] = EARLIER
    df.loc[df["Review Date"].between(PREVIOUS_8_START, PREVIOUS_8_END), "Window"] = PREVIOUS_8
    df.loc[df["Review Date"].between(LAST_4_START, LAST_4_END), "Window"] = LAST_4
    return df


def filter_data(df, supervisors=None, agents=None, lobs=None, channels=None):
    """Keep only the rows matching the chosen filters. Empty = no filter."""
    for column, chosen in [
        ("Supervisor Name", supervisors),
        ("Agent Name", agents),
        ("LOB / Campaign", lobs),
        ("Channel", channels),
    ]:
        if chosen:
            df = df[df[column].isin(chosen)]
    return df


# =============================================================================
# THE METRICS
# =============================================================================

def ctq_poor_counts(df, category=None):
    """(Poor ratings, CTQ ratings given) - one category, or all six if None."""
    columns = [ctq_col(category)] if category else [ctq_col(c) for c in CTQ_CATEGORIES]
    ratings = df[columns]
    return int((ratings == 1).sum().sum()), int(ratings.notna().sum().sum())


def risk_fail_counts(df, item=None):
    """(Fails, applicable checks) - N/A excluded. One item, or all six if None."""
    columns = [risk_col(item)] if item else [risk_col(i) for i in RISK_ITEMS]
    statuses = df[columns]
    fails = int((statuses == "Fail").sum().sum())
    applicable = int(statuses.isin(["Pass", "Fail"]).sum().sum())
    return fails, applicable


def risk_exception_counts(df):
    """(Evaluations with any applicable fail, evaluations).

    Always looks at all six risk items, so the risk-item filter does not apply.
    """
    return int((df["Risk Exception Flag"] == "Yes").sum()), len(df)


def summarize(df, ctq_category=None, risk_item=None):
    """All headline numbers for one group of evaluations."""
    result = {}
    for key, (count, denominator) in {
        "ctq_poor": ctq_poor_counts(df, ctq_category),
        "risk_fail": risk_fail_counts(df, risk_item),
        "risk_exception": risk_exception_counts(df),
    }.items():
        result[key] = {"count": count, "denominator": denominator, "rate": rate(count, denominator)}

    evaluations = len(df)
    avg_evaluation = df["Evaluation Score"].mean() if evaluations else float("nan")
    avg_final = df["Final Score"].mean() if evaluations else float("nan")
    result["scores"] = {
        "evaluations": evaluations,
        "avg_evaluation_score": avg_evaluation,
        "avg_final_score": avg_final,
        "score_gap": avg_evaluation - avg_final,
    }
    return result


def compare_windows(df, ctq_category=None, risk_item=None):
    """Last 4 weeks vs previous 8 weeks, with a low-volume warning per metric.

    The warning uses each metric's own denominator:
      CTQ Poor Rating Rate        -> CTQ ratings
      Risk Item Failure Rate      -> applicable risk checks
      Evaluation-Level Exception  -> evaluations
      Scores                      -> evaluations
    """
    last = summarize(df[df["Window"] == LAST_4], ctq_category, risk_item)
    previous = summarize(df[df["Window"] == PREVIOUS_8], ctq_category, risk_item)

    comparison = {}
    for key, info in METRICS.items():
        comparison[key] = {
            "name": info["name"],
            "denominator_label": info["denominator"],
            "last_4": last[key],
            "previous_8": previous[key],
            "change": last[key]["rate"] - previous[key]["rate"],   # e.g. 0.012 = +1.2 points
            "low_volume": min(last[key]["denominator"], previous[key]["denominator"]) < LOW_VOLUME_MIN,
        }
    comparison["scores"] = {
        "last_4": last["scores"],
        "previous_8": previous["scores"],
        "low_volume": min(last["scores"]["evaluations"], previous["scores"]["evaluations"]) < LOW_VOLUME_MIN,
    }
    return comparison


def weekly_trend(df, ctq_category=None, risk_item=None, all_weeks=None):
    """One row per week with every metric and its count (for the charts).

    all_weeks: the full list of Week Start dates, so weeks with no matching
    evaluations still appear (as gaps) instead of disappearing.
    """
    rows = []
    weeks = all_weeks if all_weeks is not None else sorted(df["Week Start"].unique())
    for week in weeks:
        week_df = df[df["Week Start"] == week]
        s = summarize(week_df, ctq_category, risk_item)
        rows.append({
            "Week Start": pd.Timestamp(week),
            "Evaluations": s["scores"]["evaluations"],
            "CTQ Poor Ratings": s["ctq_poor"]["count"],
            "CTQ Ratings": s["ctq_poor"]["denominator"],
            "CTQ Poor Rating Rate": s["ctq_poor"]["rate"],
            "Risk Fails": s["risk_fail"]["count"],
            "Applicable Risk Checks": s["risk_fail"]["denominator"],
            "Risk Item Failure Rate": s["risk_fail"]["rate"],
            "Risk Exceptions": s["risk_exception"]["count"],
            "Evaluation-Level Risk Exception Rate": s["risk_exception"]["rate"],
            "Avg Evaluation Score": s["scores"]["avg_evaluation_score"],
            "Avg Final Score": s["scores"]["avg_final_score"],
            "Score Gap": s["scores"]["score_gap"],
        })
    trend = pd.DataFrame(rows)
    trend["Window"] = EARLIER
    trend.loc[trend["Week Start"].between(PREVIOUS_8_START, PREVIOUS_8_END), "Window"] = PREVIOUS_8
    trend.loc[trend["Week Start"].between(LAST_4_START, LAST_4_END), "Window"] = LAST_4
    return trend


# =============================================================================
# QUICK OVERVIEW (runs only when this file is run directly)
# =============================================================================

if __name__ == "__main__":
    data = load_data()
    print(f"Loaded {len(data):,} evaluations, "
          f"{data['Review Date'].min():%d %b %Y} to {data['Review Date'].max():%d %b %Y}")
    print(f"Window sizes: {LAST_4} = {(data['Window'] == LAST_4).sum():,} evaluations, "
          f"{PREVIOUS_8} = {(data['Window'] == PREVIOUS_8).sum():,} evaluations")
    overview = compare_windows(data)
    for key in METRICS:
        m = overview[key]
        print(f"  {m['name']:38} {m['previous_8']['rate']:6.2%} -> {m['last_4']['rate']:6.2%}"
              f"  ({m['change'] * 100:+.2f} points; {m['last_4']['denominator']:,} {m['denominator_label']})")
    s = overview["scores"]
    print(f"  Avg Evaluation Score {s['previous_8']['avg_evaluation_score']:.2f} -> "
          f"{s['last_4']['avg_evaluation_score']:.2f}, Avg Final Score "
          f"{s['previous_8']['avg_final_score']:.2f} -> {s['last_4']['avg_final_score']:.2f}")
