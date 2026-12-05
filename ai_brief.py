"""
OpsTrace AI - AI-written investigation brief (Step 12c)

Claude writes the wording of the six-step brief; Python keeps every fact and number. Rules are
frozen in docs/DESIGN.md section 11.5 (written before the first run). If anything fails, the
Step 11 template brief (views/ai_investigation_content.brief) is returned with the reason.

How it works:
  1. references(pack): every evidence item gets a reference (P1, E1-E4, C.., T.., H.., R.., X1, O1,
     S1-S3) and keeps its exact Step 11 text, taken from the template brief itself.
  2. request_payload(pack): the minimum data Claude receives - labels, the references and the
     placeholder names allowed in each step. Never raw data, actions, files, answer keys or the key.
  3. One request to Claude Sonnet 5.5 for a fixed JSON structure; one retry if the request or the
     checks fail; then the template brief.
  4. validate(): structure, tags, coverage, reference groups and Claude's own wording (no digits,
     no quantity words, no cause words, only allowed placeholders).
  5. assemble() + final_checks(): Python inserts the exact fixed texts and figures, then checks
     every insertion character for character, the number origin, and the Step 11 number and
     cause-word safeguards.

Step 12e (DESIGN.md 11.5, Amendment AI-8) adds the live-request controls:
  - live_enabled(): live requests from the app only when the private .env holds exactly the line
    OPSTRACE_LIVE_AI=1 (terminal settings are ignored; .env is read again at every press);
  - at most LIVE_REQUEST_LIMIT live attempts per server run, counted before sending, under a lock;
  - effort "medium"; and, for every attempt, an in-memory log of tokens, seconds, result and
    estimated cost (never written to disk, never with the key).

No screen code. The API key is read only from ANTHROPIC_API_KEY (.env, ignored by Git) when a
request is made, and is never stored, logged or shown. Nothing is written to disk. The request
function can be replaced by a simulated Claude for offline tests. All data is synthetic.
"""

import json
import os
import re
import threading
import time
from pathlib import Path

import investigation as inv
from views import ai_investigation_content as template

ROOT = Path(__file__).resolve().parent
MODEL = "claude-sonnet-5-5"                     # DESIGN.md 11.5 rule 1 (changing it needs an amendment)
TIMEOUT_SECONDS = 60
MAX_ATTEMPTS = 2                                # the first request plus one retry
MAX_TOKENS = 8000                               # thinking and reply together (AI-8 point 3)
EFFORT = "medium"                               # AI-8 point 3 (changing it needs an amendment)

# Live requests (AI-8 point 1): this code setting stays False. The app sends live requests only
# when the private .env file holds exactly the line OPSTRACE_LIVE_AI=1 - see live_enabled().
LIVE_REQUESTS_ENABLED = False
ENV_FILE = ROOT / ".env"
LIVE_SETTING = "OPSTRACE_LIVE_AI"
SWITCHED_OFF_REASON = "Live AI requests are switched off"

# App request limit (AI-8 point 2): a per-process safeguard, not a spending limit.
LIVE_REQUEST_LIMIT = 10
LIMIT_REASON = f"the live AI request limit for this server run has been reached ({LIVE_REQUEST_LIMIT} requests)"
_live_lock = threading.Lock()
_live_requests_made = 0

# Estimated cost (AI-8 points 4 and 6). Official Claude Sonnet 5.5 prices, checked 2 Dec 2026;
# estimates only - Anthropic's own billing is the record.
PRICE_INPUT_PER_MILLION = 2.00
PRICE_OUTPUT_PER_MILLION = 10.00
INPUT_ALLOWANCE_TOKENS = 2000                   # allowance for instructions the API adds
COST_FROM_USAGE = "usage report"
COST_MAXIMUM = "maximum estimate (no usage report)"
COST_BLOCKED = "blocked before sending (no API request)"
COST_NO_REQUEST = "no API request"

# Test-only simulated Claude (DESIGN.md 9.4.2): used only when this setting is "1", which only the
# 8504 test preview sets (untracked .claude/launch.json). It makes no API call; its briefs are
# clearly labelled as simulated and go through every check like a real reply.
SIMULATED_SETTING = "OPSTRACE_SIMULATED_AI"

