"""
OpsTrace AI - Acquisition & Application checks (developer tool, Step 6a)

Checks acquisition_metrics.py and views/acquisition_content.py in BOTH reporting modes,
without a browser:
  1. Independent recalculation: every KPI is worked out again here with plain pandas,
     straight from the CSV files and with the period dates typed in by hand, unfiltered
     and for several filter choices. Rates must use the FILTERED visits / starts as the
     denominator.
  2. Filter consistency: the Mobile and Desktop figures add up to the total; the campaign
     rows add up to the total; campaign choices follow the traffic source.
  3. Consistency with the Business Overview funnel (visits, starts, completed).
  4. Drop-off, campaign table and weekly trend add up.
  5. Page content: tile order, units, colour directions; no findings, causes,
     recommendations, Attention labels or estimates.
  6. Safety: no answer key is read by the new files; analysis.py and the Quality Insights
     page are unchanged since the last commit; the data files are read, never written.

It never opens an answer key and writes nothing.

Run from the project folder:
    .\\.venv\\Scripts\\python.exe -B dev/check_acquisition.py
"""

import ast
import math
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import acquisition_metrics as am  # noqa: E402
import lending_metrics as lm  # noqa: E402
import ui  # noqa: E402
from views import acquisition_content as content  # noqa: E402

results = []


def check(group, name, ok, detail=""):
    results.append((group, bool(ok), name, detail))


def close(a, b):
    if isinstance(a, float) and isinstance(b, float) and math.isnan(a) and math.isnan(b):
        return True
    return math.isclose(float(a), float(b), rel_tol=0, abs_tol=1e-12)


# ---- Independent inputs: plain CSV reads, dates typed in by hand --------------------------
DATA = ROOT / "data" / "lending"
S = pd.read_csv(DATA / "web_sessions.csv", parse_dates=["Visit Date"])
A = pd.read_csv(DATA / "applications.csv", parse_dates=["Start Date", "Submit Date"])
T = lambda x: pd.Timestamp(x)
WINDOWS = {   # mode: (comparison, current, comparison days, current days)
    "mtd": ((T("2026-10-01"), T("2026-10-22")), (T("2026-11-01"), T("2026-11-22")), 22, 22),
    "rolling": ((T("2026-08-31"), T("2026-10-25")), (T("2026-10-26"), T("2026-11-22")), 56, 28),
}
FILTER_CASES = {
    "no filter": {},
    "Mobile only": {"device": "Mobile"},
    "Desktop only": {"device": "Desktop"},
    "Email only": {"source": "Email"},
    "Search & Social Ads": {"campaign": "CAM-10"},
    "No campaign": {"campaign": am.NO_CAMPAIGN},
    "Prescreened mail + Mobile": {"source": "Prescreened direct mail", "device": "Mobile"},
}


def pick(table, f):
    t = table
    if f.get("campaign") == am.NO_CAMPAIGN:
        t = t[t["Campaign_ID"].isna()]
    elif f.get("campaign"):
        t = t[t["Campaign_ID"] == f["campaign"]]
    if f.get("source"):
        t = t[t["Traffic Source"] == f["source"]]
    if f.get("device"):
        t = t[t["Device"] == f["device"]]
    return t


def expected(f, window):
    s, a = pick(S, f), pick(A, f)
    v = s[(s["Visit Date"] >= window[0]) & (s["Visit Date"] <= window[1])]
    st = a[(a["Start Date"] >= window[0]) & (a["Start Date"] <= window[1])]
    done = a[(a["Submitted"] == "Yes") & (a["Submit Date"] >= window[0]) & (a["Submit Date"] <= window[1])]
    return {"visits": len(v), "v2s": (v["Application Started"] == "Yes").sum() / len(v) if len(v) else float("nan"),
            "starts": len(st), "s2c": (st["Submitted"] == "Yes").sum() / len(st) if len(st) else float("nan"),
            "completed": len(done), "abandoned": int((st["Submitted"] == "No").sum())}


d = lm.load_data()
campaigns = am.load_campaigns()
FLOW = {"visits": "website_visits", "starts": "applications_started", "completed": "applications_completed",
        "abandoned": "abandoned_applications"}

