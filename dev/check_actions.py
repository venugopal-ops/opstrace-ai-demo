"""
OpsTrace AI - action tracking and realised measurement checks (developer tool, Step 10c)

Checks actions.py and realised.py against docs/DESIGN.md sections 9.3.3 and 11.3, without a browser:
  1. Actions: create, save, load, status moves, validation, damaged files, interrupted saves,
     backup and reset - every test in its own temporary folder.
  2. Realised window: Monday, Wednesday and Sunday implementation dates; 4 complete weeks.
  3. Realised results on FICTIONAL records only: rate, average, count and snapshot measures
     against hand calculations; the 30-case minimum and missing weeks give "Measurement
     limitation" (never zero, never an improvement); with the real data end every action is
     "Not measurable yet".
  4. Separation: once per opportunity; measuring never changes an action's status or dates; no
     estimates, loans or dollars in realised results.
  5. Safety: the real state/actions.json keeps its original state (not created if it did not
     exist); detector.py, lending_metrics.py, impact.py, analysis.py, the data and DESIGN.md 11.1 /
     11.2 unchanged; no answer key in the new code.

It never opens an answer key and never writes outside temporary folders.

Run from the project folder:
    .\\.venv\\Scripts\\python.exe -B dev/check_actions.py
"""

import ast
import copy
import subprocess
import sys
import tempfile
from datetime import date, datetime, timedelta
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import actions as act  # noqa: E402
import detector as det  # noqa: E402
import realised as rl  # noqa: E402

results = []
REAL_FILE = act.ACTIONS_FILE
real_existed = REAL_FILE.exists()
real_bytes = REAL_FILE.read_bytes() if real_existed else None
state_existed = act.STATE_DIR.exists()


def check(group, name, ok, detail=""):
    results.append((group, bool(ok), name, detail))


def refused(fn, error=act.ActionError):
    try:
        fn()
    except error:
        return True
    return False


KEY = ("fund_success", None)
OTHER = ("acq_stopped_step_4", None)
TODAY = date(2026, 12, 5)                      # a fixed "today" for the storage tests (dates after it are future)


def one(tmp):
    return act.create([], KEY, "Funding success", "Check bank-detail validation", "Funding operations lead",
                      "first note", today=TODAY)


