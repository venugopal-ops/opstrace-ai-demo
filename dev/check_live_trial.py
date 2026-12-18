"""
OpsTrace AI - live brief trial checks (developer tool, Step 12e Stage A; DESIGN.md 11.5, Amendment AI-8)

Checks dev/live_brief_trial.py entirely offline: every request goes to a FAKE Claude prepared here,
every network connection is blocked, and the trial reads only throwaway .env files in a temporary
folder outside the project (the real .env is never opened). No API call, no key, no cost.

  1. Isolation: network blocked; .env redirected; no file written; real .env and answer keys never opened.
  2. Gate and dry run: without --confirm nothing is sent; the approval-gate text comes before any request.
  3. Refusals: live switch on (each control), no key, unknown problems, typo guards.
  4. Ledger for one problem: sent with usage, sent without usage (maximum), refusal, cut-off, errors.
  5. Limits: budget, request maximum, input overrun.
  6. Total across problems: never more than --max-requests in total; 2 per problem; shared budget.
  7. Totals and reporting: sent, blocked, usage reported, usage missing, estimated cost.
  8. Security: no key or error text in the output; the app's switch and request limit untouched.

Run from the project folder:
    .\\.venv\\Scripts\\python.exe -B dev/check_live_trial.py
"""

import ast
import contextlib
import io
import os
import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "dev"))
warnings.filterwarnings("ignore")


# ---- isolation: the network guard and the record of opened files (before anything is imported) ----
class NetworkBlocked(RuntimeError):
    """Raised by the guard: these offline checks never connect to another computer."""


opened, writes, network_attempts = [], [], []
recording = {"on": False}
WRITE_FLAGS = os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_APPEND


def _watch(event, args):
    if event == "open" and args and args[0]:
        opened.append(str(args[0]))
        mode, flags = (args[1] if len(args) > 1 else None), (args[2] if len(args) > 2 else 0)
        writing = (isinstance(mode, str) and any(c in mode for c in "wax+")) or \
                  (mode is None and isinstance(flags, int) and flags & WRITE_FLAGS)
        if writing and recording["on"]:
            writes.append(str(args[0]))
    elif event in ("socket.connect", "socket.getaddrinfo"):
        network_attempts.append(event)
        raise NetworkBlocked(f"network blocked in offline checks ({event})")


sys.addaudithook(_watch)
# This check's own process only (never the terminal): no key, switch, simulated mode or Anthropic
# package settings inherited from the terminal reach the fake runs. Values are never read or shown.
for _setting in ("ANTHROPIC_API_KEY", "OPSTRACE_LIVE_AI", "OPSTRACE_SIMULATED_AI", "ANTHROPIC_LOG",
                 "ANTHROPIC_BASE_URL", "ANTHROPIC_CUSTOM_HEADERS"):
    os.environ.pop(_setting, None)

import ai_brief as ab  # noqa: E402

REAL_ENV = ROOT / ".env"
TMP = tempfile.TemporaryDirectory(prefix="opstrace-trial-check-")
TMP_DIR = Path(TMP.name)
ab.ROOT = TMP_DIR
ab.ENV_FILE = TMP_DIR / ".env"
REAL_REQUEST = ab.anthropic_request

import live_brief_trial as trial  # noqa: E402

results = []


def check(group, name, ok, detail=""):
    results.append((group, bool(ok), name, detail))


KEY_ENV = "ANTHROPIC_API_KEY=test-only-not-a-key\n"
SECRET = "test-only-SECRET-7f3a"
USAGE = {"input_tokens": 1712, "output_tokens": 2940}
BAD_USAGE = {"input_tokens": 1700, "output_tokens": 3000}


FOLDER = object()      # R3: a folder in place of .env - it exists but cannot be read as a file


def write_env(text):
    """The throwaway .env in the temporary folder: text, bytes, FOLDER, or None to remove it."""
    path = TMP_DIR / ".env"
    if path.is_dir():
        path.rmdir()
    if text is None:
        path.unlink(missing_ok=True)
    elif text is FOLDER:
        path.mkdir()
    elif isinstance(text, bytes):
        path.write_bytes(text)
    else:
        path.write_text(text, encoding="utf-8")


class TimedOut(Exception):
    """A made-up time-limit error."""


class LeakyError(Exception):
    status_code = 401


