"""
OpsTrace AI - AI-written brief checks (developer tool, Step 12c)

Checks ai_brief.py against docs/DESIGN.md section 11.5 with a SIMULATED Claude: every reply is
prepared here, so there are no API calls, no API key and no .env. The real validation, retry,
fallback and assembly code in ai_brief.py runs exactly as it would with real replies.

  1. References and the data sent: every Step 11 item numbered with its exact text; only the
     selected problem's minimum evidence is sent.
  2. Good replies for all 17 problems: accepted, assembled with Python's exact texts and figures,
     and passing the Step 11 safeguards.
  3. Bad replies: each rule-breaking reply is rejected with a clear reason.
  4. Ordinary words are allowed (whole-word matching only).
  5. One retry: bad-then-good gives the AI brief after two requests; two failures give the
     template brief with the reason, never a third request.
  6. No key: the template brief, with no request attempted.
  7. Final checks catch tampering with inserted texts or figures.
  8. Safety: model and retry settings, no key or file writing in the code, no answer key opened,
     no .env created, Step 11 and calculation files unchanged.
  9. Step 12d: live switch off, simulated mode, page wiring.
Step 12e (DESIGN.md 11.5, Amendment AI-8):
 10. Network and .env isolation: every network connection is blocked; the real project .env is
     never opened (ai_brief reads only throwaway .env files in a temporary folder outside the project).
 11. Live switch: only exactly one OPSTRACE_LIVE_AI=1 line in .env turns it on; terminal settings never
     do; .env is read again at every call; no committed configuration file turns it on.
 12. Request limit, retries and lock: attempts counted before sending, the limit blocks, the lock holds.
 13. Usage and estimated cost: from the usage report, the maximum when a sent request has none,
     zero when blocked; request settings (effort "medium") captured with a fake package.
 14. No key or sensitive information in results, reasons, logs or the data sent.
 15. Analytical rules unchanged: the analytical functions and instructions are identical to the
     Step 12d commit; every failure still returns the exact Step 11 template brief.
 16. R5 (DESIGN.md 9.4.2, Amendment AI-9): the note beside the button says what pressing it will do -
     checked in the code and by rendering the real page offline with Streamlit's own page tester
     (live off, simulated, live on); .env.example holds OPSTRACE_LIVE_AI=0. The network guard lets
     through loopback connections (this computer to itself), which the page tester needs, only while
     a page is being rendered; at all other times loopback is blocked too. Inherited Anthropic package
     and proxy settings are cleared in this check's own process before anything runs.

Run from the project folder:
    .\\.venv\\Scripts\\python.exe -B dev/check_ai_brief.py
"""

import ast
import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import types
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
warnings.filterwarnings("ignore")


# ---- Step 12e: the network guard and the record of opened files (before anything is imported) ----
class NetworkBlocked(RuntimeError):
    """Raised by the guard: this offline check never connects to another computer."""


opened, network_attempts, loopback_connections, loopback_blocked = [], [], [], []
LOOPBACK = ("127.0.0.1", "::1")          # this computer talking to itself - never another computer
_loopback_window = {"open": False}       # C2: loopback is allowed only while a page is being rendered


def _watch(event, args):
    if event == "open" and args and args[0]:
        opened.append(str(args[0]))
    elif event == "socket.connect" and len(args) > 1 and isinstance(args[1], tuple) and args[1][0] in LOOPBACK:
        if _loopback_window["open"]:
            loopback_connections.append(args[1][0])  # Python's own internal pipe, used by the page tester
        else:
            loopback_blocked.append(args[1][0])
            raise NetworkBlocked("loopback blocked outside the page-rendering window")
    elif event in ("socket.connect", "socket.getaddrinfo"):
        network_attempts.append(event)
        raise NetworkBlocked(f"network blocked in offline checks ({event})")


class loopback_window:
    """C2: opens the loopback exception for one page render and always closes it again, even when the
    render fails. Connections to any other computer stay blocked inside the window too."""

    def __enter__(self):
        _loopback_window["open"] = True

    def __exit__(self, *exc):
        _loopback_window["open"] = False
        return False


sys.addaudithook(_watch)

# Nothing from the terminal can reach the checks: no key, no live switch, no simulated mode, and (C1) no
# Anthropic package setting or proxy that could redirect a request. This changes only this check's own
# process - never the Windows environment or any other program. Values are never read or shown.
INHERITED = ("ANTHROPIC_API_KEY", "OPSTRACE_LIVE_AI", "OPSTRACE_SIMULATED_AI",
             "ANTHROPIC_BASE_URL", "ANTHROPIC_CUSTOM_HEADERS", "ANTHROPIC_LOG",
             "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")
for _setting in INHERITED:
    os.environ.pop(_setting, None)

import ai_brief as ab  # noqa: E402

# ai_brief reads .env only through ENV_FILE (the switch) and ROOT / ".env" (the key). Both point at a
# throwaway folder outside the project, deleted at the end, so the real .env is never opened.
REAL_ENV = ROOT / ".env"
TMP = tempfile.TemporaryDirectory(prefix="opstrace-check-")
TMP_DIR = Path(TMP.name)
ab.ROOT = TMP_DIR
ab.ENV_FILE = TMP_DIR / ".env"
REAL_REQUEST = ab.anthropic_request
import findings as fx  # noqa: E402
import investigation as inv  # noqa: E402
from views import ai_investigation_content as template  # noqa: E402
from views import opportunities_content as opp  # noqa: E402

ENV_FILE = ROOT / ".env"
env_existed = ENV_FILE.exists()
results = []


def check(group, name, ok, detail=""):
    results.append((group, bool(ok), name, detail))


# ---- the 17 evidence packs (same inputs as the page) ----
f = opp.findings(fx.get_results())
problems = f["problems"]
numbers = opp.rank_numbers(problems)
titles = {fx.problem_key(p): opp.finding_title(p) for p in problems}
estimates, overlaps = fx.get_estimates(), fx.get_overlaps()
packs = {numbers[fx.problem_key(p)]: inv.evidence_pack(p, problems, estimates, overlaps, numbers, titles)
         for p in problems}


# ---- the simulated Claude ----
SENTENCES = {
    "P": "In plain terms, {title} moved {before_after} over the {last_period}.",
    "E": "This is one of the detector's rules, and the problem met it with {cases}.",
    "C": "The data shows this directly.",
    "T": "This is a timing observation only and is not treated as an explanation.",
    "H": "This is worth checking with the team before anyone acts on it.",
    "R": "This is an option to test, for leadership review.",
    "X": "This is an estimate of {estimate_short}, not an achieved result.",
    "O": "These estimates share cases, so they are kept separate.",
    "S": "Success would mean returning to {target}.",
}


def good_reply(pack):
    """A correct reply: every reference once, in its own step and group, with plain wording."""
    refs = ab.references(pack)
    disclaimer = ab.last_disclaimer_ref(refs)
    steps = []
    for n in range(1, 7):
        items = [{"tag": v["tag"], "source": r, "wording": "" if r == disclaimer else SENTENCES[v["group"]]}
                 for r, v in refs.items() if v["step"] == n]
        steps.append({"step": n, "items": items})
    return {"steps": steps}


class SimulatedClaude:
    """Stands in for anthropic_request: returns prepared (stop_reason, text) replies in order, or
    raises a prepared error, and counts the requests."""

    def __init__(self, *replies):
        self.replies, self.calls, self.payloads = list(replies), 0, []

    def __call__(self, payload, api_key):
        self.calls += 1
        self.payloads.append(payload)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def ok(reply):
    return ("end_turn", json.dumps(reply))


# =============================================================================
# 1. REFERENCES AND THE DATA SENT
# =============================================================================
A = "1. REFERENCES AND THE DATA SENT"
ref_ok, text_ok, payload_ok, other_ok = [], [], [], []
for n, pack in packs.items():
    refs = ab.references(pack)
    tpl = template.brief(pack)
    ref_ok.append(len(refs) == sum(len(s["items"]) for s in tpl))
    tpl_parts = [it["parts"] for s in tpl for it in s["items"]]
    text_ok.append([v["parts"] for v in refs.values()] == tpl_parts)
    payload = ab.request_payload(pack)
    blob = json.dumps(payload, ensure_ascii=False)
    payload_ok.append(set(payload) == {"problem", "steps"} and len(payload["steps"]) == 6
                      and not inv.unsupported_numbers(blob, pack)
                      and not re.search(r"owner|answer|ANSWER_KEY|\.csv|\.json|sk-ant|api_key", blob, re.I))
    # Other problems' figures never travel: no other problem's before -> after appears
    other_ok.append(not any(o["figures"]["before_after"] in blob for m, o in packs.items()
                            if m != n and o["figures"]["before_after"] != pack["figures"]["before_after"]))
