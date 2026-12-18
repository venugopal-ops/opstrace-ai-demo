"""
OpsTrace AI - live AI brief trial (developer tool, Step 12e Stage A; DESIGN.md 11.5, Amendment AI-8)

Runs a controlled live trial of the AI-written brief for named problems (the "#N" numbers on
Business Opportunities), separately from the Streamlit app. It uses the same evidence packs and the
same ai_brief.generate() as the app, so the request, validation, retry and template fallback are
identical. It never switches the app's live AI on, never writes any file and never shows the API key.

MANUAL APPROVAL GATE: a live trial is run only after the owner has explicitly approved that specific
trial in ChatGPT and confirmed the Anthropic Console spending limit. The script cannot check that
approval. The --confirm flag is only a technical safety catch: it is never an approval.

Limits for the whole run:
  --max-requests  API requests sent in total, retries included, across all selected problems
                  (default 2; at most 2 per selected problem and never more than 10)
  --max-cost      planned estimated-cost budget for the whole run (default $0.18; at most $1.00)
Each problem has at most 2 attempts (the first request and one retry; ai_brief.MAX_ATTEMPTS).

The trial refuses (nothing sent) when: the app's live switch is on (LIVE_REQUESTS_ENABLED or
ai_brief.live_enabled()); .env holds a line exactly OPSTRACE_LIVE_AI=1 even where the app reads it as
off (a byte-order mark or a conflicting line); .env exists but cannot be read; an ANTHROPIC_API_KEY
is set in the terminal (only the key in the project's .env may be used); ANTHROPIC_LOG,
ANTHROPIC_BASE_URL or ANTHROPIC_CUSTOM_HEADERS is set in the terminal or in .env (logging, another
server address, extra headers); any selected problem is not in the current problem list; a limit is
out of range; or, with --confirm, no key is found in .env. Setting values are never shown.

Before every request the trial estimates that request's maximum cost (AI-8 point 6): input = the
request text in bytes + 2,000 tokens for the first attempt of a problem, or that problem's actual
attempt-1 input for its retry; output = the full 8,000 tokens. The request is sent only if the
requests already sent are below --max-requests and the estimated cost already counted plus this
maximum stays within --max-cost; otherwise it is BLOCKED (not sent, $0). A sent request counts at
the usage-based estimate when Anthropic reports usage, otherwise at its maximum estimate. These are
ESTIMATES ONLY: the Anthropic Console's billing is the record.

Dry run (no request is sent; safe):
    .\\.venv\\Scripts\\python.exe -B dev/live_brief_trial.py --problems 2
Live trial (run by the owner only, after the ChatGPT approval for this specific trial):
    .\\.venv\\Scripts\\python.exe -B dev/live_brief_trial.py --problems 2 --max-requests 2 --max-cost 0.18 --confirm
"""

import argparse
import contextlib
import io
import math
import os
import sys
import time
import warnings
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
warnings.filterwarnings("ignore")
try:                                                    # hide Streamlit's "no runtime" notices outside the app
    import streamlit.logger
    streamlit.logger.set_log_level("error")
except Exception:                                       # noqa: BLE001 - cosmetic only
    pass

import ai_brief as ab  # noqa: E402
from views import ai_investigation_content as template  # noqa: E402

DEFAULT_MAX_REQUESTS = 2
ABSOLUTE_MAX_REQUESTS = 10
DEFAULT_MAX_COST = 0.18
ABSOLUTE_MAX_COST = 1.00
LIVE_LINE = ab.LIVE_SETTING + "=1"

GATE_TEXT = ("MANUAL APPROVAL GATE: run this only after the owner has explicitly approved this specific trial in "
             "ChatGPT and confirmed the Anthropic Console spending limit. --confirm is a technical safety catch, "
             "not an approval.")
ESTIMATE_NOTE = "ESTIMATES ONLY - the Anthropic Console's billing is the record."
SENT, BLOCKED = "SENT", "BLOCKED"
USAGE_BASED = "usage-based estimate"
MAXIMUM = "maximum estimate (usage not reported)"
NOT_SENT = "not sent"


class Refused(Exception):
    """The trial refuses to run; the message says why. Nothing has been sent."""

    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


class TrialBlocked(Exception):
    """Raised instead of sending a request that the trial's limits do not allow."""


# =============================================================================
# 1. CHECKS BEFORE ANYTHING IS SENT
# =============================================================================