# =============================================================================
# 1. ACTIONS (temporary folders only)
# =============================================================================
A = "1. ACTIONS (temporary folders only)"
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "actions.json"
    check(A, "A missing file loads as 'no actions' and creates nothing", act.load(path) == [] and not path.exists())
    acts = one(tmp)
    a1 = acts[0]
    check(A, "Create: #1, Proposed, today's date, linked to the opportunity",
          a1["id"] == 1 and a1["status"] == act.PROPOSED and a1["created"] == TODAY.isoformat()
          and act.opportunity_key(a1) == KEY and a1["approved"] is None and a1["implemented"] is None)
    acts = act.create(acts, OTHER, "Stopped at step 4", "Simplify bank step", "Digital product owner", today=TODAY)
    check(A, "A second action becomes #2", [a["id"] for a in acts] == [1, 2])
    act.save(acts, path)
    check(A, "Save then load gives identical records; no temporary file left behind",
          act.load(path) == acts and not (Path(tmp) / "actions.json.tmp").exists())

    s = act.approve(acts, 1, today=TODAY)
    check(A, "Proposed -> Approved records the approved date", s[0]["status"] == act.APPROVED and s[0]["approved"] == TODAY.isoformat())
    s2 = act.implement(s, 1, date(2026, 11, 25), today=TODAY)
    check(A, "Approved -> Implemented records the implementation date",
          s2[0]["status"] == act.IMPLEMENTED and s2[0]["implemented"] == "2026-11-25")
    back = act.move_back(s2, 1, today=TODAY)
    check(A, "Implemented -> Approved (moved back) clears the implemented date",
          back[0]["status"] == act.APPROVED and back[0]["implemented"] is None and back[0]["approved"] == TODAY.isoformat())
    back2 = act.move_back(back, 1, today=TODAY)
    check(A, "Approved -> Proposed (moved back) clears the approved date",
          back2[0]["status"] == act.PROPOSED and back2[0]["approved"] is None)
    check(A, "Skipping Proposed -> Implemented is refused", refused(lambda: act.implement(acts, 1, date(2026, 11, 25), today=TODAY)))
    check(A, "Moving back from Proposed is refused", refused(lambda: act.move_back(acts, 1, today=TODAY)))
    check(A, "Approving twice is refused", refused(lambda: act.approve(s, 1, today=TODAY)))
    check(A, "'Realised' can never be saved as a status",
          refused(lambda: act.save([dict(acts[0], status="Realised")], Path(tmp) / "r.json")) and "Realised" not in act.STATUSES)
    check(A, "Every status change is written to the history", len(s2[0]["history"]) == 3, " | ".join(s2[0]["history"]))

    # Validation
    bad = [("", "Owner"), ("abc", "Owner"), ("x" * 301, "Owner")]
    check(A, "Description: empty, too short (under 5) or too long (over 300) refused",
          all(refused(lambda d=d: act.create([], KEY, "t", d, o, today=TODAY)) for d, o in bad))
    check(A, "Owner: empty, 1 character or over 60 characters refused",
          all(refused(lambda o=o: act.create([], KEY, "t", "Valid description", o, today=TODAY)) for o in ("", "J", "x" * 61)))
    check(A, "Owner that looks like an e-mail address or phone number refused",
          refused(lambda: act.create([], KEY, "t", "Valid description", "jo@example.com", today=TODAY))
          and refused(lambda: act.create([], KEY, "t", "Valid description", "07700 900123", today=TODAY)))
    check(A, "Notes over 500 characters refused",
          refused(lambda: act.create([], KEY, "t", "Valid description", "Ops lead", "n" * 501, today=TODAY)))
    check(A, "Implementation date 22 Nov 2026 refused (not after the data end)",
          refused(lambda: act.implement(s, 1, date(2026, 11, 22), today=TODAY)))
    check(A, "Implementation date 23 Nov 2026 accepted", act.implement(s, 1, date(2026, 11, 23), today=TODAY)[0]["status"] == act.IMPLEMENTED)
    real_today = date.today()
    check(A, "Tomorrow (from the computer's current date) refused as in the future",
          refused(lambda: act.check_implementation_date(real_today + timedelta(days=1))), f"today = {real_today:%d %b %Y}")
    check(A, "A date after the given 'today' refused (today is never a fixed date)",
          refused(lambda: act.implement(s, 1, TODAY + timedelta(days=1), today=TODAY)))

    # Damaged file: reported, never overwritten
    damaged = Path(tmp) / "damaged.json"
    for content in ("{not json", '{"version": 1, "actions": [{"id": 1, "status": "Realised"}]}'):
        damaged.write_text(content, encoding="utf-8")
        before = damaged.read_bytes()
        reported = refused(lambda: act.load(damaged), act.ActionsFileError)
        not_saved = refused(lambda: act.save(acts, damaged), act.ActionsFileError)
        check(A, f"Damaged file ({'broken text' if content.startswith('{not') else 'unknown status'}) is reported and "
                 "never overwritten", reported and not_saved and damaged.read_bytes() == before)

    # Interrupted save: the old file stays exactly as it was
    before = path.read_bytes()
    invalid = refused(lambda: act.save(acts + [dict(acts[0], id=3, owner="")], path))
    original_dump = act.json.dump

    def broken_dump(*args, **kwargs):
        raise OSError("simulated failure while writing")
    act.json.dump = broken_dump
    try:
        crashed = refused(lambda: act.save(acts, path), OSError)
    finally:
        act.json.dump = original_dump
    check(A, "An interrupted save (invalid record, or a failure while writing) leaves the old file unchanged",
          invalid and crashed and path.read_bytes() == before)

    # Backup and reset
    check(A, "Backup contents equal the file", act.backup_bytes(path) == path.read_bytes())
    now = datetime(2026, 12, 5, 10, 30, 0)
    b1 = act.reset(path, now=now)
    first_bytes = b1.read_bytes() if b1 else None
    check(A, "Reset renames the file to a dated backup and deletes nothing",
          b1 is not None and b1.name == "actions_backup_20261205-103000.json" and not path.exists() and first_bytes == before)
    act.save(acts[:1], path)
    b2 = act.reset(path, now=now)
    check(A, "A second reset at the same moment gets a new name; the first backup is untouched",
          b2 is not None and b2 != b1 and b2.name == "actions_backup_20261205-103000_1.json" and b1.read_bytes() == first_bytes)
    check(A, "Reset with no file does nothing", act.reset(path, now=now) is None)


