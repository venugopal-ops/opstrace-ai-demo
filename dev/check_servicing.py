"""
OpsTrace AI - Customer Servicing checks (developer tool, Step 7b)

Checks servicing_metrics.py and views/servicing_content.py in BOTH reporting modes, without
a browser:
  1. Independent recalculation: every KPI is worked out again here with plain pandas,
     straight from interactions.csv and complaints.csv, with the period dates typed in by
     hand, unfiltered and for several filter choices.
  2. Definitions: repeat contacts use tracked contacts only; first-contact resolution uses the
     Customer Servicing and Application Support teams only; both are "not available" for the
     Collections team.
  3. Open complaints: rebuilt independently, one complaint at a time, for both dates.
  4. Filter consistency: channels, teams and reasons add up to the total.
  5. Breakdowns add up; comparisons use shares (never raw totals of unequal periods).
  6. Consistency with the Business Overview cards, including the approved Step 7b change
     (repeat contacts now of tracked contacts).
  7. Page content: tile order, units, colour directions; no findings, causes,
     recommendations, Attention labels or estimates.
  8. Safety: no answer key in the new code; analysis.py and the Quality Insights page
     unchanged since the last commit; no data file changed.

It never opens an answer key and writes nothing.

Run from the project folder:
    .\\.venv\\Scripts\\python.exe -B dev/check_servicing.py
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
import servicing_metrics as sm  # noqa: E402
from views import business_overview_content as overview_content  # noqa: E402
from views import servicing_content as content  # noqa: E402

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
IX = pd.read_csv(DATA / "interactions.csv", parse_dates=["Interaction Date"])
CP = pd.read_csv(DATA / "complaints.csv", parse_dates=["Complaint Date", "Resolved Date"])
T = pd.Timestamp
WINDOWS = {   # mode: (comparison, current, comparison days, current days)
    "mtd": ((T("2026-10-01"), T("2026-10-22")), (T("2026-11-01"), T("2026-11-22")), 22, 22),
    "rolling": ((T("2026-08-31"), T("2026-10-25")), (T("2026-10-26"), T("2026-11-22")), 56, 28),
}
FILTER_CASES = {
    "no filter": {},
    "Voice only": {"channel": "Voice"},
    "Chat only": {"channel": "Chat"},
    "Customer Servicing team": {"team": "Customer Servicing"},
    "Application Support team": {"team": "Application Support"},
    "Collections team": {"team": "Collections"},
    "Autopay enrollment": {"reason": "Autopay enrollment"},
    "Email + Customer Servicing + Payment question": {"channel": "Email", "team": "Customer Servicing",
                                                      "reason": "Payment question"},
}


def pick(f):
    x = IX
    for key, col in (("channel", "Channel"), ("team", "Team"), ("reason", "Contact Reason")):
        if f.get(key):
            x = x[x[col] == f[key]]
    return x, CP[CP["Interaction_ID"].isin(x["Interaction_ID"])]


def expected(f, w):
    x, cp = pick(f)
    x = x[(x["Interaction Date"] >= w[0]) & (x["Interaction Date"] <= w[1])]
    servicing = x[x["Team"] != "Collections"]
    tracked = x[x["Repeat Contact (7 days)"].isin(["Yes", "No"])]
    complaints = cp[(cp["Complaint Date"] >= w[0]) & (cp["Complaint Date"] <= w[1])]
    return {"contacts": len(x),
            "fcr": (servicing["Resolution Status"] == "Resolved first contact").mean() if len(servicing) else None,
            "repeat": (tracked["Repeat Contact (7 days)"] == "Yes").mean() if len(tracked) else None,
            "hours": float(x["Resolution Time (hours)"].mean()) if len(x) else float("nan"),
            "per_1000": len(complaints) / len(x) * 1000 if len(x) else float("nan")}


def open_independent(f, day):
    _, cp = pick(f)
    return sum(1 for raised, resolved in zip(cp["Complaint Date"], cp["Resolved Date"])
               if raised <= day and (pd.isna(resolved) or resolved > day))


d = lm.load_data()

for mode in ("mtd", "rolling"):
    G = mode.upper()
    period = lm.reporting_period(mode)
    comp_w, cur_w, comp_days, cur_days = WINDOWS[mode]
    check(G, "Period dates match the hand-typed dates", period["comparison"] == comp_w and period["current"] == cur_w)

    # 1-3. Independent recalculation
    for case, f in FILTER_CASES.items():
        k = sm.kpis(d, period, f)
        e_prev, e_cur = expected(f, comp_w), expected(f, cur_w)
        bad = []
        c = k["contacts"]
        shown = (e_prev["contacts"], e_cur["contacts"]) if mode == "mtd" else \
            (e_prev["contacts"] / (comp_days / 7), e_cur["contacts"] / (cur_days / 7))
        if not (c["total_last"] == e_cur["contacts"] and close(c["previous"], shown[0]) and close(c["last"], shown[1])
                and close(c["change"], (e_cur["contacts"] / cur_days) / (e_prev["contacts"] / comp_days) - 1)):
            bad.append("contacts")
        for key, name in (("fcr", "first_contact_resolution"), ("repeat", "repeat_contacts")):
            got = k[name]
            if e_cur[key] is None and e_prev[key] is None:
                if got is not None:
                    bad.append(f"{name} should be unavailable")
            elif not (close(got["last"], float(e_cur[key])) and close(got["previous"], float(e_prev[key]))):
                bad.append(name)
        for key, name in (("hours", "resolution_hours"), ("per_1000", "complaints_per_1000")):
            got = k[name]
            if not (close(got["last"], e_cur[key]) and close(got["previous"], e_prev[key])
                    and close(got["change"], e_cur[key] - e_prev[key])):
                bad.append(name)
        o = k["open_complaints_now"]
        if not (o["last"] == open_independent(f, cur_w[1]) and o["previous"] == open_independent(f, comp_w[1])):
            bad.append("open_complaints_now")
        check(G, f"[{case}] all six KPIs equal an independent recalculation", not bad,
              ", ".join(bad) if bad else f"contacts {e_cur['contacts']:,}, repeat "
                                         f"{'n/a' if e_cur['repeat'] is None else round(float(e_cur['repeat']), 4)}, "
                                         f"open {o['last']} (vs {o['previous']})")

    # 2. Definitions
    k = sm.kpis(d, period)
    m = k["measures"]["last"]
    x = IX[(IX["Interaction Date"] >= cur_w[0]) & (IX["Interaction Date"] <= cur_w[1])]
    check(G, "Repeat contacts divide by tracked contacts only (blank = not tracked), not by all contacts",
          m["tracked"] == int(x["Repeat Contact (7 days)"].notna().sum()) and m["tracked"] < m["contacts"]
          and close(k["repeat_contacts"]["last"], m["repeats"] / m["tracked"]))
    check(G, "First-contact resolution covers the Customer Servicing and Application Support teams only",
          m["fcr_contacts"] == int(x["Team"].isin(["Customer Servicing", "Application Support"]).sum()))
    coll = sm.kpis(d, period, {"team": "Collections"})
    check(G, "Collections team: first-contact resolution and repeat contacts are not available",
          coll["first_contact_resolution"] is None and coll["repeat_contacts"] is None)
    check(G, "Open complaints on the reporting date equal the complaints whose status is still Open",
          k["open_complaints_now"]["last"] == int((CP["Status"] == "Open").sum()))

    # 4. Filter consistency
    for name, key, values in (("channels", "channel", sorted(IX["Channel"].unique())),
                              ("teams", "team", sorted(IX["Team"].unique())),
                              ("contact reasons", "reason", sorted(IX["Contact Reason"].unique()))):
        parts = [sm.kpis(d, period, {key: v}) for v in values]
        check(G, f"The {name} add up to the total (contacts, tracked, repeats, complaints, open complaints)",
              all(sum(p["measures"]["last"][f_] for p in parts) == m[f_]
                  for f_ in ("contacts", "tracked", "repeats", "complaints", "fcr_contacts", "resolved_first"))
              and sum(p["open_complaints_now"]["last"] for p in parts) == k["open_complaints_now"]["last"])

    # 5. Breakdowns
    s = sm.servicing(d, period)
    r = s["reasons"]
    check(G, "Contacts by reason: 8 largest + 'Other reasons' add up to all contacts; shares add up to 100%",
          int(r["Contacts"].sum()) == m["contacts"] and len(r) == 9 and r["Reason"].iloc[-1] == sm.OTHER_REASONS
          and int(r["Reasons"].sum()) == IX["Contact Reason"].nunique()
          and close(float(r["Share"].sum()), 1.0) and close(float(r["Previous share"].sum()), 1.0))
    c = s["complaints"]
    check(G, "Complaint categories add up to complaints raised in the period and to complaints open now",
          int(c["Complaints"].sum()) == m["complaints"] and int(c["Open now"].sum()) == k["open_complaints_now"]["last"])
    check(G, "Comparisons in the breakdowns are shares, not raw totals (periods can differ in length)",
          "Previous contacts" not in r.columns and "Previous complaints" not in c.columns
          and "Previous share" in r.columns and "Previous share" in c.columns)
    resolved = CP[(CP["Status"] == "Resolved") & (CP["Resolved Date"] >= cur_w[0]) & (CP["Resolved Date"] <= cur_w[1])]
    row = c.iloc[0]
    check(G, "Days to resolve (largest category) equals an independent average of complaints resolved in the period",
          close(row["Days to resolve"], float(resolved.loc[resolved["Category"] == row["Category"], "Days to Resolve"].mean())),
          row["Category"])
    wk = s["weekly"]
    check(G, "Weekly: 26 weeks adding up to all contacts and all tracked contacts",
          len(wk) == 26 and int(wk["Contacts"].sum()) == len(IX)
          and int(wk["Tracked"].sum()) == int(IX["Repeat Contact (7 days)"].notna().sum()))

    # 6. Consistency with the Business Overview
    area = lm.area_measures(d, period)["servicing"]
    check(G, "Repeat contacts equal the Business Overview card (approved Step 7b definition: of tracked contacts)",
          close(area["repeat_contacts"]["last"], k["repeat_contacts"]["last"])
          and close(area["repeat_contacts"]["previous"], k["repeat_contacts"]["previous"]))
    check(G, "Complaints per 1,000 contacts equal the Business Overview card",
          close(area["complaints_per_1000"]["last"], k["complaints_per_1000"]["last"])
          and close(area["complaints_per_1000"]["previous"], k["complaints_per_1000"]["previous"]))

    # 7. Page content
    tiles = content.kpi_tiles(s)
    check(G, "Six tiles in the agreed order", [t["label"] for t in tiles] == [
        "Contacts", "Resolved first time", "Repeat contacts", "Resolution time", "Complaints", "Open complaints"])
    names = ["contacts", "first_contact_resolution", "repeat_contacts", "resolution_hours", "complaints_per_1000",
             "open_complaints_now"]
    check(G, "Every tile shows the calculated value and change",
          all(close(float(t["value"]), float(k[n]["last"])) and close(t["change"], k[n]["change"])
              for t, n in zip(tiles, names)))
    unit = "month to date" if mode == "mtd" else "a week"
    check(G, "Units say what each tile covers",
          [t["unit"] for t in tiles] == [unit, "servicing teams", "of tracked", None, "per 1,000 contacts", "on 22 Nov"]
          and tiles[5]["note"] == f"vs {k['open_complaints_now']['previous']} on {comp_w[1].day} {comp_w[1]:%b}")
    check(G, "Colour direction: contacts neither; resolved higher-better; repeats, time, complaints, open lower-better",
          [t["higher_is_better"] for t in tiles] == [None, True, False, False, False, False])
    coll_tiles = content.kpi_tiles(sm.servicing(d, period, {"team": "Collections"}))
    check(G, "Collections filter: the two tiles show no value and say why",
          coll_tiles[1]["value"] is None and coll_tiles[1]["note"] == content.FCR_NOT_AVAILABLE
          and coll_tiles[2]["value"] is None and coll_tiles[2]["note"] == content.REPEAT_NOT_AVAILABLE)
    check(G, "Reason value labels: the full chart shows the counts only (unchanged)",
          content.reason_value_labels(s) == [f"{n:,}" for n in s["reasons"]["Contacts"]])
    coll_s = sm.servicing(d, period, {"team": "Collections"})
    cr = coll_s["reasons"]
    check(G, "Collections filter: the single 'Past-due payment' bar is labelled with its calculated count and share",
          list(cr["Reason"]) == ["Past-due payment"]
          and content.reason_value_labels(coll_s) == [f"<b>{int(cr['Contacts'].iloc[0]):,} contacts</b>  ·  "
                                                      f"{cr['Share'].iloc[0] * 100:.0f}% of these contacts"],
          content.reason_value_labels(coll_s)[0])
    labels, _, _ = content.reason_series(s)
    headers, rows = content.complaint_rows(s)
    words = " ".join(str(v) for t in tiles for v in t.values()).lower() + " " + " ".join(
        labels + [str(cell) for row_ in rows for cell in row_] + [content.reasons_subtitle(s),
                                                                  content.complaints_subtitle(s)]).lower()
    check(G, "No findings, causes, recommendations, Attention labels or estimates in the content",
          not any(w in words for w in ("because", "caused", "should", "recommend", "estimate", "attention",
                                       "opportunit", "could")))

# Data facts and filters
F = "DATA & FILTERS"
check(F, "Repeat contacts are tracked for the Customer Servicing team only (blank for the other teams)",
      IX.groupby("Team")["Repeat Contact (7 days)"].apply(lambda v: v.notna().all() or v.isna().all()).all()
      and IX.loc[IX["Team"] == "Customer Servicing", "Repeat Contact (7 days)"].notna().all()
      and IX.loc[IX["Team"] != "Customer Servicing", "Repeat Contact (7 days)"].isna().all())
check(F, "Collections contacts never end 'Resolved first contact' (why they are left out of that rate)",
      not (IX.loc[IX["Team"] == "Collections", "Resolution Status"] == "Resolved first contact").any())
linked = CP.merge(IX[["Interaction_ID", "Interaction Date", "Channel"]], on="Interaction_ID", suffixes=("", "_i"))
check(F, "Every complaint links to one contact with the same date and channel (so filters follow the contact)",
      len(linked) == len(CP) and (linked["Complaint Date"] == linked["Interaction Date"]).all()
      and (linked["Channel"] == linked["Channel_i"]).all())
o = sm.filter_options(d)
check(F, "Filter choices come from the data",
      set(o["channel"]) == set(IX["Channel"]) and o["team"] == sorted(IX["Team"].unique())
      and o["reason"] == sorted(IX["Contact Reason"].unique()))
check(F, "The page uses the shared period selector (period kept across navigation)",
      "ui.period_selector()" in (ROOT / "views" / "servicing.py").read_text(encoding="utf-8"))
check(F, "The Overview card is labelled with the new definition",
      any(name == "Repeat contacts (of tracked)" for _, _, _, spec in overview_content.CARDS for name, *_ in spec))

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


new_files = ["servicing_metrics.py", "views/servicing.py", "views/servicing_content.py"]
check(Z, "The new page files never refer to an answer key in their code",
      not any("answer" in s_.lower() for f in new_files for s_ in code_strings(ROOT / f)))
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
