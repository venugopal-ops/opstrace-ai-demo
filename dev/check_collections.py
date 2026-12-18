"""
OpsTrace AI - Collections & Recovery checks (developer tool, Step 8a)

Checks collections_metrics.py and views/collections_content.py in BOTH reporting modes,
without a browser:
  1. Independent recalculation: every KPI is worked out again here with plain pandas, straight
     from the CSV files and with the period dates typed in by hand, unfiltered and for several
     attempt filters. Collected is counted on the day the money was received.
  2. Cures: rebuilt independently, one account at a time, and shown per weekly snapshot.
  3. Delinquency buckets and pending events: rebuilt independently for both dates.
  4. Filter consistency: buckets and attempt types add up to the total; portfolio figures are
     the same whatever the attempt filters; the event filter only changes the events table.
  5. Consistency with the Business Overview (30+ days past due, promises kept, assistance
     routing time).
  6. Page content: tile order, units, colour directions; no findings, causes,
     recommendations, Attention labels or estimates.
  7. Safety: no answer key in the new code; analysis.py and the Quality Insights page
     unchanged since the last commit; no data file changed.

It never opens an answer key and writes nothing.

Run from the project folder:
    .\\.venv\\Scripts\\python.exe -B dev/check_collections.py
"""

import ast
import math
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import collections_metrics as cm  # noqa: E402
import lending_metrics as lm  # noqa: E402
from views import collections_content as content  # noqa: E402

results = []


def check(group, name, ok, detail=""):
    results.append((group, bool(ok), name, detail))


def close(a, b):
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    return math.isclose(float(a), float(b), rel_tol=0, abs_tol=1e-9)


# ---- Independent inputs: plain CSV reads, dates typed in by hand --------------------------
DATA = ROOT / "data" / "lending"
CA = pd.read_csv(DATA / "collections_activity.csv", parse_dates=["Attempt Date", "Promise Date"])
EV = pd.read_csv(DATA / "account_events.csv", parse_dates=["Event Date", "Routed Date"])
ST = pd.read_csv(DATA / "account_status_weekly.csv", parse_dates=["Week Ending"])
T = pd.Timestamp
WINDOWS = {   # mode: (comparison, current, comparison days, current days)
    "mtd": ((T("2026-10-01"), T("2026-10-22")), (T("2026-11-01"), T("2026-11-22")), 22, 22),
    "rolling": ((T("2026-08-31"), T("2026-10-25")), (T("2026-10-26"), T("2026-11-22")), 56, 28),
}
FILTER_CASES = {
    "no filter": {},
    "1-30 bucket": {"bucket": "1-30"},
    "61-90 bucket": {"bucket": "61-90"},
    "Calls only": {"attempt": "Call"},
    "Texts only": {"attempt": "Text"},
    "31-60 + Email": {"bucket": "31-60", "attempt": "Email"},
}
inw = lambda s, w: (s >= w[0]) & (s <= w[1])


def pick(f):
    x = CA
    if f.get("bucket"):
        x = x[x["Delinquency Bucket"] == f["bucket"]]
    if f.get("attempt"):
        x = x[x["Attempt Type"] == f["attempt"]]
    return x


def expected(f, w):
    x = pick(f)
    a = x[inw(x["Attempt Date"], w)]
    reached = a[a["Reached Customer"] == "Yes"]
    due = a[a["Promise Kept"].isin(["Yes", "No"])]
    received = 0.0
    for outcome, paid, attempt_day, promise_day in zip(x["Outcome"], x["Amount Paid"], x["Attempt Date"], x["Promise Date"]):
        if paid > 0:
            day = promise_day if outcome == "Promise to pay" else attempt_day
            if w[0] <= day <= w[1]:
                received += paid
    return {"reached": len(reached) / len(a) if len(a) else float("nan"),
            "promise": (reached["Outcome"] == "Promise to pay").sum() / len(reached) if len(reached) else float("nan"),
            "kept": (due["Promise Kept"] == "Yes").sum() / len(due) if len(due) else float("nan"),
            "collected": received}