# =============================================================================
# 2. REALISED WINDOW
# =============================================================================
W = "2. REALISED WINDOW"
expected = {date(2026, 11, 23): (date(2026, 11, 30), date(2026, 12, 27)),
            date(2026, 11, 25): (date(2026, 11, 30), date(2026, 12, 27)),
            date(2026, 11, 29): (date(2026, 11, 30), date(2026, 12, 27)),
            date(2026, 11, 30): (date(2026, 12, 7), date(2027, 1, 3))}
for day, (start, end) in expected.items():
    _, _, a, b = rl.window(day)
    check(W, f"Implemented {day:%a %d %b %Y} -> {start:%a %d %b} - {end:%a %d %b %Y}",
          (a, b) == (start, end) and a.weekday() == 0 and b.weekday() == 6 and (b - a).days + 1 == 28,
          f"{a:%a %d %b %Y} - {b:%a %d %b %Y}")


# =============================================================================
# 3. REALISED RESULTS ON FICTIONAL RECORDS
# =============================================================================
R = "3. REALISED RESULTS (fictional records only)"
FAKE_END = date(2027, 1, 31)                   # a pretend data end, used only with the made-up records below
START = date(2026, 11, 25)                     # window weeks 27-30 (30 Nov - 27 Dec 2026)


def fake_measure(key, kind, better, rows, dims=None):
    frame = pd.DataFrame(rows)
    return {key: det.Measure(key, "Test", "test", key, kind, better, lambda: frame.copy(), dims or [])}


def problem(key, kind, better, last, previous=0.0, segment=None):
    return {"measure": key, "kind": kind, "better": better, "last": last, "previous": previous, "segment": segment}


def rate_rows(per_week):
    """per_week: {week: (hits, cases)}"""
    return [{"week": w, "hit": i < hits} for w, (hits, n) in per_week.items() for i in range(n)]


# Rate: 40 good outcomes of 50 in each of 4 weeks = 160 / 200 = 80.0%; baseline 70.0% -> +10.0 pts, better
m = fake_measure("t_rate", det.RATE, det.HIGHER, rate_rows({w: (40, 50) for w in range(27, 31)}))
r = rl.measure(problem("t_rate", det.RATE, det.HIGHER, 0.70, 0.75), START, m, FAKE_END)
check(R, "Rate: 160 / 200 = 80.0%; vs baseline 70.0% = +10.0 pts, better direction",
      r["status"] == rl.MEASURED and abs(r["after"] - 0.80) < 1e-12 and abs(r["change"] - 0.10) < 1e-12
      and r["cases"] == 200 and r["direction"] == "better direction", f"{r['after']:.1%}")
# Average: 8 cases a week at 2, 3, 4 and 3 days = mean 3.0; baseline 3.5 (lower is better) -> -0.5, better
rows = [{"week": w, "value": v} for w, v in zip(range(27, 31), (2.0, 3.0, 4.0, 3.0)) for _ in range(8)]
r = rl.measure(problem("t_avg", det.AVERAGE, det.LOWER, 3.5), START, fake_measure("t_avg", det.AVERAGE, det.LOWER, rows), FAKE_END)
check(R, "Average: 32 cases at 2, 3, 4, 3 days = 3.0 days; vs baseline 3.5 = -0.5, better direction",
      r["status"] == rl.MEASURED and abs(r["after"] - 3.0) < 1e-12 and abs(r["change"] + 0.5) < 1e-12
      and r["direction"] == "better direction")
# Count: 10, 12, 8, 10 events = 40 / 4 weeks = 10 a week; baseline 12 (lower is better) -> -2, better
rows = [{"week": w} for w, n in zip(range(27, 31), (10, 12, 8, 10)) for _ in range(n)]
r = rl.measure(problem("t_cnt", det.COUNT, det.LOWER, 12.0), START, fake_measure("t_cnt", det.COUNT, det.LOWER, rows), FAKE_END)
check(R, "Count: 10 + 12 + 8 + 10 events = 10 a week; vs baseline 12 = -2, better direction",
      r["status"] == rl.MEASURED and abs(r["after"] - 10.0) < 1e-12 and abs(r["change"] + 2.0) < 1e-12
      and r["direction"] == "better direction")