check(A, "Every Step 11 item gets exactly one reference (all 17 problems)", all(ref_ok))
check(A, "Each reference keeps the exact Step 11 text and bold parts", all(text_ok))
check(A, "Payload = problem labels + six steps of references and allowed placeholders; no owners, files, "
         "answer keys or key; every number in it is from the pack", all(payload_ok))
title_only = sum(1 for pack in packs.values() for c in pack["confirmed"] if c["type"] == "segment problem")
check(A, "No other problem's figures are sent: related-slice facts, timing and overlap items carry titles only",
      all(other_ok), f"{title_only} related-slice facts sent as titles only")
p2 = packs[2]
r2 = ab.references(p2)
check(A, "Example #2 references", sorted(r2) == sorted(r2) and {"P1", "E1", "E4", "C1", "T1", "H1", "R1", "X1", "O1",
                                                                "S1", "S3"} <= set(r2), ", ".join(r2))
# Amendment MR-10: #1 and #4 share 103 account events and their estimates use different units
r1, r4 = ab.references(packs[1]), ab.references(packs[4])
_o1 = ab._ref_text(r1["O1"])
check(A, "MR-10: #1 and #4 each get a second confirmed reference (C2) and an overlap reference (O1) carrying the counted 103 "
         "shared account events and the different-units sentence; the number passes the pack's number-origin check; only "
         "#1 and #4 have a pack overlap 'note'",
      len(r1) == 21 and len(r4) == 18
      and ab._ref_text(r1["C2"]) == "Shares 103 underlying account events with #4 Assistance requests per week."
      and ab._ref_text(r4["C2"]) == "Shares 103 underlying account events with #1 Days to route to a specialist."
      and "103 underlying account events" in _o1 and "should not be combined" in _o1
      and r1["C2"]["tag"] == r4["C2"]["tag"] == "CONFIRMED" and r1["O1"]["tag"] == r4["O1"]["tag"] == "ESTIMATE"
      and inv.unsupported_numbers(_o1, packs[1]) == [] and inv.unsupported_numbers(ab._ref_text(r4["O1"]), packs[4]) == []
      and [n for n, p in packs.items() if any("note" in o for o in p["impact"]["overlaps"])] == [1, 4])


# =============================================================================
# 2. GOOD REPLIES FOR ALL 17 PROBLEMS
# =============================================================================
G = "2. GOOD REPLIES (all 17 problems)"
good = {}
for n, pack in packs.items():
    sim = SimulatedClaude(ok(good_reply(pack)))
    good[n] = (ab.generate(pack, request=sim, api_key="test-only"), sim)
check(G, "All 17 accepted as AI briefs on the first request", all(r["source"] == "ai" and r["attempts"] == 1
                                                                  and s.calls == 1 for r, s in good.values()))
check(G, "All 17 pass the Step 11 number and cause-word safeguards after assembly",
      all(not inv.unsupported_numbers(template.brief_text(r["steps"]), packs[n])
          and not inv.cause_words(template.brief_text(r["steps"])) for n, (r, _) in good.items()))


def fixed_parts(steps):
    return [[(t, b) for (t, b), o in zip(it["parts"], it["origins"]) if o == "fixed"] for s in steps for it in s["items"]]


check(G, "Every evidence item appears once with its exact Step 11 text (coverage + exact insertion)",
      all(fixed_parts(r["steps"]) == [it["parts"] for s in template.brief(packs[n]) for it in s["items"]]
          for n, (r, _) in good.items()))
fig_ok = all(t == packs[n]["figures"][o.split(":", 1)[1]] for n, (r, _) in good.items() for s in r["steps"]
             for it in s["items"] for (t, _), o in zip(it["parts"], it["origins"]) if o.startswith("figure:"))
check(G, "Every inserted figure equals the evidence pack value character for character", fig_ok)
check(G, "Claude's own words contain no digits in any brief (number origin)",
      all(not re.search(r"\d", t) for r, _ in good.values() for s in r["steps"] for it in s["items"]
          for (t, _), o in zip(it["parts"], it["origins"]) if o == "claude"))
check(G, "Same six steps and labels as Step 11; step 6 ends with the exact disclaimer",
      all([s["tag"] for s in r["steps"]] == list(template.STEP_TAGS)
          and template.item_text(r["steps"][5]["items"][-1]) == "Observed after the action; not proof that the action caused it."
          for r, _ in good.values()))
check(G, "Timing items keep the exact Step 11 wording, and the first-week note when the pack has it",
      all(any("this is timing only, not proof of cause" in template.item_text(it) for it in r["steps"][2]["items"]
              if it["tag"] == template.TIMING) or not packs[n]["timing"]["shown"]
          for n, (r, _) in good.items())
      and all((inv.FIRST_WEEK_NOTE in template.brief_text(r["steps"])) == bool(packs[n]["timing"]["note"])
              for n, (r, _) in good.items()))


# =============================================================================
# 3. BAD REPLIES ARE REJECTED
# =============================================================================
B = "3. BAD REPLIES ARE REJECTED (example #2)"


def mutate(change):
    reply = copy.deepcopy(good_reply(p2))
    change(reply)
    return reply


def item(reply, ref):
    return next(it for s in reply["steps"] for it in s["items"] if it["source"] == ref)


def set_wording(ref, text):
    return lambda r: item(r, ref).update(wording=text)


bad_cases = [
    ("A digit in Claude's wording", set_wording("P1", "It rose by 6 points."), "digit"),
    ("Quantity word 'doubled'", set_wording("P1", "The rate almost doubled."), "quantity word"),
    ("Quantity word 'half'", set_wording("R1", "This could remove half of the gap."), "quantity word"),
    ("Cause word 'because'", set_wording("C1", "It rose because mobile users struggled."), "cause word"),
    ("Cause words 'resulted in' / 'drove'", set_wording("H1", "This drove the change."), "cause word"),
    ("Hypothesis cited as Confirmed", lambda r: item(r, "H1").update(tag=template.CONFIRMED), "is tagged"),
    ("Timing item cited as Hypothesis", lambda r: item(r, "T1").update(tag=template.HYPOTHESIS), "is tagged"),
    ("A hypothesis missing (coverage)",
     lambda r: r["steps"][2].update(items=[it for it in r["steps"][2]["items"] if it["source"] != "H2"]), "missing"),
    ("A recommendation repeated", lambda r: r["steps"][3]["items"].append(dict(item(r, "R1"))), "repeated"),
    ("An unknown reference", lambda r: r["steps"][2]["items"].append({"tag": template.CONFIRMED, "source": "C9",
                                                                      "wording": "Extra."}), "unknown reference"),
    ("An item moved to the wrong step",
     lambda r: (r["steps"][3]["items"].append(r["steps"][2]["items"].pop(0))), "placed in step"),
    ("An unknown placeholder", set_wording("X1", "Worth {revenue} a month."), "not allowed"),
    ("A placeholder not allowed in that step", set_wording("H1", "Compare with {before_after}."), "not allowed"),
    ("Disclaimer with added wording", set_wording(ab.last_disclaimer_ref(r2), "Results are guaranteed."),
     "disclaimer"),
    ("Wrong number of steps", lambda r: r["steps"].pop(), "six steps"),
    ("Not the fixed structure", lambda r: r.clear(), "fixed structure"),
]
for name, change, expected in bad_cases:
    problems_found = ab.validate(mutate(change), p2)
    check(B, f"{name} -> rejected", any(expected in p for p in problems_found), "; ".join(problems_found)[:110])