AI_LABEL = "AI-GENERATED BRIEF (CLAUDE SONNET 5.5)"
AI_LINE = "Wording by Claude; every figure inserted by Python from the evidence pack and checked."
AI_FOOTER = "Wording by Claude Sonnet 5.5 from the evidence pack; every figure inserted and checked by Python."
SIMULATED_LABEL = "AI-GENERATED BRIEF (SIMULATED — NO API CALL)"
SIMULATED_LINE = ("Test preview only: wording from a simulated Claude, no API call was made; every figure "
                  "inserted by Python from the evidence pack and checked.")
SIMULATED_FOOTER = "Simulated wording for testing (no API call); every figure inserted and checked by Python."

QUANTITY_WORDS = ("two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve",
                  "twenty", "thirty", "forty", "fifty", "hundred", "thousand", "million", "billion", "dozen",
                  "double", "doubled", "twice", "triple", "tripled", "half", "halved", "percent", "percentage")
CAUSE_WORDS = ("because", "caused by", "due to", "led to", "resulted in", "drove")

# Reference groups: the tag each must carry and the step it belongs to (DESIGN.md 11.4 / 11.5)
GROUPS = {"P": (template.ACTUAL, 1), "E": (template.ACTUAL, 2), "C": (template.CONFIRMED, 3),
          "T": (template.TIMING, 3), "H": (template.HYPOTHESIS, 3), "R": (template.RECOMMENDATION, 4),
          "X": (template.ESTIMATE, 5), "O": (template.ESTIMATE, 5), "S": (template.ACTUAL, 6)}
# Figure placeholders Claude may use in each step (names only; Python inserts the values)
PLACEHOLDERS = {
    1: ["title", "number", "area", "priority", "before_after", "change", "previous", "last", "last_period",
        "previous_period"],
    2: ["change", "cases", "weeks_moved", "p_value", "strength"],
    3: ["title"],
    4: ["title"],
    5: ["estimate_short"],
    6: ["target", "data_end"],
}
PLACEHOLDER = re.compile(r"\{([^{}]*)\}")
DIGIT = re.compile(r"\d")


class BriefError(Exception):
    """A reply that breaks a DESIGN.md 11.5 rule (the message says which)."""


# =============================================================================
# 1. REFERENCES AND THE PAYLOAD SENT TO CLAUDE
# =============================================================================

def _prefix_for(step_number, tag):
    if step_number == 1:
        return "P"
    if step_number == 2:
        return "E"
    if step_number == 3:
        return {template.CONFIRMED: "C", template.TIMING: "T", template.HYPOTHESIS: "H"}[tag]
    if step_number == 4:
        return "R"
    if step_number == 5:
        return "X"
    return "S"


def references(pack):
    """{reference: {"group", "step", "tag", "parts"}} - every Step 11 template item, numbered.
    The parts are the template's exact (text, bold) pieces, so the fixed text can never differ
    from Step 11. In step 5 the first item is the estimate (X1) and the overlap note, when present,
    is O1."""
    refs = {}
    for step in template.brief(pack):
        counts = {}
        for item in step["items"]:
            prefix = _prefix_for(step["number"], item["tag"])
            if step["number"] == 5 and counts.get("X"):
                prefix = "O"
            counts[prefix] = counts.get(prefix, 0) + 1
            refs[f"{prefix}{counts[prefix]}"] = {"group": prefix, "step": step["number"], "tag": item["tag"],
                                                 "parts": list(item["parts"])}
    return refs


def _ref_text(ref):
    return "".join(text for text, _ in ref["parts"])


