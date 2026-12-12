# OpsTrace AI – Lending Operations Intelligence

> **This is a prototype built on entirely synthetic (invented) data.** No real customers, company,
> employees or systems are involved, and nothing in the project connects to any real system.
> Results here say nothing about any real lender.

OpsTrace AI is a working Streamlit application that helps an operations leader in a consumer
lending business answer three questions: **what changed, where is it concentrated, and what could
it be worth?** It then helps plan an investigation into why.

## 1. The business problem

Operations leaders receive many charts and metrics but little help deciding which movements matter.
A number that moves in one week is often noise, and a genuine problem can hide among dozens of
screens.

OpsTrace AI applies fixed, written rules to the data and lists a change only when it is large
enough, measured on enough cases, sustained over several weeks and unlikely to be chance. For each
listed change it shows how big the change is, where it is concentrated, and a clearly labelled
estimate of what it may be worth.

## 2. How it works

1. **Data.** Synthetic lending data covers the customer journey: website visits, applications,
   decisions, funding, servicing contacts, collections and quality reviews.
2. **Python calculates every number.** All metrics are computed in plain Python with pandas. Screens
   only display them.
3. **The change detector applies frozen rules.** It always compares the **last 4 weeks
   (26 Oct – 22 Nov 2026)** with the **previous 8 weeks (31 Aug – 25 Oct 2026)**. A change is listed
   only if it passes all four gates:
   - *Big enough:* at least a 20% relative change (and at least 2 percentage points for rates).
   - *Enough cases:* at least 30 cases in each period (rates also need a minimum number of events).
   - *Sustained:* at least 3 of the last 4 weeks moved the same way, and the change stays large
     without the single biggest week.
   - *Very unlikely to be chance:* a statistical test suited to the type of measure, with a p-value
     below 0.01.
4. **Impact estimates** turn a finding into potential funded loan volume (or waiting time in
   case-days), always labelled as an estimate.
5. **AI Investigation** turns a finding into a structured investigation brief.

## 3. The pages

| Page | What it shows |
|---|---|
| **Business Overview** | Executive summary for the selected period (month to date, or last 4 weeks): lending funnel, six headline tiles, weekly trends and a status card for each business area. |
| Acquisition & Application, Underwriting & Decisioning, Funding, Customer Servicing, Collections & Recovery | One page for each stage of the lending journey. |
| **Business Opportunities** | The detector's findings ranked by priority. Each shows the actual change, the periods compared, the number of cases measured, the evidence, an estimate, and a what-if scenario. |
| Quality Insights | Quality-review (QA) results over the same fixed windows: poor-rating share and risk exceptions. |
| **AI Investigation** | A structured investigation brief for each finding. |

### Business Opportunities

- Estimates are **potential additional funded loan volume per 4 weeks**. They are **not** revenue,
  profit or savings, and they are not forecasts or guaranteed results.
- Where two findings share the same applications or loans, the page marks them
  **"Overlaps #N – do not add"**. Estimates must not be added together.
- Delays that do not directly cost money, such as time taken to reach a specialist, are shown in
  **case-days of waiting** (days of delay added up across cases), not in dollars.
- Actual, estimate and realised results are kept apart. Realised results need data after an action
  has been taken. This dataset ends on 22 November 2026, so none are shown.
- You can record management actions against a finding. They are stored in a local file
  (`state/actions.json`, ignored by Git) on the machine that runs the app, and they never change any
  figure. A running copy has no login, so anyone who can reach it can use this feature. Do not enter
  real or sensitive information.

### Example findings in this synthetic data

| Finding | Before → after | Cases measured | Estimate |
|---|---|---|---|
| Applicants stopping at bank and income verification | 11.9% → 18.5% | 1,183 started applications | ≈ $298k potential funded volume per 4 weeks |
| Funding success | 96.0% → 88.7% | 159 loans with a funding outcome | ≈ $153k potential funded volume per 4 weeks |
| Days to reach a specialist | 1.34 → 3.27 days | 169 routed requests and notices | ≈ 326 extra case-days of waiting |

Rates compare the last 4 weeks with the previous 8 weeks. Funding success counts only loans that
reached a final outcome (funded, failed or cancelled), and the routing figure counts only requests
already routed to a specialist.

**The two dollar estimates (≈ $298k and ≈ $153k) are not additive.** The acquisition estimate
already assumes the earlier share of approved applications that went on to be funded, which
includes funding failures, so the two partly count the same loans. Never add them together, and
never read either as revenue, profit or savings.

### AI Investigation

For a chosen finding the page builds a six-step brief:

1. Problem statement
2. Method and statistics
3. What may be driving the change (separating **confirmed** facts from **hypotheses** to test)
4. Options to test
5. Potential impact (labelled as an estimate)
6. How success would be measured

The briefs state what the data shows, suggest what to check, and say what cannot yet be tested.
They do **not** claim to determine root causes. Plain-English journey descriptions are written for
findings #1 and #2; the other findings use the general template.

## 4. Current AI status

- **Template-based briefs are active.** Each brief is written from the app's own evidence using
  fixed rules. Python inserts every number, and each brief is checked before it is shown. The page
  says so: "no AI model was used for this brief".
- **Live Claude integration is switched off, and it has not been demonstrated.** `ai_brief.py`
  contains code that would let Claude rewrite the wording while Python still supplies all figures
  and the template acts as the fallback. This is disabled in this version, and no live request has
  been demonstrated end to end. A test-only simulated-reply mode exists in `ai_brief.py`; the tests
  that use it are not part of this repository. With it off, the "Write AI brief (Claude)" button
  shows the template brief and sends nothing.
