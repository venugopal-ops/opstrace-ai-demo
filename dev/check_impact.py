"""
OpsTrace AI - impact estimate checks (developer tool, Step 10a)

Checks impact.py against the rules frozen in docs/DESIGN.md section 11.2, without a browser:
  1. Arithmetic: the section 11 mobile example's own inputs give +23 loans and about $0.30M;
     closing 8 of the 15.5 points gives +12 loans.
  2. What-if: 0% gives 0, 100% equals the full opportunity, the share is applied only once.
  3. Lost cases by measure kind: rate and average use the last-4-week count, count is x 4,
     snapshot is a level (not x 4).
  4. Funnel rates: each rate equals its numerator / denominator, recounted independently here;
     pending and in-progress cases are left out; offers never taken up count as not funded.
  5. Errors, never silent zeros: unknown kind, missing funnel path, missing time unit, a
     non-problem, a share outside 0-100%.
  6. Real data: every detector problem gets an estimate; loan volume only for Acquisition,
     Underwriting and Funding rate measures; lost cases agree with the detector's own extra
     cases; no label says revenue, profit or saved.
  7. Safety: detector.py, analysis.py and the data files unchanged; no answer key in impact.py;
     DESIGN.md 11.2 holds the rules and labels the code uses.

It never opens an answer key and writes nothing.

Run from the project folder:
    .\\.venv\\Scripts\\python.exe -B dev/check_impact.py
"""

import ast
import math
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import acquisition_metrics as am  # noqa: E402
import analysis  # noqa: E402
import detector as det  # noqa: E402
import impact as im  # noqa: E402
import lending_metrics as lm  # noqa: E402

results = []


def check(group, name, ok, detail=""):
    results.append((group, bool(ok), name, detail))


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol * max(1.0, abs(a), abs(b))


def raises(fn):
    try:
        fn()
    except im.EstimateError:
        return True
    return False


def fake(measure, area, kind, change, last_cases=0, weekly_last=None, status=det.PROBLEM):
    """A made-up detector problem with only the fields impact.py reads."""
    weekly_cases = {w: 0 for w in det.PREVIOUS_WEEKS + det.LAST_WEEKS}
    for w, n in zip(det.LAST_WEEKS, weekly_last or []):
        weekly_cases[w] = n
    return {"name": measure, "measure": measure, "area": area, "kind": kind, "change": change,
            "cases": (0, last_cases), "weekly_cases": weekly_cases, "status": status, "segment": None}


def fake_funnel(shares, average):
    rates = {k: {"name": k, "numerator": 0, "denominator": 0, "share": v} for k, v in shares.items()}
    return {"rates": rates, "average_loan": {"name": "average", "value": average, "loans": 0}, "cohort": "test"}


# 1. Arithmetic: the section 11 mobile example, from its own stated inputs
A = "1. ARITHMETIC (section 11 mobile example, its own inputs)"
loans, volume = im.chain(522 * (0.320 - 0.165), [0.943, 0.377, 0.803], 13127)
check(A, "522 x 15.5 pts x 94.3% x 37.7% x 80.3% = +23 loans", round(loans) == 23, f"{loans:.2f}")
check(A, "x $13,127 = about $0.30M of estimated additional funded loan volume", round(volume, -3) == 303000,
      f"${volume:,.0f}")
mobile = fake("acq_stopped_step_4", "Acquisition", det.RATE, -0.155, last_cases=522)
example = fake_funnel({"past_step_4": 0.943, "approved": 0.377, "funded": 0.803}, 13127)
full = im.estimate(mobile, example)
check(A, "estimate() on the same inputs gives the same +23 loans", round(full["loans"]) == 23 and close(full["loans"], loans))
partial = im.estimate(mobile, example, share=0.08 / 0.155)
check(A, "Closing 8 of the 15.5 points (32.0% -> 24.0%) gives +12 loans", round(partial["loans"]) == 12,
      f"{partial['loans']:.2f}")

