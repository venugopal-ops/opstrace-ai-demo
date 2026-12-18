"""
OpsTrace AI - Quality Insights page checks (developer tool, Step 8b restyle)

The Step 8b restyle is presentation only. This checks, without a browser, that:
  1. Every tile and every count on the restyled page is exactly analysis.py's figure
     (compare_windows), unfiltered and for several filter choices (supervisor, agent, LOB,
     channel, CTQ category, risk item).
  2. The unfiltered page shows the same figures as before the restyle (typed in by hand from
     the old page: 8.7% / 6.8%, 405 of 4,662 ... ).
  3. The page still calls analysis.py the same way (filter_data, compare_windows, weekly_trend),
     keeps its fixed windows (no app-wide period selector), offers the same filter choices,
     keeps the agent list narrowed to the chosen supervisors, and no longer uses the sidebar.
  4. Chart shading covers the same windows as before.
  5. Safety: analysis.py unchanged since the last commit; no answer key in the page code; no data
     file changed; no findings, causes or recommendations in the content.

It never opens an answer key and writes nothing.

Run from the project folder:
    .\\.venv\\Scripts\\python.exe -B dev/check_quality_page.py
"""

import ast
import math
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import analysis as a  # noqa: E402
from views import quality_insights_content as content  # noqa: E402

results = []


def check(group, name, ok, detail=""):
    results.append((group, bool(ok), name, detail))


def same(x, y):
    if x is None or y is None:
        return x is None and (y is None or (isinstance(y, float) and math.isnan(y)))
    return math.isclose(float(x), float(y), rel_tol=0, abs_tol=1e-12)


df = a.load_data()
page_src = (ROOT / "views" / "quality_insights.py").read_text(encoding="utf-8")

# 1. Tiles and counts equal analysis.py, unfiltered and filtered
sup = sorted(df["Supervisor Name"].unique())[0]
agent = sorted(a.filter_data(df, supervisors=[sup])["Agent Name"].unique())[0]
CASES = {
    "no filter": ({}, None, None),
    f"supervisor {sup}": ({"supervisors": [sup]}, None, None),
    f"agent {agent}": ({"supervisors": [sup], "agents": [agent]}, None, None),
    "first LOB": ({"lobs": [sorted(df["LOB / Campaign"].unique())[0]]}, None, None),
    "Chat channel": ({"channels": ["Chat"]}, None, None),
    f"CTQ category {a.CTQ_CATEGORIES[0]}": ({}, a.CTQ_CATEGORIES[0], None),
    f"risk item {a.RISK_ITEMS[0]}": ({}, None, a.RISK_ITEMS[0]),
    "Voice + CTQ + risk item": ({"channels": ["Voice"]}, a.CTQ_CATEGORIES[-1], a.RISK_ITEMS[-1]),
}
P = "1. PAGE FIGURES = analysis.py"
for case, (f, ctq, risk) in CASES.items():
    filtered = a.filter_data(df, f.get("supervisors"), f.get("agents"), f.get("lobs"), f.get("channels"))
    comp = a.compare_windows(filtered, ctq, risk)
    tiles = content.kpi_tiles(comp)
    ok = True
    for t, key in zip(tiles[:3], ("ctq_poor", "risk_fail", "risk_exception")):
        m = comp[key]
        ok &= same(t["value"], m["last_4"]["rate"]) and same(t["previous"], m["previous_8"]["rate"]) \
            and same(t["change"], m["change"])
    s_last, s_prev = comp["scores"]["last_4"], comp["scores"]["previous_8"]
    for t, key in zip(tiles[3:], ("avg_evaluation_score", "avg_final_score", "score_gap")):
        ok &= same(t["value"], s_last[key]) and same(t["previous"], s_prev[key]) \
            and same(t["change"], s_last[key] - s_prev[key])
    headers, rows = content.counts_rows(comp, ctq, risk)
    for row, key in zip(rows[:3], ("ctq_poor", "risk_fail", "risk_exception")):
        m = comp[key]
        ok &= row[1].startswith(f"{m['last_4']['count']:,} of {m['last_4']['denominator']:,} ") \
            and row[2].startswith(f"{m['previous_8']['count']:,} of {m['previous_8']['denominator']:,} ")
    ok &= rows[3][1] == f"{s_last['evaluations']:,} evaluations" and rows[3][2] == f"{s_prev['evaluations']:,} evaluations"
    check(P, f"[{case}] six tiles and the counts table equal analysis.compare_windows", ok,
          f"{len(filtered):,} evaluations, CTQ poor {comp['ctq_poor']['last_4']['rate']:.4f}")

# 2. Same unfiltered figures as the page showed before the restyle (typed in by hand)
B = "2. SAME FIGURES AS BEFORE THE RESTYLE"
comp = a.compare_windows(df)
tiles = content.kpi_tiles(comp)
headers, rows = content.counts_rows(comp)
shown = [ui_text for ui_text in (f"{t['value'] * 100:.1f}%" if t["kind"] == "pct" else f"{t['value']:.2f}" for t in tiles)]
check(B, "Tile values: 8.7% / 2.3% / 10.0% / 2.61 / 2.36 / 0.26", shown == ["8.7%", "2.3%", "10.0%", "2.61", "2.36", "0.26"],
      " / ".join(shown))
check(B, "Comparison values: 6.8% / 2.3% / 10.0% (previous 8 weeks)",
      [f"{t['previous'] * 100:.1f}%" for t in tiles[:3]] == ["6.8%", "2.3%", "10.0%"])
