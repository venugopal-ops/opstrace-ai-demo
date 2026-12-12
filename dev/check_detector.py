"""
OpsTrace AI - change detector checks (developer tool, Step 9a)

  1. The statistical tests match published reference values (normal, Student t, binomial),
     and each measure type uses its own test.
  2. Independent scenarios built by hand (not from the data): a sustained problem, an
     improvement, a small sample, a one-week spike, a change that is not sustained, a change
     that could be chance, a change too small to list, a rate near 100%, and one case of each
     measure type (rate, average, count, snapshot rate).
  3. Segments: "where it's concentrated" and when a segment is listed on its own.
  4. Priority bands follow the frozen rules.
  5. On the real data: every listed finding passes all four gates; the detector's measures equal
     the page figures for the same windows; the windows are the fixed ones; nothing says why or
     recommends anything.
  6. Safety: the detector never refers to an answer key; the frozen rules in DESIGN.md match the
     constants in detector.py; analysis.py and the data files are unchanged.

Then it prints the detector's actual findings, improvements and watch list with their evidence.

It never opens an answer key and writes nothing.

Run from the project folder:
    .\\.venv\\Scripts\\python.exe -B dev/check_detector.py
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
import analysis as qa_analysis  # noqa: E402
import collections_metrics as cm  # noqa: E402
import detector as det  # noqa: E402
import funding_metrics as fm  # noqa: E402
import lending_metrics as lm  # noqa: E402
import servicing_metrics as sm  # noqa: E402
import underwriting_metrics as um  # noqa: E402

results = []


def check(group, name, ok, detail=""):
    results.append((group, bool(ok), name, detail))


def near(x, y, tol):
    return x is not None and y is not None and abs(x - y) <= tol


# =============================================================================
# 1. STATISTICAL TESTS vs published reference values
# =============================================================================
S = "1. STATISTICAL TESTS"
check(S, "Normal: z = 1.96 gives p = 0.0500 (two-sided)", near(det.normal_two_sided(1.96), 0.049996, 1e-5))
check(S, "Normal: z = 2.576 gives p = 0.0100", near(det.normal_two_sided(2.576), 0.009996, 1e-5))
check(S, "Student t: t = 2.228, df = 10 gives p = 0.050 (table value)", near(det.t_two_sided(2.228139, 10), 0.05, 1e-5))
check(S, "Student t: t = 2.0, df = 10 gives p = 0.0734", near(det.t_two_sided(2.0, 10), 0.073388, 1e-5))
check(S, "Student t: t = 4.032, df = 5 gives p = 0.010 (table value)", near(det.t_two_sided(4.032143, 5), 0.01, 1e-5))
check(S, "Student t approaches the normal for large df (t = 1.96, df = 100000)",
      near(det.t_two_sided(1.96, 100000), 0.05, 1e-4))
check(S, "Binomial: 10 of 10 at p = 0.5 gives 2/1024 = 0.00195", near(det.binomial_two_sided(10, 10, 0.5), 2 / 1024, 1e-12))
check(S, "Binomial: 2 of 10 at p = 0.5 gives 112/1024 = 0.1094", near(det.binomial_two_sided(2, 10, 0.5), 112 / 1024, 1e-12))
check(S, "Binomial: 7 of 20 at p = 0.5 gives 0.2632", near(det.binomial_two_sided(7, 20, 0.5), 0.263176, 1e-5))
# Two-proportion by hand: 10/100 vs 20/100 -> pooled 0.15, se 0.0504975, z 1.98030
z = 0.10 / math.sqrt(0.15 * 0.85 * (1 / 100 + 1 / 100))
check(S, "Two-proportion z-test: 10/100 vs 20/100 gives z = 1.980, p = 0.0477",
      near(z, 1.98030, 1e-4) and near(det.two_proportion_test(10, 100, 20, 100), det.normal_two_sided(z), 1e-12)
      and near(det.two_proportion_test(10, 100, 20, 100), 0.04768, 1e-4))
# Welch by hand: [1..5] vs [2,4,6,8,10] -> t = 1.8974, df = 5.882
t_hand, df_hand = 3 / math.sqrt(2.5 / 5 + 10 / 5), (2.5 / 5 + 10 / 5) ** 2 / ((2.5 / 5) ** 2 / 4 + (10 / 5) ** 2 / 4)
check(S, "Welch t-test: [1..5] vs [2,4,..,10] gives t = 1.897 on 5.88 df (p = 0.108)",
      near(t_hand, 1.897367, 1e-5) and near(df_hand, 5.882353, 1e-5)
      and near(det.welch_test([1, 2, 3, 4, 5], [2, 4, 6, 8, 10]), det.t_two_sided(t_hand, df_hand), 1e-12)
      and near(det.welch_test([1, 2, 3, 4, 5], [2, 4, 6, 8, 10]), 0.1077, 2e-3))
check(S, "Poisson rate test: 80 events in 8 weeks vs 80 in 4 weeks = binomial(80 of 160 at 4/12)",
      near(det.poisson_rate_test(80, 8, 80, 4), det.binomial_two_sided(80, 160, 4 / 12), 1e-12)
      and det.poisson_rate_test(80, 8, 80, 4) < 1e-4)
check(S, "Poisson rate test: no change (80 in 8 weeks vs 40 in 4) gives a large p",
      det.poisson_rate_test(80, 8, 40, 4) > 0.9)


# =============================================================================
# Scenario builders (hand-made records; weeks 14-21 previous, 22-25 last)
# =============================================================================

def rate_records(prev_rate, last_rates, n_per_week):
    """Exactly round(rate * n) hits in each week."""
    rows = []
    for w in det.PREVIOUS_WEEKS:
        hits = round(prev_rate * n_per_week)
        rows += [(w, i < hits) for i in range(n_per_week)]
    for w, r in zip(det.LAST_WEEKS, last_rates):
        hits = round(r * n_per_week)
        rows += [(w, i < hits) for i in range(n_per_week)]
    return pd.DataFrame(rows, columns=["week", "hit"])


def average_records(prev_values, last_values):
    rows = [(w, v) for w in det.PREVIOUS_WEEKS for v in prev_values]
    rows += [(w, v) for w in det.LAST_WEEKS for v in last_values]
    return pd.DataFrame(rows, columns=["week", "value"])


def count_records(prev_per_week, last_per_week):
    rows = [(w,) for w in det.PREVIOUS_WEEKS for _ in range(prev_per_week)]
    rows += [(w,) for w, n in zip(det.LAST_WEEKS, last_per_week) for _ in range(n)]
    return pd.DataFrame(rows, columns=["week"])


def snapshot_records(prev_shares, last_shares, loans):
    rows = []
    for w, s in zip(det.PREVIOUS_WEEKS + det.LAST_WEEKS, prev_shares + last_shares):
        hits = round(s * loans)
        rows += [(w, i < hits) for i in range(loans)]
    return pd.DataFrame(rows, columns=["week", "hit"])


# =============================================================================
# 2. INDEPENDENT SCENARIOS
# =============================================================================
C = "2. SCENARIOS"
r = det.evaluate(rate_records(0.10, [0.20] * 4, 200), det.RATE, det.LOWER)
check(C, "Sustained genuine problem (10% -> 20% every week, 200 cases a week) is a PROBLEM, High priority",
      r["status"] == det.PROBLEM and r["priority"] == "High" and r["weeks_moved"] == 4, f"p = {r['p_value']:.2e}")
r = det.evaluate(rate_records(0.20, [0.10] * 4, 200), det.RATE, det.LOWER)
check(C, "Sustained improvement (a lower-is-better rate 20% -> 10%) is an IMPROVEMENT", r["status"] == det.IMPROVEMENT)
r = det.evaluate(rate_records(0.10, [0.50] * 4, 5), det.RATE, det.LOWER)
check(C, "Small sample (5 cases a week: 40 vs 20) is INCONCLUSIVE 'too few cases', even with a huge change",
      r["status"] == det.INCONCLUSIVE and r["reason"] == "too few cases", f"cases {r['cases']}")
r = det.evaluate(rate_records(0.10, [0.10, 0.10, 0.10, 0.60], 200), det.RATE, det.LOWER)
check(C, "One-week spike (only the last week jumps) is INCONCLUSIVE 'one-week spike'",
      r["status"] == det.INCONCLUSIVE and r["reason"] == "one-week spike",
      f"{r['previous']:.1%} -> {r['last']:.1%}; without the spike {r['without_extreme']:.1%}")
r = det.evaluate(rate_records(0.10, [0.10, 0.10, 0.30, 0.30], 200), det.RATE, det.LOWER)
check(C, "Change in only 2 of 4 weeks is INCONCLUSIVE 'not sustained'",
      r["status"] == det.INCONCLUSIVE and r["reason"] == "not sustained" and r["weeks_moved"] == 2)
r = det.evaluate(rate_records(0.10, [0.20] * 4, 10), det.RATE, det.LOWER)
check(C, "Big, sustained change on few cases (80 vs 40) with p = 0.13 is INCONCLUSIVE 'could be chance'",
      r["status"] == det.INCONCLUSIVE and r["reason"] == "could be chance" and near(r["p_value"], 0.1287, 2e-3),
      f"p = {r['p_value']:.3f}")
r = det.evaluate(rate_records(0.10, [0.11] * 4, 500), det.RATE, det.LOWER)
check(C, "Small change (10% -> 11%: +1 pt, +10%) is ignored (not listed), even though it is sustained",
      r["status"] is None)
r = det.evaluate(rate_records(0.96, [0.88] * 4, 200), det.RATE, det.HIGHER)
check(C, "Rate near 100% (success 96% -> 88%) is judged on the rarer outcome (failures 4% -> 12%): a PROBLEM",
      r["status"] == det.PROBLEM and near(r["relative"], 2.0, 1e-9), f"relative change {r['relative']:.0%}")
r = det.evaluate(rate_records(0.40, [0.48] * 4, 200), det.RATE, det.HIGHER)
check(C, "A higher-is-better rate rising 40% -> 48% (+20% relative, +8 pts) is an IMPROVEMENT",
      r["status"] == det.IMPROVEMENT)
prev_vals, last_vals = [1.0, 1.5, 2.0] * 10, [3.0, 3.5, 4.0] * 10
r = det.evaluate(average_records(prev_vals, last_vals), det.AVERAGE, det.LOWER)
check(C, "AVERAGE (days 1.5 -> 3.5) is a PROBLEM, tested with Welch's t-test on the individual values",
      r["status"] == det.PROBLEM and near(r["p_value"], det.welch_test(prev_vals * 8, last_vals * 4), 1e-15))
r = det.evaluate(count_records(10, [20] * 4), det.COUNT, det.LOWER)
check(C, "COUNT (10 -> 20 events a week) is a PROBLEM, tested with the Poisson rate test",
      r["status"] == det.PROBLEM and near(r["p_value"], det.poisson_rate_test(80, 8, 80, 4), 1e-15))
r = det.evaluate(count_records(10, [11] * 4), det.COUNT, det.LOWER)
check(C, "COUNT with a 10% rise (10 -> 11 a week) is ignored", r["status"] is None)
prev_sh = [0.030, 0.031, 0.029, 0.030, 0.031, 0.029, 0.030, 0.030]
r = det.evaluate(snapshot_records(prev_sh, [0.060, 0.061, 0.059, 0.060], 1000), det.SNAPSHOT, det.LOWER)
check(C, "SNAPSHOT rate (3% -> 6% of loans) is a PROBLEM, tested on the 12 weekly shares (not on loan-weeks)",
      r["status"] == det.PROBLEM and near(r["p_value"], det.welch_test(prev_sh, [0.060, 0.061, 0.059, 0.060]), 1e-9))
r = det.evaluate(snapshot_records(prev_sh, [0.045] * 4, 1000), det.SNAPSHOT, det.LOWER)
check(C, "SNAPSHOT rate 3% -> 4.5% (+1.5 pts, under the 2-point minimum) is ignored", r["status"] is None)
r = det.evaluate(snapshot_records([0.05] * 8, [0.20] * 4, 20), det.SNAPSHOT, det.LOWER)
check(C, "SNAPSHOT with 20 loans per snapshot (1 -> 4 past due) is INCONCLUSIVE 'too few cases'",
      r["status"] == det.INCONCLUSIVE and r["reason"] == "too few cases")
r = det.evaluate(rate_records(0.0, [0.10] * 4, 50), det.RATE, det.LOWER)
check(C, "Amendment 1: a rate with enough cases (400 / 200) but 0 events before is INCONCLUSIVE 'too few events'",
      r["status"] == det.INCONCLUSIVE and r["reason"] == "too few events" and r["events"] == (0, 20),
      f"events {r['events']}")
r = det.evaluate(rate_records(0.96, [0.88] * 4, 200), det.RATE, det.HIGHER)
check(C, "Amendment 1: 'events' are the rarer outcome (failures 64 -> 96, not successes 1,536 -> 704)",
      r["events"] == (64, 96) and r["status"] == det.PROBLEM)
r = det.evaluate(snapshot_records([0.03] * 8, [0.0] * 4, 100), det.SNAPSHOT, det.LOWER)
p_degenerate = det.welch_test([0.03] * 8, [0.0] * 4)
check(C, "Amendment 1: a snapshot share 3% -> 0% (3 -> 0 loans per snapshot) is 'too few events', not an improvement",
      r["status"] == det.INCONCLUSIVE and r["reason"] == "too few events",
      f"without the rule the zero-variance Welch p-value would be {p_degenerate:.0e}")
r = det.evaluate(snapshot_records([0.05] * 8, [0.10] * 4, 100), det.SNAPSHOT, det.LOWER)
check(C, "Amendment 1: a snapshot share 5% -> 10% of 100 loans (5 -> 10 a snapshot) passes the events gate",
      r["events"] == (5.0, 10.0) and r["reason"] != "too few events")
rate_p = det.evaluate(rate_records(0.10, [0.20] * 4, 200), det.RATE, det.LOWER)["p_value"]
records = rate_records(0.10, [0.20] * 4, 200)
check(C, "Each type uses its own test: the same 0/1 data tested as a RATE gives the z-test p-value, not Welch's",
      near(rate_p, det.two_proportion_test(160, 1600, 160, 800), 1e-15)
      and not near(rate_p, det.welch_test(list(records[records['week'] < 22]['hit'].astype(float)),
                                          list(records[records['week'] >= 22]['hit'].astype(float))), 1e-15))


# =============================================================================
# 3. SEGMENTS: concentration and separate segment findings
# =============================================================================
G = "3. SEGMENTS"


def two_segment_records(a_prev, a_last, b_prev, b_last, n_a, n_b):
    ra = rate_records(a_prev, [a_last] * 4, n_a).assign(Device="A")
    rb = rate_records(b_prev, [b_last] * 4, n_b).assign(Device="B")
    return pd.concat([ra, rb], ignore_index=True)


m = det.Measure("t", "Test", "test", "Test rate", det.RATE, det.LOWER,
                lambda: two_segment_records(0.10, 0.30, 0.10, 0.11, 200, 200),
                [("Device", det._column_segments("Device"))])
items, n = det.scan_measure(m)
whole = [i for i in items if i["segment"] is None]
check(G, "A change carried by one segment is reported once, 'mainly' in that segment (>= 50% of the extra cases)",
      len(items) == 1 and whole and whole[0]["status"] == det.PROBLEM and whole[0]["concentration"]
      and whole[0]["concentration"][0][:2] == ["Device", "A"] and whole[0]["concentration"][0][2] >= 0.5,
      f"{whole[0]['concentration'][0][2]:.0%} of the extra cases in segment A" if whole and whole[0]["concentration"] else "")
check(G, "Evaluations counted: the whole measure plus each segment", n == 3)
m = det.Measure("t2", "Test", "test", "Test rate", det.RATE, det.LOWER,
                lambda: two_segment_records(0.10, 0.30, 0.10, 0.10, 100, 1900),   # whole: 10% -> 11%, too small
                [("Device", det._column_segments("Device"))])
items, _ = det.scan_measure(m)
check(G, "A segment problem hidden in a stable whole is listed on its own (the whole is not a finding)",
      [(i["segment"], i["status"]) for i in items] == [(("Device", "A"), det.PROBLEM)])
m = det.Measure("t3", "Test", "test", "Test rate", det.RATE, det.LOWER,
                lambda: two_segment_records(0.10, 0.50, 0.10, 0.10, 3, 900),
                [("Device", det._column_segments("Device"))])
items, _ = det.scan_measure(m)
check(G, "A segment with too few cases is not listed on its own", items == [])

# =============================================================================
# 4. PRIORITY BANDS
# =============================================================================
P = "4. PRIORITY"
check(P, "High: +100% relative, all 4 weeks, p < 0.001",
      det.evaluate(rate_records(0.10, [0.20] * 4, 200), det.RATE, det.LOWER)["priority"] == "High")
r = det.evaluate(rate_records(0.10, [0.135] * 4, 400), det.RATE, det.LOWER)
check(P, "Medium: +35% relative (under 50%)", r["status"] == det.PROBLEM and r["priority"] == "Medium",
      f"relative {r['relative']:.0%}, p = {r['p_value']:.4f}")
r = det.evaluate(rate_records(0.30, [0.41, 0.41, 0.41, 0.29], 400), det.RATE, det.LOWER)
check(P, "Low: +27% relative in 3 of 4 weeks (under 30%, not all 4 weeks)", r["status"] == det.PROBLEM and r["priority"] == "Low",
      f"relative {r['relative']:.0%}, {r['weeks_moved']} of 4 weeks")
r = det.evaluate(rate_records(0.40, [0.48] * 4, 200), det.RATE, det.HIGHER)
check(P, "A change exactly on the 20% threshold counts as 'at least 20%' (40% -> 48%)",
      r["status"] is not None and near(r["relative"], 0.20, 1e-9))

# =============================================================================
# 5. REAL DATA
# =============================================================================
R = "5. REAL DATA"
d = lm.load_data()
d["campaigns"] = am.load_campaigns()
qa = qa_analysis.load_data()
out = det.run(d, qa)
listed = out["problems"] + out["improvements"]

check(R, "Detection windows are the fixed rolling windows (= lending_metrics.FIXED_ROLLING and analysis.py)",
      lm.START_DATE + pd.Timedelta(weeks=det.PREVIOUS_WEEKS[0]) == lm.FIXED_ROLLING["comparison"][0] == qa_analysis.PREVIOUS_8_START
      and lm.START_DATE + pd.Timedelta(weeks=det.LAST_WEEKS[-1], days=6) == lm.FIXED_ROLLING["current"][1] == qa_analysis.LAST_4_END
      and lm.START_DATE + pd.Timedelta(weeks=det.LAST_WEEKS[0]) == lm.FIXED_ROLLING["current"][0])
check(R, "Every problem and improvement passes all four gates",
      all(i["cases"][0] >= 30 and i["cases"][1] >= 30 and i["weeks_moved"] >= 3 and i["p_value"] < 0.01
          and det._big_enough(i["kind"], i["previous"], i["last"])
          and det._big_enough(i["kind"], i["previous"], i["without_extreme"]) for i in listed),
      f"{len(out['problems'])} problems, {len(out['improvements'])} improvements")
check(R, "Amendment 1: every listed rate or snapshot-rate finding has at least 5 events of the rarer outcome in each window",
      all(min(i["events"]) >= 5 for i in listed if i["kind"] in (det.RATE, det.SNAPSHOT)),
      f"smallest: {min((min(i['events']) for i in listed if i['events']), default=0):.1f}")
check(R, "Every watch-list item passed gate 1 and names the gate it failed",
      all(det._big_enough(i["kind"], i["previous"], i["last"])
          and i["reason"] in ("too few cases", "too few events", "one-week spike", "not sustained", "could be chance")
          for i in out["watch"]))
check(R, "Problems point the bad way and improvements the good way",
      all(i["change"] * i["better"] < 0 for i in out["problems"]) and all(i["change"] * i["better"] > 0 for i in out["improvements"]))

# The detector's measures equal the page figures for the same windows
period = lm.FIXED_ROLLING
by_key = {m.key: m for m in det.catalogue(d, qa)}


def whole(key):
    m = by_key[key]
    return det.evaluate(m.build(), m.kind, m.better)


acq = am.kpis(d, period)
uw = um.kpis(d, period)
fu = fm.kpis(d, period)
sv = sm.kpis(d, period)
co = cm.kpis(d, period)
qc = qa_analysis.compare_windows(qa)
pairs = [
    ("Visit -> start", whole("acq_visit_to_start"), acq["visit_to_start"]),
    ("Start -> complete", whole("acq_start_to_complete"), acq["start_to_complete"]),
    ("Approval rate (of decisions)", whole("uw_approval_rate"), uw["approval_rate"]),
    ("Review turnaround", whole("uw_review_turnaround"), uw["review_turnaround"]),
    ("Time to decision", whole("uw_time_to_decision"), uw["time_to_decision"]),
    ("Funding success", whole("fund_success"), fu["funding_success"]),
    ("Days to fund", whole("fund_days_to_fund"), fu["days_to_fund"]),
    ("Resolved first time", whole("svc_resolved_first_time"), sv["first_contact_resolution"]),
    ("Repeat contacts", whole("svc_repeat_contacts"), sv["repeat_contacts"]),
    ("Resolution time", whole("svc_resolution_hours"), sv["resolution_hours"]),
    ("Customers reached", whole("col_reached"), co["customers_reached"]),
    ("Promise rate", whole("col_promise_rate"), co["promise_rate"]),
    ("Promises kept", whole("col_promises_kept"), co["promises_kept"]),
    ("30+ days past due", whole("port_past_due_30"), co["past_due_30_plus"]),
]
bad = [n for n, r_, page in pairs if not (near(r_["previous"], page["previous"], 1e-9) and near(r_["last"], page["last"], 1e-9))]
check(R, "The detector's whole-measure values equal the pages' figures for the same windows (14 measures)",
      not bad, ", ".join(bad) or "all equal")
qa_bad = [k for k, key in (("ctq_poor", "qa_ctq_poor"), ("risk_fail", "qa_risk_fail"), ("risk_exception", "qa_risk_exception"))
          if not (near(whole(key)["previous"], qc[k]["previous_8"]["rate"], 1e-12)
                  and near(whole(key)["last"], qc[k]["last_4"]["rate"], 1e-12))]
check(R, "Quality measures equal analysis.py's figures (CTQ poor 6.8% -> 8.7%, risk fail, exception)",
      not qa_bad, ", ".join(qa_bad) or "all equal")
events = whole("col_events_assistance_request")
check(R, "Count measure (assistance requests a week) equals an independent count",
      near(events["last"], int(d["account_events"].pipe(lambda e: ((e["Event Type"] == "Assistance request")
                                                                     & e["Event Date"].between(*period["current"])).sum())) / 4, 1e-12))
text = " ".join(str(i.get(k)) for i in listed + out["watch"] for k in ("name", "reason", "segment", "concentration")).lower()
import re  # noqa: E402
check(R, "Findings state what and where only: no 'because', 'caused', 'should', 'recommend' or 'solution' (whole words)",
      not re.search(r"\b(because|caused|should|recommend\w*|solutions?)\b", text))

# =============================================================================
# 6. SAFETY
# =============================================================================
Z = "6. SAFETY"


def code_strings(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
            and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs]


check(Z, "detector.py never refers to an answer key in its code",
      not any("answer" in s.lower() for s in code_strings(ROOT / "detector.py")))
design = (ROOT / "docs" / "DESIGN.md").read_text(encoding="utf-8")
section = design[design.index("### 11.1 Change detector rules"):design.index("## 12.")]
check(Z, "The frozen rules in DESIGN.md 11.1 match the constants in detector.py",
      det.MIN_RELATIVE == 0.20 and "at least 20%" in section and det.MIN_POINTS == 0.02 and "2 percentage points" in section
      and det.MIN_CASES == 30 and "At least 30 cases" in section and det.MIN_WEEKS_MOVED == 3 and "3 of the 4" in section
      and det.P_MAX == 0.01 and "p < 0.01" in section and det.CONCENTRATION_SHARE == 0.5 and "at least 50%" in section
      and det.HIGH_RELATIVE == 0.5 and det.MEDIUM_RELATIVE == 0.3 and det.STRONG_P == 0.001 and "p < 0.001" in section
      and det.MIN_EVENTS == 5 and "Amendment 1" in section and "5 cases of the rarer outcome in each window" in section)
git = r"C:\Program Files\Git\cmd\git.exe"
check(Z, "analysis.py unchanged since the last commit",
      subprocess.run([git, "diff", "--quiet", "HEAD", "--", "analysis.py"], cwd=ROOT).returncode == 0)
changed = subprocess.run([git, "status", "--porcelain", "--", "data"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
check(Z, "No data file changed", changed == "", changed)

# =============================================================================
# REPORT
# =============================================================================
current = None
for group, ok, name, detail in results:
    if group != current:
        print(f"\n{group}")
        current = group
    print(f"  [{'PASS' if ok else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
passed = sum(ok for _, ok, _, _ in results)
print(f"\n{passed} of {len(results)} checks passed")
print("OVERALL: " + ("ALL CHECKS PASSED" if passed == len(results) else "SOME CHECKS FAILED"))


def fmt(kind, v, name=""):
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "–"
    if kind in (det.RATE, det.SNAPSHOT):
        return f"{v:.1%}"
    if kind == det.COUNT:
        return f"{v:.1f}/wk"
    return f"{v:.2f}"


def line(i):
    seg = f" [{i['segment'][0]}: {i['segment'][1]}]" if i["segment"] else ""
    pts = f"{i['change'] * 100:+.1f} pts" if i["kind"] in (det.RATE, det.SNAPSHOT) else f"{i['change']:+.2f}"
    ev = f" · events {i['events'][0]:.0f} / {i['events'][1]:.0f}" if i.get("events") else ""
    s = (f"  {i['area']:<18} {i['name']}{seg}\n      {fmt(i['kind'], i['previous'])} -> {fmt(i['kind'], i['last'])} "
         f"({pts}, {i['relative']:.0%} rel.) · cases {i['cases'][0]:,} / {i['cases'][1]:,}{ev} · "
         f"{i['weeks_moved']} of 4 weeks · p = {i['p_value']:.1e}")
    if i["status"] != det.INCONCLUSIVE:
        s += f" · {i['priority']} · {i['extra_per_week']:.1f} extra a week"
        for dim, label, share, prev, last in i["concentration"]:
            s += f"\n      mainly {dim} = {label}: {share:.0%} of the extra cases ({fmt(i['kind'], prev)} -> {fmt(i['kind'], last)})"
    else:
        s += f" · reason: {i['reason']}"
    return s


print(f"\nDETECTOR RESULTS on the real data ({out['scanned']} measure-segment evaluations; last 4 weeks vs previous 8)")
for title, key in (("PROBLEMS", "problems"), ("IMPROVEMENTS", "improvements"), ("WATCH LIST (inconclusive)", "watch")):
    print(f"\n{title}: {len(out[key])}")
    for i in out[key]:
        print(line(i))
sys.exit(0 if passed == len(results) else 1)