# Snapshot: 40 loans a week, 4, 6, 8, 2 past due = 10%, 15%, 20%, 5% -> mean 12.5%; baseline 10% (lower better) -> worse
r = rl.measure(problem("t_snap", det.SNAPSHOT, det.LOWER, 0.10), START,
               fake_measure("t_snap", det.SNAPSHOT, det.LOWER, rate_rows({27: (4, 40), 28: (6, 40), 29: (8, 40), 30: (2, 40)})),
               FAKE_END)
check(R, "Snapshot: mean of 10%, 15%, 20%, 5% = 12.5%; vs baseline 10.0% = +2.5 pts, worse direction",
      r["status"] == rl.MEASURED and abs(r["after"] - 0.125) < 1e-12 and abs(r["change"] - 0.025) < 1e-12
      and r["direction"] == "worse direction")
# Slice: only the problem's segment is counted
seg_rows = [dict(x, seg="A") for x in rate_rows({w: (45, 50) for w in range(27, 31)})] + \
           [dict(x, seg="B") for x in rate_rows({w: (5, 50) for w in range(27, 31)})]
dims = [("Seg", lambda rec: {"A": rec["seg"] == "A", "B": rec["seg"] == "B"})]
r = rl.measure(problem("t_seg", det.RATE, det.HIGHER, 0.80, segment=("Seg", "A")), START,
               fake_measure("t_seg", det.RATE, det.HIGHER, seg_rows, dims), FAKE_END)
check(R, "Slice: only the problem's segment counts (A: 180 / 200 = 90.0%, not the 50.0% of A + B)",
      r["status"] == rl.MEASURED and abs(r["after"] - 0.90) < 1e-12 and r["cases"] == 200)

# 30-case minimum and missing weeks
lim = [rl.measure(problem("t29", det.RATE, det.HIGHER, 0.5), START,
                  fake_measure("t29", det.RATE, det.HIGHER, rate_rows({27: (8, 8), 28: (7, 7), 29: (7, 7), 30: (7, 7)})), FAKE_END)]
check(R, "29 cases in the window -> Measurement limitation, no figure shown",
      lim[0]["status"] == rl.LIMITED and lim[0]["after"] is None and lim[0]["change"] is None
      and "29 cases" in lim[0]["limitation"], lim[0]["message"])
r30 = rl.measure(problem("t30", det.RATE, det.HIGHER, 0.5), START,
                 fake_measure("t30", det.RATE, det.HIGHER, rate_rows({27: (8, 8), 28: (8, 8), 29: (7, 7), 30: (7, 7)})), FAKE_END)
check(R, "30 cases in the window -> measured", r30["status"] == rl.MEASURED and r30["cases"] == 30)
lim.append(rl.measure(problem("tgap", det.RATE, det.HIGHER, 0.5), START,
                      fake_measure("tgap", det.RATE, det.HIGHER, rate_rows({27: (20, 30), 28: (20, 30), 29: (20, 30)})), FAKE_END))
check(R, "A week with no records -> Measurement limitation naming that week (21 Dec 2026)",
      lim[-1]["status"] == rl.LIMITED and lim[-1]["after"] is None and "21 Dec 2026" in lim[-1]["limitation"], lim[-1]["message"])
lim.append(rl.measure(problem("tsnap29", det.SNAPSHOT, det.LOWER, 0.1), START,
                      fake_measure("tsnap29", det.SNAPSHOT, det.LOWER,
                                   rate_rows({27: (4, 40), 28: (4, 40), 29: (4, 40), 30: (3, 29)})), FAKE_END))
check(R, "Snapshot with a weekly snapshot of 29 loans -> Measurement limitation that names the snapshot",
      lim[-1]["status"] == rl.LIMITED and lim[-1]["after"] is None
      and "a weekly snapshot has only 29 loans" in lim[-1]["limitation"], lim[-1]["message"])
lim.append(rl.measure(problem("tnone", det.RATE, det.HIGHER, 0.5), START, fake_measure("tnone", det.RATE, det.HIGHER,
                                                                                     [{"week": 5, "hit": True}]), FAKE_END))
check(R, "No records at all in the window -> Measurement limitation", lim[-1]["status"] == rl.LIMITED)
check(R, "A limitation never shows zero, a change or a direction ('this is not an improvement')",
      all(x["after"] is None and x["change"] is None and x["direction"] is None and "not an improvement" in x["message"]
          for x in lim))
