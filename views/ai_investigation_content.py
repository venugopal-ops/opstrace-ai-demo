"""
OpsTrace AI - AI Investigation content (Step 11: template brief, no AI yet)

Plain Python, no screen code. Turns one evidence pack (investigation.evidence_pack, DESIGN.md
11.4) into the six-step brief using fixed templates. It calculates nothing and adds no number:
every number comes from the pack's own text, so investigation.unsupported_numbers() and
investigation.cause_words() can check the whole brief before the page shows it.

Each item carries its tag: ACTUAL, CONFIRMED, TIMING ONLY, HYPOTHESIS, RECOMMENDATION (FOR REVIEW),
ESTIMATE. Hypotheses are always "Worth checking: ..." and recommendations "Option to test: ...";
nothing is stated as a cause. All data is synthetic.
"""

from views import ai_investigation_enrichment as enrichment      # Amendment AI-12 (Findings #1 and #2 only)

PAGE_TITLE = "AI Investigation"
TEMPLATE_LABEL = "Template brief"                     # DESIGN.md 9.4.1, Amendment AI-10 point 1
FOOTER = "Written from the evidence pack by fixed rules; no AI model was used for this brief."   # AI-10 point 2

ACTUAL, CONFIRMED, TIMING, HYPOTHESIS, RECOMMENDATION, ESTIMATE = (
    "ACTUAL", "CONFIRMED", "TIMING ONLY", "HYPOTHESIS", "RECOMMENDATION (FOR REVIEW)", "ESTIMATE")
TAGS = (ACTUAL, CONFIRMED, TIMING, HYPOTHESIS, RECOMMENDATION, ESTIMATE)

# When the data confirms nothing: a whole-measure problem vs a problem that is already one segment
NOTHING_CONFIRMED_WHOLE = "No location or link is confirmed by the data; the change is spread across segments."
NOTHING_CONFIRMED_SLICE = "No other location or link is confirmed by the data."

STEP_TITLES = ["Problem statement", "Evidence", "Contributing factors", "Proposed solution", "Expected impact",
               "Success measurement"]
STEP_TAGS = [ACTUAL, ACTUAL, None, RECOMMENDATION, ESTIMATE, "ACTUAL, later"]


def item(tag, *parts):
    """One bullet: its tag and its text parts; a part is (text, bold)."""
    return {"tag": tag, "parts": [p if isinstance(p, tuple) else (p, False) for p in parts]}


def brief(pack):
    """The six steps for one problem, built only from its evidence pack (DESIGN.md 11.4)."""
    g = pack["figures"]
    steps = []

    # 1. Problem statement (ACTUAL)
    steps.append([item(ACTUAL, f"{g['title']} moved ", (f"{g['before_after']} ({g['change']})", True),
                       f", {g['last_period']} vs {g['previous_period']} · {g['area']} · priority {g['priority']}.")])

    # 2. Evidence (ACTUAL): how it passed the four rules
    steps.append([item(ACTUAL, (f"{e['name']}:", True), f" {e['text']}.") for e in pack["evidence"]])

    # 3. Contributing factors: CONFIRMED, TIMING ONLY, HYPOTHESIS (never merged)
    factors = [item(CONFIRMED, f"{c['text']}.") for c in pack["confirmed"]]
    if not factors:
        is_slice = pack["key"][1] is not None                      # the problem is already one segment
        factors.append(item(CONFIRMED, NOTHING_CONFIRMED_SLICE if is_slice else NOTHING_CONFIRMED_WHOLE))
    t = pack["timing"]
    if t["shown"]:
        others = ", ".join(x["text"] for x in t["shown"]) + (f" and {t['more_text']} more" if t["more"] else "")
        factors.append(item(TIMING, f"Also started in the week of {t['week_text']}: {others}; {t['not_proof']}."))
        if t["note"]:
            factors.append(item(TIMING, t["note"]))
    else:
        factors.append(item(TIMING, "No other problem first moved in the same week."))
    factors += [item(HYPOTHESIS, f"Worth checking: {h}.") for h in pack["hypotheses"]]
    steps.append(factors)

    # 4. Proposed solution (RECOMMENDATION, FOR REVIEW)
    steps.append([item(RECOMMENDATION, f"Option to test: {r}.") for r in pack["recommendations"]])

    # 5. Expected impact (ESTIMATE)
    impact = [item(ESTIMATE, (pack["impact"]["text"], True), ". The full opportunity: the gain if the measure "
                                                             "returned to its previous 8-week level.")]
    same_unit = [o for o in pack["impact"]["overlaps"] if "note" not in o]
    if same_unit:
        impact.append(item(ESTIMATE, "Overlaps " + ", ".join(o["text"] for o in same_unit)
                           + " – these estimates share cases; do not add them."))
    for o in pack["impact"]["overlaps"]:                    # Amendment MR-10: estimates in different units
        if "note" in o:
            impact.append(item(ESTIMATE, f"Overlaps {o['text']} – {o['note'][0].lower()}{o['note'][1:]}"))
    steps.append(impact)

    # 6. Success measurement (ACTUAL, later)
    s = pack["success"]
    steps.append([item(ACTUAL, "Target: back to the previous 8-week level (", (s["target"], True),
                       f"), measured on the same measure over {s['window_rule']}."),
                  item(ACTUAL, f"{s['status']}."),
                  item(ACTUAL, s["disclaimer"])])
    # Amendments AI-12 and AI-13: only the findings in enrichment.ENABLED get fixed plain-English wording (extras() is None
    # for the rest, so their brief is exactly what it was). Every item keeps its existing step, tag and reference group;
    # a wording rule that does not recognise the pack's text leaves that item as it was.
    extra = enrichment.extras(pack)
    if extra:
        if extra["implication"]:                                           # step 1: what the measure means
            steps[0].append(item(ACTUAL, "What this means: " + extra["implication"]))
        for it in steps[2]:                                                # step 3: what the data shows, in plain words
            if it["tag"] == CONFIRMED:
                plain = enrichment.confirmed_text(pack["key"], item_text(it))
                if plain:
                    it["parts"] = [(plain, False)]
        hypotheses = [it for it in steps[2] if it["tag"] == HYPOTHESIS]
        for it, wording in zip(hypotheses, extra["hypotheses"]):           # step 3: a question and how far it can be tested
            if wording:
                it["parts"] = [(wording[0], False), (" " + wording[1], False)]
        for it, option in zip(steps[3], extra["options"]):                 # step 4: the option, without the prefix
            if option:
                it["parts"] = [(option, False)]
        if extra["impact"]:                                                # step 5: inside the one estimate item
            steps[4][0]["parts"] = extra["impact"]
        if extra["overlap"] and len(steps[4]) > 1:                         # step 5: the overlap warning, in plain words
            steps[4][1]["parts"] = [(extra["overlap"], False)]
        disclaimer = steps[5][-1]                                          # step 6: five labelled lines, the fixed
        steps[5] = [dict(item(ACTUAL, text), label=label) for label, text in extra["success"]] \
            + [dict(disclaimer, label=enrichment.LABELS[-1])]              # disclaimer (unchanged) last
    return [{"number": n, "title": STEP_TITLES[n - 1], "tag": STEP_TAGS[n - 1], "items": items}
            for n, items in enumerate(steps, 1)]


def item_text(it):
    return "".join(text for text, _ in it["parts"])


def brief_text(steps):
    """The whole brief as plain text, as shown (step headings included), for the safeguards."""
    lines = []
    for s in steps:
        lines.append(f"{s['number']} {s['title']}")
        lines += [f"{it['tag']}: {item_text(it)}" for it in s["items"]]
    return "\n".join(lines)
