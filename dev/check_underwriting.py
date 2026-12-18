"""
OpsTrace AI - Underwriting & Decisioning checks (developer tool, Step 6b)

Checks underwriting_metrics.py and views/underwriting_content.py in BOTH reporting modes,
without a browser:
  1. Independent recalculation: every KPI is worked out again here with plain pandas,
     straight from applications.csv and with the period dates typed in by hand, unfiltered
     and for several filter choices (including each verification type).
  2. Pending applications: the point-in-time count is rebuilt independently, day by day
     (an application is pending on a day if it was submitted on or before that day and its
     decision came later or not at all); the age buckets and the reasons each add up to the
     total; reasons come only from applications pending on that date.
  3. Filter consistency: devices and traffic sources add up to the total; the verification
     types cover every submitted application.
  4. Consistency with the Business Overview cards (decisions, review turnaround).
  5. Page content: tile order, units, "of decisions" label, colour directions, no decline %
     tile; no findings, causes, recommendations, Attention labels or estimates.
  6. Safety: no answer key in the new code; analysis.py and the Quality Insights page
     unchanged since the last commit; no data file changed.

It never opens an answer key and writes nothing.

Run from the project folder:
    .\\.venv\\Scripts\\python.exe -B dev/check_underwriting.py
"""

import ast
import math
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import lending_metrics as lm  # noqa: E402
import underwriting_metrics as um  # noqa: E402
from views import underwriting_content as content  # noqa: E402

results = []


def check(group, name, ok, detail=""):
    results.append((group, bool(ok), name, detail))


def close(a, b):
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    return math.isclose(float(a), float(b), rel_tol=0, abs_tol=1e-12)


# ---- Independent inputs: plain CSV read, dates typed in by hand ---------------------------
A = pd.read_csv(ROOT / "data" / "lending" / "applications.csv",
                parse_dates=["Submit Date", "Decision Date", "Review End Date"])
SUB = A[A["Submitted"] == "Yes"]
T = pd.Timestamp
WINDOWS = {   # mode: (comparison, current, comparison days, current days)
    "mtd": ((T("2026-10-01"), T("2026-10-22")), (T("2026-11-01"), T("2026-11-22")), 22, 22),
    "rolling": ((T("2026-08-31"), T("2026-10-25")), (T("2026-10-26"), T("2026-11-22")), 56, 28),
}
FILTER_CASES = {
    "no filter": {},
    "Mobile only": {"device": "Mobile"},
    "Digital ads only": {"source": "Digital ads"},
    "Income check": {"verification": "Income"},
    "Bank check": {"verification": "Bank"},
    "Identity check": {"verification": "Identity"},
    "No verification needed": {"verification": um.NO_VERIFICATION},
    "Not assessed": {"verification": um.NOT_ASSESSED},
    "Email + Desktop + Income": {"source": "Email", "device": "Desktop", "verification": "Income"},
}


def pick(f):
    t = SUB
    if f.get("source"):
        t = t[t["Traffic Source"] == f["source"]]
    if f.get("device"):
        t = t[t["Device"] == f["device"]]
    v = f.get("verification")
    if v in ("Income", "Bank", "Identity"):
        t = t[t["Verification Needed"].fillna("").str.contains(v, regex=False)]
    elif v == um.NO_VERIFICATION:
        t = t[t["Verification Needed"].isna()]
    elif v == um.NOT_ASSESSED:
        t = t[t["Verification Needed"] == "Not assessed"]
    return t


def mean(s):
    return float(s.mean()) if len(s) else float("nan")


def expected(f, w):
    t = pick(f)
    dec = t[t["Application Status"].isin(["Approved", "Declined"]) & (t["Decision Date"] >= w[0]) & (t["Decision Date"] <= w[1])]
    rev = t[(t["Manual Review"] == "Yes") & (t["Review End Date"] >= w[0]) & (t["Review End Date"] <= w[1])]
    n = len(dec)
    return {"decisions": n,
            "approval": (dec["Application Status"] == "Approved").sum() / n if n else float("nan"),
            "manual": (dec["Manual Review"] == "Yes").sum() / n if n else float("nan"),
            "review": mean(rev["Review Turnaround Days"]),
            "ttd": mean((dec["Decision Date"] - dec["Submit Date"]).dt.days)}


def pending_independent(f, day):
    """Day-by-day rebuild: walk every submitted application and ask 'was it waiting on this day?'."""
    count, ages, reasons = 0, [], {}
    for r in pick(f).itertuples(index=False):
        submitted_by = r[SUB.columns.get_loc("Submit Date")] <= day
        decided = r[SUB.columns.get_loc("Decision Date")]
        if submitted_by and (pd.isna(decided) or decided > day):
            count += 1
            ages.append((day - r[SUB.columns.get_loc("Submit Date")]).days)
            reason = r[SUB.columns.get_loc("Pending Reason")]
            reason = um.NO_REASON if pd.isna(reason) else reason
            reasons[reason] = reasons.get(reason, 0) + 1
    buckets = {"0–2 days": sum(a <= 2 for a in ages), "3–7 days": sum(3 <= a <= 7 for a in ages),
               "8–14 days": sum(8 <= a <= 14 for a in ages), "15+ days": sum(a >= 15 for a in ages)}
    return count, buckets, reasons