SYSTEM = (
    "You write the wording of a six-step investigation brief for a lending business's CEO, using only the "
    "evidence references you are given. Python, not you, owns every fact and number.\n"
    "Rules:\n"
    "- Return only the JSON structure requested: six steps in order, each a list of items "
    "{tag, source, wording}.\n"
    "- Use every reference exactly once, in its own step, with its own tag. Never move a reference to "
    "another group: a hypothesis (H) is never confirmed, and a timing item (T) is never a cause.\n"
    "- Your wording is one short, plain sentence that explains the referenced item for a busy executive. "
    "Python shows the item's exact fixed text next to your sentence, so do not repeat it.\n"
    "- Never write digits or quantity words (two to twelve, twenty, thirty, forty, fifty, hundred, thousand, "
    "million, billion, dozen, double, doubled, twice, triple, tripled, half, halved, percent, percentage). "
    "Where a figure is needed, write a placeholder from the list allowed for that step, for example "
    "{before_after}.\n"
    "- Never write cause words (because, caused by, due to, led to, resulted in, drove). Describe what the "
    "data shows; hypotheses are only worth checking, recommendations are only options to test.\n"
    "- Keep estimates as estimates and never describe them as achieved results.\n"
    "- For the disclaimer reference (the last item of step 6) leave the wording empty."
)


def sent_text(pack, ref, value):
    """The text Claude receives for one reference. A confirmed fact about another problem that is
    a slice of the same measure is sent as that problem's title only - its before -> after figures
    stay with Python (DESIGN.md 11.5 rule 2: other problems travel as titles only). Python still
    shows the complete Step 11 text, figures included, in the assembled brief."""
    if value["group"] == "C":
        index = int(ref[1:]) - 1
        confirmed = pack["confirmed"]
        if index < len(confirmed) and confirmed[index]["type"] == "segment problem":
            return confirmed[index]["text"].rsplit(" (", 1)[0] + "."      # drop "(before → after)"
    return _ref_text(value)


def request_payload(pack):
    """Exactly what Claude receives (DESIGN.md 11.5 rule 2): the selected problem's labels, its
    references with their texts, and the placeholder names allowed in each step."""
    g = pack["figures"]
    refs = references(pack)
    return {
        "problem": {"title": g["title"], "area": g["area"], "priority": g["priority"], "kind": pack["kind"],
                    "last_period": g["last_period"], "previous_period": g["previous_period"]},
        "steps": [{"step": n, "title": template.STEP_TITLES[n - 1],
                   "references": [{"ref": r, "tag": v["tag"], "text": sent_text(pack, r, v)}
                                  for r, v in refs.items() if v["step"] == n],
                   "placeholders": ["{" + p + "}" for p in PLACEHOLDERS[n]]} for n in range(1, 7)],
    }


OUTPUT_SCHEMA = {
    "type": "object",
    "properties": {"steps": {"type": "array", "items": {
        "type": "object",
        "properties": {"step": {"type": "integer"}, "items": {"type": "array", "items": {
            "type": "object",
            "properties": {"tag": {"type": "string", "enum": list(template.TAGS)},
                           "source": {"type": "string"}, "wording": {"type": "string"}},
            "required": ["tag", "source", "wording"], "additionalProperties": False}}},
        "required": ["step", "items"], "additionalProperties": False}}},
    "required": ["steps"], "additionalProperties": False,
}


# =============================================================================
# 2. THE REQUEST (one function; replaced by a simulated Claude in offline tests)
# =============================================================================

def read_api_key():
    """ANTHROPIC_API_KEY from the environment or the project's .env file (never printed or stored)."""
    if not os.environ.get("ANTHROPIC_API_KEY"):
        try:
            from dotenv import load_dotenv
        except ImportError:
            return None
        load_dotenv(ROOT / ".env", override=False)
    return os.environ.get("ANTHROPIC_API_KEY") or None


def anthropic_request(payload, api_key):
    """One request to Claude Sonnet 5.5 with the fixed JSON structure and effort "medium".
    Returns (stop_reason, text, usage); usage is {"input_tokens", "output_tokens"} from Anthropic's
    usage report (output includes thinking), or None when the reply has none. Never the key.
    The package's own retries are off (one retry is handled by generate())."""
    import anthropic
    client = anthropic.Anthropic(api_key=api_key, max_retries=0, timeout=TIMEOUT_SECONDS)
    response = client.messages.create(
        model=MODEL, max_tokens=MAX_TOKENS, system=SYSTEM,
        output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": OUTPUT_SCHEMA}},
        messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
    )
    text = "".join(block.text for block in response.content if getattr(block, "type", "") == "text")
    report = getattr(response, "usage", None)
    usage = None
    if report is not None and isinstance(getattr(report, "input_tokens", None), int) \
            and isinstance(getattr(report, "output_tokens", None), int):
        usage = {"input_tokens": report.input_tokens, "output_tokens": report.output_tokens}
    return response.stop_reason, text, usage