# 2. What-if
W = "2. WHAT-IF"
zero = im.estimate(mobile, example, share=0)
check(W, "0% of the gap gives exactly 0 loans and $0", zero["loans"] == 0 and zero["value"] == 0)
check(W, "100% equals the full opportunity", close(im.estimate(mobile, example, share=1.0)["value"], full["value"]))
half = im.estimate(mobile, example, share=0.5)
check(W, "50% gives exactly half the loans (share applied once, before the funnel stages)",
      close(half["loans"], 0.5 * full["loans"]) and close(half["lost_cases"], 0.5 * full["lost_cases_full"]))
check(W, "... and not 50% at every stage (which would give 12.5%)", not close(half["loans"], 0.5 ** 4 * full["loans"]))
check(W, "Lost cases before the share stay recorded (full gap)", close(half["lost_cases_full"], full["lost_cases_full"]))

# 3. Lost cases by measure kind
K = "3. LOST CASES BY KIND"
fund = fake("fund_success", "Funding", det.RATE, -0.10, last_cases=400)
f40 = im.estimate(fund, fake_funnel({}, 13127))
check(K, "Rate: 10 pts x 400 finished loans = 40 loans (already loans, no stages)",
      close(f40["loans"], 40) and close(f40["value"], 40 * 13127) and f40["stages"] == [])
route = fake("col_days_to_route", "Collections", det.AVERAGE, 1.93, last_cases=50)
r = im.estimate(route, fake_funnel({}, 1))
check(K, "Average: +1.93 days x 50 cases = 96.5 case-days of cumulative additional waiting time",
      close(r["value"], 96.5) and r["unit"] == "case-days" and r["type"] == "time", f"{r['value']}")
hours = im.estimate(fake("svc_resolution_hours", "Customer servicing", det.AVERAGE, 2.0, last_cases=10), fake_funnel({}, 1))
check(K, "Average in hours: unit is case-hours", hours["unit"] == "case-hours" and close(hours["value"], 20))
events = im.estimate(fake("col_events_x", "Collections", det.COUNT, 3.0), fake_funnel({}, 1))
check(K, "Count: +3 events a week x 4 = 12 events per 4 weeks", close(events["value"], 12) and events["type"] == "events")
snap = im.estimate(fake("port_past_due_30", "Portfolio", det.SNAPSHOT, 0.01, weekly_last=[1000, 1000, 1000, 1000]),
                   fake_funnel({}, 1))
check(K, "Snapshot: +1 pt x 1,000 active loans = 10 loans at any one time (not x 4)",
      close(snap["value"], 10) and snap["period"] == "at any one time")
promises = im.estimate(fake("col_promises_kept", "Collections", det.RATE, -0.10, last_cases=300), fake_funnel({}, 1))
check(K, "Rate outside the dollar areas: own units (cases), no dollar value",
      promises["type"] == "cases" and promises["unit"] == "cases" and close(promises["value"], 30))
uw_time = im.estimate(fake("uw_review_turnaround", "Underwriting", det.AVERAGE, 1.0, last_cases=80), fake_funnel({}, 1))
check(K, "Time measure inside a dollar area: own units (case-days), no dollar value",
      uw_time["type"] == "time" and uw_time["unit"] == "case-days")

# 4. Funnel rates, recounted independently
F = "4. FUNNEL RATES (recounted independently)"
d = lm.load_data()
funnel = im.funnel_rates(d)
rates = funnel["rates"]
apps = d["applications"].copy()
apps["week"] = lm.week_index(apps["Start Date"])
cohort = apps[(apps["week"] >= 14) & (apps["week"] <= 21)]
n_started = len(cohort)
n_submitted = int((cohort["Submitted"] == "Yes").sum())
check(F, "Cohort = applications started in weeks 14-21 (31 Aug - 25 Oct 2026)",
      funnel["cohort_size"] == n_started and rates["complete"]["denominator"] == n_started, str(n_started))