for name, reply, expected in [("Broken JSON", ("end_turn", "{not json"), "not valid JSON"),
                              ("Reply cut off at the length limit", ("max_tokens", "{}"), "incomplete"),
                              ("Claude declined", ("refusal", ""), "declined"),
                              ("Connection error", ConnectionError("offline"), "request failed"),
                              ("Time limit reached", TimeoutError("60s"), "request failed")]:
    sim = SimulatedClaude(reply, reply)
    res = ab.generate(p2, request=sim, api_key="test-only")
    check(B, f"{name} -> template brief with the reason", res["source"] == "template" and expected in res["reason"]
          and res["steps"] == template.brief(p2), res["reason"])


# =============================================================================
# 4. ORDINARY WORDS ARE ALLOWED
# =============================================================================
W = "4. ORDINARY WORDS ARE ALLOWED (whole-word matching)"
for sentence in ("This happens often and someone should check it.", "It is one of the first signals.",
                 "A single team saw a few cases; several teams saw most of them.", "The second option is quicker.",
                 "Network and tonight's batch look normal."):
    check(W, f"Allowed: {sentence!r}", not ab.wording_problems(sentence, 3))
check(W, "Hyphenated quantity words are still caught ('two-thirds')", ab.wording_problems("About two-thirds moved.", 3))


# =============================================================================
# 5. ONE RETRY
# =============================================================================
R = "5. ONE RETRY, THEN THE TEMPLATE"
bad = ok(mutate(set_wording("P1", "It rose by 6 points.")))
sim = SimulatedClaude(bad, ok(good_reply(p2)))
res = ab.generate(p2, request=sim, api_key="test-only")
check(R, "Bad reply, then good reply -> AI brief after exactly 2 requests",
      res["source"] == "ai" and res["attempts"] == 2 and sim.calls == 2)
sim = SimulatedClaude(bad, bad, ok(good_reply(p2)))
res = ab.generate(p2, request=sim, api_key="test-only")
check(R, "Bad twice -> template brief with the reason; never a third request",
      res["source"] == "template" and sim.calls == 2 and res["attempts"] == 2 and "after one retry" in res["reason"]
      and "digit" in res["reason"], res["reason"])
sim = SimulatedClaude(ConnectionError("down"), ok(good_reply(p2)))
res = ab.generate(p2, request=sim, api_key="test-only")
check(R, "Request error, then good reply -> AI brief after 2 requests", res["source"] == "ai" and sim.calls == 2)
check(R, "Every request sends the same minimum payload", all(p == ab.request_payload(p2) for p in sim.payloads))


# =============================================================================
# 6. NO KEY: TEMPLATE, NO REQUEST
# =============================================================================
K = "6. NO API KEY"
# Always runs (Step 12e): the key reader looks only in the empty temporary folder, never the real .env.
os.environ.pop("ANTHROPIC_API_KEY", None)
real_request, attempted, real_switch = ab.anthropic_request, [], ab.LIVE_REQUESTS_ENABLED
ab.anthropic_request = lambda payload, key: attempted.append(1) or ("end_turn", "{}")
ab.LIVE_REQUESTS_ENABLED = True          # in memory, for this check only: reaches the key check (still no key)
try:
    res = ab.generate(p2)
finally:
    ab.anthropic_request, ab.LIVE_REQUESTS_ENABLED = real_request, real_switch
check(K, "No key -> template brief with 'No API key set' and no request attempted",
      res["source"] == "template" and "No API key set" in res["reason"] and res["attempts"] == 0
      and not attempted and res["steps"] == template.brief(p2), res["reason"])
fallback_no_key = res


# =============================================================================
# 7. FINAL CHECKS CATCH TAMPERING
# =============================================================================
T = "7. FINAL CHECKS CATCH TAMPERING"
steps = ab.assemble(good_reply(p2), p2)
check(T, "An untouched assembled brief passes the final checks", not ab.final_checks(steps, p2))


def tamper(origin_test, new_text):
    s = copy.deepcopy(steps)
    for st in s:
        for it in st["items"]:
            for i, o in enumerate(it["origins"]):
                if origin_test(o):
                    it["parts"][i] = (new_text, it["parts"][i][1])
                    return s
    return s


check(T, "A changed fixed text is caught", any("fixed text" in p for p in
                                               ab.final_checks(tamper(lambda o: o == "fixed", "Changed."), p2)))
check(T, "A changed figure is caught", any("inserted figure" in p for p in
                                           ab.final_checks(tamper(lambda o: o.startswith("figure:"), "99.9%"), p2)))
check(T, "A number inside Claude's words is caught",
      any("came from Claude" in p for p in ab.final_checks(tamper(lambda o: o == "claude", " 7 more cases."), p2)))


# =============================================================================
# 8. SAFETY
# =============================================================================
Z = "8. SAFETY"
src = (ROOT / "ai_brief.py").read_text(encoding="utf-8")
tree = ast.parse(src)
check(Z, "Model is Claude Sonnet 5.5; one retry (2 attempts); package retries off; 60-second limit",
      ab.MODEL == "claude-sonnet-5-5" and ab.MAX_ATTEMPTS == 2 and "max_retries=0" in src and ab.TIMEOUT_SECONDS == 60)
check(Z, "No key in the code; the key is read only from ANTHROPIC_API_KEY",
      "sk-ant" not in src and set(re.findall(r"[A-Z_]*API_KEY[A-Z_]*", src)) == {"ANTHROPIC_API_KEY"})