# ---- Step 12e: the live switch, the app request limit and estimated cost (AI-8) ----------------

def live_enabled():
    """True only when LIVE_REQUESTS_ENABLED is True (it stays False) or the private .env file holds
    exactly one OPSTRACE_LIVE_AI line and it is exactly OPSTRACE_LIVE_AI=1. Terminal (environment)
    settings are never consulted. .env is only read, never written, and is read again on every
    call, so removing the line switches live requests off from the next button press."""
    if LIVE_REQUESTS_ENABLED:
        return True
    try:
        text = ENV_FILE.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return False
    lines = [line.strip() for line in text.splitlines() if line.strip().startswith(LIVE_SETTING)]
    return lines == [LIVE_SETTING + "=1"]


def _reserve_live_request():
    """Counts one live attempt before it is sent; False (nothing counted) once the limit is reached.
    The lock lets only one caller at a time check and count, so two clicks at once cannot both
    take the last place."""
    global _live_requests_made
    with _live_lock:
        if _live_requests_made >= LIVE_REQUEST_LIMIT:
            return False
        _live_requests_made += 1
        return True


def live_requests_made():
    """How many live attempts this server run has counted (for tests and the trial report)."""
    return _live_requests_made


def estimated_cost(input_tokens, output_tokens):
    """Estimated cost in dollars: input x $2 per million + output (thinking included) x $10 per million."""
    return input_tokens * PRICE_INPUT_PER_MILLION / 1_000_000 + output_tokens * PRICE_OUTPUT_PER_MILLION / 1_000_000


def input_token_estimate(payload):
    """Pre-request input estimate (AI-8 point 6): the request text measured in bytes (system
    instructions, reply structure and payload) plus INPUT_ALLOWANCE_TOKENS for instructions the API
    adds. An estimate, not a verified maximum."""
    text = SYSTEM + json.dumps(OUTPUT_SCHEMA) + json.dumps(payload, ensure_ascii=False)
    return len(text.encode("utf-8")) + INPUT_ALLOWANCE_TOKENS


def max_attempt_cost(input_tokens):
    """The maximum estimated cost of one attempt: the given input plus the full MAX_TOKENS output."""
    return estimated_cost(input_tokens, MAX_TOKENS)


# =============================================================================
# 3. VALIDATION OF CLAUDE'S REPLY (before anything is assembled)
# =============================================================================

def _without_placeholders(text):
    return PLACEHOLDER.sub(" ", text)


def wording_problems(wording, step):
    """Rule-5 checks on Claude's own words: digits, quantity words (whole words only), cause words,
    and placeholders that are unknown or not allowed in this step."""
    problems = []
    plain = _without_placeholders(wording)
    if DIGIT.search(plain):
        problems.append("a digit in Claude's wording")
    lower = plain.lower()
    found = [w for w in QUANTITY_WORDS if re.search(rf"\b{w}\b", lower)]
    if found:
        problems.append(f"quantity word(s) in Claude's wording: {', '.join(found)}")
    causes = [w for w in CAUSE_WORDS if re.search(rf"\b{re.escape(w)}\b", lower)]
    if causes:
        problems.append(f"cause word(s) in Claude's wording: {', '.join(causes)}")
    for name in PLACEHOLDER.findall(wording):
        if name not in PLACEHOLDERS[step]:
            problems.append(f"placeholder {{{name}}} is not allowed in step {step}")
    if "{" in plain or "}" in plain:
        problems.append("an unmatched brace in Claude's wording")
    return problems