class Fake:
    """A fake Claude for the trial. Each call takes the next scripted behaviour (the last one repeats),
    counts the calls independently of the trial, and never connects anywhere."""

    def __init__(self, *script, out=None):
        self.script, self.calls, self.out, self.seen_at_first_call = list(script), 0, out, None

    def __call__(self, payload, api_key):
        self.calls += 1
        if self.calls == 1 and self.out is not None:
            self.seen_at_first_call = self.out.getvalue()
        step = self.script.pop(0) if len(self.script) > 1 else self.script[0]
        kind, usage = (step, USAGE) if isinstance(step, str) else step
        if kind == "good":
            return ab.simulated_request(payload, api_key) + (usage,)
        if kind == "good-no-usage":
            return ab.simulated_request(payload, api_key) + (None,)
        if kind == "bad":
            return "end_turn", "not json", usage
        if kind == "refusal":
            return "refusal", "", usage
        if kind == "cutoff":
            return "max_tokens", '{"steps": [', usage
        if kind == "timeout":
            raise TimedOut("made-up time limit")
        if kind == "error401":
            raise LeakyError(f"rejected key {SECRET}")
        raise ValueError(kind)


def run(args, script=None, env=KEY_ENV, use_default_request=False, terminal=None):
    """One trial run with a fake Claude: throwaway .env, output captured. terminal: settings placed in
    this process's environment for the run only (removed afterwards). Returns (code, ledger, text, fake)."""
    write_env(env)
    os.environ.update(terminal or {})
    out = io.StringIO()
    fake = Fake(*(script or ["good"]), out=out)
    recording["on"] = True
    try:
        with contextlib.redirect_stderr(io.StringIO()) as err:
            if use_default_request:
                ab.anthropic_request = fake
                code, ledger = trial.run_trial(args, out=out)
            else:
                code, ledger = trial.run_trial(args, request=fake, out=out)
    finally:
        recording["on"] = False
        ab.anthropic_request = REAL_REQUEST
        for setting in ("ANTHROPIC_API_KEY", "OPSTRACE_LIVE_AI", "ANTHROPIC_LOG", "ANTHROPIC_BASE_URL",
                        "ANTHROPIC_CUSTOM_HEADERS"):
            os.environ.pop(setting, None)              # read_api_key copied the test .env into memory
        write_env(None)
    return code, ledger, out.getvalue() + err.getvalue(), fake


def statuses(ledger):
    return [(e["problem"], e["attempt"], e["status"]) for e in ledger.entries]


CONFIRM = ["--problems", "2", "--confirm"]
limit_before = ab.live_requests_made()

# =============================================================================
# 1. ISOLATION
# =============================================================================
I = "1. ISOLATION"
try:
    import socket
    socket.getaddrinfo("api.anthropic.com", 443)
    guard_blocked = False
except NetworkBlocked:
    guard_blocked = True
check(I, "The network guard blocks a deliberate connection attempt", guard_blocked)
deliberate = len(network_attempts)
check(I, "ai_brief reads .env only from the temporary folder outside the project",
      ab.ENV_FILE == TMP_DIR / ".env" and ab.ROOT == TMP_DIR and ROOT not in TMP_DIR.parents, str(TMP_DIR))
packs = trial.load_packs()
p2_payload = ab.request_payload(packs[2][1])
EST2 = ab.input_token_estimate(p2_payload)
MAX2 = ab.max_attempt_cost(EST2)

# =============================================================================
# 2. GATE AND DRY RUN
# =============================================================================
G = "2. GATE AND DRY RUN"
code, ledger, text, fake = run(["--problems", "2"], env=None)
check(G, "No --confirm: dry run, nothing sent, exit code 0",
      code == 0 and fake.calls == 0 and ledger is None and "DRY RUN: nothing was sent" in text)
check(G, "Dry run shows the input estimate and the maximum cost per attempt",
      f"input estimate {EST2:,} tokens" in text and f"${MAX2:.4f}" in text, f"{EST2:,} tokens, ${MAX2:.4f}")
check(G, "Dry run works without a key and says so", "API key found: no" in text)
check(G, "Dry run shows the approval gate and the command for the owner to run",
      trial.GATE_TEXT in text and "--confirm" in text.split("DRY RUN")[1] and "ChatGPT" in text)
code, ledger, text, fake = run(CONFIRM)
check(G, "With --confirm the approval-gate text is printed before any request is sent",
      fake.calls == 1 and fake.seen_at_first_call is not None and fake.seen_at_first_call.count(trial.GATE_TEXT) == 2)