- **No API key is needed to run the app.** If you create a private `.env` file, Git ignores it. Do
  not enable live AI.

## 5. Synthetic data and its limits

- Everything in `data/lending/` is invented, including customers, employees, campaigns and
  amounts: 8,154 applications, 7,094 loans and 61,097 website sessions between 25 May and
  22 Nov 2026, plus servicing, collections and quality-review records.
- Patterns were built into the data on purpose so that the detector could be tested. Real data
  would be noisier.
- Lending rules and rates are simplified illustrations, not compliance guidance.
- The scripts used to generate this synthetic data are not part of this repository. The CSV files in
  `data/lending/` are provided as they are and cannot be regenerated from here.

## 6. Technology

Python, [Streamlit](https://streamlit.io) (user interface), pandas (calculations), Plotly
(charts), python-dotenv and the Anthropic Python SDK (used only by the switched-off live AI
option). `requirements.txt` pins every package, including its dependencies, to the versions tested
with Python 3.14.5.

## 7. Project structure

```
app.py                    Entry point and page navigation
views/                    One file per page; *_content.py files hold the wording
*_metrics.py              Metric calculations for each stage of the journey
lending_metrics.py        Shared calculations and reporting periods
detector.py               The change detector (frozen rules)
findings.py               Shares detector results across pages
impact.py, realised.py    Impact estimates; measurement of realised results (needs later data)
investigation.py          Evidence pack behind AI Investigation
ai_brief.py               Brief wording and checks; the switched-off live Claude option
actions.py                Local record of management actions
analysis.py               Quality Insights calculations
ui.py                     Shared look and feel
data/lending/             Synthetic datasets (CSV)
dev/                      Developer checks (a selection; see section 8)
assets/, .streamlit/      Logo and Streamlit settings (including server settings used for hosting)
requirements.txt          Pinned package versions
docs/DESIGN.md            Design, definitions and frozen rules (public edition: the list of
                          patterns built into the data is omitted)
```

## 8. Run it locally

You need **Python 3.11 or newer** (the pinned pandas and Streamlit require it). The project was
developed and tested on **Windows with Python 3.14**. Other systems and versions have not been tested.

In PowerShell, from the project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Then open <http://localhost:8501>. This repository's `.streamlit/config.toml` does not restrict the
address, so Streamlit's default applies and the app may also be reachable from other devices on
your network. To restrict it to your own computer, add `--server.address localhost` to the last
command. The first page load runs the detector and can take several seconds. Use the sidebar to
move between pages.

### Local use and hosted deployment

This README describes running the prototype on your own computer. The pinned `requirements.txt` and
the `.streamlit/config.toml` (headless mode, no usage statistics, no address restriction) are set up
so the app can also be deployed to a hosting service. This README gives no hosted address and does
not promise that a hosted copy is available. Behaviour on a hosted copy, including saved actions,
has not been verified. Please do not change `requirements.txt` or `.streamlit/config.toml` without
checking the effect on any deployment.

### Developer checks

The scripts in `dev/` are a selection of the checks written during development. They check
calculations and wording without a browser. The development history they were originally compared
with is not part of this repository, so checks that depended on it, checks that depended on the
data-generation scripts, and checks that depended on other files left out of this repository, are
not included. **No pass result is claimed for any of them here; results can differ by machine and
setup.**

| Group | Checks | What to expect |
|---|---|---|
| Needs Git and a commit | `check_acquisition`, `check_actions`, `check_collections`, `check_detector`, `check_funding`, `check_impact`, `check_quality_page`, `check_servicing`, `check_underwriting` | Compare the working files with the latest commit (`HEAD`) and the repository status, so they only run in a Git clone that has a commit and no uncommitted changes. `check_actions` also expects `state/` to be ignored by Git and compares `docs/DESIGN.md` with its committed copy. They are intended to be runnable in such a clone. |

Other things to know:

- `check_actions`, `check_detector` and `check_impact` also read `docs/DESIGN.md` and compare its
  wording or rules with the code.
- Most checks call Git at `C:\Program Files\Git\cmd\git.exe`, the default location of Git for
  Windows.

For example, from a Git clone with no uncommitted changes:

```powershell
.\.venv\Scripts\python.exe -B dev/check_detector.py
```

## 9. Known limitations

- Synthetic data only. Findings show **what** changed and **where**, not proven causes.
- Estimates assume the previous level could be restored. They are hypotheses for discussion.
- One fixed detection window (last 4 weeks against the previous 8 weeks).
- Richer investigation briefs exist for findings #1 and #2 only.
- Outcomes after an action cannot be measured, because the data ends on 22 November 2026.
- A single-user prototype: no login and no database. A running copy can be used by anyone who can
  reach it. Actions are saved in a local file on the machine running the app.
- The finding cards mark overlaps within their own list (for example #2 with #10, and #7 with
  #16). They do not mark the overlap between the acquisition (#2) and funding (#7) estimates, so
  do not add those two.
- Behaviour on a hosted copy has not been verified.
- Live Claude briefs are not enabled.
- Tested on Windows only.

## 10. Possible future work (ideas, not commitments)

- Evaluate live AI wording under controlled approval and spending limits.
- Write richer briefs for the remaining findings.
- Measure realised results once data after an action exists.
- Connect to other data sources.

## 11. Licence

No licence has been chosen. All rights are reserved by the author until one is added.