writes = {(n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", ""))
          for n in ast.walk(tree) if isinstance(n, ast.Call)} & {"open", "write", "write_text", "write_bytes", "dump"}
check(Z, "ai_brief.py writes nothing to disk (no file-writing calls)", not writes, ", ".join(sorted(writes)))
check(Z, "No answer-key file opened during this whole check",
      not [x for x in opened if "answer_key" in x.lower()], f"{len(opened)} files opened")
check(Z, "No .env created by the tests", ENV_FILE.exists() == env_existed, "absent" if not env_existed else "present")
git = r"C:\Program Files\Git\cmd\git.exe"
# views/ai_investigation_content.py left this list in M2-1 (Amendment AI-10 changes its label and footer on
# purpose); its content stays covered by dev/check_investigation.py and by group 16's page renders.
# ui.py left this list in M2-2a: decision Q3 explicitly approved a presentation-only change there (an optional
# hover hint on area-card measures). The hint and its presentation-only behaviour are verified in
# dev/check_business_overview.py ("MR-3 terminology (M2-2a)"); the AI page still renders here in group 16.
# investigation.py and findings.py left this list in Amendment MR-10 (the overlap lookup now includes the account-events
# family, and the evidence pack words an overlap between estimates in different units precisely). Their content stays
# covered by dev/check_opportunities.py (W8, W9, W9b: every other pack is identical to the last commit) and by
# dev/check_investigation.py.
unchanged = ["detector.py",   # page: see group 9
             "impact.py", "realised.py", "analysis.py", "lending_metrics.py", "actions.py", "app.py"]
changed = [p for p in unchanged if subprocess.run([git, "diff", "--quiet", "HEAD", "--", p], cwd=ROOT).returncode]
check(Z, "Step 11 files and calculation files unchanged since the last commit", not changed, ", ".join(changed))
data = subprocess.run([git, "status", "--porcelain", "--", "data"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
check(Z, "No data file or answer key changed", data == "", data)


# =============================================================================
# 9. STEP 12d: LIVE SWITCH, SIMULATED MODE, PAGE WIRING
# =============================================================================
N = "9. STEP 12d: LIVE SWITCH, SIMULATED MODE, PAGE WIRING"
check(N, "Live requests are switched off (LIVE_REQUESTS_ENABLED = False)", ab.LIVE_REQUESTS_ENABLED is False
      and "LIVE_REQUESTS_ENABLED = False" in src and "LIVE_REQUESTS_ENABLED = True" not in src)
saved_key, saved_sim = os.environ.get("ANTHROPIC_API_KEY"), os.environ.pop(ab.SIMULATED_SETTING, None)
os.environ["ANTHROPIC_API_KEY"] = "test-only-not-a-key"            # even with a key present...
real_request, attempted = ab.anthropic_request, []
ab.anthropic_request = lambda payload, key: attempted.append(1) or ("end_turn", "{}")
try:
    off = ab.generate(p2)
    sim_off = ab.simulated_mode()
finally:
    ab.anthropic_request = real_request
    if saved_key is None:
        os.environ.pop("ANTHROPIC_API_KEY", None)
    else:
        os.environ["ANTHROPIC_API_KEY"] = saved_key
check(N, "Switch off: no request even with a key present; template brief with the 'switched off' reason",
      off["source"] == "template" and off["reason"] == ab.SWITCHED_OFF_REASON and off["attempts"] == 0
      and not attempted and off["steps"] == template.brief(p2), off["reason"])
check(N, "Simulated mode is off unless its setting is present", sim_off is False)
os.environ[ab.SIMULATED_SETTING] = "1"
try:
    sims = {n: ab.generate(pack) for n, pack in packs.items()}
finally:
    if saved_sim is None:
        os.environ.pop(ab.SIMULATED_SETTING, None)
    else:
        os.environ[ab.SIMULATED_SETTING] = saved_sim
check(N, "Simulated mode: all 17 give a simulated AI brief that passes every 11.5 check and the page safeguards",
      all(r["source"] == "ai" and r["simulated"] is True and r["attempts"] == 1 and not ab.final_checks(r["steps"], packs[n])
          and not inv.unsupported_numbers(template.brief_text(r["steps"]), packs[n])
          and not inv.cause_words(template.brief_text(r["steps"])) for n, r in sims.items()))
check(N, "Simulated mode makes no API call (the real request function is never used)",
      ab.simulated_request is not ab.anthropic_request and "anthropic" not in ab.simulated_request.__code__.co_names)
check(N, "Labels: 'AI-GENERATED BRIEF (SIMULATED — NO API CALL)' and 'AI-GENERATED BRIEF (CLAUDE SONNET 5.5)'",
      ab.SIMULATED_LABEL == "AI-GENERATED BRIEF (SIMULATED — NO API CALL)"
      and ab.AI_LABEL == "AI-GENERATED BRIEF (CLAUDE SONNET 5.5)")
launch = ROOT / ".claude" / "launch.json"
configs = json.loads(launch.read_text(encoding="utf-8"))["configurations"] if launch.exists() else []
sim_ports = [c.get("port") for c in configs if (c.get("env") or {}).get(ab.SIMULATED_SETTING) == "1"]
tracked = subprocess.run([git, "grep", "-l", ab.SIMULATED_SETTING], cwd=ROOT, capture_output=True, text=True).stdout.split()
check(N, "Simulated mode is set only in the 8504 test preview; no tracked file sets it",
      sim_ports == [8504] and set(tracked) <= {"ai_brief.py", "dev/check_ai_brief.py", "docs/DESIGN.md",
                                               "dev/check_live_trial.py"}   # it only clears the setting (M2-1)
      and "OPSTRACE_SIMULATED_AI=1" not in (ROOT / "app.py").read_text(encoding="utf-8"),
      f"ports {sim_ports}; tracked files naming it: {', '.join(tracked) or 'none'}")
page = (ROOT / "views" / "ai_investigation.py").read_text(encoding="utf-8")
page_code = page.split('"""', 2)[2]
needed = ["ai_brief.generate(pack)", '"Write AI brief (Claude)"', "button_note()", "NOTE_SIMULATED", "NOTE_LIVE_OFF",
          "NOTE_LIVE_ON",
          "Claude is writing the brief…", '"Show template brief"', '"Show AI brief"', "AI brief not shown: ",
          "Showing the template ", "ai_brief.AI_LABEL", "ai_brief.SIMULATED_LABEL", "ai_brief.AI_LINE",
          "ai_brief.AI_FOOTER", "ai_brief.SIMULATED_FOOTER", "content.FOOTER", "st.session_state"]
check(N, "Page: button, note, spinner, both toggles, amber note, labels, lines and footers are wired",
      all(x in page_code for x in needed), ", ".join(x for x in needed if x not in page_code))
check(N, "Page runs the Step 11 safeguards on an AI brief before keeping it, and before drawing any brief",
      "inv.unsupported_numbers(ai_text, pack)" in page_code and "inv.cause_words(ai_text)" in page_code
      and page_code.index("inv.unsupported_numbers(ai_text, pack)") < page_code.index("for s in steps")
      and page_code.index("inv.unsupported_numbers(text, pack)") < page_code.index("for s in steps"))
ptree = ast.parse(page)
pwrites = {(n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", ""))
           for n in ast.walk(ptree) if isinstance(n, ast.Call)} & {"open", "write", "write_text", "write_bytes", "dump"}
check(N, "Page keeps AI briefs in session memory only (no file writing)", not pwrites, ", ".join(sorted(pwrites)))
check(N, "The Step 11 template is still the default and the fallback (template steps drawn unless an AI brief "
         "passed and is selected)", "steps = content.brief(pack)" in page_code and 'ai_view.get(key) == "ai"' in page_code)

# =============================================================================
# STEP 12e helpers (DESIGN.md 11.5, Amendment AI-8)
# =============================================================================
SWITCH_ON = "ANTHROPIC_API_KEY=test-only-not-a-key\nOPSTRACE_LIVE_AI=1\n"
GOOD = ok(good_reply(p2))
BAD = ok(mutate(set_wording("P1", "It rose by 6 points.")))
USAGE = {"input_tokens": 1712, "output_tokens": 2940}


def write_env(text):
    """The throwaway .env in the temporary folder (None removes it). Never the project's .env."""
    path = TMP_DIR / ".env"
    if text is None:
        path.unlink(missing_ok=True)
    else:
        path.write_text(text, encoding="utf-8")


class FakeLive:
    """Stands in for the real anthropic_request on the live path: returns prepared
    (stop_reason, text, usage) replies in order, or raises a prepared error. Never connects."""

    def __init__(self, *replies, delay=0.0):
        self.replies, self.calls, self.delay, self.lock = list(replies), 0, delay, threading.Lock()

    def __call__(self, payload, api_key):
        with self.lock:
            self.calls += 1
            reply = self.replies.pop(0) if len(self.replies) > 1 else self.replies[0]
        if self.delay:
            time.sleep(self.delay)
        if isinstance(reply, Exception):
            raise reply
        return reply


def live_run(fake, used=0, env=SWITCH_ON, simulated=False):
    """One generate(p2) on the live path with a fake request: throwaway .env, counter preset."""
    write_env(env)
    os.environ.pop("ANTHROPIC_API_KEY", None)
    if simulated:
        os.environ[ab.SIMULATED_SETTING] = "1"
    ab.anthropic_request, ab._live_requests_made = fake, used
    try:
        return ab.generate(p2)
    finally:
        ab.anthropic_request = REAL_REQUEST
        os.environ.pop(ab.SIMULATED_SETTING, None)
        os.environ.pop("ANTHROPIC_API_KEY", None)        # load_dotenv copied the test key into memory
        os.environ.pop("OPSTRACE_LIVE_AI", None)
        write_env(None)


def with_usage(reply, usage=USAGE):
    return reply + (usage,)


class TimedOut(Exception):
    """A made-up time-limit error."""


# =============================================================================
# 10. NETWORK AND .ENV ISOLATION
# =============================================================================
I = "10. STEP 12e: NETWORK AND .ENV ISOLATION"
try:
    import socket
    socket.getaddrinfo("api.anthropic.com", 443)
    guard_blocked = False
except NetworkBlocked:
    guard_blocked = True
check(I, "The network guard blocks a deliberate connection attempt", guard_blocked and network_attempts,
      f"{len(network_attempts)} attempt(s) blocked")
deliberate_attempts = len(network_attempts)


def loopback_attempt():
    """A deliberate loopback connection (to this computer, port 9). True when the guard blocks it."""
    import socket
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.settimeout(1)
        s.connect(("127.0.0.1", 9))
        return False
    except NetworkBlocked:
        return True
    except OSError:
        return False                                  # the guard let it through (nothing listening)
    finally:
        s.close()


check(I, "C1: inherited Anthropic settings and proxy settings are cleared in this check's own process",
      not any(name in os.environ for name in INHERITED), f"{len(INHERITED)} setting names cleared")
check(I, "C2: a loopback connection outside the page-rendering window is blocked", loopback_attempt()
      and loopback_blocked == ["127.0.0.1"] and not _loopback_window["open"])
try:
    with loopback_window():
        window_was_open = _loopback_window["open"]
        raise RuntimeError("made-up render failure")
except RuntimeError:
    pass
check(I, "C2: the loopback window closes again even when a render fails",
      window_was_open is True and _loopback_window["open"] is False)


def external_attempt(kind):
    """C3: a deliberate outside attempt - a DNS lookup of api.anthropic.com, or a connection to 192.0.2.1
    (reserved for documentation; leads nowhere). True when the guard blocks it before it starts."""
    import socket
    try:
        if kind == "dns":
            socket.getaddrinfo("api.anthropic.com", 443)
        else:
            s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            try:
                s.settimeout(1)
                s.connect(("192.0.2.1", 443))
            finally:
                s.close()
        return False
    except NetworkBlocked:
        return True
    except OSError:
        return False                                  # the guard let it through


blocked_before_c3 = len(network_attempts)
with loopback_window():
    window_open_during_c3 = _loopback_window["open"]
    dns_blocked_in_window = external_attempt("dns")
    connect_blocked_in_window = external_attempt("connect")
check(I, "C3: inside the loopback window, a DNS lookup of api.anthropic.com is still blocked",
      window_open_during_c3 is True and dns_blocked_in_window)
check(I, "C3: inside the loopback window, a connection to 192.0.2.1 is still blocked; the window closes afterwards",
      connect_blocked_in_window and _loopback_window["open"] is False
      and len(network_attempts) == blocked_before_c3 + 2)
deliberate_attempts = len(network_attempts)          # the C3 attempts are deliberate too
check(I, "ai_brief reads .env only from the temporary folder outside the project",
      ab.ENV_FILE == TMP_DIR / ".env" and ab.ROOT == TMP_DIR and ROOT not in TMP_DIR.parents and TMP_DIR != ROOT,
      str(TMP_DIR))
root_lines = [ln.strip() for ln in (ROOT / "ai_brief.py").read_text(encoding="utf-8").splitlines() if "ROOT" in ln]
check(I, "ai_brief uses ROOT only for .env (so redirecting it covers the key reader)",
      len(root_lines) == 3 and all(ln.startswith(("ROOT = ", "ENV_FILE = ROOT", "load_dotenv(ROOT")) for ln in root_lines),
      " | ".join(root_lines))


# =============================================================================
# 11. LIVE SWITCH
# =============================================================================
L = "11. STEP 12e: LIVE SWITCH (.env only)"
switch_cases = {
    "no .env": None, "key line only": "ANTHROPIC_API_KEY=test-only-not-a-key\n", "=0": "OPSTRACE_LIVE_AI=0\n",
    'quoted "1"': 'OPSTRACE_LIVE_AI="1"\n', "=true": "OPSTRACE_LIVE_AI=true\n",
    "commented line": "# OPSTRACE_LIVE_AI=1\n", "two lines (1 then 0)": "OPSTRACE_LIVE_AI=1\nOPSTRACE_LIVE_AI=0\n",
    "exactly one =1 line": SWITCH_ON,
}
seen = {}
for name, text in switch_cases.items():
    write_env(text)
    seen[name] = ab.live_enabled()
write_env(None)
check(L, "Only exactly one OPSTRACE_LIVE_AI=1 line turns the switch on",
      seen == {n: n == "exactly one =1 line" for n in switch_cases},
      ", ".join(f"{n}: {'on' if v else 'off'}" for n, v in seen.items()))
(TMP_DIR / ".env").mkdir()
folder_off = ab.live_enabled()
(TMP_DIR / ".env").rmdir()
(TMP_DIR / ".env").write_bytes(b"\xff\xfeOPSTRACE_LIVE_AI=1\n")
garbled_off = ab.live_enabled()
write_env(None)
check(L, "A folder in place of .env, or a file that is not valid text, means off", not folder_off and not garbled_off)
os.environ["OPSTRACE_LIVE_AI"] = "1"
terminal_on = ab.live_enabled()
terminal_run = live_run(FakeLive(with_usage(GOOD)), env="ANTHROPIC_API_KEY=test-only-not-a-key\n")
os.environ.pop("OPSTRACE_LIVE_AI", None)
check(L, "A terminal setting OPSTRACE_LIVE_AI=1 alone never turns it on",
      terminal_on is False and terminal_run["reason"] == ab.SWITCHED_OFF_REASON)
fake = FakeLive(with_usage(GOOD))
first = live_run(fake)
second = live_run(fake, env="ANTHROPIC_API_KEY=test-only-not-a-key\n")
third = live_run(fake)
check(L, ".env is read again at every call: on, line removed -> off at once (no request), line back -> on",
      first["source"] == "ai" and second["reason"] == ab.SWITCHED_OFF_REASON and second["attempts"] == 0
      and third["source"] == "ai" and fake.calls == 2)
fake = FakeLive(with_usage(GOOD))
sim_live = live_run(fake, simulated=True)
check(L, "Simulated mode takes priority over a live switch: no request, nothing counted",
      sim_live["simulated"] is True and fake.calls == 0 and ab.live_requests_made() == 0)
check(L, "The code setting LIVE_REQUESTS_ENABLED is still False", ab.LIVE_REQUESTS_ENABLED is False)
tracked_files = subprocess.run([git, "ls-files"], cwd=ROOT, capture_output=True, text=True).stdout.split()
config_files = [p for p in tracked_files if Path(p).name.startswith(".env") or Path(p).suffix in
                (".json", ".toml", ".ini", ".cfg", ".yaml", ".yml", ".example")]
active = [p for p in config_files
          if any(ln.strip() == "OPSTRACE_LIVE_AI=1" for ln in (ROOT / p).read_text(encoding="utf-8").splitlines())]
check(L, "No committed configuration file holds an active OPSTRACE_LIVE_AI=1 line", not active,
      f"{len(config_files)} configuration file(s) checked: {', '.join(config_files) or 'none'}")
launch_env = [c.get("env") or {} for c in configs]
check(L, "The untracked launch.json never sets OPSTRACE_LIVE_AI", all("OPSTRACE_LIVE_AI" not in e for e in launch_env))
def sets_live_setting(code):
    """True when the code itself (not comments or text) writes the live setting into the environment:
    os.environ[...] = ..., or environ.setdefault / environ.update / putenv naming the setting."""
    names = ("OPSTRACE_LIVE_AI", "LIVE_SETTING")
    for n in ast.walk(ast.parse(code)):
        targets = n.targets if isinstance(n, ast.Assign) else [n.target] if isinstance(n, ast.AugAssign) else []
        for t in targets:
            if isinstance(t, ast.Subscript) and "environ" in ast.dump(t.value) and any(x in ast.dump(t.slice) for x in names):
                return True
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr in ("setdefault", "update",
                                                                                            "putenv", "__setitem__"):
            if ("environ" in ast.dump(n.func.value) or n.func.attr == "putenv") and any(x in ast.dump(n) for x in names):
                return True
    return False


setters = [p for p in ("ai_brief.py", "app.py", "views/ai_investigation.py")
           if sets_live_setting((ROOT / p).read_text(encoding="utf-8"))]
probe = sets_live_setting('import os\nos.environ["OPSTRACE_LIVE_AI"] = "1"\n') and \
    sets_live_setting("import os\nos.environ.setdefault(LIVE_SETTING, '1')\n") and \
    not sets_live_setting('"""Terminal (environment) settings: OPSTRACE_LIVE_AI is never read."""\n')
check(L, "The code-structure test itself spots an environment write and ignores explanatory text", probe)
check(L, "No code puts the live setting into the environment (ai_brief.py, app.py, the page)", not setters,
      ", ".join(setters))


# =============================================================================
# 12. REQUEST LIMIT, RETRIES AND LOCK
# =============================================================================
Q = "12. STEP 12e: REQUEST LIMIT, RETRIES AND LOCK"
check(Q, "The app limit is 10 live attempts per server run", ab.LIVE_REQUEST_LIMIT == 10)
fake = FakeLive(with_usage(GOOD))
res = live_run(fake)
check(Q, "A passing live request counts 1", res["source"] == "ai" and fake.calls == 1 and ab.live_requests_made() == 1)
fake = FakeLive(with_usage(BAD), with_usage(BAD))
res = live_run(fake)
check(Q, "A failed request and its retry count 2; never a third", fake.calls == 2 and ab.live_requests_made() == 2
      and res["attempts"] == 2)
fake = FakeLive(TimedOut("made-up time limit"), TimedOut("made-up time limit"))
timeout_res = live_run(fake)
check(Q, "Timed-out attempts are counted (counted before sending)", fake.calls == 2 and ab.live_requests_made() == 2
      and timeout_res["source"] == "template", timeout_res["reason"])
fake = FakeLive(with_usage(BAD), with_usage(GOOD))
at_nine = live_run(fake, used=9)
check(Q, "At 9 used: the first attempt is sent (the 10th); the retry is blocked, not sent",
      fake.calls == 1 and ab.live_requests_made() == 10 and at_nine["attempts"] == 1 and at_nine["source"] == "template"
      and ab.LIMIT_REASON in at_nine["reason"] and len(at_nine["attempt_log"]) == 2, at_nine["reason"])
fake = FakeLive(with_usage(GOOD))
at_ten = live_run(fake, used=10)
check(Q, "At the limit: nothing is sent, attempts 0, the limit reason",
      fake.calls == 0 and at_ten["attempts"] == 0 and at_ten["reason"] == ab.LIMIT_REASON
      and ab.live_requests_made() == 10, at_ten["reason"])
counts = []
fake = FakeLive(with_usage(GOOD))
for env in ("ANTHROPIC_API_KEY=test-only-not-a-key\n", "OPSTRACE_LIVE_AI=1\n"):   # switched off; no key
    live_run(fake, used=3, env=env)
    counts.append(ab.live_requests_made())
live_run(fake, used=3, simulated=True)
counts.append(ab.live_requests_made())
write_env(SWITCH_ON)
ab._live_requests_made = 3
ab.generate(p2, request=SimulatedClaude(GOOD), api_key="test-only")                # a request function passed in
counts.append(ab.live_requests_made())
write_env(None)
os.environ.pop("ANTHROPIC_API_KEY", None)
check(Q, "Nothing is counted when switched off, with no key, in simulated mode or with a passed-in request function",
      counts == [3, 3, 3, 3] and fake.calls == 0, str(counts))
ab._live_requests_made = 0
wins = []
threads = [threading.Thread(target=lambda: wins.append(ab._reserve_live_request())) for _ in range(40)]
for t in threads:
    t.start()
for t in threads:
    t.join()
check(Q, "Lock: 40 simultaneous reservations give exactly 10", sum(wins) == 10 and ab.live_requests_made() == 10,
      f"{sum(wins)} granted")
write_env(SWITCH_ON)
fake = FakeLive(with_usage(GOOD), delay=0.3)
ab.anthropic_request, ab._live_requests_made = fake, 8
outcomes = []
threads = [threading.Thread(target=lambda: outcomes.append(ab.generate(p2))) for _ in range(6)]
for t in threads:
    t.start()
for t in threads:
    t.join()
ab.anthropic_request = REAL_REQUEST
write_env(None)
os.environ.pop("ANTHROPIC_API_KEY", None)
check(Q, "Six simultaneous briefs with 8 used: exactly 2 requests sent, the other 4 stopped by the limit",
      fake.calls == 2 and ab.live_requests_made() == 10 and sum(o["source"] == "ai" for o in outcomes) == 2
      and sum(o["reason"] == ab.LIMIT_REASON for o in outcomes) == 4, f"{fake.calls} sent")
ab._live_requests_made = 0


# =============================================================================
# 13. USAGE AND ESTIMATED COST
# =============================================================================
U = "13. STEP 12e: USAGE AND ESTIMATED COST"
check(U, "Prices $2 / $10 per million, allowance 2,000 tokens, effort medium",
      ab.PRICE_INPUT_PER_MILLION == 2.00 and ab.PRICE_OUTPUT_PER_MILLION == 10.00
      and ab.INPUT_ALLOWANCE_TOKENS == 2000 and ab.EFFORT == "medium")
check(U, "Cost formula: 1,712 input + 2,940 output = $0.032824",
      abs(ab.estimated_cost(1712, 2940) - 0.032824) < 1e-12, f"${ab.estimated_cost(1712, 2940):.6f}")
p2_payload = ab.request_payload(p2)
recount = len((ab.SYSTEM + json.dumps(ab.OUTPUT_SCHEMA) + json.dumps(p2_payload, ensure_ascii=False)).encode("utf-8"))
check(U, "Input estimate = request text in bytes + 2,000 (recounted independently)",
      ab.input_token_estimate(p2_payload) == recount + 2000, f"{recount} bytes + 2,000 = {recount + 2000} tokens")
max_p2 = (recount + 2000) * 2 / 1e6 + 8000 * 10 / 1e6
check(U, "Maximum per attempt = input estimate + the full 8,000 output tokens",
      abs(ab.max_attempt_cost(ab.input_token_estimate(p2_payload)) - max_p2) < 1e-12, f"${max_p2:.4f} for #2")
res = live_run(FakeLive(with_usage(GOOD)))
e = res["attempt_log"][0]
check(U, "Usage reported: tokens and cost from the usage report",
      e["cost_basis"] == ab.COST_FROM_USAGE and e["input_tokens"] == 1712 and e["output_tokens"] == 2940
      and abs(e["estimated_cost"] - 0.032824) < 1e-12 and isinstance(e["seconds"], float) and e["seconds"] >= 0
      and e["result"] == "passed")
check(U, "Sent but timed out (no usage report): each attempt counted at the maximum estimate",
      [x["cost_basis"] for x in timeout_res["attempt_log"]] == [ab.COST_MAXIMUM] * 2
      and all(abs(x["estimated_cost"] - max_p2) < 1e-12 and x["input_tokens"] is None for x in timeout_res["attempt_log"]))
res = live_run(FakeLive(GOOD + (None,)))
check(U, "Sent and answered but without a usage report: counted at the maximum estimate",
      res["source"] == "ai" and res["attempt_log"][0]["cost_basis"] == ab.COST_MAXIMUM)
res = live_run(FakeLive(("end_turn", "not json", {"input_tokens": 1700, "output_tokens": 500}),
                        ("end_turn", "not json", {"input_tokens": 1700, "output_tokens": 500})))
check(U, "Sent with usage but failed validation: cost from the usage report, then one retry",
      [x["cost_basis"] for x in res["attempt_log"]] == [ab.COST_FROM_USAGE] * 2 and "not valid JSON" in res["reason"])
blocked = at_nine["attempt_log"][-1]
check(U, "Blocked by the limit (never sent): recorded as blocked, no usage, zero cost",
      blocked["cost_basis"] == ab.COST_BLOCKED and blocked["estimated_cost"] == 0.0 and blocked["input_tokens"] is None
      and blocked["output_tokens"] is None and blocked["result"].startswith("blocked")
      and at_nine["attempt_log"][0]["cost_basis"] == ab.COST_FROM_USAGE)
sim_res = ab.generate(p2, request=SimulatedClaude(GOOD), api_key="test-only")
check(U, "Simulated or test requests: 'no API request', no cost",
      sim_live["attempt_log"][0]["cost_basis"] == ab.COST_NO_REQUEST and sim_live["attempt_log"][0]["estimated_cost"] is None
      and sim_res["attempt_log"][0]["cost_basis"] == ab.COST_NO_REQUEST)
captured = {}


class _FakeMessages:
    def __init__(self, usage):
        self.usage = usage

    def create(self, **kw):
        captured["request"] = kw
        return types.SimpleNamespace(stop_reason="end_turn", content=[types.SimpleNamespace(type="text", text="{}")],
                                     usage=self.usage)


def fake_package(usage):
    def client(**kw):
        captured["client"] = kw
        return types.SimpleNamespace(messages=_FakeMessages(usage))
    return types.SimpleNamespace(Anthropic=client)


real_pkg = sys.modules.get("anthropic")
try:
    sys.modules["anthropic"] = fake_package(types.SimpleNamespace(input_tokens=11, output_tokens=22))
    out_usage = ab.anthropic_request(p2_payload, "test-only-not-a-key")
    sys.modules["anthropic"] = fake_package(None)
    out_none = ab.anthropic_request(p2_payload, "test-only-not-a-key")
finally:
    if real_pkg is not None:
        sys.modules["anthropic"] = real_pkg
    else:
        sys.modules.pop("anthropic", None)
rq, cl = captured["request"], captured["client"]
check(U, "Request settings (fake package): Sonnet 5.5, 8,000 tokens, effort medium + JSON format, no package "
         "retries, 60 seconds",
      rq["model"] == "claude-sonnet-5-5" and rq["max_tokens"] == 8000 and rq["output_config"]["effort"] == "medium"
      and rq["output_config"]["format"] == {"type": "json_schema", "schema": ab.OUTPUT_SCHEMA}
      and cl["max_retries"] == 0 and cl["timeout"] == 60)
check(U, "The usage report comes back as two whole numbers only (None when the reply has none)",
      out_usage[2] == {"input_tokens": 11, "output_tokens": 22} and out_none[2] is None)


# =============================================================================
# 14. NO KEY OR SENSITIVE INFORMATION EXPOSED
# =============================================================================
S = "14. STEP 12e: NO KEY OR SENSITIVE INFORMATION EXPOSED"
SECRET = "test-only-SECRET-7f3a"
secret_env = f"ANTHROPIC_API_KEY={SECRET}\nOPSTRACE_LIVE_AI=1\n"
seen_keys = []


def remember_key(reply):
    def request(payload, api_key):
        seen_keys.append(api_key)
        return reply
    return request


passing = live_run(remember_key(with_usage(GOOD)), env=secret_env)
check(S, "The key from .env reaches only the request function", seen_keys == [SECRET])


class LeakyError(Exception):
    status_code = 401


failing = live_run(FakeLive(LeakyError(f"rejected key {SECRET}"), LeakyError(f"rejected key {SECRET}")), env=secret_env)
everything = json.dumps([passing, failing], default=str, ensure_ascii=False)
check(S, "The key appears nowhere in the results: brief, reason, attempt log, Claude's wording or data sent",
      SECRET not in everything and "ANTHROPIC_API_KEY" not in everything)
check(S, "An error whose message contains the key: only the error type and the numeric status code are kept",
      failing["reason"] == "after one retry: the request failed (LeakyError)"
      and [x["error_status"] for x in failing["attempt_log"]] == [401, 401], failing["reason"])
sent_text = json.dumps(p2_payload, ensure_ascii=False)
check(S, "The data sent to Claude holds no key, no key name and no switch setting",
      "ANTHROPIC" not in sent_text and "OPSTRACE" not in sent_text and SECRET not in sent_text)
calls_named = {(n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", ""))
               for n in ast.walk(tree) if isinstance(n, ast.Call)}
imports = {a.name for n in ast.walk(tree) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names} | \
          {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
check(S, "ai_brief.py prints and logs nothing (no print or logging calls)",
      "print" not in calls_named and "logging" not in imports and not {"info", "debug", "warning", "error"} & calls_named)


# =============================================================================
# 15. ANALYTICAL RULES UNCHANGED
# =============================================================================
V = "15. STEP 12e: ANALYTICAL RULES UNCHANGED"
STEP_12D = "be8c771"
old_src = subprocess.run([git, "show", f"{STEP_12D}:ai_brief.py"], cwd=ROOT, capture_output=True, text=True,
                         encoding="utf-8").stdout
old_tree = ast.parse(old_src)


def top_level(t):
    found = {}
    for n in t.body:
        if isinstance(n, ast.FunctionDef):
            found[n.name] = ast.dump(n)
        elif isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
            found[n.targets[0].id] = ast.dump(n.value)
    return found


FROZEN = ["references", "sent_text", "request_payload", "wording_problems", "validate", "assemble", "final_checks",
          "SYSTEM", "OUTPUT_SCHEMA", "MODEL", "TIMEOUT_SECONDS", "MAX_ATTEMPTS", "MAX_TOKENS"]
old_parts, new_parts = top_level(old_tree), top_level(tree)
differ = [n for n in FROZEN if n not in old_parts or old_parts.get(n) != new_parts.get(n)]
check(V, "Analytical functions, instructions and settings identical to the Step 12d commit (be8c771)",
      old_src and not differ, "differ: " + ", ".join(differ) if differ else f"{len(FROZEN)} parts compared")
checked_src = ast.get_source_segment(src, next(n for n in tree.body if isinstance(n, ast.FunctionDef)
                                               and n.name == "_checked"))
steps_in_order = ['"refusal"', '"end_turn"', "json.loads(", "validate(", "assemble(", "final_checks("]
positions = [checked_src.find(s) for s in steps_in_order]
check(V, "The reply checks keep their order: refusal, cut-off, JSON, validate, assemble, final checks",
      all(p >= 0 for p in positions) and positions == sorted(positions))
template_p2 = template.brief(p2)
switched_off = live_run(FakeLive(with_usage(GOOD)), env="ANTHROPIC_API_KEY=test-only-not-a-key\n")
failed_twice = ab.generate(p2, request=SimulatedClaude(BAD, BAD), api_key="test-only")
fallbacks = {"switched off": switched_off, "no key": fallback_no_key, "blocked by the limit": at_ten,
             "failed twice": failed_twice, "timed out twice": timeout_res}
check(V, "Every failure returns exactly the Step 11 template brief with a reason",
      all(r["source"] == "template" and r["steps"] == template_p2 and r["reason"] for r in fallbacks.values()),
      ", ".join(fallbacks))
check(V, "An accepted AI brief still passes every final check and the page safeguards",
      not ab.final_checks(passing["steps"], p2)
      and not inv.unsupported_numbers(template.brief_text(passing["steps"]), p2)
      and not inv.cause_words(template.brief_text(passing["steps"])))


# =============================================================================
# 16. R5: THE PAGE SAYS WHAT THE BUTTON WILL DO (DESIGN.md 9.4.2, Amendment AI-9)
# =============================================================================
P = "16. R5: PAGE NOTE MATCHES THE STATE (Amendment AI-9)"
APPROVED_NOTES = {
    "NOTE_SIMULATED": "Test preview: a simulated Claude writes this brief. No API request is sent and nothing is charged.",
    "NOTE_LIVE_OFF": "Live AI requests are switched off. Pressing the button shows the template brief below. "
                     "No request is sent and nothing is charged.",
    "NOTE_LIVE_ON": "Each AI brief starts with one API request, with up to one retry if needed. "
                    "Each attempt may incur charges.",
}
page_tree_full = ast.parse(page)
page_notes = {n.targets[0].id: ast.literal_eval(n.value) for n in page_tree_full.body
              if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name)
              and n.targets[0].id in APPROVED_NOTES}
design_text = " ".join((ROOT / "docs" / "DESIGN.md").read_text(encoding="utf-8").split())
check(P, "The three notes use the exact approved wording, and each appears word for word in DESIGN.md AI-9",
      page_notes == APPROVED_NOTES and all(f'"{t}"' in design_text for t in APPROVED_NOTES.values()))
note_fn = next((n for n in page_tree_full.body if isinstance(n, ast.FunctionDef) and n.name == "button_note"), None)
branches = []
if note_fn is not None:
    for node in note_fn.body:
        if isinstance(node, ast.If):
            branches.append((ast.dump(node.test), ast.dump(node.body[0].value) if isinstance(node.body[0], ast.Return) else ""))
        elif isinstance(node, ast.Return):
            branches.append(("else", ast.dump(node.value)))
order_ok = (len(branches) == 3 and "simulated_mode" in branches[0][0] and "NOTE_SIMULATED" in branches[0][1]
            and "live_enabled" in branches[1][0] and "NOTE_LIVE_ON" in branches[1][1]
            and branches[2] == ("else", ast.dump(ast.Name(id="NOTE_LIVE_OFF", ctx=ast.Load()))))
check(P, "Order as in ai_brief.generate(): test preview first, then the live switch; the live-on note only in the "
         "live-switch branch; otherwise the switched-off note", order_ok)
page_calls = {(n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", ""))
              for n in ast.walk(page_tree_full) if isinstance(n, ast.Call)}
page_env_writes = [n for n in ast.walk(page_tree_full)
                   if (isinstance(n, (ast.Assign, ast.AugAssign, ast.Delete))
                       and any(isinstance(t, ast.Subscript) and "environ" in ast.dump(t.value)
                               for t in (n.targets if hasattr(n, "targets") else [n.target])))
                   or (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                       and n.func.attr in ("pop", "update", "setdefault", "clear", "putenv")
                       and "environ" in ast.dump(n.func.value))]
check(P, "The page only reads the live switch (ai_brief.live_enabled); it never writes .env, files or the environment",
      "live_enabled" in page_calls and not page_env_writes and "load_dotenv" not in page and "ENV_FILE" not in page
      and not page_calls & {"open", "write", "write_text", "write_bytes", "dump", "putenv"})

from streamlit.testing.v1 import AppTest  # noqa: E402 - Streamlit's own offline page tester (no browser, no server)

PAGE_FILE = str(ROOT / "views" / "ai_investigation.py")


def render(env=None, simulated=False, press=False, finding=None):
    """Renders the real page offline with Streamlit's tester, under the network guard, with ai_brief reading
    only the throwaway .env. Returns (markdown texts, exceptions, errors shown, requests attempted).
    finding: the ranked finding number to open (default: the page's own default, #1)."""
    write_env(env)
    if simulated:
        os.environ[ab.SIMULATED_SETTING] = "1"
    tried = []
    ab.anthropic_request = lambda payload, key: tried.append(1) or ("end_turn", "{}", None)   # never reached
    before = ab.live_requests_made()
    try:
        with loopback_window():                      # C2: loopback allowed only during this render
            at = AppTest.from_file(PAGE_FILE, default_timeout=300)
            if finding is not None:
                at.session_state["inv_n"] = finding
            at.run()
            if press:
                next(b for b in at.button if b.label == "Write AI brief (Claude)").click().run()
        texts = [m.value for m in at.markdown]
        return texts, [e.value for e in at.exception], [e.value for e in at.error], tried, ab.live_requests_made() - before
    finally:
        ab.anthropic_request = REAL_REQUEST
        os.environ.pop(ab.SIMULATED_SETTING, None)
        os.environ.pop("ANTHROPIC_API_KEY", None)
        os.environ.pop("OPSTRACE_LIVE_AI", None)
        write_env(None)


def shows(texts, note):
    return any(ui_escape(note) in t for t in texts)


def ui_escape(text):
    import ui
    return ui._e(text)


TEMPLATE_PILL = f'<span class="inv-template">{ui_escape(template.TEMPLATE_LABEL.upper())}</span>'
texts, errs, shown_errors, tried, counted = render(press=False)
check(P, "Live off, page rendered: the switched-off note is shown, and neither other note",
      not errs and shows(texts, APPROVED_NOTES["NOTE_LIVE_OFF"]) and not shows(texts, APPROVED_NOTES["NOTE_LIVE_ON"])
      and not shows(texts, APPROVED_NOTES["NOTE_SIMULATED"]), "; ".join(map(str, errs)))
texts, errs, shown_errors, tried, counted = render(press=True)
amber = f"AI brief not shown: {ui_escape(ab.SWITCHED_OFF_REASON)}. Showing the template brief."
check(P, "Live off, button pressed (AI-15): no amber box (the switched-off note beside the button is the one message, shown once), "
         "the template label stays, no AI label, no request attempted or counted",
      not errs and not any(amber in t for t in texts) and not any("AI brief not shown" in t for t in texts)
      and sum(t.count(APPROVED_NOTES["NOTE_LIVE_OFF"]) for t in texts) == 1 and any(TEMPLATE_PILL in t for t in texts)
      and not any(ab.AI_LABEL in t or ab.SIMULATED_LABEL in t for t in texts) and not tried and counted == 0)
# Amendment AI-13: Findings #1 and #2 show plain-English headings for steps 3 to 5 (typed here, not read from the page code);
# every other finding keeps the original step titles, checked on #3 below. The page opens on #1 by default.
HEADINGS_1_2 = ["What changed", "Why this was flagged", "What the data shows, and what to investigate", "Options to test",
                "Potential impact", "Success measurement"]          # AI-16: the same six headings for every finding
check(P, "The template brief, its safeguards and the footer are intact for #1 (its six steps under the AI-16 headings, "
         "footer, no safeguard error)",
      all(any(ui_escape(title) in t for t in texts) for title in HEADINGS_1_2)
      and any(ui_escape(template.FOOTER) in t for t in texts) and not shown_errors)
texts3, errs3, shown_errors3, tried3, counted3 = render(press=False, finding=3)
check(P, "The template brief, its safeguards and the footer are intact for every other finding (checked on #3): the same six "
         "AI-16 headings (the step titles in the template are unchanged), footer, no safeguard error, no retired heading, "
         "no request attempted",
      not errs3 and all(any(ui_escape(title) in t for t in texts3) for title in HEADINGS_1_2)
      and template.STEP_TITLES == ["Problem statement", "Evidence", "Contributing factors", "Proposed solution",
                                   "Expected impact", "Success measurement"]
      and any(ui_escape(template.FOOTER) in t for t in texts3) and not shown_errors3
      and not any("What may be driving the change" in t for t in texts3) and not tried3 and counted3 == 0)
texts, errs, shown_errors, tried, counted = render(simulated=True)
check(P, "Simulated mode, page rendered: the test-preview note is shown, and neither other note",
      not errs and shows(texts, APPROVED_NOTES["NOTE_SIMULATED"]) and not shows(texts, APPROVED_NOTES["NOTE_LIVE_OFF"])
      and not shows(texts, APPROVED_NOTES["NOTE_LIVE_ON"]))
texts, errs, shown_errors, tried, counted = render(env=SWITCH_ON)
check(P, "Live on (throwaway .env), page rendered without pressing the button: the live-on note is shown; "
         "no request attempted",
      not errs and shows(texts, APPROVED_NOTES["NOTE_LIVE_ON"]) and not shows(texts, APPROVED_NOTES["NOTE_LIVE_OFF"])
      and not tried and counted == 0)
example = (ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
live_lines = [ln.strip() for ln in example if ln.strip().startswith("OPSTRACE_LIVE_AI")]
key_lines = [ln.strip() for ln in example if ln.strip().startswith("ANTHROPIC_API_KEY")]
check(P, ".env.example: exactly one live-switch line and it is OPSTRACE_LIVE_AI=0; the key line stays empty; "
         "nothing that looks like a key",
      live_lines == ["OPSTRACE_LIVE_AI=0"] and key_lines == ["ANTHROPIC_API_KEY="]
      and not any("sk-ant" in ln for ln in example))


# ---- end of run: isolation held throughout ----------------------------------------------------
write_env(None)
TMP.cleanup()
real_env_text = os.path.normcase(str(REAL_ENV))
real_env_opened = [x for x in opened if os.path.normcase(os.path.abspath(x)) == real_env_text]
check(I, "No other network connection was attempted during the whole run",
      len(network_attempts) == deliberate_attempts, f"{len(network_attempts)} blocked in total, all deliberate")
check(I, "The only connections let through were loopback (this computer to itself) inside the page-rendering "
         "window, used internally by the page tester; none to another computer",
      set(loopback_connections) <= set(LOOPBACK) and len(loopback_connections) > 0,
      f"{len(loopback_connections)} loopback connection(s) inside the window")
after_renders = loopback_attempt()
check(I, "C2: after all page renders, loopback outside the window is blocked again",
      after_renders and not _loopback_window["open"] and loopback_blocked == ["127.0.0.1", "127.0.0.1"])
check(I, "The real project .env was never opened", not real_env_opened, f"{len(opened)} files opened in total")
check(I, "The temporary folder was deleted", not TMP_DIR.exists())
check(I, "No API key or live setting left in this run's environment",
      not any(os.environ.get(s) for s in ("ANTHROPIC_API_KEY", "OPSTRACE_LIVE_AI", "OPSTRACE_SIMULATED_AI")))

# Report (groups in order of first appearance)
order = []
for group, _, _, _ in results:
    if group not in order:
        order.append(group)
for group in order:
    print(f"\n{group}")
    for g, passed, name, detail in results:
        if g == group:
            print(f"  [{'PASS' if passed else 'FAIL'}] {name}" + (f"  ({detail})" if detail else ""))
passed = sum(p for _, p, _, _ in results)
print(f"\n{passed} of {len(results)} checks passed")
print("OVERALL: " + ("ALL CHECKS PASSED" if passed == len(results) else "SOME CHECKS FAILED"))
sys.exit(0 if passed == len(results) else 1)