check(G, "The gate says --confirm is a technical safety catch, not an approval, and names ChatGPT",
      "--confirm is a technical safety catch" in trial.GATE_TEXT and "not an approval" in trial.GATE_TEXT
      and "ChatGPT" in trial.GATE_TEXT)
code, ledger, text, fake = run(CONFIRM, use_default_request=True)
check(G, "Without a test fake the trial sends through ai_brief.anthropic_request (the approved settings)",
      code == 0 and fake.calls == 1 and ledger.sent == 1)

# =============================================================================
# 3. REFUSALS (nothing sent)
# =============================================================================
F = "3. REFUSALS (nothing sent)"
ab.LIVE_REQUESTS_ENABLED = True
try:
    code, ledger, text, fake = run(CONFIRM)
finally:
    ab.LIVE_REQUESTS_ENABLED = False
check(F, "LIVE_REQUESTS_ENABLED True -> refused", code == 3 and fake.calls == 0 and "LIVE_REQUESTS_ENABLED is True" in text)
code, ledger, text, fake = run(CONFIRM, env=KEY_ENV + "OPSTRACE_LIVE_AI=1\n")
check(F, ".env with OPSTRACE_LIVE_AI=1 -> refused", code == 3 and fake.calls == 0 and ".env contains OPSTRACE_LIVE_AI=1" in text)
write_env(KEY_ENV + "OPSTRACE_LIVE_AI=1\nOPSTRACE_LIVE_AI=0\n")
app_would_be_off = not ab.live_enabled()
code, ledger, text, fake = run(CONFIRM, env=KEY_ENV + "OPSTRACE_LIVE_AI=1\nOPSTRACE_LIVE_AI=0\n")
check(F, ".env with =1 and a conflicting =0 -> still refused (although the app would be off)",
      app_would_be_off and code == 3 and fake.calls == 0)
code, ledger, text, fake = run(CONFIRM, env=KEY_ENV + "# OPSTRACE_LIVE_AI=1\n")
check(F, "A commented-out line does not count: the trial runs", code == 0 and fake.calls == 1)
code, ledger, text, fake = run(CONFIRM, env=None)
check(F, "No API key with --confirm -> refused", code == 4 and fake.calls == 0 and "no API key found" in text)
bad_problems = {v: run(["--problems", v, "--confirm"])[:2] + (None,) for v in ("0", "18", "x", "2,2", "")}
check(F, "Unknown or repeated problems (0, 18, x, 2,2, empty) -> refused",
      all(c == 2 and lg is None for c, lg, _ in bad_problems.values()))
code, ledger, text, fake = run(["--confirm"])
check(F, "Missing --problems -> refused", code == 2 and fake.calls == 0)
bad_costs = {v: run(CONFIRM + ["--max-cost", v])[0] for v in ("0", "-1", "1.01", "18", "nan")}
check(F, "Typo guard: --max-cost 0, -1, 1.01, 18, nan -> refused", set(bad_costs.values()) == {2}, str(bad_costs))
bad_requests = {
    "0 (one problem)": run(CONFIRM + ["--max-requests", "0"])[0],
    "-1 (one problem)": run(CONFIRM + ["--max-requests", "-1"])[0],
    "3 (one problem)": run(CONFIRM + ["--max-requests", "3"])[0],
    "5 (two problems)": run(["--problems", "2,5", "--confirm", "--max-requests", "5"])[0],
    "11 (six problems)": run(["--problems", "1,2,3,4,5,6", "--confirm", "--max-requests", "11"])[0],
}
check(F, "Typo guard: --max-requests 0, -1, 3 (one problem), 5 (two), 11 (six) -> refused",
      set(bad_requests.values()) == {2}, str(bad_requests))
code, ledger, text, fake = run(["--problems", "2", "--max-cost", "1.00", "--max-requests", "2"])
check(F, "Accepted: --max-cost 1.00 with --max-requests 2", code == 0 and "planned budget $1.00" in text)
check(F, "Defaults: 2 requests in total, $0.18 budget, $1.00 absolute maximum, 10 requests absolute maximum",
      trial.DEFAULT_MAX_REQUESTS == 2 and trial.DEFAULT_MAX_COST == 0.18 and trial.ABSOLUTE_MAX_COST == 1.00
      and trial.ABSOLUTE_MAX_REQUESTS == 10)