d = lm.load_data()

for mode in ("mtd", "rolling"):
    G = mode.upper()
    period = lm.reporting_period(mode)
    comp_w, cur_w, comp_days, cur_days = WINDOWS[mode]
    check(G, "Period dates match the hand-typed dates", period["comparison"] == comp_w and period["current"] == cur_w)

    # 1 + 2. Independent recalculation, unfiltered and filtered
    for case, f in FILTER_CASES.items():
        k = um.kpis(d, period, f)
        e_prev, e_cur = expected(f, comp_w), expected(f, cur_w)
        bad = []
        dec = k["decisions"]
        shown = (e_prev["decisions"], e_cur["decisions"]) if mode == "mtd" else \
            (e_prev["decisions"] / (comp_days / 7), e_cur["decisions"] / (cur_days / 7))
        per_day = (e_cur["decisions"] / cur_days) / (e_prev["decisions"] / comp_days) - 1
        if not (dec["total_last"] == e_cur["decisions"] and close(dec["previous"], shown[0])
                and close(dec["last"], shown[1]) and close(dec["change"], per_day)):
            bad.append("decisions")
        for key, name, kind in (("approval", "approval_rate", "pts"), ("manual", "manual_review_share", "pts"),
                                ("review", "review_turnaround", "days"), ("ttd", "time_to_decision", "days")):
            c = k[name]
            if not (close(c["last"], e_cur[key]) and close(c["previous"], e_prev[key])
                    and close(c["change"], e_cur[key] - e_prev[key])):
                bad.append(name)
        for side, day in (("last", cur_w[1]), ("previous", comp_w[1])):
            count, buckets, reasons = pending_independent(f, day)
            got = k["pending"][side]
            if not (got["total"] == count and got["ages"] == buckets and got["reasons"] == reasons):
                bad.append(f"pending on {day:%d %b}")
        if not (k["pending_now"]["last"] == k["pending"]["last"]["total"]
                and k["pending_now"]["previous"] == k["pending"]["previous"]["total"]):
            bad.append("pending tile")
        check(G, f"[{case}] all six KPIs and both pending snapshots equal an independent recalculation", not bad,
              ", ".join(bad) if bad else f"decisions {e_cur['decisions']:,}, approval {e_cur['approval']:.4f}, "
                                         f"pending {k['pending']['last']['total']} (vs {k['pending']['previous']['total']})")

    # 2. Pending reconciles
    k = um.kpis(d, period)
    p = k["pending"]
    check(G, "Pending age buckets add up to the pending total (both dates)",
          all(sum(p[s]["ages"].values()) == p[s]["total"] for s in ("last", "previous")),
          f"{p['last']['total']} = {' + '.join(str(v) for v in p['last']['ages'].values())}")
    check(G, "Pending reasons add up to the pending total (both dates)",
          all(sum(p[s]["reasons"].values()) == p[s]["total"] for s in ("last", "previous")))
    check(G, "Pending is counted on the reporting date and the comparison period's last day",
          p["last"]["date"] == cur_w[1] and p["previous"]["date"] == comp_w[1])
    check(G, "Pending on the reporting date equals the applications whose status is still Pending",
          p["last"]["total"] == int((SUB["Application Status"] == "Pending").sum()))
    check(G, "Pending reasons use only applications pending on that date (not all who ever waited)",
          sum(p["last"]["reasons"].values()) < int(SUB["Pending Reason"].notna().sum()))

    # 3. Filter consistency
    m = k["measures"]["last"]
    devices = [um.kpis(d, period, {"device": x}) for x in ("Mobile", "Desktop")]
    check(G, "Mobile + Desktop add up to the total (decisions, approved, manual, pending)",
          sum(x["measures"]["last"]["decisions"] for x in devices) == m["decisions"]
          and sum(x["measures"]["last"]["approved"] for x in devices) == m["approved"]
          and sum(x["measures"]["last"]["manual"] for x in devices) == m["manual"]
          and sum(x["pending"]["last"]["total"] for x in devices) == p["last"]["total"])
    sources = [um.kpis(d, period, {"source": s}) for s in sorted(SUB["Traffic Source"].unique())]
    check(G, "Traffic sources add up to the total (decisions, pending)",
          sum(x["measures"]["last"]["decisions"] for x in sources) == m["decisions"]
          and sum(x["pending"]["last"]["total"] for x in sources) == p["last"]["total"])
    exclusive = [um.kpis(d, period, {"verification": v})["measures"]["last"]["decisions"]
                 for v in (um.NO_VERIFICATION, um.NOT_ASSESSED)]
    any_check = int((pick({})["Verification Needed"].fillna("Not assessed") != "Not assessed").pipe(
        lambda s: (s & pick({})["Application Status"].isin(["Approved", "Declined"])
                   & pick({})["Decision Date"].between(*cur_w)).sum()))
    check(G, "Verification types cover every decision: none needed + not assessed + needing a check = total",
          sum(exclusive) + any_check == m["decisions"])
    check(G, "Approval rate is of decisions: approved ÷ (approved + declined)",
          m["approved"] + m["declined"] == m["decisions"]
          and close(k["approval_rate"]["last"], m["approved"] / m["decisions"]))

    # 4. Consistency with the Business Overview cards (no filter)
    area = lm.area_measures(d, period)["underwriting"]
    check(G, "Decisions equal the Business Overview 'Decisions a week' card (same count, shown per week)",
          close(area["decisions_per_week"]["last"], m["decisions"] / (cur_days / 7))
          and close(area["decisions_per_week"]["change"], k["decisions"]["change"]))
    check(G, "Review turnaround equals the Business Overview card",
          close(area["review_turnaround_days"]["last"], k["review_turnaround"]["last"])
          and close(area["review_turnaround_days"]["previous"], k["review_turnaround"]["previous"]))

    # Decline reasons and weekly series
    u = um.underwriting(d, period)
    dr = u["decline_reasons"]
    check(G, "Decline reasons add up to all declines in the period; shares add up to 100%",
          int(dr["Declines"].sum()) == m["declined"] and close(float(dr["Share"].sum()), 1.0))
    wk = u["weekly"]
    decided = SUB[SUB["Application Status"].isin(["Approved", "Declined"])]
    check(G, "Weekly decisions: 26 weeks adding up to every decision",
          len(wk) == 26 and int(wk["Approved"].sum() + wk["Declined"].sum()) == len(decided))

    # 5. Page content
    tiles = content.kpi_tiles(u)
    check(G, "Six tiles in the agreed order (Time to decision instead of a decline %)",
          [t["label"] for t in tiles] == ["Decisions", "Approval rate", "Pending now", "Manual reviews",
                                          "Manual review turnaround", "Time to decision"])   # MR-3 (M2-2a)
    check(G, "No decline-rate tile", not any("decline" in t["label"].lower() for t in tiles))
    check(G, "Approval rate is labelled 'of decisions'", tiles[1]["unit"] == "of decisions")
    names = ["decisions", "approval_rate", "pending_now", "manual_review_share", "review_turnaround", "time_to_decision"]
    check(G, "Every tile shows the calculated value and change",
          all(close(t["value"], k[n]["last"]) and close(t["change"], k[n]["change"]) for t, n in zip(tiles, names)))
    check(G, "Pending tile names both dates",
          tiles[2]["unit"] == "on 22 Nov"
          and tiles[2]["note"] == f"vs {p['previous']['total']} on {comp_w[1].day} {comp_w[1]:%b}",
          f"{tiles[2]['unit']} | {tiles[2]['note']}")
    unit = "month to date" if mode == "mtd" else "a week"
    check(G, f"Decisions tile says its basis ('{unit}')", tiles[0]["unit"] == unit)
    check(G, "Colour direction: decisions and manual share neither; approval higher-better; pending, "
             "turnaround and time to decision lower-better",
          [t["higher_is_better"] for t in tiles] == [None, True, False, None, False, False])
    names_, now, before = content.age_series(u)
    check(G, "Age chart bars add up to the pending total (now and on the comparison date)",
          sum(now) == p["last"]["total"] and sum(before) == p["previous"]["total"])
    reasons, rnow, _ = content.reason_series(u)
    check(G, "Reason chart bars add up to the pending total", sum(rnow) == p["last"]["total"])
    words = " ".join(str(v) for t in tiles for v in t.values()).lower() + " " + " ".join(
        [content.pending_subtitle(u), content.decline_subtitle(u)] + reasons).lower()
    check(G, "No findings, causes, recommendations, Attention labels or estimates in the content",
          not any(w in words for w in ("because", "caused", "should", "recommend", "estimate", "attention",
                                       "opportunit", "could")))

# Filter options
o = um.filter_options(d)
check("FILTERS", "Verification choices: Income, Bank, Identity checks, No verification needed, Not assessed",
      o["verification"] == ["Income", "Bank", "Identity", "No verification needed", "Not assessed"])
blank = SUB[SUB["Verification Needed"].isna()]
check("FILTERS", "Blank verification type means no extra checks: never declined, no decline reason",
      (blank["Application Status"] != "Declined").all() and blank["Decision Reason"].isna().all())
na = SUB[SUB["Verification Needed"] == "Not assessed"]
check("FILTERS", "'Not assessed' means a credit decision before verification: never approved",
      (na["Application Status"] != "Approved").all())
check("FILTERS", "Filters apply to this page only (the Business Overview page has no filter bar)",
      "filter_bar" not in (ROOT / "views" / "business_overview.py").read_text(encoding="utf-8"))
check("FILTERS", "The page uses the shared period selector (period kept across navigation)",
      "ui.period_selector()" in (ROOT / "views" / "underwriting.py").read_text(encoding="utf-8"))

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


new_files = ["underwriting_metrics.py", "views/underwriting.py", "views/underwriting_content.py"]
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