check(B, "Changes: +1.9 pts / -0.0 pts / +0.1 pts / -0.04 / -0.04 / -0.00",
      [f"{t['change'] * 100:+.1f}" for t in tiles[:3]] == ["+1.9", "-0.0", "+0.1"]
      and [f"{t['change']:+.2f}" for t in tiles[3:]] == ["-0.04", "-0.04", "-0.00"])
check(B, "Counts: 405 of 4,662 / 80 of 3,503 / 78 of 777 (last 4); 588 of 8,664 / 153 of 6,593 / 144 of 1,444 (previous 8)",
      [r[1].split(" (")[0] for r in rows[:3]] == ["405 of 4,662 CTQ ratings", "80 of 3,503 applicable risk checks",
                                                 "78 of 777 evaluations"]
      and [r[2].split(" (")[0] for r in rows[:3]] == ["588 of 8,664 CTQ ratings", "153 of 6,593 applicable risk checks",
                                                     "144 of 1,444 evaluations"])
check(B, "Colour direction: rates and the score gap lower-better; the two scores higher-better (as before)",
      [t["higher_is_better"] for t in tiles] == [False, False, False, True, True, False])
check(B, "MR-3 labels (M2-2a): 'Poor quality ratings' (of ratings (CTQ)); 'Risk exceptions' (share of evaluations)",
      tiles[0]["label"] == "Poor quality ratings" and tiles[0]["unit"] == "of ratings (CTQ)"
      and tiles[2]["label"] == "Risk exceptions" and tiles[2]["unit"] == "share of evaluations")
check(B, "MR-3 labels (M2-2a): counts table and chart title read 'Poor quality rating rate (CTQ)'",
      str(rows[0][0]) == "<b>Poor quality rating rate (CTQ)</b>"
      and content.chart_titles()["ctq"] == "Poor quality rating rate (CTQ)")

# 3. Same calls, filters and windows
S = "3. SAME CALCULATIONS, FILTERS AND WINDOWS"
check(S, "The page calls analysis.filter_data, compare_windows and weekly_trend with the same arguments",
      "a.filter_data(df, supervisors, agents, lobs, channels)" in page_src
      and "a.compare_windows(filtered, ctq_category, risk_item)" in page_src
      and "a.weekly_trend(filtered, ctq_category, risk_item, ALL_WEEKS)" in page_src)
check(S, "Same filter choices as before (supervisor, agent, LOB / campaign, channel, CTQ category, risk item)",
      all(s in page_src for s in ('sorted(df["Supervisor Name"].unique())', 'sorted(df["LOB / Campaign"].unique())',
                                  'sorted(df["Channel"].unique())', "[content.ALL_CTQ] + a.CTQ_CATEGORIES",
                                  "[content.ALL_RISK] + a.RISK_ITEMS"))
      and "a.filter_data(df, supervisors=supervisors)" in page_src)
check(S, "Filters moved out of the sidebar (no st.sidebar on the page)", "st.sidebar" not in page_src)
check(S, "Fixed windows kept: no app-wide period selector on this page", "period_selector" not in page_src)
prev_w, last_w = content.chart_windows()
half = pd.Timedelta(days=3.5)
check(S, "Chart shading covers the same windows as before the restyle",
      prev_w == (a.PREVIOUS_8_START - half, a.LAST_4_START - half)
      and last_w == (a.LAST_4_START - half, a.LAST_4_END - pd.Timedelta(days=6) + half))
check(S, "Windows are analysis.py's: 26 Oct - 22 Nov 2026 vs 31 Aug - 25 Oct 2026",
      content.LAST_4_LABEL == "26 Oct – 22 Nov 2026" and content.PREVIOUS_8_LABEL == "31 Aug – 25 Oct 2026")
small = a.compare_windows(a.filter_data(df, agents=[agent]))
check(S, "Small-sample notes follow analysis.py's rule (shown when a denominator is below the minimum)",
      len(content.low_volume_notes(small)) == sum(small[k]["low_volume"] for k in ("ctq_poor", "risk_fail", "risk_exception"))
      + int(small["scores"]["low_volume"]) and content.low_volume_notes(comp) == [])

# 4. Safety
Z = "4. SAFETY"


def code_strings(path):
    """Every text value in a file's code, leaving out docstrings (which only describe the file)."""
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
            and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str)
            and id(n) not in docs]


git = r"C:\Program Files\Git\cmd\git.exe"
check(Z, "analysis.py (the QA calculations) unchanged since the last commit",
      subprocess.run([git, "diff", "--quiet", "HEAD", "--", "analysis.py"], cwd=ROOT).returncode == 0)
check(Z, "The page files never refer to an answer key in their code",
      not any("answer" in s.lower() for f in ("views/quality_insights.py", "views/quality_insights_content.py")
              for s in code_strings(ROOT / f)))
changed = subprocess.run([git, "status", "--porcelain", "--", "data"], cwd=ROOT, capture_output=True,
                         text=True).stdout.strip()
check(Z, "No data file changed", changed == "", changed)
words = " ".join(str(v) for t in tiles for v in t.values()).lower() + " " + " ".join(
    str(c) for r in rows for c in r).lower()
check(Z, "No findings, causes, recommendations, Attention labels or estimates in the content",
      not any(w in words for w in ("because", "caused", "should", "recommend", "estimate", "attention", "opportunit")))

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