# =============================================================================
# 4. LEDGER FOR ONE PROBLEM
# =============================================================================
L = "4. LEDGER (one problem)"
code, ledger, text, fake = run(CONFIRM, ["good"])
e = ledger.entries[0]
check(L, "A pass: 1 sent, usage reported, usage-based estimate",
      statuses(ledger) == [(2, 1, "SENT")] and e["input_tokens"] == 1712 and e["basis"] == trial.USAGE_BASED
      and abs(e["cost"] - 0.032824) < 1e-12 and "Result: AI brief" in text, f"${e['cost']:.6f}")
code, ledger, text, fake = run(CONFIRM, [("bad", BAD_USAGE), "good"])
check(L, "A bad reply then a good one: 2 sent, both usage-based, AI brief",
      statuses(ledger) == [(2, 1, "SENT"), (2, 2, "SENT")] and all(x["basis"] == trial.USAGE_BASED for x in ledger.entries)
      and "Result: AI brief" in text)
code, ledger, text, fake = run(CONFIRM, [("refusal", {"input_tokens": 1700, "output_tokens": 500})])
check(L, "A refusal: sent and counted from its usage, retried once, then the template brief",
      ledger.sent == 2 and all(x["basis"] == trial.USAGE_BASED for x in ledger.entries)
      and "Claude declined the request" in text and "Result: template brief" in text)
code, ledger, text, fake = run(CONFIRM, [("cutoff", {"input_tokens": 1700, "output_tokens": 8000})])
check(L, "A cut-off reply: sent and counted from its usage (8,000 output tokens)",
      ledger.sent == 2 and all(abs(x["cost"] - ab.estimated_cost(1700, 8000)) < 1e-12 for x in ledger.entries)
      and "stop reason: max_tokens" in text)
code, ledger, text, fake = run(CONFIRM, ["timeout"])
timeout_text, timeout_ledger = text, ledger
check(L, "A timeout: sent, usage not reported, counted at the maximum estimate",
      ledger.entries[0]["status"] == "SENT" and ledger.entries[0]["basis"] == trial.MAXIMUM
      and abs(ledger.entries[0]["cost"] - MAX2) < 1e-12 and "usage: not reported" in text)
check(L, "After a timeout the retry is blocked by the $0.18 budget (two maxima would be about $0.19)",
      statuses(ledger) == [(2, 1, "SENT"), (2, 2, "BLOCKED")] and fake.calls == 1)
code, ledger, text, fake = run(CONFIRM + ["--max-cost", "0.20"], ["timeout"])
check(L, "Timeout twice with a $0.20 budget: both sent, both at the maximum estimate",
      ledger.sent == 2 and all(x["basis"] == trial.MAXIMUM for x in ledger.entries) and fake.calls == 2)
code, ledger, text, fake = run(CONFIRM, ["good-no-usage"])
check(L, "Answered but without a usage report: counted at the maximum estimate",
      ledger.entries[0]["basis"] == trial.MAXIMUM and "Result: AI brief" in text)
code, ledger, text, fake = run(CONFIRM, ["error401"])
check(L, "An error with a status code: sent, maximum estimate, only the error type and status shown",
      ledger.entries[0]["basis"] == trial.MAXIMUM and "LeakyError (status 401)" in text and SECRET not in text)

# =============================================================================
# 5. LIMITS
# =============================================================================
M = "5. LIMITS (budget, request maximum, input overrun)"
code, ledger, text, fake = run(CONFIRM + ["--max-cost", "0.10"], [("bad", BAD_USAGE), "good"])
retry_max = ab.max_attempt_cost(1700)
check(M, "--max-cost 0.10: attempt 1 sent; the retry (estimated from attempt 1's actual input) is BLOCKED at $0",
      statuses(ledger) == [(2, 1, "SENT"), (2, 2, "BLOCKED")] and ledger.entries[1]["cost"] == 0.0 and fake.calls == 1
      and f"estimate ${retry_max:.4f} would exceed" in text, ledger.entries[1]["reason"])
code, ledger, text, fake = run(CONFIRM + ["--max-cost", "0.05"], ["good"])
check(M, "--max-cost 0.05: the first attempt is BLOCKED, nothing sent",
      statuses(ledger) == [(2, 1, "BLOCKED")] and fake.calls == 0 and "not attempted" in text)
code, ledger, text, fake = run(CONFIRM + ["--max-requests", "1"], [("bad", BAD_USAGE), "good"])
check(M, "--max-requests 1: the retry is BLOCKED by the request maximum",
      statuses(ledger) == [(2, 1, "SENT"), (2, 2, "BLOCKED")] and fake.calls == 1
      and "request maximum reached (1 of 1 sent)" in text)