def validate(reply, pack):
    """Every 11.5 check that can be made on the reply itself. Returns a list of problems (empty = pass)."""
    refs = references(pack)
    if not isinstance(reply, dict) or not isinstance(reply.get("steps"), list):
        return ["the reply is not the fixed structure"]
    steps = reply["steps"]
    if [s.get("step") if isinstance(s, dict) else None for s in steps] != [1, 2, 3, 4, 5, 6]:
        return ["the reply does not have the six steps in order"]
    problems, seen = [], []
    for s in steps:
        n = s["step"]
        if not isinstance(s.get("items"), list) or not s["items"]:
            problems.append(f"step {n} has no items")
            continue
        for it in s["items"]:
            if not isinstance(it, dict) or set(it) != {"tag", "source", "wording"} \
                    or not all(isinstance(it[k], str) for k in it):
                problems.append(f"step {n} has an item that is not {{tag, source, wording}}")
                continue
            ref = it["source"]
            seen.append(ref)
            if ref not in refs:
                problems.append(f"unknown reference {ref!r} in step {n}")
                continue
            group_tag, group_step = GROUPS[refs[ref]["group"]]
            if refs[ref]["step"] != n:
                problems.append(f"{ref} is placed in step {n}, not step {refs[ref]['step']}")
            if it["tag"] != group_tag:
                problems.append(f"{ref} is tagged {it['tag']}, not {group_tag}")
            problems += [f"{ref}: {p}" for p in wording_problems(it["wording"], n)]
            if ref == last_disclaimer_ref(refs) and it["wording"].strip():
                problems.append("the disclaimer item must have empty wording")
    missing = [r for r in refs if r not in seen]
    repeated = sorted({r for r in seen if seen.count(r) > 1})
    if missing:
        problems.append(f"missing evidence item(s): {', '.join(missing)}")
    if repeated:
        problems.append(f"repeated evidence item(s): {', '.join(repeated)}")
    if steps[5].get("items") and isinstance(steps[5]["items"][-1], dict) \
            and steps[5]["items"][-1].get("source") != last_disclaimer_ref(refs):
        problems.append("step 6 does not end with the disclaimer")
    step3_tags = {it.get("tag") for it in steps[2].get("items", []) if isinstance(it, dict)}
    if not {template.CONFIRMED, template.TIMING, template.HYPOTHESIS} <= step3_tags:
        problems.append("step 3 does not hold Confirmed, Timing only and Hypothesis")
    return problems


def last_disclaimer_ref(refs):
    return [r for r, v in refs.items() if v["group"] == "S"][-1]


# =============================================================================
# 4. ASSEMBLY (Python inserts fixed texts and figures) AND FINAL CHECKS
# =============================================================================

def _claude_parts(wording, figures):
    """Claude's sentence split into pieces: its own words ("claude") and inserted figures ("figure:name")."""
    parts, pos = [], 0
    for m in PLACEHOLDER.finditer(wording):
        if m.start() > pos:
            parts.append((wording[pos:m.start()], False, "claude"))
        parts.append((figures[m.group(1)], True, f"figure:{m.group(1)}"))
        pos = m.end()
    if pos < len(wording):
        parts.append((wording[pos:], False, "claude"))
    return parts


def assemble(reply, pack):
    """The AI brief in the same shape as the Step 11 brief (so the page draws it the same way).
    Each item: the exact Step 11 fixed text, then Claude's sentence with Python's figures."""
    refs, figures = references(pack), pack["figures"]
    steps = []
    for s in reply["steps"]:
        items = []
        for it in s["items"]:
            fixed = [(t, b, "fixed") for t, b in refs[it["source"]]["parts"]]
            wording = it["wording"].strip()
            claude = ([(" ", False, "claude")] + _claude_parts(wording, figures)) if wording else []
            pieces = fixed + claude
            items.append({"tag": it["tag"], "source": it["source"], "parts": [(t, b) for t, b, _ in pieces],
                          "origins": [o for _, _, o in pieces]})
        n = s["step"]
        steps.append({"number": n, "title": template.STEP_TITLES[n - 1], "tag": template.STEP_TAGS[n - 1],
                      "items": items})
    return steps