def parse_args(argv):
    parser = argparse.ArgumentParser(prog="live_brief_trial.py",
                                     description="Controlled live trial of the AI-written brief (see the file header).")
    parser.add_argument("--problems", required=True, help="problem numbers as on Business Opportunities, e.g. 2 or 2,5")
    parser.add_argument("--max-requests", type=int, default=DEFAULT_MAX_REQUESTS,
                        help="API requests sent in total for the whole run, retries included (default 2)")
    parser.add_argument("--max-cost", type=float, default=DEFAULT_MAX_COST,
                        help="planned estimated-cost budget in dollars for the whole run (default 0.18; at most 1.00)")
    parser.add_argument("--confirm", action="store_true",
                        help="technical safety catch for a live trial; NOT an approval (see the file header)")
    with contextlib.redirect_stderr(io.StringIO()) as errors:
        try:
            args = parser.parse_args(argv)
        except SystemExit:
            raise Refused("invalid command: " + " ".join(errors.getvalue().split()), 2) from None
    return args


def problem_numbers(text):
    """The listed problem numbers (format only; whether each exists is checked against the loaded
    problem list by check_problems_exist, before any request is possible)."""
    parts = [p.strip() for p in text.split(",")]
    if not parts or any(not p.isdigit() for p in parts):
        raise Refused(f"--problems must be problem numbers as on Business Opportunities, for example 2 or 2,5 "
                      f"(got '{text}')", 2)
    numbers = [int(p) for p in parts]
    if len(set(numbers)) != len(numbers):
        raise Refused(f"--problems lists a problem more than once (got '{text}')", 2)
    return numbers


def check_problems_exist(numbers, packs):
    """R2: every selected problem must exist in the loaded list, or the whole run is refused
    (a partly valid selection never proceeds)."""
    missing = [n for n in numbers if n not in packs]
    if missing:
        available = f"1 to {max(packs)}" if packs else "none"
        raise Refused(f"problem(s) {', '.join('#' + str(n) for n in missing)} not in the current problem list "
                      f"(available: {available}); the whole run is refused", 2)


# Anthropic package settings that change logging, the server address or the request headers (R4, R7).
GUARDED_SETTINGS = {
    "ANTHROPIC_LOG": "Anthropic SDK logging (request details could be printed)",
    "ANTHROPIC_BASE_URL": "a different API server address (the key and the request would be sent there)",
    "ANTHROPIC_CUSTOM_HEADERS": "extra request headers added to every request",
}


def check_environment():
    """R1, R4 and R7 - in the terminal, before the key is read and before any request is possible.
    Only setting names are shown, never their values."""
    if "ANTHROPIC_API_KEY" in os.environ:
        raise Refused("an ANTHROPIC_API_KEY is set in this terminal. Remove it (for example: Remove-Item "
                      "Env:ANTHROPIC_API_KEY) so that only the key in the project's .env is used", 5)
    found = [name for name in GUARDED_SETTINGS if os.environ.get(name, "").strip()]
    if found:
        raise Refused(f"{', '.join(found)} set in this terminal: "
                      + "; ".join(GUARDED_SETTINGS[n] for n in found)
                      + ". Remove " + ("it" if len(found) == 1 else "them") + " (for example: "
                      + ", ".join(f"Remove-Item Env:{n}" for n in found) + ") before running the trial", 6)


def check_settings_from_env_file():
    """R7, right after .env has been read (the key reader copies every .env line into this trial's own
    memory, never into the terminal or the file). The terminal was already checked, so anything found
    here came from the project's .env. Runs before any request is possible; values are never shown."""
    found = [name for name in GUARDED_SETTINGS if os.environ.get(name, "").strip()]
    if found:
        raise Refused(f"the project's .env sets {', '.join(found)}: "
                      + "; ".join(GUARDED_SETTINGS[n] for n in found)
                      + ". Remove " + ("that line" if len(found) == 1 else "those lines")
                      + " from .env before running the trial", 7)


def check_limits(max_requests, max_cost, problem_count):
    """Typo guards: requests 1 .. min(2 x problems, 10); budget above $0 and at most $1.00."""
    allowed = min(ab.MAX_ATTEMPTS * problem_count, ABSOLUTE_MAX_REQUESTS)
    if not 1 <= max_requests <= allowed:
        raise Refused(f"--max-requests must be from 1 to {allowed} for {problem_count} problem(s) "
                      f"(at most {ab.MAX_ATTEMPTS} per problem and never more than {ABSOLUTE_MAX_REQUESTS}); "
                      f"got {max_requests}", 2)
    if math.isnan(max_cost) or not 0 < max_cost <= ABSOLUTE_MAX_COST:
        raise Refused(f"--max-cost must be above $0 and at most ${ABSOLUTE_MAX_COST:.2f}; got {max_cost}", 2)