code, ledger, text, fake = run(CONFIRM, [("bad", {"input_tokens": EST2 + 500, "output_tokens": 400}), "good"])
check(M, "Input overrun: attempt 1 reports more input than estimated -> retry blocked, warning printed",
      statuses(ledger) == [(2, 1, "SENT"), (2, 2, "BLOCKED")] and fake.calls == 1
      and "WARNING: input tokens reported" in text)

# =============================================================================
# 6. TOTAL ACROSS PROBLEMS
# =============================================================================
T = "6. TOTAL ACROSS PROBLEMS (--max-requests is per run)"
TWO = ["--problems", "2,5", "--confirm"]
scenarios = {
    "#2 passes, #5 passes": (["good", "good"], [(2, 1, "SENT"), (5, 1, "SENT")]),
    "#2 passes, #5 fails": (["good", ("bad", BAD_USAGE), "good"], [(2, 1, "SENT"), (5, 1, "SENT"), (5, 2, "BLOCKED")]),
    "#2 needs its retry": ([("bad", BAD_USAGE), "good", "good"], [(2, 1, "SENT"), (2, 2, "SENT"), (5, 1, "BLOCKED")]),
    "#2 fails twice": ([("bad", BAD_USAGE)], [(2, 1, "SENT"), (2, 2, "SENT"), (5, 1, "BLOCKED")]),
}
outcome = {}
for name, (script, expected) in scenarios.items():
    code, ledger, text, fake = run(TWO, script)
    outcome[name] = (statuses(ledger) == expected and fake.calls == 2 and ledger.sent == 2, text)
for name, (ok_, _) in outcome.items():
    check(T, f"Two problems, default 2 in total - {name}: exactly 2 requests sent", ok_)
check(T, "A problem blocked before any request is shown as 'not attempted' with the template brief",
      "not attempted" in outcome["#2 needs its retry"][1])
code, ledger, text, fake = run(TWO + ["--max-requests", "4"], [("bad", {"input_tokens": 1700, "output_tokens": 500})])
check(T, "--max-requests 4 with two problems: each problem still at most 2 attempts (4 sent)",
      fake.calls == 4 and [s for s in statuses(ledger)] == [(2, 1, "SENT"), (2, 2, "SENT"), (5, 1, "SENT"), (5, 2, "SENT")])
code, ledger, text, fake = run(TWO + ["--max-cost", "0.12"], ["good", "good"])
check(T, "Shared budget $0.12: after #2 ($0.0328), #5's first attempt (about $0.09) is BLOCKED",
      statuses(ledger) == [(2, 1, "SENT"), (5, 1, "BLOCKED")] and fake.calls == 1)

# =============================================================================
# 7. TOTALS AND REPORTING
# =============================================================================
R = "7. TOTALS AND REPORTING"
check(R, "Timeout example: '1 sent, 1 blocked', usage reported 0 of 1, usage missing 1",
      "Requests: 1 sent, 1 blocked" in timeout_text and "Usage reported: 0 of 1 sent" in timeout_text
      and "Usage missing: 1" in timeout_text)
check(R, "Timeout example: cost line separates usage-based and maximum estimates and adds up",
      f"$0.0000 usage-based + ${MAX2:.4f} maximum estimates = ${MAX2:.4f} of the $0.18 budget" in timeout_text
      and abs(timeout_ledger.counted - MAX2) < 1e-12)
code, ledger, text, fake = run(CONFIRM + ["--max-cost", "0.20"], [("bad", BAD_USAGE), "timeout"])
usage_part, max_part = ab.estimated_cost(1700, 3000), ab.max_attempt_cost(1700)
check(R, "Mixed example: one usage-based and one maximum estimate, totals exact",
      ledger.sent == 2 and ledger.blocked == 0 and abs(ledger.counted - (usage_part + max_part)) < 1e-12
      and "Usage reported: 1 of 2 sent" in text and "Usage missing: 1" in text
      and f"${usage_part:.4f} usage-based + ${max_part:.4f} maximum estimates" in text)
check(R, "Every confirmed run says the figures are estimates and the Console's billing is the record",
      trial.ESTIMATE_NOTE in text and "BLOCKED" in timeout_text and "Anthropic usage: none (not sent)" in timeout_text)
check(R, "Blocked requests count $0 and are never counted as sent",
      all(x["cost"] == 0.0 for x in timeout_ledger.entries if x["status"] == "BLOCKED") and timeout_ledger.sent == 1)