for mode in ("mtd", "rolling"):
    G = mode.upper()
    period = lm.reporting_period(mode)
    comp_w, cur_w, comp_days, cur_days = WINDOWS[mode]
    check(G, "Period dates match the hand-typed dates", period["comparison"] == comp_w and period["current"] == cur_w)

    # 1. Independent recalculation, unfiltered and filtered
    for case, f in FILTER_CASES.items():
        k = am.kpis(d, period, f)
        e_prev, e_cur = expected(f, comp_w), expected(f, cur_w)
        ok, bad = True, []
        for key, name in FLOW.items():
            c = k[name]
            per_day_change = (e_cur[key] / cur_days) / (e_prev[key] / comp_days) - 1
            shown = (e_prev[key], e_cur[key]) if mode == "mtd" else (e_prev[key] / (comp_days / 7),
                                                                      e_cur[key] / (cur_days / 7))
            good = c["total_last"] == e_cur[key] and c["total_previous"] == e_prev[key] and close(c["change"], per_day_change) \
                and close(c["previous"], shown[0]) and close(c["last"], shown[1])
            ok &= good
            bad += [] if good else [name]
        for key, name in (("v2s", "visit_to_start"), ("s2c", "start_to_complete")):
            c = k[name]
            good = close(c["last"], e_cur[key]) and close(c["previous"], e_prev[key]) \
                and close(c["change"], e_cur[key] - e_prev[key])
            ok &= good
            bad += [] if good else [name]
        check(G, f"[{case}] all six KPIs equal an independent recalculation (filtered denominators)", ok,
              ", ".join(bad) if bad else f"visits {e_cur['visits']:,}, visit→start {e_cur['v2s']:.4f}, "
                                         f"start→complete {e_cur['s2c']:.4f}")

    # 2. Filter consistency
    total = am.kpis(d, period)["counts"]["last"]
    mob, desk = (am.kpis(d, period, {"device": x})["counts"]["last"] for x in ("Mobile", "Desktop"))
    check(G, "Mobile + Desktop add up to the total (visits, started visits, starts, submitted, abandoned, completed)",
          all(mob[x] + desk[x] == total[x] for x in total))
    by_source = [am.kpis(d, period, {"source": s})["counts"]["last"] for s in sorted(S["Traffic Source"].unique())]
    check(G, "The five traffic sources add up to the total", all(sum(c[x] for c in by_source) == total[x] for x in total))
    check(G, "Rates are not averages of sub-group rates: total visit→start = all started visits ÷ all visits",
          close(am.kpis(d, period)["visit_to_start"]["last"], total["visits_started"] / total["visits"]))

    # 3. Consistency with the Business Overview funnel (no filter)
    fc = lm.funnel_counts(d, cur_w)
    check(G, "Visits, starts and completed equal the Business Overview funnel",
          (total["visits"], total["starts"], total["completed"]) ==
          (fc["Website visits"], fc["Applications started"], fc["Applications completed"]),
          f"{total['visits']:,} / {total['starts']:,} / {total['completed']:,}")
    check(G, "Every started application is either submitted or abandoned",
          total["starts_submitted"] + total["starts_abandoned"] == total["starts"])

    # 4. Drop-off, campaign table, weekly trend
    a = am.acquisition(d, campaigns, period)
    drop = a["dropoff"]
    ok = True
    for device, rows in drop.groupby("Device"):
        started = int(rows["Started"].iloc[0])
        submitted = am.kpis(d, period, {"device": device})["counts"]["last"]["starts_submitted"]
        e = pick(A, {"device": device})
        e = e[(e["Start Date"] >= cur_w[0]) & (e["Start Date"] <= cur_w[1])]
        ok &= started == len(e) and int(rows["Stopped"].sum()) + submitted == started
        ok &= all(int(r.Stopped) == int(((e["Submitted"] == "No") & (e["Last Step Reached"] == r.Step)).sum())
                  for r in rows.itertuples())
    check(G, "Drop-off: per device, stopped counts match an independent count and stopped + submitted = started", ok)
    check(G, "Drop-off: both devices and all five steps shown with no filter", len(drop) == 10)
    only_mobile = am.dropoff_by_step(d, period, {"device": "Mobile"})
    check(G, "Drop-off with the Mobile filter shows Mobile only", set(only_mobile["Device"]) == {"Mobile"})
    t = a["campaigns"]
    check(G, "Campaign rows add up to the total visits and starts",
          int(t["Visits"].sum()) == total["visits"] and int(t["Starts"].sum()) == total["starts"])
    row = t[t["key"] == "CAM-10"].iloc[0]
    e = expected({"campaign": "CAM-10"}, cur_w)
    check(G, "Campaign row (Search & Social Ads) equals an independent recalculation",
          row["Visits"] == e["visits"] and close(row["Visit to start"], e["v2s"]) and close(row["Start to complete"], e["s2c"]))
    check(G, "Campaign table is sorted by visits, largest first", list(t["Visits"]) == sorted(t["Visits"], reverse=True))
    wk = a["weekly"]
    check(G, "Weekly trend: 26 weeks; weekly visits and starts add up to all visits and starts",
          len(wk) == 26 and int(wk["Visits"].sum()) == len(S) and int(wk["Starts"].sum()) == len(A))

    # 5. Page content
    tiles = content.kpi_tiles(a)
    check(G, "Six tiles in the agreed order (MR-1: 'Not submitted', was 'Abandoned starts')", [x["label"] for x in tiles] == [
        "Website visits", "Visit → start", "Starts", "Start → complete", "Completions", "Not submitted"])
    c_ = a["kpis"]["counts"]["last"]
    ident = content.starts_identity(a)
    check(G, "MR-1: the note shows started = submitted + not submitted (same applications) with this period's totals",
          f"{c_['starts']:,} started = {c_['starts_submitted']:,} submitted + {c_['starts_abandoned']:,} not submitted" in ident
          and c_["starts"] == c_["starts_submitted"] + c_["starts_abandoned"]
          and f"Completions ({c_['completed']:,}) count applications by submission date" in ident, ident)
    k = a["kpis"]
    names = ["website_visits", "visit_to_start", "applications_started", "start_to_complete",
             "applications_completed", "abandoned_applications"]
    check(G, "Every tile shows the calculated value, change and comparison value",
          all(close(x["value"], k[n]["last"]) and close(x["change"], k[n]["change"]) and close(x["previous"], k[n]["previous"])
              for x, n in zip(tiles, names)))
    unit = "month to date" if mode == "mtd" else "a week"
    check(G, f"Count tiles say their basis ('{unit}'); rate tiles have none",
          [x["unit"] for x in tiles] == [unit, None, unit, None, unit, unit])
    check(G, "Colour direction: visits neither; rates, starts, completed higher-better; not submitted lower-better",
          [x["higher_is_better"] for x in tiles] == [None, True, True, True, True, False])
    check(G, "Not submitted is a count (not a rate that would repeat start → complete)",
          tiles[5]["kind"] == "count" and tiles[5]["change_kind"] == "relative")
    headers, rows = content.campaign_rows(a)
    words = " ".join(str(c) for r in rows for c in r).lower() + " " + " ".join(
        str(v) for x in tiles for v in x.values()).lower()
    check(G, "No findings, causes, recommendations, Attention labels or estimates in the content",
          not any(w in words for w in ("because", "caused", "should", "recommend", "estimate", "attention",
                                       "opportunit", "could")))