def switch_findings():
    """What the trial sees about the app's live switch:
      app_on       - the app itself would send live requests (LIVE_REQUESTS_ENABLED, or live_enabled());
      line_present - .env holds a line exactly OPSTRACE_LIVE_AI=1 (also behind a byte-order mark),
                     even when the app reads its switch as off (a BOM, or a conflicting line);
      unreadable   - .env exists but cannot be read."""
    found = {"app_on": False, "app_reasons": [], "line_present": False, "unreadable": False}
    if ab.LIVE_REQUESTS_ENABLED is True:
        found["app_reasons"].append("LIVE_REQUESTS_ENABLED is True in ai_brief.py")
    try:
        text = ab.ENV_FILE.read_text(encoding="utf-8")
    except FileNotFoundError:
        text = ""
    except (OSError, UnicodeDecodeError):
        text = ""
        found["unreadable"] = True
    found["line_present"] = any(line.replace("﻿", "").strip() == LIVE_LINE for line in text.splitlines())
    if ab.live_enabled() and not found["app_reasons"]:
        found["app_reasons"].append(f".env contains {LIVE_LINE}, which the app reads as ON")
    found["app_on"] = bool(found["app_reasons"])
    return found


def check_live_switch():
    """R8: refuses with an accurate message for each situation. The trial never runs while the app
    could send live requests, and it also refuses whenever the exact switch line is present."""
    f = switch_findings()
    if f["app_on"]:
        raise Refused("the app's live AI switch is ON (" + "; ".join(f["app_reasons"]) + "). Switch it off "
                      "first: the trial never runs while the app could send live requests", 3)
    if f["line_present"]:
        raise Refused(f"the project's .env contains the line {LIVE_LINE}. The app itself currently reads its "
                      "switch as OFF (a byte-order mark or a conflicting OPSTRACE_LIVE_AI line), but the trial "
                      "refuses whenever this line is present. Remove the line from .env", 3)
    if f["unreadable"]:
        raise Refused(".env exists but could not be read, so the live switch cannot be confirmed as off. "
                      "Fix or remove the file first", 3)


def switch_status_line():
    """The end-of-run line: OFF, or what changed."""
    f = switch_findings()
    if not (f["app_on"] or f["line_present"] or f["unreadable"]):
        return "App live switch: OFF (unchanged)"
    return "App live switch: CHECK - " + ("ON" if f["app_on"] else f"{LIVE_LINE} line present or .env unreadable")


def load_packs():
    """{problem number: (title, evidence pack)} - the same inputs as the AI Investigation page."""
    import findings as fx
    import investigation as inv
    from views import opportunities_content as opp
    try:
        import streamlit.logger
        streamlit.logger.set_log_level("error")       # hide "no runtime" notices outside Streamlit
    except Exception:                                   # noqa: BLE001 - cosmetic only
        pass
    f = opp.findings(fx.get_results())
    problems = f["problems"]
    numbers = opp.rank_numbers(problems)
    titles = {fx.problem_key(p): opp.finding_title(p) for p in problems}
    estimates, overlaps = fx.get_estimates(), fx.get_overlaps()
    return {numbers[fx.problem_key(p)]: (titles[fx.problem_key(p)],
                                         inv.evidence_pack(p, problems, estimates, overlaps, numbers, titles))
            for p in problems}


# =============================================================================
# 2. THE LEDGER: EVERY REQUEST SENT OR BLOCKED (memory only)
# =============================================================================