def final_checks(steps, pack):
    """Checks on the assembled brief (rule 5, items 6-8): exact insertions, number origin, the
    Step 11 number and cause-word safeguards, labels and the closing disclaimer."""
    refs, figures, problems = references(pack), pack["figures"], []
    for s in steps:
        for it in s["items"]:
            fixed = [(t, b) for (t, b), o in zip(it["parts"], it["origins"]) if o == "fixed"]
            if fixed != refs[it["source"]]["parts"]:
                problems.append(f"{it['source']}: fixed text differs from Step 11")
            for (t, _), o in zip(it["parts"], it["origins"]):
                if o.startswith("figure:") and t != figures[o.split(":", 1)[1]]:
                    problems.append(f"{it['source']}: inserted figure {o} differs from the evidence pack")
                if o == "claude" and DIGIT.search(t):
                    problems.append(f"{it['source']}: a number came from Claude's wording")
    text = template.brief_text(steps)
    unsupported, causes = inv.unsupported_numbers(text, pack), inv.cause_words(text)
    if unsupported:
        problems.append(f"numbers not in the evidence pack: {', '.join(unsupported)}")
    if causes:
        problems.append(f"cause wording in the brief: {', '.join(causes)}")
    if [s["tag"] for s in steps] != list(template.STEP_TAGS):
        problems.append("step labels differ from Step 11")
    if {it["tag"] for it in steps[4]["items"]} != {template.ESTIMATE}:
        problems.append("step 5 is not labelled ESTIMATE only")
    if any(it["tag"] == template.ACTUAL for s in steps if s["number"] in (3, 4, 5) for it in s["items"]):
        problems.append("an estimated or hypothetical item is labelled ACTUAL")
    if template.item_text(steps[5]["items"][-1]) != inv.rl.DISCLAIMER:
        problems.append("step 6 does not end with the exact disclaimer")
    return problems


# =============================================================================
# 5. GENERATE: one request, one retry, then the template
# =============================================================================

def _checked(reply_text, stop_reason, pack):
    """All 11.5 checks on one reply (unchanged from Step 12c). Returns (steps, None, reply) or
    (None, reason, None)."""
    if stop_reason == "refusal":
        return None, "Claude declined the request", None
    if stop_reason != "end_turn":
        return None, f"the reply was incomplete (stop reason: {stop_reason})", None
    try:
        reply = json.loads(reply_text)
    except (TypeError, ValueError):
        return None, "the reply was not valid JSON", None
    problems = validate(reply, pack)
    if problems:
        return None, "; ".join(problems[:3]), None
    steps = assemble(reply, pack)
    problems = final_checks(steps, pack)
    if problems:
        return None, "; ".join(problems[:3]), None
    return steps, None, reply


def _attempt(payload, pack, request, api_key, number, live):
    """One request and all checks. Returns (steps, reason, log entry, reply): steps or reason is None.
    The request function returns (stop_reason, text) or (stop_reason, text, usage). The log entry is
    kept in memory only. live=True means a real request was sent: without a usage report it is
    counted at its maximum estimated cost (AI-8 point 4)."""
    entry = {"attempt": number, "result": None, "input_tokens": None, "output_tokens": None,
             "seconds": 0.0, "estimated_cost": None, "cost_basis": COST_NO_REQUEST, "error_status": None}
    started = time.monotonic()
    usage, steps, reason, reply = None, None, None, None
    try:
        answer = request(payload, api_key)
    except Exception as error:                                # any request failure: error, time limit, network
        reason = f"the request failed ({type(error).__name__})"
        status = getattr(error, "status_code", None)
        entry["error_status"] = status if isinstance(status, int) else None
    else:
        stop_reason, text = answer[0], answer[1]
        usage = answer[2] if len(answer) > 2 else None
        steps, reason, reply = _checked(text, stop_reason, pack)
    entry["seconds"] = round(time.monotonic() - started, 2)
    entry["result"] = "passed" if steps is not None else reason
    if usage:
        entry.update(input_tokens=usage["input_tokens"], output_tokens=usage["output_tokens"],
                     estimated_cost=estimated_cost(usage["input_tokens"], usage["output_tokens"]),
                     cost_basis=COST_FROM_USAGE)
    elif live:                                                # sent, but failed, timed out or no usage report
        entry.update(estimated_cost=max_attempt_cost(input_token_estimate(payload)), cost_basis=COST_MAXIMUM)
    return steps, reason, entry, reply


def _blocked_entry(number):
    """An attempt stopped by the app request limit before anything was sent: no usage, zero cost."""
    return {"attempt": number, "result": "blocked: " + LIMIT_REASON, "input_tokens": None, "output_tokens": None,
            "seconds": 0.0, "estimated_cost": 0.0, "cost_basis": COST_BLOCKED, "error_status": None}


