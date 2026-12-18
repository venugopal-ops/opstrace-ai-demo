"""
OpsTrace AI - Funding checks (developer tool, Step 7a)

Checks funding_metrics.py and views/funding_content.py in BOTH reporting modes, without a
browser:
  1. Independent recalculation: every KPI is worked out again here with plain pandas,
     straight from loans.csv and applications.csv, with the period dates typed in by hand,
     unfiltered and for several filter choices.
  2. Offers accepted: only approvals at least 5 days before each period's last day; the
     same rule for both periods; not shown with a payment-method filter.
  3. In progress now: rebuilt independently, one loan at a time, for both dates.
  4. Filter consistency: payment methods and loan purposes add up to the total.
  5. Consistency with the Business Overview (loans funded, new loan funding, funding
     success, direct-pay funding time).
  6. Page content: tile order, units, colour directions; no findings, causes,
     recommendations, Attention labels or estimates.
  7. Safety: no answer key in the new code; analysis.py and the Quality Insights page
     unchanged since the last commit; no data file changed.

It never opens an answer key and writes nothing.

Run from the project folder:
    .\\.venv\\Scripts\\python.exe -B dev/check_funding.py
"""

import ast
import math
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import funding_metrics as fm  # noqa: E402
import lending_metrics as lm  # noqa: E402
from views import funding_content as content  # noqa: E402

results = []


def check(group, name, ok, detail=""):
    results.append((group, bool(ok), name, detail))


def close(a, b):
    if a is None or b is None:
        return a is b
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    return math.isclose(float(a), float(b), rel_tol=0, abs_tol=1e-9)


# ---- Independent inputs: plain CSV reads, dates typed in by hand --------------------------
DATA = ROOT / "data" / "lending"
LOANS = pd.read_csv(DATA / "loans.csv", parse_dates=["Approval Date", "Acceptance Date", "Outcome Date"])
NEW = LOANS[LOANS["Loan Source"] == "New (in window)"]
APPS = pd.read_csv(DATA / "applications.csv", parse_dates=["Decision Date"])
T = pd.Timestamp
WINDOWS = {   # mode: (comparison, current, comparison days, current days)
    "mtd": ((T("2026-10-01"), T("2026-10-22")), (T("2026-11-01"), T("2026-11-22")), 22, 22),
    "rolling": ((T("2026-08-31"), T("2026-10-25")), (T("2026-10-26"), T("2026-11-22")), 56, 28),
}
FILTER_CASES = {
    "no filter": {},
    "Direct pay": {"method": "Direct pay to creditors"},
    "Same-day debit card": {"method": "Same-day debit card"},
    "Debt consolidation": {"purpose": "Debt consolidation"},
    "Medical": {"purpose": "Medical"},
    "Bank transfer + Home improvement": {"method": "Bank transfer (ACH)", "purpose": "Home improvement"},
}


def pick(f):
    loans, apps = NEW, APPS
    if f.get("method"):
        loans = loans[loans["Disbursement Method"] == f["method"]]
    if f.get("purpose"):
        loans = loans[loans["Loan Purpose"] == f["purpose"]]
        apps = apps[apps["Loan Purpose"] == f["purpose"]]
    return loans, apps


def expected(f, w):
    loans, apps = pick(f)
    out = lambda t: t[(t["Outcome Date"] >= w[0]) & (t["Outcome Date"] <= w[1])]
    funded = out(loans[loans["Funding Status"] == "Funded"])
    finished = out(loans[loans["Funding Status"].isin(["Funded", "Failed", "Cancelled"])])
    last_approval = w[1] - pd.Timedelta(days=5)
    approved = apps[(apps["Application Status"] == "Approved") & (apps["Decision Date"] >= w[0])
                    & (apps["Decision Date"] <= last_approval)]
    acc = None if f.get("method") else (approved["Application_ID"].isin(loans["Application_ID"]).sum() / len(approved)
                                        if len(approved) else float("nan"))
    return {"funded": len(funded), "amount": float(funded["Funded Amount"].sum()),
            "success": len(funded) / len(finished) if len(finished) else float("nan"),
            "days": float(funded["Days Approval to Funding"].mean()) if len(funded) else float("nan"),
            "accepted": acc}


def in_progress_independent(f, day):
    loans, _ = pick(f)
    n = 0
    for accepted_on, outcome_on in zip(loans["Acceptance Date"], loans["Outcome Date"]):
        if accepted_on <= day and (pd.isna(outcome_on) or outcome_on > day):
            n += 1
    return n


d = lm.load_data()