# Real data end: not measurable yet
nm = rl.measure(problem("t_rate", det.RATE, det.HIGHER, 0.70), START, m)
check(R, "With the real data end (22 Nov 2026): 'Not measurable yet: needs data through 27 Dec 2026', no figures",
      nm["status"] == rl.NOT_YET and "27 Dec 2026" in nm["message"] and nm["after"] is None and nm["change"] is None
      and rl.DATA_END == date(2026, 11, 22), nm["message"])
check(R, "Every result carries the disclaimer",
      all(x["disclaimer"] == "Observed after the action; not proof that the action caused it." for x in lim + [r, r30, nm]))


# =============================================================================
# 4. SEPARATION: once per opportunity, status untouched, no estimates
# =============================================================================
S = "4. STATUS AND REALISED ARE SEPARATE"
today = date(2026, 12, 5)
acts = act.create([], ("t_rate", None), "Test rate", "First action on it", "Ops lead", today=today)
acts = act.create(acts, ("t_rate", None), "Test rate", "Second action on it", "Ops analyst", today=today)
acts = act.create(acts, ("t_avg", None), "Test average", "Still only proposed", "Ops lead", today=today)
acts = act.create(acts, ("t_cnt", None), "Test count", "Approved, not implemented", "Ops lead", today=today)
for i in (1, 2, 4):
    acts = act.approve(acts, i, today=today)
acts = act.implement(acts, 1, date(2026, 12, 1), today=today)
acts = act.implement(acts, 2, date(2026, 11, 25), today=today)
frozen = copy.deepcopy(acts)
probs = [problem("t_rate", det.RATE, det.HIGHER, 0.70), problem("t_avg", det.AVERAGE, det.LOWER, 3.5),
         problem("t_cnt", det.COUNT, det.LOWER, 12.0)]
measures = {**m, **fake_measure("t_avg", det.AVERAGE, det.LOWER, [{"week": 27, "value": 1.0}]),
            **fake_measure("t_cnt", det.COUNT, det.LOWER, [{"week": 27}])}
key = lambda p: (p["measure"], tuple(p["segment"]) if p.get("segment") else None)  # noqa: E731
out = rl.measure_all(probs, acts, measures, FAKE_END, key=key)
check(S, "Once per opportunity: two Implemented actions on one opportunity give one result",
      list(out) == [("t_rate", None)])
check(S, "The earliest implementation date (25 Nov, not 1 Dec) starts the window",
      out[("t_rate", None)]["start"] == date(2026, 11, 25) and out[("t_rate", None)]["window"][0] == date(2026, 11, 30))
check(S, "Proposed and Approved (not implemented) actions are not measured",
      ("t_avg", None) not in out and ("t_cnt", None) not in out)
check(S, "Measuring changes no action's status or dates (Implemented stays Implemented)", acts == frozen)
nm_all = rl.measure_all(probs, acts, measures, key=key)
check(S, "With 'Not measurable yet' the actions stay Implemented, never 'Realised'",
      nm_all[("t_rate", None)]["status"] == rl.NOT_YET and acts == frozen
      and all(a["status"] in act.STATUSES for a in acts))
fields = set().union(*(x.keys() for x in lim + [r, r30, nm]))
check(S, "Realised results hold no estimate, loans or dollar fields, and no '$'",
      not fields & {"loans", "value", "volume", "stages", "average_loan", "estimate"}
      and "$" not in str(lim + [r, r30, nm]), ", ".join(sorted(fields)))


def imports(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}


check(S, "realised.py does not import impact.py (no estimates); actions.py imports no data or calculation module",
      "impact" not in imports(ROOT / "realised.py")
      and not imports(ROOT / "actions.py") & {"impact", "detector", "lending_metrics", "analysis", "findings", "pandas"},
      f"actions.py imports: {', '.join(sorted(imports(ROOT / 'actions.py')))}")


# =============================================================================
# 5. SAFETY
# =============================================================================
Z = "5. SAFETY"
git = r"C:\Program Files\Git\cmd\git.exe"
for f in ("detector.py", "lending_metrics.py", "impact.py", "analysis.py"):
    check(Z, f"{f} unchanged since the last commit",
          subprocess.run([git, "diff", "--quiet", "HEAD", "--", f], cwd=ROOT).returncode == 0)