class Ledger:
    """One entry per request the trial sent or blocked, for the whole run, kept in memory only."""

    def __init__(self, max_requests, max_cost):
        self.max_requests, self.max_cost = max_requests, max_cost
        self.entries, self.stopped = [], None

    @property
    def sent(self):
        return sum(e["status"] == SENT for e in self.entries)

    @property
    def blocked(self):
        return sum(e["status"] == BLOCKED for e in self.entries)

    @property
    def counted(self):
        return sum(e["cost"] for e in self.entries)

    def block_reason(self, maximum):
        """Why the next request may not be sent (None when it may)."""
        if self.stopped:
            return self.stopped
        if self.sent >= self.max_requests:
            return f"request maximum reached ({self.sent} of {self.max_requests} sent)"
        remaining = self.max_cost - self.counted
        if maximum > remaining + 1e-12:
            return f"estimate ${maximum:.4f} would exceed the remaining budget ${max(remaining, 0):.4f}"
        return None

    def record(self, **entry):
        self.entries.append(entry)
        return entry


def trial_request(ledger, problem, real_request):
    """The request function the trial hands to ai_brief.generate() for one problem: it checks the
    limits before every attempt, sends through real_request, times it and records usage."""
    state = {"attempt": 0, "first_input": None, "blocked": False}

    def request(payload, api_key):
        state["attempt"] += 1
        number = state["attempt"]
        if state["blocked"]:                            # already blocked for this problem: still nothing sent
            raise TrialBlocked("blocked")
        estimate = ab.input_token_estimate(payload)
        input_basis = state["first_input"] if (number > 1 and state["first_input"] is not None) else estimate
        maximum = ab.max_attempt_cost(input_basis)
        reason = ledger.block_reason(maximum)
        if reason:
            state["blocked"] = True
            ledger.record(problem=problem, attempt=number, status=BLOCKED, reason=reason, result="not sent",
                          seconds=0.0, input_tokens=None, output_tokens=None, cost=0.0, basis=NOT_SENT, error=None)
            raise TrialBlocked(reason)
        started = time.monotonic()
        try:
            answer = real_request(payload, api_key)
        except Exception as error:                      # sent, but no reply: counted at the maximum (AI-8)
            status = getattr(error, "status_code", None)
            ledger.record(problem=problem, attempt=number, status=SENT, reason=None, result=None,
                          seconds=round(time.monotonic() - started, 2), input_tokens=None, output_tokens=None,
                          cost=maximum, basis=MAXIMUM,
                          error=type(error).__name__ + (f" (status {status})" if isinstance(status, int) else ""))
            raise
        seconds = round(time.monotonic() - started, 2)
        usage = answer[2] if len(answer) > 2 else None
        if usage:
            ledger.record(problem=problem, attempt=number, status=SENT, reason=None, result=None, seconds=seconds,
                          input_tokens=usage["input_tokens"], output_tokens=usage["output_tokens"],
                          cost=ab.estimated_cost(usage["input_tokens"], usage["output_tokens"]), basis=USAGE_BASED,
                          error=None)
            if number == 1:
                state["first_input"] = usage["input_tokens"]
                if usage["input_tokens"] > estimate:
                    ledger.stopped = (f"input tokens reported ({usage['input_tokens']:,}) exceeded the estimate "
                                      f"({estimate:,}); remaining requests stopped")
        else:
            ledger.record(problem=problem, attempt=number, status=SENT, reason=None, result=None, seconds=seconds,
                          input_tokens=None, output_tokens=None, cost=maximum, basis=MAXIMUM, error=None)
        return answer

    return request


# =============================================================================
# 3. THE RUN
# =============================================================================