# Cures, account by account
cure_days = []
for loan, rows in ST.sort_values("Week Ending").groupby("Loan_ID"):
    prev = None
    for dpd, status, week in zip(rows["Days Past Due"], rows["Account Status"], rows["Week Ending"]):
        if prev is not None and prev > 0 and dpd == 0 and status == "Active":
            cure_days.append(week)
        prev = dpd
cure_days = pd.Series(cure_days)
snapshots = pd.Series(ST["Week Ending"].unique())


def cures_expected(w):
    return inw(cure_days, w).sum() / inw(snapshots, w).sum()


def dpd30_expected(w):
    active = ST[(ST["Account Status"] == "Active") & inw(ST["Week Ending"], w)]
    return float((active["Days Past Due"] > 30).groupby(active["Week Ending"]).mean().mean())


d = lm.load_data()

for mode in ("mtd", "rolling"):
    G = mode.upper()
    period = lm.reporting_period(mode)
    comp_w, cur_w, comp_days, cur_days = WINDOWS[mode]
    check(G, "Period dates match the hand-typed dates", period["comparison"] == comp_w and period["current"] == cur_w)

    # 1. Independent recalculation
    for case, f in FILTER_CASES.items():
        k = cm.kpis(d, period, f)
        e_prev, e_cur = expected(f, comp_w), expected(f, cur_w)
        bad = []
        for key, name in (("reached", "customers_reached"), ("promise", "promise_rate"), ("kept", "promises_kept")):
            c = k[name]
            if not (close(c["last"], e_cur[key]) and close(c["previous"], e_prev[key])
                    and close(c["change"], e_cur[key] - e_prev[key])):
                bad.append(name)
        c = k["collected"]
        per_day = (e_cur["collected"] / cur_days) / (e_prev["collected"] / comp_days) - 1
        shown = (e_prev["collected"], e_cur["collected"]) if mode == "mtd" else \
            (e_prev["collected"] / (comp_days / 7), e_cur["collected"] / (cur_days / 7))
        if not (close(c["total_last"], e_cur["collected"]) and close(c["previous"], shown[0]) and close(c["last"], shown[1])
                and close(c["change"], per_day)):
            bad.append("collected")
        # 2. Portfolio figures: independent and unaffected by the attempt filters
        if not (close(k["past_due_30_plus"]["last"], dpd30_expected(cur_w))
                and close(k["past_due_30_plus"]["previous"], dpd30_expected(comp_w))):
            bad.append("past_due_30_plus")
        if not (close(k["accounts_cured"]["last"], cures_expected(cur_w))
                and close(k["accounts_cured"]["previous"], cures_expected(comp_w))):
            bad.append("accounts_cured")
        check(G, f"[{case}] all six KPIs equal an independent recalculation", not bad,
              ", ".join(bad) if bad else f"reached {e_cur['reached']:.4f}, kept {e_cur['kept']:.4f}, "
                                         f"collected ${e_cur['collected']:,.0f}")

    k = cm.kpis(d, period)
    m = k["measures"]["last"]
    check(G, "Cures are per weekly snapshot (the periods hold different numbers of snapshots)",
          k["accounts_cured"]["basis"] == "per week" and close(k["accounts_cured"]["last"], cures_expected(cur_w)),
          f"{int(inw(snapshots, cur_w).sum())} snapshots now, {int(inw(snapshots, comp_w).sum())} in the comparison")
    check(G, "Collected counts each payment on the day it was received (kept promise: its promise date)",
          close(m["collected"], expected({}, cur_w)["collected"])
          and not close(m["collected"], float(CA.loc[inw(CA["Attempt Date"], cur_w), "Amount Paid"].sum())))

    # 3. Buckets and pending events, point in time
    c = cm.collections(d, period)
    b = c["buckets"]
    snap = ST.loc[ST["Week Ending"] <= cur_w[1], "Week Ending"].max()
    active = ST[(ST["Week Ending"] == snap) & (ST["Account Status"] == "Active")]
    check(G, "Delinquency buckets equal an independent count on the latest snapshot (accounts and balance)",
          c["bucket_snapshot"] == snap
          and all(int((active["Delinquency Bucket"] == r.Bucket).sum()) == r.Accounts
                  and close(float(active.loc[active["Delinquency Bucket"] == r.Bucket, "Balance"].sum()), r.Balance)
                  for r in b.itertuples()) and int(b["Accounts"].sum()) == len(active))
    check(G, "Bucket shares add up to 100% on both dates", close(float(b["Share"].sum()), 1.0)
          and close(float(b["Previous share"].sum()), 1.0))
    ev = c["events"]
    waiting = sum(1 for raised, routed in zip(EV["Event Date"], EV["Routed Date"])
                  if raised <= cur_w[1] and (pd.isna(routed) or routed > cur_w[1]))
    raised = EV[inw(EV["Event Date"], cur_w)]
    check(G, "Special events add up: events raised in the period and events waiting on the reporting date",
          int(ev["Events"].sum()) == len(raised) and int(ev["Pending now"].sum()) == waiting
          and close(float(ev["Share"].sum()), 1.0))
    check(G, "Event comparisons are shares, not raw totals (periods can differ in length)",
          "Previous share" in ev.columns and "Previous events" not in ev.columns)

    # 4. Filter consistency
    for name, key, values in (("delinquency buckets", "bucket", cm.ATTEMPT_BUCKETS),
                              ("attempt types", "attempt", cm.ATTEMPT_TYPES)):
        parts = [cm.kpis(d, period, {key: v}) for v in values]
        check(G, f"The {name} add up to the total (attempts, reached, promises, due, kept, collected)",
              all(sum(p["measures"]["last"][f_] for p in parts) == m[f_]
                  for f_ in ("attempts", "reached", "promises", "resolved_promises", "kept"))
              and close(sum(p["measures"]["last"]["collected"] for p in parts), m["collected"]))
    filtered = cm.collections(d, period, {"attempt": "Call", "bucket": "1-30"})
    check(G, "Attempt filters leave the portfolio figures and the bucket chart unchanged",
          close(filtered["kpis"]["past_due_30_plus"]["last"], k["past_due_30_plus"]["last"])
          and close(filtered["kpis"]["accounts_cured"]["last"], k["accounts_cured"]["last"])
          and filtered["buckets"].equals(c["buckets"]))
    only = cm.collections(d, period, {"event": "Dispute"})
    check(G, "The event filter changes only the special-events table",
          list(only["events"]["Event type"]) == ["Dispute"] and only["kpis"]["measures"] == k["measures"])

    # 5. Consistency with the Business Overview
    o = lm.overview(d, period)
    check(G, "30+ days past due equals the Business Overview tile",
          close(o["kpis"]["past_due_30_plus"]["last"], k["past_due_30_plus"]["last"])
          and close(o["kpis"]["past_due_30_plus"]["previous"], k["past_due_30_plus"]["previous"]))
    check(G, "Promises kept equals the Business Overview card",
          close(o["areas"]["collections"]["promises_kept"]["last"], k["promises_kept"]["last"])
          and close(o["areas"]["collections"]["promises_kept"]["previous"], k["promises_kept"]["previous"]))
    assist = ev[ev["Event type"] == "Assistance request"]["Days to route"].iloc[0]
    check(G, "Assistance request days to route equals the Business Overview 'Assistance routing time' card",
          close(o["areas"]["collections"]["assistance_routing_days"]["last"], assist))

    # Weekly
    wk = c["weekly"]
    check(G, "Weekly: 26 weeks adding up to every attempt and every dollar received",
          len(wk) == 26 and int(wk["Attempts"].sum()) == len(CA)
          and close(float(wk["Collected"].sum()), float(CA["Amount Paid"].sum())))

    # 6. Page content
    tiles = content.kpi_tiles(c)
    check(G, "Six tiles in the agreed order", [t["label"] for t in tiles] == [
        "30+ days past due", "Customers reached", "Promise rate", "Promises kept", "Collected", "Accounts cured"])
    names = ["past_due_30_plus", "customers_reached", "promise_rate", "promises_kept", "collected", "accounts_cured"]
    values = [k[n]["total_last" if n == "collected" else "last"] for n in names]
    check(G, "Every tile shows the calculated value and change",
          all(close(t["value"], v) and close(t["change"], k[n]["change"]) for t, n, v in zip(tiles, names, values)))
    check(G, "Units say what each rate is of; cures say 'a week'",
          [t["unit"] for t in tiles] == [None, "of attempts", "of reached", "of due", None, "a week"])
    check(G, "Colour direction: past due lower-better; the other five higher-better",
          [t["higher_is_better"] for t in tiles] == [False, True, True, True, True, True])
    labels, accounts, text, _ = content.bucket_series(c)
    check(G, "Bucket chart shows the four past-due buckets with accounts and balance; Current is named in the subtitle",
          labels == ["1-30 days", "31-60 days", "61-90 days", "90+ days"]
          and accounts == list(b.loc[b["Bucket"] != "Current", "Accounts"])
          and f"{int(b.loc[b['Bucket'] == 'Current', 'Accounts'].iloc[0]):,} current" in content.buckets_subtitle(c))
    headers, rows = content.event_rows(c)
    words = " ".join(str(v) for t in tiles for v in t.values()).lower() + " " + " ".join(
        labels + text + [str(cell) for r in rows for cell in r] + [content.buckets_subtitle(c),
                                                                   content.events_subtitle(c)]).lower()
    check(G, "No findings, causes, recommendations, Attention labels or estimates in the content",
          not any(w in words for w in ("because", "caused", "should", "recommend", "estimate", "attention",
                                       "opportunit", "could")))