check(F, "% complete = submitted / started", rates["complete"]["numerator"] == n_submitted)
for n in range(1, 6):
    reached_later = cohort["Last Step Reached"].apply(lambda s: int(s.split(" ")[0]) > n)
    past = int(((cohort["Submitted"] == "Yes") | reached_later).sum())
    check(F, f"% past step {n} who submit = submitted / (submitted or stopped after step {n})",
          rates[f"past_step_{n}"]["denominator"] == past and rates[f"past_step_{n}"]["numerator"] == n_submitted,
          f"{n_submitted} / {past}")
sub = cohort[cohort["Submitted"] == "Yes"]
n_appr = int((sub["Application Status"] == "Approved").sum())
n_decl = int((sub["Application Status"] == "Declined").sum())
check(F, "% approved = approved / (approved + declined); pending left out",
      rates["approved"]["numerator"] == n_appr and rates["approved"]["denominator"] == n_appr + n_decl,
      f"{n_appr} / {n_appr + n_decl}")
ids = sub.loc[sub["Application Status"] == "Approved", "Application_ID"]
new = d["loans"][d["loans"]["Loan Source"] == lm.NEW_LOAN]
status_by_app = new.drop_duplicates("Application_ID").set_index("Application_ID")["Funding Status"]
outcome = ids.map(status_by_app)                              # NaN = offer never taken up
n_in_progress = int((outcome == "In progress").sum())
n_funded = int((outcome == "Funded").sum())
n_not_taken = int(outcome.isna().sum())
check(F, "% funded = funded / (approved - still in progress); offers never taken up count as not funded",
      rates["funded"]["numerator"] == n_funded and rates["funded"]["denominator"] == len(ids) - n_in_progress,
      f"{n_funded} / {len(ids) - n_in_progress} ({n_not_taken} not taken up, {n_in_progress} in progress left out)")
funded_amounts = new[new["Application_ID"].isin(ids) & (new["Funding Status"] == "Funded")]["Funded Amount"]
check(F, "Average funded loan = mean funded amount of the cohort's funded new loans",
      close(funnel["average_loan"]["value"], float(funded_amounts.mean())) and funnel["average_loan"]["loans"] == len(funded_amounts),
      f"${funnel['average_loan']['value']:,.0f} from {len(funded_amounts)} loans")
check(F, "Every rate's share = numerator / denominator and lies between 0 and 1",
      all(close(r["share"], r["numerator"] / r["denominator"]) and 0 <= r["share"] <= 1 for r in rates.values()))

# 5. Errors, never silent zeros
E = "5. ERRORS (never a silent zero)"
check(E, "Unknown measure kind -> error", raises(lambda: im.estimate(fake("x", "Quality", "mystery", 0.1, 100), funnel)))
check(E, "Acquisition rate with no funnel path -> error",
      raises(lambda: im.estimate(fake("acq_new_measure", "Acquisition", det.RATE, -0.1, 100), funnel)))
check(E, "Time measure with no unit -> error",
      raises(lambda: im.estimate(fake("new_time_measure", "Funding", det.AVERAGE, 1.0, 100), funnel)))
check(E, "Watch-list item (not a problem) -> error",
      raises(lambda: im.estimate(fake("fund_success", "Funding", det.RATE, -0.1, 100, status=det.INCONCLUSIVE), funnel)))
check(E, "What-if share above 100% or below 0% -> error",
      raises(lambda: im.estimate(fund, funnel, share=1.5)) and raises(lambda: im.estimate(fund, funnel, share=-0.1)))

# 6. Real data
R = "6. REAL DATA (detector problems)"
d["campaigns"] = am.load_campaigns()
out = det.run(d, analysis.load_data())
problems = out["problems"]
estimates, _ = im.estimate_all(problems, d)
check(R, "Every detector problem gets an estimate (17)", len(estimates) == len(problems) == 17)
check(R, "Every estimate is a positive, finite number",
      all(e["value"] > 0 and math.isfinite(e["value"]) for e in estimates))