changed = subprocess.run([git, "status", "--porcelain", "--", "data"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
check(Z, "No data file or answer key changed", changed == "", changed)
committed = subprocess.run([git, "show", "HEAD:docs/DESIGN.md"], cwd=ROOT, capture_output=True, text=True,
                           encoding="utf-8").stdout
design = (ROOT / "docs" / "DESIGN.md").read_text(encoding="utf-8")


def section(text, heading):
    start = text.index(heading)
    end = min(i for i in (text.find("\n### ", start + 1), text.find("\n## ", start + 1)) if i != -1)
    return text[start:end].strip().removesuffix("---").strip()


check(Z, "DESIGN.md 11.1 and 11.2 identical to the last commit",
      all(section(committed, h) == section(design, h)
          for h in ("### 11.1 Change detector rules", "### 11.2 Impact estimate rules")))


def code_strings(path):
    tree = ast.parse(path.read_text(encoding="utf-8"))
    docs = {id(n.body[0].value) for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef)) and n.body
            and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant)}
    return [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs]


check(Z, "actions.py and realised.py never refer to an answer key in their code",
      not any("answer" in s.lower() for p in ("actions.py", "realised.py") for s in code_strings(ROOT / p)))
check(Z, "state/ is ignored by Git", subprocess.run([git, "check-ignore", "-q", "state/actions.json"], cwd=ROOT).returncode == 0)
now_exists = REAL_FILE.exists()
check(Z, "The real state/actions.json keeps its original state (not created if it did not exist)",
      now_exists == real_existed and (not now_exists or REAL_FILE.read_bytes() == real_bytes)
      and act.STATE_DIR.exists() == state_existed,
      "did not exist before or after" if not real_existed else "same bytes before and after")

# =============================================================================
# 6. PAGE WORDING (views/opportunities_content.py, fictional actions; no browser)
# =============================================================================
P = "6. PAGE WORDING (fictional actions)"
import re  # noqa: E402
import warnings  # noqa: E402
warnings.filterwarnings("ignore")
from views import opportunities_content as content  # noqa: E402

k_rate, k_avg, k_fund, k_bank = ("t_rate", None), ("t_avg", None), ("fund_success", None), ("fund_reason_x", None)
pw = act.create([], k_rate, "Test rate", "First action on rate", "Ops lead", today=today)
pw = act.create(pw, k_rate, "Test rate", "Second action on rate", "Ops analyst", today=today)
pw = act.create(pw, k_avg, "Test average", "Action on average", "Ops lead", today=today)
pw = act.create(pw, k_fund, "Funding success", "Action on funding", "Funding lead", today=today)
pw = act.create(pw, k_bank, "Bank details", "Action on bank details", "Payments analyst", today=today)
for i in (1, 3):
    pw = act.approve(pw, i, today=today)
    pw = act.implement(pw, i, date(2026, 11, 25), today=today)
probs = {k_rate: problem("t_rate", det.RATE, det.HIGHER, 0.70) | {"name": "Test rate"},
         k_avg: problem("t_avg", det.AVERAGE, det.LOWER, 3.5) | {"name": "Test average (days)"},
         k_fund: {"kind": det.RATE, "name": "Funding success"}, k_bank: {"kind": det.RATE, "name": "Bank details"}}
fake_est = {k_rate: {"type": "volume", "value": 153000.0, "loans": 11.7, "unit": "$", "period": "per 4 weeks"},
            k_avg: {"type": "time", "value": 326.0, "unit": "case-days", "per_case": 1.93, "period": "per 4 weeks",
                    "note": "waiting added up across cases, not calendar delay"},      # as impact.estimate() returns (M2a-4)
            k_fund: {"type": "volume", "value": 153000.0, "loans": 11.7, "unit": "$", "period": "per 4 weeks"},
            k_bank: {"type": "volume", "value": 135000.0, "loans": 10.3, "unit": "$", "period": "per 4 weeks"}}
real_res = {k_rate: r, k_avg: lim[0]}                     # measured (fictional) and a limitation
pw_overlaps = {k_fund: [k_bank], k_bank: [k_fund]}
pw_numbers = {k_rate: 1, k_avg: 2, k_fund: 7, k_bank: 16}
pw_titles = {k: probs[k]["name"] for k in probs}
heads, rows_pw = content.action_rows(pw, pw_numbers, pw_titles, fake_est, real_res, pw_overlaps, probs)
col = {h: i for i, h in enumerate(heads)}

check(P, "Counts line: counts only ('5 actions: 3 proposed · 0 approved · 2 implemented'), never sums",
      content.action_counts_text(pw) == "5 actions: 3 proposed · 0 approved · 2 implemented"
      and "$" not in content.action_counts_text(pw), content.action_counts_text(pw))