def _claude_wording(reply):
    """Claude's own sentences from an accepted reply, in order (for the trial report)."""
    return [item["wording"] for step in reply["steps"] for item in step["items"] if item["wording"]]


SIMULATED_SENTENCES = {
    "P": "In plain terms, {title} moved {before_after} over the {last_period}.",
    "E": "This is one of the detector's rules, and the problem met it.",
    "C": "The data shows this directly.",
    "T": "This is a timing observation only and is not treated as an explanation.",
    "H": "This is worth checking with the team before anyone acts on it.",
    "R": "This is an option to test, for leadership review.",
    "X": "This is an estimate of {estimate_short}, not an achieved result.",
    "O": "These estimates share cases, so they are kept separate.",
    "S": "Success would mean returning to {target}.",
}


def simulated_mode():
    """True only when the test preview's setting is present (never in the normal app)."""
    return os.environ.get(SIMULATED_SETTING) == "1"


def simulated_request(payload, api_key):
    """A simulated Claude for the test preview: builds a well-formed reply from the payload alone
    (every reference once, plain wording). No network, no key. Returns (stop_reason, text)."""
    steps = []
    for step in payload["steps"]:
        refs = step["references"]
        items = [{"tag": r["tag"], "source": r["ref"],
                  "wording": "" if (step["step"] == 6 and r is refs[-1]) else SIMULATED_SENTENCES[r["ref"][0]]}
                 for r in refs]
        steps.append({"step": step["step"], "items": items})
    return "end_turn", json.dumps({"steps": steps})


def generate(pack, request=None, api_key=None):
    """The brief for one problem: the AI brief when it passes every check, otherwise the Step 11
    template brief with the reason. request: the function that asks Claude (offline tests pass a
    simulated Claude); api_key: only for tests - normally read from ANTHROPIC_API_KEY.
    Without a request function: the test preview's simulated Claude when its setting is on (it
    takes priority and never sends anything); otherwise nothing is sent unless live_enabled().
    Live requests from the app (Step 12e, AI-8): each attempt, the retry included, is counted
    before it is sent; once LIVE_REQUEST_LIMIT is reached nothing more is sent.
    Returns {"source": "ai" | "template", "simulated", "steps", "reason", "attempts", "sent",
    "attempt_log", "claude_wording"}; "attempts" counts requests actually made. Memory only."""
    payload = request_payload(pack)
    fallback = {"source": "template", "simulated": False, "steps": template.brief(pack), "sent": payload,
                "attempt_log": [], "claude_wording": []}
    simulated, live = False, False
    if request is None and simulated_mode():
        request, api_key, simulated = simulated_request, "simulated", True
    if request is None and not live_enabled():
        return dict(fallback, reason=SWITCHED_OFF_REASON, attempts=0)
    if request is None:
        try:
            import anthropic  # noqa: F401
        except ImportError:
            return dict(fallback, reason="the anthropic package is not installed", attempts=0)
        api_key = read_api_key()
        if not api_key:
            return dict(fallback, reason="No API key set (ANTHROPIC_API_KEY in .env)", attempts=0)
        request, live = anthropic_request, True
    reasons, log, made = [], [], 0
    for attempt in range(1, MAX_ATTEMPTS + 1):
        if live and not _reserve_live_request():              # the app limit: nothing is sent
            log.append(_blocked_entry(attempt))
            return dict(fallback, reason=(f"{reasons[-1]}; no retry: " if reasons else "") + LIMIT_REASON,
                        attempts=made, attempt_log=log)
        steps, reason, entry, reply = _attempt(payload, pack, request, api_key, attempt, live)
        made += 1
        log.append(entry)
        if steps is not None:
            return {"source": "ai", "simulated": simulated, "steps": steps, "reason": None, "attempts": attempt,
                    "sent": payload, "attempt_log": log, "claude_wording": _claude_wording(reply)}
        reasons.append(reason)
    return dict(fallback, reason=f"after one retry: {reasons[-1]}", attempts=MAX_ATTEMPTS, attempt_log=log)