volume = [e for e in estimates if e["type"] == "volume"]
check(R, "Loan volume only for Acquisition, Underwriting and Funding rate measures",
      all(e["area"] in im.DOLLAR_AREAS and e["kind"] == det.RATE for e in volume)
      and all(e["type"] != "volume" for e in estimates if e["area"] not in im.DOLLAR_AREAS or e["kind"] != det.RATE))
check(R, "Every loan-volume estimate shows its stage rates, average loan and cohort",
      all("stages" in e and "average_loan" in e and e["cohort"] for e in volume))
agree = []
for p, e in zip(problems, estimates):
    if p["kind"] in (det.RATE, det.COUNT):
        agree.append(close(e["lost_cases_full"], p["extra_per_week"] * len(det.LAST_WEEKS)))
    elif p["kind"] == det.SNAPSHOT:
        agree.append(close(e["lost_cases_full"], p["extra_per_week"]))
check(R, "Lost cases agree with the detector's own extra cases (rate / count: x 4; snapshot: level)", all(agree),
      f"{len(agree)} compared")
forbidden = ("revenue", "profit", "saved", "saving")
check(R, "No label says revenue, profit or money saved",
      not any(w in (e["label"] + e.get("note", "")).lower() for e in estimates for w in forbidden))
check(R, "Every estimate states its period (per 4 weeks, or at any one time for snapshots)",
      all(e["period"] == ("at any one time" if e["kind"] == det.SNAPSHOT else "per 4 weeks") for e in estimates))

# 7. Safety
Z = "7. SAFETY"
git = r"C:\Program Files\Git\cmd\git.exe"
for f in ("detector.py", "analysis.py"):
    check(Z, f"{f} unchanged since the last commit",
          subprocess.run([git, "diff", "--quiet", "HEAD", "--", f], cwd=ROOT).returncode == 0)
changed = subprocess.run([git, "status", "--porcelain", "--", "data"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
check(Z, "No data file changed", changed == "", changed)
tree = ast.parse((ROOT / "impact.py").read_text(encoding="utf-8"))
# Code text only: skip the descriptions (docstrings), which may say "never reads any ANSWER_KEY.md"
docs = {id(n.body[0].value) for n in ast.walk(tree)
        if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
        and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
strings = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs]
check(Z, "impact.py never refers to an answer key in its code", not any("answer" in s.lower() for s in strings))
imports = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
check(Z, "impact.py is calculations only (no screen code)", "streamlit" not in imports, ", ".join(sorted(imports)))
design = (ROOT / "docs" / "DESIGN.md").read_text(encoding="utf-8")
section = design[design.index("### 11.2 Impact estimate rules"):design.index("## 12.")]
section = " ".join(section.split())          # DESIGN.md wraps lines; compare the words, not the line breaks
check(Z, "DESIGN.md 11.2 holds the labels and rules the code uses",
      im.VOLUME_LABEL in section and "estimated cumulative additional waiting time per 4 weeks" in section
      and "never multiplied by 4" in section and "applied once" in section and "never" in section
      and "31 Aug–25 Oct 2026" in section and "not revenue, profit or money saved" in section)

# Information (not checks): the real estimates, for review
print("\nINFORMATION - estimates for the detector's problems (full opportunity, ESTIMATE)")
for p, e in zip(problems, estimates):
    seg = f" [{p['segment'][0]}: {p['segment'][1]}]" if p.get("segment") else ""
    if e["type"] == "volume":
        text = f"{e['loans']:.1f} loans, ${e['value']:,.0f}"
    else:
        text = f"{e['value']:,.1f} {e['unit']}"
    print(f"  {p['priority']:6} {p['area']:18} {p['name']}{seg}: {text}")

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