# =============================================================================
# 8. SECURITY
# =============================================================================
S = "8. SECURITY"
code, ledger, text, fake = run(CONFIRM, ["error401"], env=f"ANTHROPIC_API_KEY={SECRET}\n")
check(S, "A key and an error message containing it appear nowhere in the output",
      SECRET not in text and "API key found: yes" in text and "ANTHROPIC_API_KEY=" not in text)
check(S, "Every confirmed run ends with the app's live switch still OFF",
      "App live switch: OFF (unchanged)" in text and ab.LIVE_REQUESTS_ENABLED is False)
check(S, "The app's own request limit was never used by the trial", ab.live_requests_made() == limit_before)
trial_src = (ROOT / "dev" / "live_brief_trial.py").read_text(encoding="utf-8")
trial_tree = ast.parse(trial_src)
calls = {(n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", ""))
         for n in ast.walk(trial_tree) if isinstance(n, ast.Call)}
environ_writes = [n for n in ast.walk(trial_tree)
                  if (isinstance(n, (ast.Assign, ast.AugAssign, ast.Delete))
                      and any(isinstance(t, ast.Subscript) and "environ" in ast.dump(t.value)
                              for t in (n.targets if hasattr(n, "targets") else [n.target])))
                  or (isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                      and n.func.attr in ("pop", "update", "setdefault", "clear", "popitem", "__setitem__")
                      and "environ" in ast.dump(n.func.value))]
check(S, "The trial never writes to the terminal environment or to project files: its code has no file-writing "
         "calls and no environment writes. (The key reader may load .env values into the trial's own process "
         "memory; that changes neither the terminal environment nor the .env file.)",
      not calls & {"open", "write", "write_text", "write_bytes", "dump", "putenv", "unsetenv"} and not environ_writes)
env_bytes = (KEY_ENV + "# a comment line\n").encode("utf-8")
write_env(env_bytes)
before = (TMP_DIR / ".env").read_bytes()
recording["on"] = True
try:
    with contextlib.redirect_stderr(io.StringIO()):
        trial.run_trial(CONFIRM, request=Fake("good"), out=io.StringIO())
finally:
    recording["on"] = False
after = (TMP_DIR / ".env").read_bytes()
loaded_into_memory = os.environ.get("ANTHROPIC_API_KEY") == "test-only-not-a-key"
os.environ.pop("ANTHROPIC_API_KEY", None)
write_env(None)
check(S, "After a run the .env file is byte-for-byte unchanged; its values were only loaded into this process",
      before == after == env_bytes and loaded_into_memory)
check(S, "No file was written during any trial run (outside the temporary test folder)",
      not [w for w in writes if not os.path.normcase(os.path.abspath(w)).startswith(os.path.normcase(str(TMP_DIR)))],
      f"{len(writes)} write(s), all in the temporary folder" if writes else "none")

# =============================================================================
# 9. HARDENING (review corrections R1-R4)
# =============================================================================
H = "9. HARDENING (R1 terminal key, R2 problem list, R3 .env robustness, R4 SDK logging)"
# R1 - a key in the terminal is refused; a key from .env is reported as such
code, ledger, text, fake = run(CONFIRM, terminal={"ANTHROPIC_API_KEY": SECRET})
check(H, "R1: a terminal ANTHROPIC_API_KEY -> refused before the key is read; nothing sent; key not shown",
      code == 5 and fake.calls == 0 and ledger is None and "set in this terminal" in text
      and "project's .env" in text and SECRET not in text and "API key found" not in text)
code, ledger, text, fake = run(["--problems", "2"], terminal={"ANTHROPIC_API_KEY": SECRET})
check(H, "R1: the terminal key also stops a dry run", code == 5 and fake.calls == 0 and SECRET not in text)
code, ledger, text, fake = run(CONFIRM, env=f"ANTHROPIC_API_KEY={SECRET}\n")
check(H, "R1: a key found through .env is reported only as 'API key found: yes (from .env)'",
      code == 0 and "API key found: yes (from .env)" in text and SECRET not in text and fake.calls == 1)
# R2 - every selected problem must exist; a partly valid selection never proceeds
real_load = trial.load_packs
trial.load_packs = lambda: {n: v for n, v in packs.items() if n != 5}       # the list without #5
try:
    code, ledger, text, fake = run(["--problems", "2,5", "--confirm"], ["good"])
finally:
    trial.load_packs = real_load
check(H, "R2: #2 valid but #5 missing from the loaded list -> the whole run refused, no request sent",
      code == 2 and fake.calls == 0 and ledger is None and "#5 not in the current problem list" in text
      and "Problem #2" not in text)
code, ledger, text, fake = run(["--problems", "2,99", "--confirm"], ["good"])
check(H, "R2: #2 valid, #99 does not exist -> refused, no request sent", code == 2 and fake.calls == 0
      and "#99 not in the current problem list" in text)
code, ledger, text, fake = run(["--problems", "0", "--confirm"], ["good"])
check(H, "R2: #0 does not exist -> refused, no request sent", code == 2 and fake.calls == 0)
# R3 - an unreadable .env and a BOM-prefixed .env can never switch live on or cause a request
write_env(FOLDER)
app_folder = ab.live_enabled()
write_env(None)
code, ledger, text, fake = run(CONFIRM, env=FOLDER)
check(H, "R3: unreadable .env (a folder in its place): app switch stays off; the trial refuses, nothing sent",
      app_folder is False and code == 3 and fake.calls == 0 and ".env exists but could not be read" in text)
BOM_SWITCH = b"\xef\xbb\xbfOPSTRACE_LIVE_AI=1\nANTHROPIC_API_KEY=test-only-not-a-key\n"
write_env(BOM_SWITCH)
app_bom = ab.live_enabled()
write_env(None)
code, ledger, text, fake = run(CONFIRM, env=BOM_SWITCH)
check(H, "R3: BOM-prefixed .env with the switch line: app switch reads off (safe); the trial still refuses",
      app_bom is False and code == 3 and fake.calls == 0 and "contains the line OPSTRACE_LIVE_AI=1" in text)
code, ledger, text, fake = run(["--problems", "2"], env=b"\xef\xbb\xbfANTHROPIC_API_KEY=test-only-not-a-key\n")
check(H, "R3: BOM-prefixed .env with only the key: the key is still found from .env; a dry run sends nothing",
      code == 0 and fake.calls == 0 and "API key found: yes (from .env)" in text and "DRY RUN" in text)
# R4 - Anthropic SDK logging switched on -> refused before any request
log_codes = {}
for value in ("debug", "info"):
    code, ledger, text, fake = run(CONFIRM, ["good"], terminal={"ANTHROPIC_LOG": value})
    log_codes[value] = (code, fake.calls, "ANTHROPIC_LOG" in text and f"={value}" not in text)
check(H, "R4: ANTHROPIC_LOG=debug (or info) -> refused, nothing sent, the setting's value not printed",
      all(c == 6 and calls == 0 and shown_ok for c, calls, shown_ok in log_codes.values()), str(log_codes))
code, ledger, text, fake = run(CONFIRM, ["good"], terminal={"ANTHROPIC_LOG": ""})
check(H, "R4: an empty ANTHROPIC_LOG is not logging -> the trial runs normally", code == 0 and fake.calls == 1)
run_src = ast.get_source_segment(trial_src, next(n for n in trial_tree.body
                                                 if isinstance(n, ast.FunctionDef) and n.name == "run_trial"))
order_marks = ["check_live_switch()", "check_environment()", "ab.read_api_key()", "check_settings_from_env_file()",
               "check_problems_exist(numbers, packs)", "ledger = Ledger("]
check(H, "Order inside run_trial: live switch, terminal settings, key read, .env settings, problem list - all "
         "before the first request can be made",
      all(m in run_src for m in order_marks) and [run_src.index(m) for m in order_marks]
      == sorted(run_src.index(m) for m in order_marks))


# =============================================================================
# 10. API DESTINATION, HEADERS AND SWITCH MESSAGES (review corrections R7-R8)
# =============================================================================
D = "10. DESTINATION, HEADERS AND SWITCH MESSAGES (R7, R8)"
PRIVATE = "made-up-private-value-5c1e"
for setting in ("ANTHROPIC_BASE_URL", "ANTHROPIC_CUSTOM_HEADERS", "ANTHROPIC_LOG"):
    code, ledger, text, fake = run(CONFIRM, ["good"], terminal={setting: PRIVATE})
    check(D, f"R7: {setting} set in the terminal -> refused before the key is read; nothing sent; value not shown",
          code == 6 and fake.calls == 0 and ledger is None and f"{setting} set in this terminal" in text
          and PRIVATE not in text and "API key found" not in text)
    code, ledger, text, fake = run(CONFIRM, ["good"], env=KEY_ENV + f"{setting}={PRIVATE}\n")
    check(D, f"R7: {setting} set in .env -> refused right after .env is read; nothing sent; value not shown",
          code == 7 and fake.calls == 0 and ledger is None and f"the project's .env sets {setting}" in text
          and PRIVATE not in text)
code, ledger, text, fake = run(["--problems", "2"], env=KEY_ENV + f"ANTHROPIC_BASE_URL={PRIVATE}\n")
check(D, "R7: a dry run is refused too when .env sets ANTHROPIC_BASE_URL", code == 7 and fake.calls == 0
      and PRIVATE not in text)
code, ledger, text, fake = run(CONFIRM, ["good"], terminal={"ANTHROPIC_BASE_URL": "",
                                                            "ANTHROPIC_CUSTOM_HEADERS": "  "})
check(D, "R7: empty or blank settings are not 'set' -> the trial runs normally", code == 0 and fake.calls == 1)
code, ledger, text, fake = run(CONFIRM, ["good"],
                               terminal={"ANTHROPIC_BASE_URL": PRIVATE, "ANTHROPIC_CUSTOM_HEADERS": PRIVATE})
check(D, "R7: several settings at once are all named, values never shown",
      code == 6 and fake.calls == 0 and "ANTHROPIC_BASE_URL, ANTHROPIC_CUSTOM_HEADERS" in text and PRIVATE not in text)
# R8 - accurate messages for each switch situation
messages = {}
for name, env in {"genuinely on": KEY_ENV + "OPSTRACE_LIVE_AI=1\n",
                  "BOM hides the line": b"\xef\xbb\xbfOPSTRACE_LIVE_AI=1\nANTHROPIC_API_KEY=test-only-not-a-key\n",
                  "conflicting line": KEY_ENV + "OPSTRACE_LIVE_AI=1\nOPSTRACE_LIVE_AI=0\n",
                  "unreadable": FOLDER}.items():
    write_env(env)
    app_on = ab.live_enabled()
    write_env(None)
    code, ledger, text, fake = run(CONFIRM, ["good"], env=env)
    messages[name] = (app_on, code, fake.calls, text)
on = messages["genuinely on"]
check(D, "R8: switch genuinely on -> 'the app's live AI switch is ON', nothing sent",
      on[0] is True and on[1] == 3 and on[2] == 0 and "the app's live AI switch is ON" in on[3])
for name in ("BOM hides the line", "conflicting line"):
    m = messages[name]
    check(D, f"R8: {name} -> the app reads OFF; the trial refuses and says the app reads OFF but the line is "
             f"present; nothing sent",
          m[0] is False and m[1] == 3 and m[2] == 0 and "contains the line OPSTRACE_LIVE_AI=1" in m[3]
          and "currently reads its switch as OFF" in m[3] and "switch is ON" not in m[3])
m = messages["unreadable"]
check(D, "R8: unreadable .env -> its own message (cannot confirm the switch is off), not 'switch is ON'",
      m[0] is False and m[1] == 3 and m[2] == 0 and "could not be read" in m[3] and "switch is ON" not in m[3])
ab.LIVE_REQUESTS_ENABLED = True
try:
    code, ledger, text, fake = run(CONFIRM, ["good"])
finally:
    ab.LIVE_REQUESTS_ENABLED = False
check(D, "R8: LIVE_REQUESTS_ENABLED True -> 'switch is ON' naming the code setting",
      code == 3 and fake.calls == 0 and "switch is ON (LIVE_REQUESTS_ENABLED is True" in text)


# ---- end of run: isolation held throughout ----------------------------------------------------
write_env(None)
TMP.cleanup()
real_env = os.path.normcase(str(REAL_ENV))
check(I, "No other network connection was attempted during the whole run",
      len(network_attempts) == deliberate, f"{len(network_attempts)} blocked in total, all deliberate")
check(I, "The real project .env was never opened",
      not [x for x in opened if os.path.normcase(os.path.abspath(x)) == real_env], f"{len(opened)} files opened in total")
check(I, "No answer-key file was opened", not [x for x in opened if "answer_key" in x.lower()])
check(I, "The temporary folder was deleted", not TMP_DIR.exists())
git = r"C:\Program Files\Git\cmd\git.exe"
changed = subprocess.run([git, "status", "--porcelain", "--", "data"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
check(I, "No data file changed", changed == "", changed)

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