# Filters and data facts
F = "DATA & FILTERS"
o = cm.filter_options(d)
check(F, "Filter choices come from the data",
      o["bucket"] == ["1-30", "31-60", "61-90", "90+"] and o["attempt"] == ["Call", "Text", "Email"]
      and o["event"] == sorted(EV["Event Type"].unique()))
kept = CA[(CA["Outcome"] == "Promise to pay") & (CA["Amount Paid"] > 0)]
check(F, "A kept promise is paid in full, on or before the data cut-off (basis of 'date received')",
      (kept["Amount Paid"] == kept["Promise Amount"]).all() and (kept["Promise Date"] <= T("2026-11-22")).all())
check(F, "Weekly snapshots are exactly 7 days apart (basis of 'per weekly snapshot')",
      (snapshots.sort_values().diff().dropna().dt.days == 7).all())
check(F, "Data delinquency buckets match days past due (1-30, 31-60, 61-90, 90+)",
      ST.loc[ST["Delinquency Bucket"] == "31-60", "Days Past Due"].between(31, 60).all()
      and ST.loc[ST["Delinquency Bucket"] == "1-30", "Days Past Due"].between(1, 30).all())
note = content.filter_note({"bucket": "1-30", "attempt": None, "event": None}, o)
check(F, "The filter note says the attempt filters do not change the portfolio figures",
      note is not None and content.PORTFOLIO_NOTE in note)