def run_trial(argv=None, request=None, out=None):
    """Runs the trial; returns (exit code, ledger or None). request: only for offline tests (a fake);
    normally ai_brief.anthropic_request. out: where the report is printed (normally the screen)."""
    out = out or sys.stdout

    def say(text=""):
        print(text, file=out)

    say("OpsTrace AI live brief trial  -  " + ESTIMATE_NOTE)
    say(GATE_TEXT)
    try:
        args = parse_args(argv)
        numbers = problem_numbers(args.problems)
        check_limits(args.max_requests, args.max_cost, len(numbers))
        check_live_switch()                             # R8 accurate messages
        check_environment()                             # R1 terminal key; R4 and R7 terminal settings
        api_key = ab.read_api_key()                     # the terminal had no key, so this can only be .env
        check_settings_from_env_file()                  # R7 settings that came from .env
        say("App live switch: OFF          API key found: " + ("yes (from .env)" if api_key else "no"))
        if args.confirm and not api_key:
            raise Refused("no API key found (ANTHROPIC_API_KEY in .env)", 4)
        packs = load_packs()
        check_problems_exist(numbers, packs)            # R2, before any request is possible
    except Refused as refusal:
        say(f"REFUSED: {refusal}")
        say("Nothing was sent.")
        return refusal.code, None

    say(f"Problems: {', '.join('#' + str(n) for n in numbers)}     Limits for the whole run: at most "
        f"{args.max_requests} request(s) in total (at most {ab.MAX_ATTEMPTS} per problem), "
        f"planned budget ${args.max_cost:.2f}")

    if not args.confirm:
        for n in numbers:
            title, pack = packs[n]
            payload = ab.request_payload(pack)
            estimate = ab.input_token_estimate(payload)
            say(f"#{n}  {title}")
            say(f"    {len(ab.references(pack))} evidence references; input estimate {estimate:,} tokens "
                f"(request bytes + {ab.INPUT_ALLOWANCE_TOKENS:,}); maximum per attempt "
                f"${ab.max_attempt_cost(estimate):.4f} (8,000 output tokens, thinking included)")
        say("DRY RUN: nothing was sent (no --confirm).")
        say("A live trial is run by the owner only, after approving this specific trial in ChatGPT:")
        say(f"    .\\.venv\\Scripts\\python.exe -B dev/live_brief_trial.py --problems {args.problems} "
            f"--max-requests {args.max_requests} --max-cost {args.max_cost:.2f} --confirm")
        return 0, None

    say(GATE_TEXT)
    ledger = Ledger(args.max_requests, args.max_cost)
    real_request = request or ab.anthropic_request
    for n in numbers:
        title, pack = packs[n]
        say("")
        say(f"Problem #{n}  {title}")
        result = ab.generate(pack, request=trial_request(ledger, n, real_request), api_key=api_key)
        mine = [e for e in ledger.entries if e["problem"] == n]
        for e in mine:
            if e["status"] == SENT:
                log = result["attempt_log"]
                logged = log[e["attempt"] - 1]["result"] if e["attempt"] <= len(log) else ""
                if e["error"]:
                    e["result"] = f"failed: the request failed ({e['error']})"
                elif logged == "passed":
                    e["result"] = "passed"
                else:
                    e["result"] = f"failed: {logged}"
                usage = (f"input {e['input_tokens']:,} / output {e['output_tokens']:,}" if e["input_tokens"] is not None
                         else "not reported")
                say(f"  Attempt {e['attempt']}  SENT     {e['result']}   {e['seconds']:.1f} s")
                say(f"             Anthropic usage: {usage}   cost: ${e['cost']:.4f} {e['basis']}")
            else:
                say(f"  Attempt {e['attempt']}  BLOCKED  not sent: {e['reason']}")
                say("             Anthropic usage: none (not sent)   cost: $0.0000")
        if not mine:
            say("  (no request)")
        if result["source"] == "ai":
            say("  Result: AI brief")
            say("  Claude's own sentences:")
            for sentence in result["claude_wording"]:
                say(f"    - {sentence}")
        else:
            blocked = [e for e in mine if e["status"] == BLOCKED]
            if mine and len(blocked) == len(mine):
                say("  Result: template brief (not attempted: blocked before any request was sent)")
            elif blocked:
                say(f"  Result: template brief (retry not sent: {blocked[0]['reason']})")
            else:
                say(f"  Result: template brief - {result['reason']}")
        say("  Brief:")
        for line in template.brief_text(result["steps"]).splitlines():
            say("    " + line)

    reported = [e for e in ledger.entries if e["status"] == SENT and e["basis"] == USAGE_BASED]
    missing = [e for e in ledger.entries if e["status"] == SENT and e["basis"] == MAXIMUM]
    say("")
    say("-" * 96)
    say(f"Requests: {ledger.sent} sent, {ledger.blocked} blocked     Usage reported: {len(reported)} of "
        f"{ledger.sent} sent     Usage missing: {len(missing)}")
    say(f"Estimated cost: ${sum(e['cost'] for e in reported):.4f} usage-based + "
        f"${sum(e['cost'] for e in missing):.4f} maximum estimates = ${ledger.counted:.4f} "
        f"of the ${args.max_cost:.2f} budget")
    if ledger.stopped and ledger.stopped.startswith("input tokens"):
        say(f"WARNING: {ledger.stopped}. The 2,000-token allowance was too small; review before any further trial.")
    say(ESTIMATE_NOTE)
    say(switch_status_line())
    return 0, ledger


def main():
    code, _ = run_trial(sys.argv[1:])
    sys.exit(code)


if __name__ == "__main__":
    main()