check(P, "Counts line: 'No actions yet.' when empty; 'could not be loaded' when the file is damaged",
      content.action_counts_text([]) == "No actions yet."
      and content.action_counts_text([], load_error=True).startswith("Actions could not be loaded"))
check(P, "Estimated impact (full gap) (ESTIMATE, violet; MR-4, M2a-4) and Realised are always separate cells; no estimate "
         "in Realised",
      "Estimated impact (full gap)" in col and "Full opportunity" not in col and "Realised" in col
      and all("ot-kind-estimate" in row[col["Estimated impact (full gap)"]] for row in rows_pw)
      and all("ot-kind-estimate" not in row[col["Realised"]] and "loan volume" not in row[col["Realised"]]
              and "$" not in row[col["Realised"]] for row in rows_pw))
measured_cell = rows_pw[0][col["Realised"]]
check(P, "Measured result: green REALISED box, with after, change and direction in the measure's unit",
      "ot-box-realised" in measured_cell and "ot-kind-realised" in measured_cell and "80.0%" in measured_cell
      and "+10.0 pts" in measured_cell and "better direction" in measured_cell)
check(P, "Measurement limitation: no figure and no REALISED box",
      "Measurement limitation" in rows_pw[2][col["Realised"]] and "ot-box-realised" not in rows_pw[2][col["Realised"]]
      and "%" not in rows_pw[2][col["Realised"]].split("Observed")[0].split("cases")[-1])
pending = content.realised_parts(nm, probs[k_rate])
check(P, "Not measurable yet: shown as text with no figure",
      pending["state"] == "pending" and pending["text"].startswith("Not measurable yet") and "%" not in pending["text"])
check(P, "Not implemented: '— (not implemented)' and no realised result",
      rows_pw[1][col["Realised"]].count("not implemented") == 1 and "ot-box-realised" not in rows_pw[1][col["Realised"]]
      and content.realised_parts(None, {})["disclaimer"] == "")
check(P, "Every realised outcome (measured, limitation, not yet) carries the disclaimer",
      all(rl.DISCLAIMER in rows_pw[i][col["Realised"]] for i in (0, 2)) and pending["disclaimer"] == rl.DISCLAIMER)
check(P, "Same opportunity: 'shares one realised result with action #x'",
      rows_pw[0][col["Note"]] == "shares one realised result with action #2"
      and rows_pw[1][col["Note"]] == "shares one realised result with action #1")
check(P, "Overlapping opportunities: 'shares cases with action #x – do not add'",
      rows_pw[3][col["Note"]] == "shares cases with action #5 – do not add"
      and rows_pw[4][col["Note"]] == "shares cases with action #4 – do not add" and rows_pw[2][col["Note"]] == "–")
pills = [row[col["Status"]] for row in rows_pw]
check(P, "Status pills show only Proposed / Approved / Implemented, never 'Realised'",
      all(any(s.upper() in p for s in act.STATUSES) for p in pills) and not any("REALISED" in p for p in pills))
with tempfile.TemporaryDirectory() as tmp:
    bom = Path(tmp) / "actions.json"
    act.save(pw, bom)
    bom.write_bytes(b"\xef\xbb\xbf" + bom.read_bytes())       # as Notepad saves it (hidden BOM marker)
    check(P, "A valid file with a hidden BOM marker (e.g. saved by Notepad) loads normally", act.load(bom) == pw)
page = (ROOT / "views" / "opportunities.py").read_text(encoding="utf-8").split('"""', 2)[2]
check(P, "The page never sums estimates or realised results, and always shows the actions file in use",
      not re.search(r"sum\([^)]*(estimate|value|realised|after|change)", page) and "Actions file in use" in page
      and "act.ACTIONS_FILE" in page)
check(P, "M2a-4: new actions still store finding_title() (display names are shown on the page only, in the confirmation "
         "and the tables)",
      "act.create(action_list, key, content.finding_title(item)" in page and "display_title(item), description" not in page
      and "page_title(item), description" not in page
      and "Action created for #{numbers[key]} · {content.page_title(item)}" in page)
check(P, "The real state/actions.json is still in its original state after group 6",
      REAL_FILE.exists() == real_existed and (not real_existed or REAL_FILE.read_bytes() == real_bytes))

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