for mode in ("mtd", "rolling"):
    G = mode.upper()
    period = lm.reporting_period(mode)
    comp_w, cur_w, comp_days, cur_days = WINDOWS[mode]
    check(G, "Period dates match the hand-typed dates", period["comparison"] == comp_w and period["current"] == cur_w)

    # 1-3. Independent recalculation
    for case, f in FILTER_CASES.items():
        k = fm.kpis(d, period, f)
        e_prev, e_cur = expected(f, comp_w), expected(f, cur_w)
        bad = []
        for key, name in (("funded", "loans_funded"), ("amount", "new_loan_funding")):
            c = k[name]
            per_day = (e_cur[key] / cur_days) / (e_prev[key] / comp_days) - 1 if e_prev[key] else float("nan")
            shown = (e_prev[key], e_cur[key]) if mode == "mtd" else (e_prev[key] / (comp_days / 7), e_cur[key] / (cur_days / 7))
            if not (close(float(c["total_last"]), float(e_cur[key])) and close(float(c["previous"]), float(shown[0]))
                    and close(float(c["last"]), float(shown[1])) and close(c["change"], per_day)):
                bad.append(name)
        for key, name in (("success", "funding_success"), ("days", "days_to_fund")):
            c = k[name]
            if not (close(c["last"], e_cur[key]) and close(c["previous"], e_prev[key])
                    and close(c["change"], e_cur[key] - e_prev[key])):
                bad.append(name)
        acc = k["offers_accepted"]
        if f.get("method"):
            if acc is not None:
                bad.append("offers_accepted should be unavailable")
        elif not (close(acc["last"], e_cur["accepted"]) and close(acc["previous"], e_prev["accepted"])):
            bad.append("offers_accepted")
        ip = k["in_progress_now"]
        if not (ip["last"] == in_progress_independent(f, cur_w[1]) and ip["previous"] == in_progress_independent(f, comp_w[1])):
            bad.append("in_progress_now")
        check(G, f"[{case}] all six KPIs equal an independent recalculation", not bad,
              ", ".join(bad) if bad else f"funded {e_cur['funded']}, success {e_cur['success']:.4f}, "
                                         f"in progress {ip['last']} (vs {ip['previous']})")

    k = fm.kpis(d, period)
    acc = k["offers_accepted"]
    check(G, "Offers accepted counts approvals up to 5 days before each period's last day (both periods)",
          acc["approved_to"] == cur_w[1] - pd.Timedelta(days=5)
          and acc["previous_approved_to"] == comp_w[1] - pd.Timedelta(days=5),
          f"{acc['approved_to']:%d %b} / {acc['previous_approved_to']:%d %b}")
    check(G, "In progress on the reporting date equals the loans whose status is still In progress",
          k["in_progress_now"]["last"] == int((NEW["Funding Status"] == "In progress").sum()))

    # 4. Filter consistency
    m = k["measures"]["last"]
    for name, key, values in (("payment methods", "method", fm.METHODS),
                              ("loan purposes", "purpose", sorted(NEW["Loan Purpose"].unique()))):
        parts = [fm.kpis(d, period, {key: v}) for v in values]
        check(G, f"The {name} add up to the total (funded, amount, finished, in progress)",
              sum(p["measures"]["last"]["funded"] for p in parts) == m["funded"]
              and close(sum(p["measures"]["last"]["funded_amount"] for p in parts), m["funded_amount"])
              and sum(p["measures"]["last"]["finished"] for p in parts) == m["finished"]
              and sum(p["in_progress_now"]["last"] for p in parts) == k["in_progress_now"]["last"])

    # 5. Consistency with the Business Overview
    o = lm.overview(d, period)
    check(G, "Loans funded and new loan funding equal the Business Overview tiles",
          close(o["kpis"]["loans_funded"]["last"], k["loans_funded"]["last"])
          and close(o["kpis"]["loans_funded"]["change"], k["loans_funded"]["change"])
          and close(o["kpis"]["new_loan_funding"]["total_last"], k["new_loan_funding"]["total_last"]))
    check(G, "Funding success equals the Business Overview card",
          close(o["areas"]["funding"]["funding_success"]["last"], k["funding_success"]["last"])
          and close(o["areas"]["funding"]["funding_success"]["previous"], k["funding_success"]["previous"]))
    direct = fm.kpis(d, period, {"method": "Direct pay to creditors"})["days_to_fund"]
    check(G, "Days to fund for direct pay equals the Business Overview 'Direct-pay funding time' card",
          close(o["areas"]["funding"]["direct_pay_funding_days"]["last"], direct["last"])
          and close(o["areas"]["funding"]["direct_pay_funding_days"]["previous"], direct["previous"]))
    check(G, "In progress on the reporting date equals the Business Overview '+N still in progress' pill",
          o["loans_in_progress"] == k["in_progress_now"]["last"])

    # Breakdowns and weekly
    f_ = fm.funding(d, period)
    t = f_["days_by_method"]
    check(G, "Days by method: funded counts add up to all loans funded in the period", int(t["Funded"].sum()) == m["funded"])
    fr = f_["failure_reasons"]
    check(G, "Failure and cancellation reasons add up to failed + cancelled in the period",
          int(fr.loc[fr["Status"] == "Failed", "Count"].sum()) == m["failed"]
          and int(fr.loc[fr["Status"] == "Cancelled", "Count"].sum()) == m["cancelled"])
    check(G, "Failure hover compares per week (never raw totals across periods of different length)",
          all(close(r["Per week"], r["Count"] / (cur_days / 7)) and close(r["Previous per week"], r["Previous count"] / (comp_days / 7))
              for _, r in fr.iterrows())
          and content.failure_series(f_)[2] == list(zip(fr["Per week"], fr["Previous per week"])))
    wk = f_["weekly"]
    funded_all = NEW[NEW["Funding Status"] == "Funded"]
    check(G, "Weekly: 26 weeks adding up to every funded loan and dollar",
          len(wk) == 26 and int(wk["Loans funded"].sum()) == len(funded_all)
          and close(float(wk["Amount funded"].sum()), float(funded_all["Funded Amount"].sum())))

    # 6. Page content
    tiles = content.kpi_tiles(f_)
    check(G, "Six tiles in the agreed order", [x["label"] for x in tiles] == [
        "Offers accepted", "Loans funded", "New loan funding", "Funding success", "Days to fund", "In progress now"])
    names = ["offers_accepted", "loans_funded", "new_loan_funding", "funding_success", "days_to_fund", "in_progress_now"]
    values = [k["offers_accepted"]["last"], k["loans_funded"]["last"], k["new_loan_funding"]["total_last"],
              k["funding_success"]["last"], k["days_to_fund"]["last"], k["in_progress_now"]["last"]]
    check(G, "Every tile shows the calculated value and change",
          all(close(float(x["value"]), float(v)) and close(x["change"], k[n]["change"])
              for x, n, v in zip(tiles, names, values)))
    check(G, "MR-1: Funding success is labelled 'of final outcomes' and the page note says what it excludes",
          tiles[3]["unit"] == "of final outcomes" and "Loans still in progress and offers never accepted are excluded"
          in content.SUCCESS_NOTE and "content.SUCCESS_NOTE" in (ROOT / "views" / "funding.py").read_text(encoding="utf-8"))
    check(G, "Offers accepted names the last approval date counted",
          tiles[0]["unit"] == f"approved to {(cur_w[1] - pd.Timedelta(days=5)).day} {(cur_w[1] - pd.Timedelta(days=5)):%b}")
    unit = "month to date" if mode == "mtd" else "a week"
    check(G, f"Loans funded says its basis ('{unit}'); in-progress names both dates",
          tiles[1]["unit"] == unit and tiles[5]["unit"] == "on 22 Nov"
          and tiles[5]["note"] == f"vs {k['in_progress_now']['previous']} on {comp_w[1].day} {comp_w[1]:%b}")
    check(G, "Colour direction: accepted, funded, funding, success higher-better; days lower-better; in progress neither",
          [x["higher_is_better"] for x in tiles] == [True, True, True, True, False, None])
    filtered_tiles = content.kpi_tiles(fm.funding(d, period, {"method": "Direct pay to creditors"}))
    check(G, "With a payment-method filter, Offers accepted shows no value and says why",
          filtered_tiles[0]["value"] is None and filtered_tiles[0]["note"] == content.ACCEPT_NOT_AVAILABLE)
    mlabels = content.method_labels(f_)
    check(G, "Days-by-method labels keep each full method name and show its funded count",
          len(mlabels) == len(t) and all(lbl.startswith(m + "<br>") and f">{n:,} loan" in lbl
                                         for lbl, m, n in zip(mlabels, t["Method"], t["Funded"])))
    labels, _, _ = content.failure_series(f_)
    words = " ".join(str(v) for x in tiles for v in x.values()).lower() + " " + " ".join(
        labels + [content.failures_subtitle(f_), content.method_subtitle(f_)]).lower()
    check(G, "No findings, causes, recommendations, Attention labels or estimates in the content",
          not any(w in words for w in ("because", "caused", "should", "recommend", "estimate", "attention",
                                       "opportunit", "could")))

# Filters and data facts
F = "FILTERS"
o = fm.filter_options(d)
check(F, "Payment-method and loan-purpose choices come from the data",
      o["method"] == fm.METHODS and o["purpose"] == sorted(NEW["Loan Purpose"].unique()))
m_ = NEW.merge(APPS[["Application_ID", "Loan Purpose", "Decision Date"]], on="Application_ID", suffixes=("", "_app"))
check(F, "Loan purpose and approval date agree between loans and applications (so both filters are fair)",
      len(m_) == len(NEW) and (m_["Loan Purpose"] == m_["Loan Purpose_app"]).all()
      and (m_["Approval Date"] == m_["Decision Date"]).all())
check(F, "Customers accept within 0-5 days of approval (the basis of the 5-day rule)",
      ((NEW["Acceptance Date"] - NEW["Approval Date"]).dt.days.between(0, 5)).all())
check(F, "The page uses the shared period selector (period kept across navigation)",
      "ui.period_selector()" in (ROOT / "views" / "funding.py").read_text(encoding="utf-8"))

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


new_files = ["funding_metrics.py", "views/funding.py", "views/funding_content.py"]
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