check(F, "The page uses the shared period selector (period kept across navigation)",
      "ui.period_selector()" in (ROOT / "views" / "collections.py").read_text(encoding="utf-8"))

# Safety
Z = "SAFETY"


def code_strings(path):
    """Every text value in a file's code, leaving out docstrings (which only describe the file)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
            and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and id(n) not in docs]


new_files = ["collections_metrics.py", "views/collections.py", "views/collections_content.py"]
check(Z, "The new page files never refer to an answer key in their code",
      not any("answer" in s.lower() for f in new_files for s in code_strings(ROOT / f)))
git = r"C:\Program Files\Git\cmd\git.exe"
# analysis.py only since Step 8b (the Quality Insights page was restyled; dev/check_quality_page.py covers it).
check(Z, "analysis.py (the Quality Insights calculations) unchanged since the last commit",
      subprocess.run([git, "diff", "--quiet", "HEAD", "--", "analysis.py"], cwd=ROOT).returncode == 0)
changed = subprocess.run([git, "status", "--porcelain", "--", "data"], cwd=ROOT, capture_output=True,
                         text=True).stdout.strip()
check(Z, "No data file changed", changed == "", changed)

# Report
current = None
for group, ok, name, detail in results:
    if group != current:
        print(f"\n{group}")
        current = group
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
passed = sum(ok for _, ok, _, _ in results)
print(f"\n{passed} of {len(results)} checks passed")
print("OVERALL: " + ("ALL CHECKS PASSED" if passed == len(results) else "SOME CHECKS FAILED"))
sys.exit(0 if passed == len(results) else 1)
