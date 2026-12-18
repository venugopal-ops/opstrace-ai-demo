# OpsTrace AI

**Operational intelligence for lending operations.** OpsTrace AI turns routine lending reports into a guided
investigation: what changed, how strong the evidence is, what may be worth checking, what it could be worth, and how
success would be measured.

> **Status: working prototype, deployed as a public demo at <https://opstrace-ai.streamlit.app>.** All data is
> synthetic. Live AI requests are switched **off**, and the app makes **no Anthropic API calls** by default. The demo
> needs no secrets.

> **About this public copy.** This branch (`capstone`) is a clean snapshot of the finished capstone project. The
> data-generator scripts, the answer-key files and the private working-rules file are not published here, and the
> development history is not included. The earlier CEO demonstration is preserved unchanged on the `main` and
> `docs-and-checks` branches; `capstone` is the more complete capstone version.

**IIT Patna Capstone Project.**

---

## Contents

1. [The problem and the objective](#1-the-problem-and-the-objective)
2. [Design principles](#2-design-principles)
3. [The nine pages](#3-the-nine-pages)
4. [How problems are detected](#4-how-problems-are-detected)
5. [AI Investigation](#5-ai-investigation)
6. [Technology](#6-technology)
7. [Getting started (Windows)](#7-getting-started-windows)
8. [Running the tests](#8-running-the-tests)
9. [Synthetic data](#9-synthetic-data)
10. [Live AI is off](#10-live-ai-is-off)
11. [Project layout](#11-project-layout)
12. [Known limitations](#12-known-limitations)
13. [Documentation and submission materials](#13-documentation-and-submission-materials)
14. [Development approach](#14-development-approach)
15. [Disclaimer](#15-disclaimer)

---

## 1. The problem and the objective

Lending leaders can see dashboards of what happened, but they still have to work out **which changes matter**,
**whether the evidence is real**, **what to investigate** and **what it is worth**. OpsTrace AI aims to move from
operational *reporting* to operational *intelligence*. It finds performance changes, shows the supporting evidence,
suggests where to look, estimates the possible business impact, and keeps estimates clearly separate from real
results.

**Intended users**

- **Operations and business leaders** read the findings, their priority and the suggested focus.
- **Analysts** follow the evidence and the calculations behind each finding.
- **Evaluators and developers** run, test and review the project.

## 2. Design principles

- **Python calculates every number; AI only interprets.** No figure in a brief is made up by a language model.
- **Actual, Estimate and Realised are kept apart.** An estimate is a possible opportunity. It is never presented as
  revenue, profit or an achieved result.
- **Suggestions are not causes.** The app shows evidence and what to check. It does not claim to prove why something
  happened.
- **Periods are compared fairly.** Totals from periods of different length are never compared directly.
- **Detector rules are frozen.** They are recorded in `docs/DESIGN.md` section 11.1, and any change must be recorded
  there as an amendment.

## 3. The nine pages

The sidebar groups the pages in five sections. Pages 1 to 8 show a "Synthetic data" badge, and the sidebar footer on every page says that all data is synthetic and runs through 22 Nov 2026.

| # | Page | What it shows |
|---|---|---|
| 1 | **Business Overview** | Executive view of lending performance: applications started, approval rate, loans funded, new loan funding, outstanding principal and 30+ days past due; a lending funnel; performance by business area. Actual figures only. |
| 2 | **Acquisition & Application** | Website visits, visit-to-start and start-to-complete rates, completions, applications not submitted, drop-off by application step, and campaigns. Filters: traffic source, campaign, device. |
| 3 | **Underwriting & Decisioning** | Decisions, approval rate, pending applications, manual reviews and their turnaround, time to decision, and decline reasons. Filters: traffic source, device, verification type. |
| 4 | **Funding** | From accepted offers to money paid out: loans funded, new loan funding, funding success, days to fund (by payment method) and failed or cancelled loans. Filters: payment method, loan purpose. |
| 5 | **Customer Servicing** | Contacts, first-time resolution, repeat contacts, resolution time, complaints, contacts by reason and complaint categories. Filters: channel, team, contact reason. |
| 6 | **Collections & Recovery** | 30+ days past due, customers reached, promise rate, promises kept, amount collected, accounts cured, past-due accounts by bucket, and special events such as assistance requests and disputes. |
| 7 | **Business Opportunities** | The detector's findings, ranked by priority, each with its evidence, an estimated impact, overlap warnings and links to the evidence and to the investigation. Also: an early-signals list, a comparison table, details for one finding, and **action tracking**. |
| 8 | **Quality Insights** | Quality-assurance results: poor quality ratings, risk item failures, risk exceptions and scores, with filters for quality category and risk item. |
| 9 | **AI Investigation** | A six-step investigation brief for one selected finding (see section 5). |

**Reporting periods.** Pages 1 to 6 let you switch between **Month to date** (1–22 Nov 2026 against 1–22 Oct 2026) and
**Last 4 weeks**; they start on Month to date. Business Opportunities, Quality Insights and AI Investigation use the
**last 4 weeks (26 Oct – 22 Nov 2026)**, and the detector compares it with the **previous 8 weeks (31 Aug – 25 Oct 2026)**.
Because the periods differ, the same measure can show different figures on different pages, by design.

**Business Opportunities in detail.** The summary tiles show the number of findings, how many are High and Medium
priority, and the number of early signals. The "largest estimated opportunity" card shows one estimate and is never a
sum. Where two findings count some of the same cases, each finding warns "overlaps #N, do not add". Action tracking lets
you record a management action for a finding (Proposed, then Approved, then Implemented), download a backup of the saved
actions, or reset them. Saved actions are temporary and shared between visitors, so enter only fictional text (see
[Known limitations](#12-known-limitations)).

**Suggested review path for an evaluator:** Business Overview, then Business Opportunities, then open finding #1 or #2
in AI Investigation.

## 4. How problems are detected

The detector compares the **last 4 weeks** with the **previous 8 weeks** (the baseline). A change becomes a **finding**
only if it passes four tests: it is **big enough**, there are **enough cases**, it is **sustained** over the recent
weeks, and it is **very unlikely to be chance** (p below 0.01). With the current data this gives:

- **17 findings**: 7 High priority and 10 Medium priority.
- **50 early signals**: changes that did not meet every rule. They are shown separately and are not counted as findings.

The full rules are in `docs/DESIGN.md` section 11.1. Impact estimates (section 11.2) and realised-result rules
(section 11.3) are defined there too.

## 5. AI Investigation

Choose a finding using the numbered chips, Previous and Next, or the dropdown. The page shows the finding's headline,
why it matters, four key numbers (Now, Before, Change, Evidence) and then six steps:

1. **What changed**
2. **Why this was flagged**
3. **What the data shows, and what to investigate** (what the data confirms, and what is still to verify)
4. **Options to test**
5. **Potential impact**
6. **Success measurement**

Every statement is tagged so a reader can tell facts from guesses: **Actual**, **Confirmed**, **Timing only**,
**Hypothesis**, **Recommendation (for review)** or **Estimate**. A "Timing coincidences" fold-out lists changes that
happened at the same time but are not treated as explanations.

### Three different things: do not confuse them

| Mode | What it is | Uses an AI model? | Sends an API request? | Default? |
|---|---|---|---|---|
| **Template brief** | Written from fixed rules and the finding's evidence pack. | No | No | **Yes. This is what the app shows.** |
| **Simulated AI preview** | A built-in test double that returns a well-formed reply, used to demonstrate the AI brief screen. It is labelled "AI-GENERATED BRIEF (SIMULATED — NO API CALL)". Enabled only by setting `OPSTRACE_SIMULATED_AI=1` when starting the app. | No | No | No |
| **Live Anthropic integration** | Code that can ask Claude to write the brief's wording. | Yes, if enabled | Yes, if enabled | **No. Switched off.** It has not been run against the real API. |

With live AI off, pressing **Write AI brief (Claude)** sends nothing. It shows the note "Live AI requests are switched
off" and keeps the template brief.

### Evidence-validation safeguards

Whenever an AI brief is produced (simulated or, if ever enabled, live), it is checked before it is shown. If any check
fails, the app tries once more and then **falls back to the template brief**, with the reason recorded:

- Every item the AI writes must point to a reference in the finding's evidence pack, and no evidence item may be left out.
- Figures are inserted by Python from the evidence pack. A digit in the AI's own wording is rejected, so it cannot
  invent a number.
- Causal wording ("because", "caused by", "due to", "led to" and similar) is rejected.
- Each item's tag must match the evidence it points to.
- Malformed, incomplete or truncated replies are rejected.
- If live mode were ever enabled, a per-run cap of 10 requests applies. This is a safeguard against accidents, not a
  spending limit.

The rules are in `docs/DESIGN.md` sections 11.4 (template briefs) and 11.5 (AI-written briefs).

## 6. Technology

| Part | Technology |
|---|---|
| Language | Python (locally tested with **Python 3.14.5**; see section 7) |
| App and pages | Streamlit 1.67.0 |
| Data handling | pandas 3.1.1 |
| Charts | Plotly 7.2.0 |
| Optional AI client | anthropic 2.15.0 (not used while live AI is off) |
| Private settings | python-dotenv 1.2.4 (reads a private `.env` file if one exists) |
| Data | Synthetic CSV files in `data/` |
| Saved actions | One local JSON file (see section 12) |

These five versions, and the 43 packages they depend on (48 in all), are pinned to exact versions in
`requirements.txt`, so a fresh install matches the tested one.

## 7. Getting started (Windows)

These steps use Windows PowerShell. The project has been **developed and tested locally on Python 3.14.5**. That is the
tested version. The pinned packages need **Python 3.12 or newer** (NumPy 2.5.5 requires it). Other Python versions
have not been tested.

**1. Open PowerShell in the project folder**

```powershell
cd E:\OpsTrace-AI
```

Use your own path if the project is somewhere else.

**2. Create the virtual environment** (a private set of packages for this project)

```powershell
python -m venv .venv
```

**3. Install the packages** (needs an internet connection)

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**4. Start the app**

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address localhost
```

**5. Open it** in a browser at <http://localhost:8501>. The first page load takes roughly 20 to 30 seconds while the
detector runs. Later loads are quick. Stop the app with `Ctrl+C` in the PowerShell window.

The project's Streamlit settings (`.streamlit/config.toml`) run the app without opening a browser automatically and apply
the dark theme. The `--server.address localhost` option in the command above makes the app accept connections only from
this computer. It is not in the settings file, because a hosted deployment must be reachable by its hosting platform.

**Optional: simulated AI preview** (no API call, no cost). Start the app like this instead:

```powershell
$env:OPSTRACE_SIMULATED_AI = "1"
.\.venv\Scripts\python.exe -m streamlit run app.py --server.address localhost
```

Then press **Write AI brief (Claude)** on the AI Investigation page. To go back to the normal mode, close the
PowerShell window, or run `Remove-Item Env:OPSTRACE_SIMULATED_AI` and restart the app.

## 8. Running the tests

Each suite is a script that prints PASS or FAIL for every check and a total at the end. **None of them calls the
Anthropic API.** Run them from the project folder. The first line below avoids a console text-encoding error on some
Windows setups.

```powershell
$env:PYTHONIOENCODING = "utf-8"
.\.venv\Scripts\python.exe dev\check_detector.py
```

Replace the script name to run another suite.

**Development baseline versus this public copy.** The private development copy had nine main suites, and all nine
passed at the last development run. This public copy is a single commit with no development history, so it does not
contain all of them. The table shows each baseline suite and what happened to it here.

| Suite | Command | Checks in the development baseline | In this public copy |
|---|---|---:|---|
| Business Opportunities | *not included in this copy* | 240 | Not included |
| AI brief | `.\.venv\Scripts\python.exe dev\check_ai_brief.py` | 131 | 129 passed, 2 failed |
| Live trial (offline checks only) | `.\.venv\Scripts\python.exe dev\check_live_trial.py` | 82 | 82 passed |
| Change detector | `.\.venv\Scripts\python.exe dev\check_detector.py` | 54 | 54 passed |
| Quality Insights | *not included in this copy* | 48 | Not included |
| AI Investigation | *not included in this copy* | 130 | Not included |
| Impact estimates | `.\.venv\Scripts\python.exe dev\check_impact.py` | 45 | 45 passed |
| Business Overview | `.\.venv\Scripts\python.exe dev\check_business_overview.py` | 110 | 110 passed |
| Saved actions | `.\.venv\Scripts\python.exe dev\check_actions.py` | 76 | 76 passed |

Six further scripts in `dev\` cover the module pages, and all of them passed in this copy: `check_acquisition.py` (63),
`check_collections.py` (63), `check_funding.py` (63), `check_servicing.py` (71), `check_underwriting.py` (74) and
`check_quality_page.py` (26). The tests that exercise saved actions use temporary files, so they do not touch your saved
actions.

**Results in this public copy.** 12 suites ran, with 858 checks: 856 passed and 2 failed. The AI brief suite passed 129
of its 131 checks, and the other 11 suites passed all 727 of theirs. These are the results for this snapshot. They are
not a claim that every historical development check can be reproduced.

**Why three baseline suites are not included.**

- **Business Opportunities (240 checks) and AI Investigation (130 checks)** compare the code with earlier development
  commits, which this copy does not contain, and they stop with an error at the first such comparison. Their baseline
  checks passed in the private development repository, but they were not verified in this one-commit copy.
- **Quality Insights (48 checks)** needs an unpublished quality-assurance file. A further lending-metrics cross-check
  (139 checks) needs the unpublished data generator. The Quality Insights page is covered here by
  `check_quality_page.py` (26 checks).

**The two failing AI brief checks.** One compares the code with an earlier development commit that this copy does not
contain. The other looks for a local, untracked preview settings file, and for a fixed list of files that may mention the
simulated-AI setting. That list predates the README rewrite. Neither failure concerns the app's behaviour.

`dev\live_brief_trial.py` is a manual script for a future live AI trial. It is **not** part of the test suites, it has
not been run, and it refuses to run while the live switch is on.

## 9. Synthetic data

**All data is synthetic.** There are no real customers, employees, companies or accounts, and any resemblance to
real people is coincidental. The business rules in the data (campaigns, underwriting, funding, servicing and collections
behaviour) are simplified prototype assumptions. They are not any real company's policy and are not compliance or legal
guidance.

- **Where:** `data/lending/` holds 15 CSV files for the lending journey (campaigns, web sessions, customers, applications,
  offers, loans, weekly account status, interactions, collections activity, complaints, account events, people, and
  quality evaluations and calibrations).
- **Period:** the data covers 26 weeks, **25 May to 22 Nov 2026**. Every reporting period ends on **22 November 2026**:
  "Latest 4 weeks" is 26 Oct to 22 Nov and "Previous 8 weeks" is 31 Aug to 25 Oct. Nothing after 22 Nov exists.
- **Produced by generator scripts:** the files were created by data-generator scripts with fixed random seeds. Those
  scripts are not part of this public copy, so the data cannot be regenerated from here. The CSV files are the data the
  app uses.

### Answer keys

The data deliberately contains planted patterns, so that a person can check whether the detector finds them on its own.
The reference lists of those patterns are **not published** in this repository, which keeps that check independent. The
application, the detector, the AI layer and the test suites never read them.

## 10. Live AI is off

- **Live AI is OFF, and no API calls are made by default.** Two things must both be true before a live request can be
  sent: the code switch `LIVE_REQUESTS_ENABLED` (currently `False`) **or** a private `.env` line that is exactly
  `OPSTRACE_LIVE_AI=1`, **and** an Anthropic API key. Neither is present in this repository: **no `.env` file exists**.
- `.env.example` shows the format and sets `OPSTRACE_LIVE_AI=0`. To use a key you would copy it to `.env` yourself.
  `.env` is ignored by Git. Never commit or share a key.
- Switching live AI on requires the project owner's explicit approval first (`docs/DESIGN.md` section 11.5, Amendment
  AI-8) and may incur charges.
- The live path has not been run against the real API, so its behaviour with a real model is **untested**. Its
  safeguards are tested offline.

## 11. Project layout

```text
app.py                        Navigation: the nine pages in five sidebar groups
views/                        The nine pages and their wording
ui.py                         Shared styles and components
*_metrics.py                  Calculations for each business area
detector.py, findings.py      Change detector and the list of findings
impact.py, realised.py        Impact estimates and realised-result rules
investigation.py              Evidence packs for each finding
ai_brief.py                   AI-brief rules, checks and the live-AI switch
actions.py                    Saved management actions
analysis.py                   Quality Insights calculations (kept unchanged by project rule)
data/                         Synthetic CSV files
dev/                          Automated tests and the manual live-trial script
docs/DESIGN.md                Full design record
.streamlit/config.toml        Streamlit settings and theme
.env.example                  Format of the private settings file (live AI off)
```

## 12. Known limitations

- **Hosted demo.** The app runs on Streamlit Community Cloud at <https://opstrace-ai.streamlit.app>. Free hosting can
  put an idle app to sleep, so the first visit after a quiet period takes longer.
- **Saved actions are temporary, shared and not private.** Action tracking on Business Opportunities saves to one local
  file, by default `state/actions.json` inside the project folder. The `state/` folder is created the first time an
  action is saved, and backups are named `state/actions_backup_<date and time>.json`. `state/` is ignored by Git.
  - **Temporary:** a hosted demo's disk is not guaranteed to last. Saved actions may be lost whenever the application
    restarts or is redeployed.
  - **Shared:** the application has no user accounts. Everyone who opens the same running application sees the same saved
    actions, and anyone can use **Download backup** or **Reset all actions**.
  - **Not private:** the application uses **synthetic demonstration data** only. Visitors must enter only fictional
    action descriptions, and nothing sensitive, personal or real.
  - The file path can be changed with the `OPSTRACE_ACTIONS_FILE` setting, which the tests use.
- **Estimates are hypotheses, not forecasts.** They assume the previous period's rate holds and treat improvement as
  straight-line.
- **Realised results cannot be shown on this dataset.** Measuring an action's result needs data after the action date,
  and the data ends on 22 Nov 2026.
- **Causes are never proven.** The app shows evidence and what to check. The "known causes" exist only because the
  synthetic data was built with planted patterns.
- **AI wording needs critical reading.** The safeguards reduce overclaiming but do not remove it.
- **Pages use different default periods** (Month to date or Last 4 weeks), so some figures differ by design.
- **Narrow screens.** At phone width (375 px), tables on Acquisition, Servicing, Collections and Quality Insights can
  make the page scroll sideways.
- **Browser console messages.** Two 404 Not Found messages have been observed in the browser console on page loads.
  Their precise source has not been conclusively established.
- **Streamlit styling.** Custom styling depends on Streamlit's page structure and may need adjusting after Streamlit
  updates.
- **Larger data would be slower.** The first page load already takes 20 to 30 seconds.

## 13. Documentation and submission materials

- **Design record:** `docs/DESIGN.md` covers the product vision, data dictionary, page layouts, the frozen detector,
  impact, realised and AI rules, and every approved amendment with its reason.
- **Kept separately from the code:** the one-page project summary, screenshots, the demo video and the capstone posts
  are maintained outside the source code. Links will be added here when they are final.

## 14. Development approach

OpsTrace AI was built step by step with an AI coding assistant (Claude Code) under human direction. The work followed a
governed, approval-controlled process, with written working rules that are kept in the private development copy:

- **Plan first.** Every step, however small, starts with a plain-English plan: what will be built, which files change,
  and how existing behaviour is protected. Nothing is built until the project owner approves it.
- **Explain before changing.** Each change is explained in beginner-friendly terms before it is made, and summarised
  with test results afterwards.
- **Rules are frozen and amended in the open.** Detector, impact and AI rules are fixed before use. Any change is
  recorded as a numbered amendment, with its reason, in `docs/DESIGN.md`.
- **Tests guard every step.** Visual and wording changes are checked against the evidence packs, request payloads and
  calculations, to show that numbers and AI safeguards did not change.
- **Separate approvals for Git.** Staging and committing are separate decisions. The exact file list is shown before
  staging, and nothing is committed without approval.
- **No live AI without approval.** Live Anthropic API usage has not been authorised or demonstrated as part of the
  current project workflow. Live AI remains OFF.

## 15. Disclaimer

OpsTrace AI is a prototype for learning and demonstration. All data is synthetic. Nothing in it is financial, credit,
legal or compliance advice, and its estimates are not forecasts.