# Filter options
o_all, o_email = am.filter_options(d, campaigns), am.filter_options(d, campaigns, "Email")
check("FILTERS", "Campaign choices follow the traffic source (Email: the two email campaigns only)",
      [c for c, _ in o_email["campaign"]] == ["CAM-08", "CAM-09"])
check("FILTERS", "All 11 campaigns plus 'No campaign' are offered with no source chosen",
      len(o_all["campaign"]) == 12 and o_all["campaign"][-1][0] == am.NO_CAMPAIGN)
check("FILTERS", "Traffic source and device choices come from the data",
      o_all["source"] == sorted(S["Traffic Source"].unique()) and o_all["device"] == ["Mobile", "Desktop"])
check("FILTERS", "Filters apply to this page only (the Business Overview page has no filter bar)",
      "filter_bar" not in (ROOT / "views" / "business_overview.py").read_text(encoding="utf-8"))

# Reporting-period preservation
P = "PERIOD LINKS"
src = (ROOT / "ui.py").read_text(encoding="utf-8")
check(P, "period_link builds 'page?period=mode'", ui.period_link("acquisition", "rolling") == "acquisition?period=rolling")
check(P, "The period selector reads the address when the session has no stored period, and keeps it up to date",
      "st.query_params.get(PERIOD_QUERY_KEY) in modes" in src and "st.query_params[PERIOD_QUERY_KEY] = mode" in src)

# Safety
Z = "SAFETY"
new_files = ["acquisition_metrics.py", "views/acquisition.py", "views/acquisition_content.py"]


def code_strings(path):
    """Every text value in a file's code (file names, column names...), leaving out docstrings,
    which only describe the file (they may say that it never reads the answer key)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
            and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and id(n) not in docs]


check(Z, "The new page files never refer to an answer key in their code",
      not any("answer" in s.lower() for f in new_files for s in code_strings(ROOT / f)))
git = r"C:\Program Files\Git\cmd\git.exe"
# analysis.py only since Step 8b: the Quality Insights page was then restyled (approved, presentation
# only) and dev/check_quality_page.py checks that it shows analysis.py's figures.
unchanged = subprocess.run([git, "diff", "--quiet", "HEAD", "--", "analysis.py"], cwd=ROOT).returncode == 0
check(Z, "analysis.py (the Quality Insights calculations) unchanged since the last commit", unchanged)
data_changed = subprocess.run([git, "status", "--porcelain", "--", "data"], cwd=ROOT, capture_output=True,
                              text=True).stdout.strip()
check(Z, "No data file changed", data_changed == "", data_changed)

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
