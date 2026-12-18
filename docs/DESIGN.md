# OpsTrace AI – Lending Operations Intelligence: Design

Status: approved Phase 1 design (data model) and approved product layout
(sections 8–11, approved after the Navy & Teal mockup review); visual design updated
to the approved Blue & Violet direction (section 9.1).
Checkpoint before this redesign: commit `f0dd41e` (Step 2 QA dashboard).
Visual references:
- `docs/mockups/opstrace_blue_violet_preview.html` – current approved look (Business
  Overview; figures from the pre-Step-4b rolling view, kept as the approved snapshot).
- `docs/mockups/opstrace_design_system.html` – internal design-system reference (not part of the app).
- `docs/mockups/opstrace_navy_teal_mockup.html` – page layouts for Business Opportunities and
  AI Investigation; its Navy & Teal colours are **superseded** by Blue & Violet.

> **Synthetic data notice.** Everything described here uses entirely synthetic
> (made-up) data for a fictional US unsecured personal lending company. Names,
> IDs, campaigns, rules, rates and patterns are prototype assumptions. They do
> not represent any real company's policy, process, people, customers or
> performance. Lending rules described here are simplified illustrations, not
> compliance or legal guidance.

---

## 1. Product vision

OpsTrace AI helps a lending company's leadership and operations teams
understand:

- how customers enter the lending journey;
- how many visitors start and complete applications;
- how many applications are approved, declined or pending;
- how many approved customers accept offers and get funded;
- how efficiently funded loans are serviced;
- how accounts move into delinquency and collections;
- what operational problems are affecting performance; and
- what actions could improve business and operational outcomes.

It is a **decision-support** product, not only a reporting dashboard: for each
important problem it shows the evidence, the likely contributing factors, a
proposed action, an estimated business impact with stated assumptions, and how
success will be measured.

QA (Quality Insights) is one important module, not the whole product.

---

## 2. Architecture (four layers)

```
 1. Synthetic data      CSV files, one per dataset (data/lending/)
        ↓
 2. Calculations        One Python file per business area works out its metrics
        ↓
 3. Findings & briefs   One shared change detector + the investigation brief writer
        ↓
 4. Screens             One page per menu item; pages display, never calculate
```

- The answer key sits outside all four layers. Only test scripts read it.
- The AI receives calculated summaries (an "evidence pack"), never the raw
  dataset and never the answer key.

---

## 3. Datasets (data dictionary)

New data goes in a new folder, `data/lending/`. The existing
`data/qa_evaluations.csv` and `data/ANSWER_KEY.md` stay untouched until a
switch is approved.

"One row =" states exactly what each row counts.

| # | Dataset | One row = | Important columns |
|---|---|---|---|
| 1 | people | one employee | Employee_ID, name, role (Agent, Supervisor, QA Evaluator, Calibration Lead), team (Collections, Customer Servicing, Application Support, Quality Assurance), supervisor |
| 2 | campaigns | one marketing campaign | Campaign_ID, name, source (Prescreened direct mail, Email, Digital ads, Partner, Organic), start and end dates |
| 3 | campaign_weekly | one campaign in one week | Campaign_ID, week, invitations mailed/sent, audience size |
| 4 | web_sessions | one website visit | Session_ID, Campaign_ID (blank = direct), date, device (Desktop, Mobile), landing page, application started? |
| 5 | customers | one person | Customer_ID, state, credit tier band, income band, employment type |
| 6 | applications | one loan application | Application_ID, Customer_ID, Session_ID, Campaign_ID, start date, last step reached, submitted?, decision, decision reason, decision date, verification needed (income, identity, bank), manual review?, review start/end dates |
| 7 | offers | one loan offer shown | Offer_ID, Application_ID, amount, term, rate band, result (Accepted, Rejected, Expired) |
| 8 | loans | one loan: a new loan from an accepted offer (Funded, Failed, Cancelled, In progress) or an existing-portfolio loan | Loan_ID, Loan Source (New (in window) / Existing portfolio), Application_ID, Offer_ID, Customer_ID, approval date, funding date, funded amount, disbursement method, funding status, failure or cancellation reason, autopay? Existing-portfolio loans have no application, offer or customer record. |
| 9 | account_status_weekly | one loan in one week | Loan_ID, week, days past due, delinquency bucket (Current, 1–30, 31–60, 61–90, 90+), balance |
| 10 | interactions | one customer contact | Interaction_ID, Loan_ID (or Application_ID), date, team, agent, channel, contact reason, resolved?, resolution time, repeat contact? |
| 11 | complaints | one complaint | Complaint_ID, Interaction_ID, Loan_ID, category, date, days to resolve |
| 12 | collections_activity | one collection attempt | Activity_ID, Loan_ID, date, bucket, attempt type (call, text, email), reached customer?, outcome, promise amount and date, promise kept?, amount paid |
| 13 | account_events | one special account event | Event_ID, Loan_ID, date, type (assistance request, bankruptcy notice, deceased notification, debt-management company, dispute), routed to specialist?, days to route |
| 14 | qa_evaluations | one QA review | all 24 existing QA columns, plus Interaction_ID, Loan_ID, QA Evaluator, disputed?, dispute outcome |
| 15 | qa_calibrations | one competency or risk item on one calibrated evaluation | Calibration_ID, Evaluation_ID, Evaluator_ID, Calibration_Lead_ID, item, original rating, calibration rating, variance, outcome, final agreed rating (full detail in section 3.1) |

Deliberately left out of version 1:

- individual loan payments (only collection payments are recorded);
- one row per mailed letter (weekly totals per campaign instead); and
- real credit scores (broad bands such as Tier A–D only).

### 3.1 QA calibration design

**Purpose.** Calibration checks whether QA evaluators score consistently. It
is separate from a *dispute* (an agent challenging their own score), which
stays in `qa_evaluations` (disputed?, dispute outcome).

**The process being modelled (synthetic):**

1. A QA evaluator completes an evaluation of a customer interaction
   (a row in `qa_evaluations`).
2. A Calibration Lead independently reviews the same interaction and
   re-scores every competency and risk item without seeing the original.
3. The two sets of ratings are compared item by item: 6 competencies (CTQ)
   and 6 risk items.
4. Each difference is discussed, a reason and decision are recorded, and a
   final agreed rating is set where applicable.

**Sampling assumption.** About 5% of evaluations are calibrated (roughly 2
per evaluator per week), giving about 280 calibrated evaluations. Each one
produces 12 rows (6 competencies + 6 risk items), about 3,400 rows in total.
Agreeing items are recorded too, because agreement rates need them in the
denominator. Roles: about 4 QA Evaluators and 1 Calibration Lead, all in
`people`.

**One row = one competency or risk item on one calibrated evaluation.**

| Field | Meaning | Values |
|---|---|---|
| Calibration_ID | One calibration session (one evaluation) | `CAL-000123` |
| Evaluation_ID | Link to the original QA evaluation | `EVAL-…` (must exist in `qa_evaluations`) |
| Evaluator_ID | Who did the original evaluation | Employee_ID (must match the evaluation) |
| Calibration_Lead_ID | Who re-scored it | Employee_ID |
| Calibration Date | When the session took place | date, on or after the review date |
| Item Type | Which part of the form | Competency, Risk Item |
| Item Name | Which competency or risk item | one of the existing 6 CTQ categories or 6 risk items |
| Original Rating | Evaluator's rating | Competency: 1, 2, 3 · Risk item: Pass, Fail, N/A |
| Calibration Rating | Calibration Lead's rating | same values |
| Match | Did they agree? | Agree, Disagree |
| Variance | Size and direction of a competency difference | Original − Calibration: −2 to +2. Positive = evaluator scored *more generously*. Blank for risk items. |
| Disagreement Type | Kind of risk-item difference | Missed fail (evaluator Pass, lead Fail), Over-marked fail (evaluator Fail, lead Pass), Applicability difference (N/A vs Pass/Fail). Blank when agreeing or for competencies. |
| Variance Reason | Why they differed | Guideline interpretation, Evidence missed in the interaction, Applicability misjudged, Rating-scale misunderstanding, Documentation not checked, Data entry error. Blank when agreeing. |
| Calibration Outcome | What was decided | Agreed – no change; Original rating upheld; Calibration rating adopted; Compromise rating (competencies only); Escalated – guideline clarification needed |
| Final Agreed Rating | Rating after discussion | Same value set. Equals the original when they agreed; blank while escalated. |
| Decision Notes | Short synthetic note of the discussion | free text, e.g. "Payment date not documented in notes" |

**Preserving the existing QA data.** `qa_evaluations` keeps the evaluator's
original ratings, exactly as today, so the existing QA dashboard and its
numbers do not change. The effect of calibration is shown separately (for
example "score after calibration"), calculated from Final Agreed Rating. It
is not written back into `qa_evaluations`.

**Calibration metrics.**

| Metric | Calculation | Notes |
|---|---|---|
| Item agreement rate | items where Match = Agree ÷ items compared | Risk items where both said N/A are excluded, so easy agreements do not inflate the rate |
| Full-evaluation agreement rate | calibrated evaluations with no disagreements ÷ calibrated evaluations | stricter, evaluation-level view |
| Average score variance | average of Variance across competency rows | shows direction: above 0 = evaluators more generous than the lead |
| Average absolute variance | average of the size of Variance, ignoring direction | shows how far apart, whatever the direction |
| Evaluation Score difference | evaluator's Evaluation Score − lead's Evaluation Score (average of 6 competencies) | in score points (scale 1.00–3.00) |
| Risk-item agreement rate | risk items in agreement ÷ risk items compared | per item; missed fails also counted separately |
| Missed-fail count | risk rows with Disagreement Type = Missed fail | most serious: a missed fail means the Final Score should have been 0 |
| Resolution mix | share of each Calibration Outcome among disagreements | e.g. how often the lead's rating was adopted |

The existing small-sample rule applies: a warning when fewer than 30 items
(or calibrated evaluations, for evaluation-level metrics) are behind a number.

**How the Calibration view displays it.** It lives as a **Calibration** tab
inside Quality Insights, next to the existing QA trend view (unchanged).
Filters: period, evaluator, Calibration Lead, item type, item, outcome.

| Display | What the user sees |
|---|---|
| KPI cards | item agreement rate, full-evaluation agreement rate, average score variance (with direction), missed fails, calibrated evaluations |
| Evaluator-wise comparison | bar chart per evaluator: agreement rate and average variance (left = stricter, right = more generous than the lead), with counts and small-sample warnings |
| Competency-wise variance | bar chart per competency: disagreement % and average variance; optional evaluator × competency grid to show where each evaluator differs |
| Risk-item agreement | bar chart per risk item: agreement %, split by missed fail / over-marked fail / applicability difference; missed fails in red |
| Trend | line chart: weekly item agreement rate |
| Calibration decision log | table, newest first: date, Evaluation_ID, evaluator, lead, item, original, calibration, final agreed, reason, outcome, notes; filterable, with escalated items highlighted in amber |

**How pattern Q3 appears here.** One evaluator shows a positive average
variance (more generous than the lead) and a lower agreement rate than the
other evaluators, mostly from rating-scale and guideline-interpretation
reasons. The exact planted numbers go in the answer key only.

---

## 4. How the datasets connect

```
campaigns ─ campaign_weekly
    │
web_sessions ──→ applications ──→ offers ──→ loans ──┬──→ account_status_weekly
                     │                               ├──→ collections_activity
                customers                            ├──→ account_events
                                                     └──→ interactions ──┬──→ complaints
                                                                         └──→ qa_evaluations ──→ qa_calibrations
people (agents, supervisors, evaluators) links to interactions,
collections_activity and qa_evaluations
```

Tracing one customer journey from a Loan_ID:

- backwards: loan → offer → application → website visit → campaign;
- forwards: loan → weekly status → contacts → complaints → collection
  attempts → QA reviews of those contacts.

---

## 5. Avoiding double counting

1. **Count each thing from the file that owns it.** Applications from
   `applications`; complaints from `complaints`, not from contacts.
2. **Count distinct IDs.** "Applications" = distinct Application_IDs;
   "customers" = distinct Customer_IDs (one customer can apply twice).
3. **One date decides the period for each metric.** Visit date for visitors,
   start date for applications, decision date for approvals, funding date for
   loans.
4. **Repeat contacts** are flagged on the later contact only.
5. **Snapshot metrics** (pending applications, delinquency) are measured as of
   the end of a week and never added up across weeks.
6. **QA reviews do not inflate contact counts.** A reviewed contact is still one
   contact; the review lives in its own file.

---

## 6. Key assumptions (synthetic)

- Same 26-week window as the existing QA data: 25 May – 22 Nov 2026.
  Comparison: last 4 weeks (26 Oct – 22 Nov 2026) vs previous 8 weeks
  (31 Aug – 25 Oct 2026).
- A journey from visit to funding takes days, not weeks, so comparing
  same-period counts is a fair approximation.
- The data includes loans funded before the window, so servicing and
  collections have volume from the first week.
- Rough sizes: about 60K website visits → 9K applications started → 6K
  completed → 2.4K approved → 1.9K funded; about 18K servicing contacts; about
  5–6K QA reviews.
- The existing 6 supervisors and 54 agents are reused. Raymond Ortiz's team
  becomes Application Support; the Customer Service teams handle servicing; the
  Collections teams handle collections.
- **Fairness rule:** demographic details are never used in synthetic approval
  decisions and never shown as an approval breakdown.
- A fixed random seed makes the data identical every time it is generated.

---

## 7. Planted problem statements

Recorded in a new answer key for testing. The app and the AI never read it.

| Area | # | Pattern the app should find |
|---|---|---|
| Acquisition & Application | A1 | Abandonment at the income & bank details step rises sharply, mainly on mobile |
| | A2 | One direct-mail campaign gets visitors but converts to applications at about half the normal rate |
| Underwriting & Decisioning | U1 | Pending applications build up, mainly waiting on income verification |
| | U2 | Manual-review turnaround rises from about 1.5 to about 3.5 days |
| Funding | F1 | Approval-to-funding time lengthens for one disbursement method |
| | F2 | Funding failures (bank details rejected) increase |
| Customer Servicing | S1 | Repeat contacts about autopay rise: enrollment is not completing |
| | S2 | Payment-date complaints increase, concentrated in Chat |
| Collections & Recovery | C1 | Delinquency is higher for loans from one campaign/month (traceable back through the journey) |
| | C2 | Promise-to-pay kept rate drops in the 31–60 days-late bucket |
| | C3 | Assistance-program requests rise, and routing to specialists slows |
| Quality Insights | Q1 | Account Documentation failures on one servicing team overlap with S1 (linked, not proven to cause) |
| | Q2 | Weaker Negotiation and Education skills in Collections coincide with C2 |
| | Q3 | One QA evaluator scores more generously than the calibration lead |
| | Q4 | Issue Diagnosis improves across the whole Application Support team (Raymond Ortiz) over the final 8 weeks (an improvement, not a problem; carried over from the original QA Pattern 3) |

**Traps** (should be labelled "inconclusive", not "problem"):

| Area | # | Trap |
|---|---|---|
| Underwriting & Decisioning | T1 | A one-week spike in fraud declines |
| Underwriting & Decisioning | T2 | The partner-referral approval rate falls, but on fewer than 30 decisions |
| Customer Servicing | T3 | Fee complaints rise sharply, but on very few complaints (fewer than 30) |
| Quality Insights | T4 | A one-week spike in Chat Consumer Authentication failures (carried over from the original QA Pattern 4) |
| Quality Insights | – | Unplanned changes in supervisor exception rates (rises or falls) that happen by chance |

Where a pattern sits on a small sample (F2, S2, Q4), it is planted as a **fixed share** rather
than a per-record chance, so the result does not depend on luck. The answer key explains, for
each pattern and trap, how it was planted.

---

## 8. Navigation and page responsibilities

Nine pages in five sidebar groups. The same menu appears on every page.

| Group | Page | Responsibility |
|---|---|---|
| Overview | 1. Business Overview | Executive business performance: how the lending business is doing. **Actual figures only.** |
| Lending origination & funding | 2. Acquisition & Application | Visits, campaigns, application starts, completion and drop-off |
| | 3. Underwriting & Decisioning | Decisions, approvals, pending work, manual-review turnaround |
| | 4. Funding | Accepted offers to money paid out: speed, success and failures |
| Customer & portfolio management | 5. Customer Servicing | Contacts, repeat contacts, resolution and complaints |
| | 6. Collections & Recovery | Delinquency, collection effectiveness, promises, assistance |
| Business improvement | 7. Business Opportunities | One place to identify, prioritise and evaluate improvements: ranked opportunities, what-if scenarios, action tracking |
| Quality & intelligence | 8. Quality Insights | QA performance: the existing QA dashboard calculations, restyled |
| | 9. AI Investigation | Detailed six-step investigation of one selected problem |

How the improvement pages connect:

- Business Overview → links to Business Opportunities (it never repeats the problem cards or the what-if).
- Business Opportunities → each opportunity opens its details, its what-if scenario and its AI Investigation.
- AI Investigation → links back to the opportunity and to its what-if scenario.
- Module pages (2–6, 8) give the detailed analysis for their own area and may show
  that area's opportunities; the Overview summarises across the organisation.

---

## 9. Visual identity and page layouts

Approved direction: **Blue & Violet** – a premium enterprise look: near-black navy
background, deep navy panels, electric blue and violet accents, subtle blue-tinted
borders. It replaces the earlier Navy & Teal direction (layouts unchanged). The
direction was inspired by reference screenshots; no other company's logo, branding,
wording, figures or screens were copied. Implemented in `.streamlit/config.toml`
(solid theme colours) and `ui.py` (gradients, sizes and components).

### 9.1 Visual standard

| Use | Colour |
|---|---|
| Page background | near-black navy `#07080F` (soft blue/violet glow at the edges) |
| Sidebar | `#090B15`, 244px wide |
| Cards and panels | `#0E1224` (raised: `#141A33`), thin blue-tinted borders, 10px corners |
| Primary text / secondary / muted | `#ECEEFA` / `#AEB4D0` / `#7D84A8` |
| Brand gradient (page title, active menu item, primary actions) | electric blue `#5B7CFF` → violet `#8B5CF6`, used selectively |
| Chart series (checked for colour-vision deficiency on the card colour) | 1st series electric blue `#5B7CFF`; 2nd series orchid `#D36AB0` only when comparing. Violet is a brand accent, never a series colour (blue + violet fails the check). |
| Chart period shading | comparison period grey; current period violet tint |
| Improvement / deterioration | green `#34D399` / red `#F2637A` (always with an arrow or a word) |
| Needs attention (detected issues only) | amber `#F5A65B` |

Typography and density (checked at 1440px and 1280px, 100% browser zoom):

- Page title 19px (gradient); section titles 14px; body text 13px; labels and secondary text 12px; nothing smaller than 11px (sidebar group headings).
- All five sidebar group headings on one line; all nine menu labels unclipped.
- KPI labels of 2–4 words; one prominent number (24px); one change line underneath. No sparklines in KPI tiles.
- Change indicators follow business meaning: lower delinquency is green; lower approvals are red.
- Business Overview layout at 1280px and wider: 6 KPI tiles in one row, 5 funnel stages in one row, both weekly charts side by side, business-area cards 4 + 3. Only below 1100px do grids drop to fewer columns.
- A "Synthetic data" badge on every page.
- Design-system demonstrations (colour samples, sample actual/estimate/realised panels, sample charts) live only in `docs/mockups/opstrace_design_system.html` and `dev/component_preview.py`, never on an app page.
- Some styles rely on Streamlit's internal page structure (sidebar width, menu highlight, gradient title). If a future Streamlit version changes it, those styles fall back to the plain theme colours without breaking the page.

Actual, estimate and realised are always visually distinct:

| Kind | Meaning | Style |
|---|---|---|
| **Actual** | Measured from the data | Solid card, normal text |
| **Estimate** | Hypothetical, from stated assumptions | Dashed violet outline, labelled "estimate" |
| **Realised** | Measured from the data after an action is implemented | Green outline, labelled "realised" |

### 9.2 Business Overview (executive business performance)

```
┌ Business Overview   Month to date: 1–22 Nov 2026 · vs 1–22 Oct 2026   [Period ▾]      Synthetic data ┐
│ INSIGHT CARDS: Business movement · Biggest concern · Biggest opportunity  (each card is a link)    │
├──────────┬──────────┬──────────┬───────────────┬──────────────────┬────────────────────────────────┤
│ Apps     │ Approval │ Loans    │ New loan      │ Outstanding      │ 30+ days past due              │
│ started  │ rate     │ funded   │ funding       │ principal        │                                │
├──────────┴──────────┴──────────┴───────────────┴──────────────────┴────────────────────────────────┤
│ LENDING FUNNEL  Visits → Started → Completed → Approved → Funded (one number each; conversion and   │
│                 change between stages: see MR-1)                                                   │
├───────────────────────────────────────────────┬────────────────────────────────────────────────────┤
│ Loans funded per week (26 weeks)              │ 30+ days past due (26 weeks)                       │
├───────────────────────────────────────────────┴────────────────────────────────────────────────────┤
│ PERFORMANCE BY BUSINESS AREA: 7 compact cards, 2 measurements each, link to the area's page        │
│ Acquisition · Underwriting · Funding · Portfolio health · Collections · Customer servicing · Quality│
└────────────────────────────────────────────────────────────────────────────────────────────────────┘
```

KPI definitions (the definitions do not change with the reporting period; only the
period and the measurement basis do - see section 9.6):

| KPI | Definition | Kind | Basis: Month to date | Basis: Last 4 weeks |
|---|---|---|---|---|
| Applications started | Applications started in the period | Flow | Total for the period | Per week |
| Approval rate | Approved ÷ decided applications (approved + declined) in the period, labelled "of decided applications"; applications awaiting a decision are shown separately (Amendment MR-1) | Rate | Rate | Rate |
| Loans funded | New loans funded in the period | Flow | Total for the period | Per week |
| New loan funding | Funded amount of new loans in the period (period shown) | Flow over a period | Total for the period | Total for the last 4 weeks (change on the weekly rate) |
| Outstanding principal | Sum of balances of active loans in the latest weekly snapshot on or before the period end (date shown) | Point-in-time balance | Balance: 22 Nov vs 18 Oct | Balance: 22 Nov vs 25 Oct |
| 30+ days past due | Share of active loans more than 30 days past due | Rate | Average of the weekly snapshots in each period | Average of the weekly snapshots in each period |

The Loans funded tile also shows the number of new loans still in progress at the
data cut-off (e.g. "+40 still in progress"), separately from the funded count.

**Amendment MR-1 (metric reconciliation, approved after the CEO-readiness review).** The same metric
name now means the same thing on every page, and every conversion follows one defined group.
*Reason:* the review found the Business Overview using different groups from the module pages for the
same names (start → complete 57.1% vs 56.7%; approval rate 33.8% vs 36.8%), and its Approved → Funded
step (−28.3 pts month to date) mixed loans approved in different periods with very recent approvals
that had not had time to fund. The funnel **stage counts are unchanged** (events dated in the period);
the percentages between them are:

| Step | Name shown | Definition |
|---|---|---|
| 1 | Visits → Started | Of website visits in the period, the share whose visit started an application. Linked by the visit's Session_ID (verified: every application carries the Session_ID of exactly one visit, on the same day) |
| 2 | Started → Completed | Of applications started in the period, the share submitted (the Acquisition and detector definition) |
| 3 | Approval rate (of decided applications) | Approved ÷ (approved + declined), decisions dated in the period (the Underwriting, detector and impact definition). A rate among decided applications, **not** a conversion of all completed applications; applications awaiting a decision (submitted, not yet decided on the period's last day = Underwriting's "Pending now") are shown separately |
| 4 | Approved → Funded (10-day) | Of the approvals decided in the period that are at least 10 days old on the reporting date, the share funded within 10 days of approval. Fewer than 30 such approvals: not shown ("not enough mature approvals yet") and never chosen as the largest drop. All approvals of the period are also shown as funded · in progress · not funded (no accepted offer yet, failed or cancelled) |

*Why 10 days:* 90% of funded loans fund within 6 days of approval, which leaves room for the offer to
be accepted; younger approvals are left out so a recent period is never compared with a mature one.
Because each percentage follows its own group, a percentage is **not** one stage count divided by the
previous one; the funnel's subtitle, step captions ("of decided · N awaiting", "funded within 10 days")
and a footnote say so. Example, month to date (1–22 Nov vs 1–22 Oct 2026): Started → Completed 57.1% →
**56.7%**; Approval rate 33.8% → **36.8%** (70 awaiting decision); Approved → Funded 54.8% (−28.3 pts)
→ **64.1% (−13.4 pts)**, from 50 of the 78 approvals decided 1–12 Nov vs 179 of 231. The Biggest concern
card and the brief name the step by its own name. Not changed: the detector (section 11.1), the impact
estimates (11.2), the source data and the AI investigation rules.

Implementation (Step 5): `views/business_overview.py` (page), `views/business_overview_content.py`
(tile, brief and card content from calculated figures), `lending_metrics.overview()` and
`lending_metrics.brief_facts()` (figures). **Step 9c:** `findings.py` runs the change detector
(`detector.py`, unchanged) once and keeps the result, shared with the Business Opportunities page;
`business_overview_content.area_status()` and `opportunity_message()` turn that result into the card
labels and the brief message (wording only, no new calculations).

- **Period selector:** top-right of the header (Month to date | Last 4 weeks), remembered for the
  session and shared with the module pages; the header names the active and comparison periods.
- **Executive brief** (calculated figures only; no causes, recommendations or estimates):
  - Business movement: loans-funded change and 30+ days past due change, with the period basis.
  - Biggest concern: the funnel step whose conversion fell the most (in points), named by the step's
    own name (Amendment MR-1); "No funnel stage fell" when none did.
  - Biggest opportunity (Step 9c): the change detector's top-ranked problem (section 11.1), facts
    only, for example "Days to route to a specialist: 1.34 days → 3.27 days (+1.93 days; last 4 weeks
    vs previous 8; top-ranked of 17 problems)." When no problem meets every rule: "No problem meets
    every detection rule (last 4 weeks vs previous 8)." No causes, recommendations or money
    estimates.
- **Insight cards (Phase 1A, presentation only):** the three brief messages above are shown as three
  clickable cards (`business_overview_content.insight_cards()` selects the figures;
  `ui.insight_cards()` draws them). The figures, definitions and periods are unchanged.
  - Each card shows the movement as a large figure, the metric name under it, and the comparison as a
    smaller detail. Colours: red or green for the loans-funded movement (by direction), amber for the
    biggest concern, violet for the opportunity.
  - Business movement: for example −46% · Loans funded · 103 vs 192 (selected period), plus a "Weekly funding
    trend" line chart of the last 12 weekly loans-funded totals (the same series as the weekly chart
    below; identical in both periods), with the latest week called out and each week's value on hover.
  - Biggest concern: the largest funnel drop in points, its current conversion, and "Funnel conversion
    by stage": the four step percentages of Amendment MR-1 and their changes as labelled horizontal bars
    (rates, not volumes; the approval bar reads "Approval (of decided)"), with the largest drop
    highlighted and a caption on what the approval and funded steps measure.
  - Biggest opportunity: the detector's top problem, its before → after, and a "Detection window"
    line whose tooltip explains the fixed window. Below it, at the bottom-right, its rank on Business
    Opportunities ("#1 of 17"; informational text with no link of its own). The whole card is the
    link to Business Opportunities, marked by a plain → arrow at the top-right (no separate text
    action; screen readers announce "View Opportunities").
  - Clicking a card (or pressing Enter on it) opens: Business movement → Funding, Biggest concern → the
    page that owns the dropped step, Biggest opportunity → Business Opportunities; the selected period
    is kept. The separate "View opportunities →" link was removed.
- **Page title:** "Business Overview" uses a larger title (27px instead of the app's 19px; same
  gradient and weight; `page_header(large=True)`, this page only). It never breaks mid-word. The
  Synthetic data badge sits right after the reporting-period text, and the header is vertically
  centred with the period selector. On phone screens the reporting period moves to its own line
  below, and the badge stays beside the title when it fits, otherwise on its own line between them.
- **Phone screens (520px or narrower), Business Overview only:** the insight cards stack; the six KPI
  tiles show two per row; the lending funnel stacks its five stages vertically, with each step's
  conversion and change between them. Desktop (6 tiles, one-row funnel) and tablet (3 tiles) layouts
  are unchanged, and other pages keep their own layouts (`kpi_row(phone_columns=2)` and
  `funnel(phone_stack=True)` are opt-in).
- **Business-area cards:** each card carries an Attention or Stable label (Step 9c). Attention = at
  least one detector problem in that area; Stable = none. Watch-list items and improvements do not
  count. The Portfolio health card uses the detector's "Portfolio" area.
  - **Fixed window:** the labels always use the detector's fixed comparison, last 4 weeks vs
    previous 8 weeks (26 Oct–22 Nov 2026 vs 31 Aug–25 Oct 2026). They do not depend on the
    reporting-period selector, so they stay the same when the period changes, while the figures on
    the cards follow the selected period. A note under the section title says so.
  - Links to each area's page are unchanged. The Quality card follows the selected period, while
    the Quality Insights page keeps its own fixed rolling windows, so its link reads "Quality
    Insights (last 4 weeks)".
- **No channel filter** for now (its meaning is not yet defined).

No problem cards, recommendations or what-if on this page.

**Amendment EX-1 to 9.2 (executive summary; approved M2).** The rules above stay word for word, except
that this amendment allows the executive summary below in addition to the executive brief and the
insight cards, and replaces the closing sentence "No problem cards, recommendations or what-if on this
page." with: "No what-if, money estimates or problem cards on this page; the executive summary may
list findings as described below." Figures, definitions, periods and the change detector are unchanged.

1. **Place.** A compact panel, "Executive summary", directly under the page header and above the three
   insight cards, which are kept (point 7).
2. **A. What happened (ACTUAL, selected period).** Loans funded and new loan funding, each with its
   change against the comparison period, on the KPI tiles' own basis (month to date: totals; last 4
   weeks: loans funded a week, new loan funding for the 4 weeks). Link: Funding.
3. **B. What moved at the same time (ACTUAL; not proof of cause).** A fixed set, always shown in this
   order whatever its direction, worded with direction only (rose, fell, unchanged), on two lines:
   - **In the period** (the selected period, against its comparison period): Started → Completed
     (Amendment MR-1); decisions a week; funding success (of loans reaching a final outcome).
   - **On <reporting date>** (point-in-time counts): applications awaiting a decision, with the count on
     <comparison end date> in brackets; loans still in progress at the data cut-off, without a
     comparison (none is calculated for this page).
   Links: Acquisition, Underwriting, Funding.
4. **C. Needs management attention (detection window; FOR REVIEW).** The change detector's findings in
   the Acquisition, Underwriting and Funding areas (the stages every funded loan passes through), in
   their existing rank order, skipping any finding that shares cases with one already listed (9.3.2,
   including Amendment MR-2a), at most three. Each shows its number, its approved headline and its
   approved management focus (Amendment MR-2b), word for word; then, when it shares cases with findings
   not listed, the line "Related: #N shares cases with this finding · on Business Opportunities"
   (numbers from the existing overlap lookup). Each links to Business Opportunities. When fewer qualify,
   fewer are shown; when none qualify: "No Acquisition, Underwriting or Funding finding passed every
   detection rule in this detection window." Findings from other areas are never added to fill the
   space. The ranking itself is not changed.
5. **Periods and dates (never typed in).** Row A and the first line of row B carry the selected
   period's label (lending_metrics.reporting_period). <reporting date> is the selected period's last day
   and <comparison end date> the comparison period's last day, both from the same period logic; loans in
   progress are counted at the data cut-off (the period's as-of date). Row C carries "Detection window
   (last 4 weeks vs previous 8 weeks): <last 4 weeks> vs <previous 8 weeks>", derived from the change
   detector's own weeks (detector.LAST_WEEKS, detector.PREVIOUS_WEEKS) and the data's first week; it
   does not follow the period selector. With today's data: 22 Nov 2026; 22 Oct (month to date) or 25 Oct
   (last 4 weeks); 26 Oct–22 Nov 2026 vs 31 Aug–25 Oct 2026.
6. **Evidence and causality.** Every figure is selected from figures Python already calculates
   (lending_metrics.overview(), the change detector's findings, the existing overlap lookup); nothing is
   recalculated and no AI is used. Fixed sentence templates; no cause words (the 11.4 list); no
   hypotheses; no money estimates (they stay on Business Opportunities, 11.2). The panel ends with:
   "Movements shown together are not proof that one caused another. The findings listed do not measure
   how much of the change each one explains; causes are investigated in AI Investigation."
7. **Insight cards.** The three insight cards stay as described above. Presentation only: the Biggest
   opportunity card shows the finding's approved headline (MR-2b) with the measure name in small text;
   its selection (the detector's top-ranked problem) is unchanged.
8. **Tests.** Every figure in the panel equals its source figure, in both periods; every date equals its
   source (reporting date, comparison end date, detection window) and the detection window is the same in
   both periods; no cause words; every link opens the right page; row C follows point 4 (fewer, or the
   empty sentence, when fewer qualify); the detector's findings, numbering, overlaps and estimates are
   unchanged.

### 9.3 Business Opportunities (improvement workspace)

```
┌ Business Opportunities                                        [Area ▾] [Sort ▾] Synthetic data ┐
│ Opportunities · High priority · Largest estimated gain (estimate) · Actions implemented       │
├───────────────────────────────────────────────────────────────────────────────────────────────┤
│ RANKED TABLE: # · Opportunity · Evidence (actual) · Priority · Contributing factor             │
│               (Confirmed / Hypothesis) · Proposed solution · Full opportunity (estimate) · ▸  │
├───────────────────────────────────────────────────────────────────────────────────────────────┤
│ OPPORTUNITY DETAILS: Evidence (actual) · Full opportunity (estimate) · Assumptions            │
├───────────────────────────────────────────────────────────────────────────────────────────────┤
│ WHAT-IF: Selected scenario · Current baseline (actual) · Projected outcome · Incremental impact│
│          + why it differs from the full opportunity · ▸ Assumptions and calculation           │
├───────────────────────────────────────────────────────────────────────────────────────────────┤
│ ACTION TRACKING: Proposed → Approved → Implemented → Realised improvement                     │
└───────────────────────────────────────────────────────────────────────────────────────────────┘
```

- Each row: short title, one key metric and comparison, priority, one-line factor, one-line solution, one headline impact with its period.
- Detailed evidence, calculations and assumptions live in the details view and the expandable assumptions panel.
- "Full opportunity" = the gain if the metric returns to its previous level. A what-if scenario may assume a smaller improvement, so its gain is smaller; the page says so.

#### 9.3.1 Business Opportunities, first version (Step 9b): detector findings only

Built in Step 9b: `views/opportunities.py` (page), `views/opportunities_content.py` (merging,
wording, formatting), checked by `dev/check_opportunities.py`. It displays the change
detector's output (`detector.py`, Step 9a, unchanged) and adds no calculation of its own.
Estimates, what-if and action tracking come in Step 10; causes and fixes in Steps 11–12.
Step 10b adds the estimates, assumptions and what-if described in 9.3.2.

```
┌ Business Opportunities · Last 4 weeks: 26 Oct – 22 Nov 2026 · vs previous 8 weeks · fixed for detection ┐
│ Summary line (counts only): "17 problems found across 6 business areas; 7 are high priority …"   │
│ Problems found │ High priority │ Improvements │ Watch list (unique findings)                      │
│ Area chips: All areas (17) · Acquisition (2) · … (filter the problem list)                         │
│ HIGH PRIORITY (n) — one line per finding (evidence labelled ACTUAL)                                │
│ ▸ n more problems (medium priority) · ▸ low priority (when any)                                    │
│ DETAILS [choose a finding]: weekly trend (12 weeks) | "How it passed the rules" checklist,         │
│         where it is concentrated, which filter to set, "Open <page> (last 4 weeks)"                │
│ Segment evidence: the same measure in each segment of one dimension, with the detector's result   │
│ ▸ Watch list (collapsed): grouped by reason, one sentence each                                     │
│ Improvements: table, or "None meet every rule in this period"                                      │
│ Scope note: what changed and where only; causes, fixes and impact come later                       │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

Presentation rules (display only; the detector's frozen rules in 11.1 are unchanged):
- **No period switch**: detection always uses the last 4 weeks vs the previous 8 weeks. The
  detector runs once and its result is kept (Streamlit cache) for every later visit.
- **Duplicates merged**: two detector items are shown as one finding, with both labels joined
  by "=", only when the measure, status, cases, events, before / after values and all 12 weekly
  values are identical (the same records under two labels, e.g. "Traffic source: Email =
  Campaign: Returning Customer Email - Fall"). Counts use the unique findings (watch list:
  54 detector items → 50 findings). Problems are never merged unless identical; their ranking
  is unchanged.
- **Watch-list reasons** do not overlap (each item has exactly one reason). "One-week spike" is
  worded **"Depends on one week"** when every last week moved but the change disappears without
  the largest week.
- **Concentration** shares above 100% (other segments moved the other way) read **"almost all"**.
- **Statistical strength in plain words**: p < 0.001 "very unlikely to be chance", p < 0.01
  "unlikely to be chance"; the exact p-value and the test used appear only in the details.
- **Links** open the module page in Last 4 weeks (`?period=rolling`; Quality Insights keeps its
  own fixed windows). A link cannot pre-set that page's filters, so the details say which filter
  to set (e.g. "set the Device filter to 'Mobile'"), or that the breakdown is not a filter there.
- **Facts only**: no causes, recommendations or money; every number is labelled Actual.

**Amendment MR-2b (executive opportunity and risk review, approved 2 Dec 2026).** *Old:* a
10-column findings table, detector-language tiles, facts only (no management focus). *New:* the
page reads as an executive review: what is happening → how performance changed → how large the
potential gap is → where → what deserves management attention. *Reason:* the CEO must be able to
see quickly which findings need leadership attention, without QA or detector terminology. The
detector, its results, ranking, estimates and overlaps are unchanged; this is presentation only.
- **Six columns:** # · What is happening · Change vs previous 8 weeks · Estimated impact · Where ·
  Management focus. Priority stays as the grouping (High; Medium one click away).
  - *What is happening:* an approved plain-English headline, with the technical finding title
    underneath, unchanged (it identifies the finding in AI Investigation, the evidence pack and
    saved actions). Headlines follow each metric's definition: rates are "a higher / smaller
    share", never "more / fewer".
  - *Change:* previous → last value and the change (the detector's values), with an evidence
    line: strength · weeks moved · last-4-weeks sample. Strength relabels the existing bands only
    (p < 0.001 "Very strong evidence", p < 0.01 "Strong evidence"). Fewer than 4 weeks and small
    samples are emphasised.
  - *Estimated impact:* `impact.estimate()` unchanged, in its own unit, labelled ESTIMATE
    (violet), per 4 weeks, the gap to the previous 8-week level, with every overlap warning.
    Loan volume is "estimated additional funded loan volume", never revenue, profit, savings or
    realised value. Different units are never combined or added.
  - *Where:* business area · segment (the detector's main concentration or the finding's own
    slice), with "x% of the increase" only when the detector reports that share.
  - *Management focus:* what deserves attention and why. It never states a cause, presents a
    hypothesis as fact, promises an outcome or is written by the AI. A "#n" reference is allowed
    only to a finding that shares cases with it (9.3.2 overlap).
- **Fixed wording:** `MANAGEMENT_WORDING` in `views/opportunities_content.py`, one entry per
  problem, approved by the project owner; it changes only with a new approval.
  `dev/check_opportunities.py` keeps an independent copy and fails on any difference. A finding
  with no approved entry shows its technical title and no management focus.
- **Special interpretations:** #4 Assistance requests is a customer-need signal, not a target to
  reduce (tagged, with a note under the estimate); team findings (#12, #14) are team-level
  patterns, not judgements of individuals (names are synthetic); #15's small sample (41 promises)
  is shown in the row.
- **Summary:** one line built from the counts, and four tiles — Findings identified ("passed all
  four detection tests": size, enough data, consistency, p < 0.01), High priority ("at least 50%
  relative change, all 4 recent weeks worse than the previous 8-week level, and very strong
  statistical evidence" — the detector's priority rule), Improvements, Under observation
  ("further large changes, not yet confirmed": they passed the size test and failed a later one).
- **Ranking note:** "Within each priority group, findings are ordered by the number of cases
  involved each week" (replaces "extra cases a week", which was inaccurate for time measures:
  their ranking value is cases measured per week). The ranking itself is unchanged.
- **Callout:** the single largest loan-volume estimate (rule unchanged), labelled "ESTIMATE ·
  additional funded loan volume · per 4 weeks · not revenue, profit, savings or realised value",
  naming any overlapping estimate with its own value; never a sum.
- **Details – metric notes and limitations:** rates measure relative change on the less common
  outcome; #7 and #16 cover new loans with a funding outcome only; #11 funded loans only; #15 small
  sample; quality ratings are rated items, not customers or conversations; risk exceptions are
  counted per quality review, with no breakdown by item; "almost all of the increase" means a
  share above 100%; findings that moved in only 3 of 4 weeks cannot be High priority.
- **Phone:** wide tables on this page scroll sideways inside their own box (page-scoped style).
- Out of scope: detector rules (11.1), estimates (11.2), ranking, realised measurement (11.3),
  action-record fields (no target date) and AI Investigation (the deep link is MR-2c).

**Amendment MR-3 (terminology; approved M2).** Labels only: every calculation, population, period, the
change detector's own measure names in detector.py, the frozen analysis.py and every internal data key
stay as they are; labels are set in the page content files. One measure has one name wherever pages
show it; different measures have names that state their scope. Section texts that quote an old label
read with the new one.

| Measure (definition unchanged) | Old label(s) and where | New label |
|---|---|---|
| Average days to route, all routed special events, by event week, detection window (detector measure col_days_to_route) | "Days to route to a specialist" (measure name shown on the Overview opportunity card, Business Opportunities and AI Investigation) | "Days to route to a specialist – all special events" |
| Average days to route, assistance requests only, events raised in the selected period | "Assistance routing time" (Overview Collections card); "Days to route", assistance row (Collections table) | "Days to route – assistance requests" (the table keeps its per-type column "Days to route") |
| Share of CTQ ratings rated poor, all six categories (analysis.py counting) | "Poor skill ratings" (Overview Quality card); "CTQ poor ratings" (Quality Insights tile) | "Poor quality ratings"; Quality Insights adds "(CTQ)" in small text |
| Share of evaluations with any applicable risk-item failure (analysis.py counting) | "Compliance exceptions" (Overview Quality card); "Risk exceptions" (Quality Insights tile) | "Risk exceptions (share of evaluations)" |
| Of mobile applications that reached step 4, the share that stopped there, selected period | "Mobile drop-off" (Overview Acquisition card) | "Mobile stop rate at bank & income verification" (hover: "of mobile applications reaching that step") |
| Average turnaround of manual reviews ending in the period | "Review turnaround" (Overview Underwriting card, Underwriting tile) | "Manual review turnaround" |
| Average days from approval to funding, direct-pay loans funded in the period | "Direct-pay funding time" (Overview Funding card); "Direct pay to creditors" (Funding chart) | "Days to fund – direct pay to creditors" |
| The change detector's fixed comparison | "Last 4 weeks vs previous 8 weeks" in notes and tooltips | "Detection window (last 4 weeks vs previous 8 weeks)" |

Distinct measures keep distinct names: the Overview mobile stop rate, finding #2 (all devices, of all
started) and finding #10 (mobile start → complete); all-event and assistance-only routing; the Overview
and Quality Insights quality figures are the same measures over different periods (selected period vs
fixed windows), which each page states. The detector's measure "Review turnaround (days)" keeps its
name where it is shown as a finding's measure name. Unchanged labels: Approval rate (MR-1), Funding
success, Promises kept, Repeat contacts (of tracked), Complaints per 1,000 contacts, Loans funded.
Finding headlines stay as approved in MR-2b.

#### 9.3.2 Business Opportunities, Step 10b: estimates, assumptions and what-if

Adds the Step 10a estimates (`impact.py`; rules in 11.2, unchanged) to the 9b page. This is
display only:
- Every estimate comes from `impact.estimate()`.
- The detector's evidence stays labelled ACTUAL.
- The problem ranking is unchanged; estimates in different units are never compared or used
  to rank.

- **Table column "Full opportunity (ESTIMATE)"**, each in its own unit and period. Examples:
  - "≈ $298k estimated additional funded loan volume · ≈ 23 loans per 4 weeks"
  - "≈ 326 case-days cumulative additional waiting time per 4 weeks"
- **Line under the tiles: "Largest estimated loan volume":** the single largest loan-volume
  estimate, with its name. It is never a sum.
- **Details → "Assumptions and calculation"** (expandable), step by step:
  - lost cases = change × count, with both numbers;
  - each funnel rate as numerator / denominator = share;
  - the average funded loan, with its number of loans;
  - the result;
  - the periods: last 4 weeks (26 Oct–22 Nov 2026); cohort of applications started
    31 Aug–25 Oct 2026; outcomes known on 22 Nov 2026.

  Own-unit estimates show change × cases, with "added up across cases, not calendar delay" for
  time.
- **Details → What-if:** a slider from 0% to 100% in steps of 5%, "share of the gap closed". It
  shows three separately labelled figures:
  1. **Observed baseline (ACTUAL):** the last-4-week value.
  2. **Scenario level (HYPOTHETICAL):** previous + (1 − share) × change. An illustration, not a
     forecast, target or guaranteed result.
  3. **Estimated impact (ESTIMATE):** `impact.estimate(share)`.

  0% gives 0; 100% equals the full opportunity. When the share is below 100%, a line explains
  why the result is smaller than the full opportunity.
- **Overlap ("overlap – do not add"):** two problems are marked as overlapping only when they
  share at least one underlying case in the last 4 weeks, checked on the records themselves:
  - (a) *Same measure, different slices:* only if their populations intersect. A CTQ category
    and a team can share evaluations; two CTQ categories cannot.
  - (b) *Different measures built from the same records:* Funding success and each "Failed or
    cancelled: <reason>" (finished new loans); Start → complete and each "Stopped at step N"
    (applications started); Review turnaround and Time to decision (submitted applications,
    Amendment MR-2a); Days to route and each event-type measure such as Assistance requests
    (account events, Amendment MR-10). Only if the cases with the worse outcome intersect (for
    time measures, the cases measured).

  **Amendment MR-2a (Review turnaround ↔ Time to decision).** *Old:* the two Underwriting time
  measures were treated as unrelated, so no overlap was flagged. *New:* they belong to the same
  record family, and the existing intersection test applies unchanged. *Reason:* both are built
  from the same submitted applications, and a manual review happens between submission and
  decision. Review time is therefore part of decision time, and adding the two estimates would
  double-count. *Evidence (last 4 weeks, recounted from the CSVs):* all 74 manual-review cases
  are among the 634 decision cases; every one of those reviews starts on or after submission and
  ends on or before the decision. Review days are 36% of those 74 applications' decision days.
  *Scope:* a warning only ("overlap – do not add"). Detector rules and results (11.1), impact
  estimates (11.2), problem numbers and ranking are unchanged. Approval rate is not included in
  this amendment, because it was outside the approved MR-2a scope and is not currently one of
  the 17 detected problems.

  Measures built from different records never overlap. The table notes "Overlaps with #x".
  Details lists the overlapping items and says "These estimates share cases; adding them would
  double-count." No total of estimates is shown anywhere on the page.
- **Wording:** never "revenue", "profit" or "saved"; estimates are never presented as realised
  results. Realised results and action tracking come in Step 10c.

#### 9.3.3 Business Opportunities, Step 10c: action tracking and realised results

Built on 9.3.2. Actions are stored locally in `state/actions.json`, which Git ignores and never
commits. The realised rules are in 11.3.

- **Details → "Actions for this opportunity":**
  - The actions already linked to it.
  - A "Create action" form: description and owner are required; notes are optional. Use a role
    or a fictional name for the owner; the data is synthetic and holds no real personal details.
  - A new action starts as **Proposed**, with today's date as its created date.
- **Section "Action tracking"** (after Improvements):
  - **Heading with counts, never sums:** "n actions: x proposed · y approved · z implemented".
  - **Table, one row per action:** action #, linked opportunity (#n and title), description,
    owner, status, dates, full opportunity (ESTIMATE, violet), realised (REALISED, green, or
    "Not measurable yet …"), and an overlap note ("shares cases with action #x – do not add").
  - **Status controls:** "Approve"; "Mark implemented" (needs a date after 22 Nov 2026); "Move
    back one step". Notes can be edited. No step can be skipped.
- **Estimate vs realised:** always in separate cells with their own labels, never combined. An
  estimate is never shown as achieved. Every realised result carries "Observed after the action;
  not proof that the action caused it."
- **Backup and reset:**
  - "Download backup" saves a copy of the actions file.
  - "Reset all actions" asks for confirmation, then renames the file to a dated backup
    (`state/actions_backup_<date-time>.json`) instead of deleting it.
  - To restore, copy a backup back to `state/actions.json`.
- **Safe saving:** every save writes a temporary file first and then replaces the old one, so an
  interrupted save can't damage the file. A damaged file shows an error and is never overwritten.

**Amendment MR-4 (Business Opportunities executive wording; approved 3 December 2026, BO-M2a).**
Amends 9.3.1 (including Amendments MR-2b and MR-3), 9.3.2 and 9.3.3, for the Business Opportunities
page only. *Old:* the order was explained by one note ("Within each priority group, findings are
ordered by the number of cases involved each week"); Details and the what-if worded estimates
differently from the table; the rules checklist led with p-values and test names; some labels used
internal or statistical terms. *New:* the wording below. *Reason:* a CEO must be able to see why
findings appear in their order and read each finding without statistical or internal terminology,
while every figure stays auditable. *Status:* approved; implementation pending in steps M2a-1 to
M2a-4 (point 8). Until a step is committed, the page keeps the earlier wording for the items in that
step.

1. **Why this order (M2a-1).** Replaces the MR-2b ranking note under "High priority" with:
   "Why this order: Findings are grouped by the size, consistency and strength of evidence behind
   the change. Within each priority group, findings involving more cases each week appear first.
   Estimated impact (in dollars, waiting time or counts) is shown separately and does not affect the
   ranking."
   Directly below it, a closed fold-out "How priority is decided" restates the existing detector
   rules (11.1; `detector.py`), unchanged:
   - Every finding passed the same four tests: big enough, enough cases, sustained, and unlikely to
     be chance.
   - High: a relative change of at least 50% against the previous 8-week level, on the same side of
     that level in all 4 recent weeks, and very strong statistical evidence (p below 0.001).
   - Medium: a relative change of at least 30%, or on the same side of the previous level in all 4
     recent weeks with very strong statistical evidence (p below 0.001).
   - Low: any other finding that passed the four tests.
   - For shares, the relative change is measured on the less common outcome: a fall in a success
     rate counts as the rise in its failure rate.
   - Within each priority group, findings involving more cases each week come first: for shares,
     the extra cases with the worse outcome each week; for counts, the extra events each week; for
     waiting times, all cases whose time was measured each week; for weekly past-due snapshots, the
     extra loans past due at any one time.
   - Estimated impact, customer impact and risk severity do not determine the ranking. Each
     finding's management focus says why it deserves attention; the largest single loan-volume
     estimate, when there is one, is shown separately under the summary tiles at the top of the page.
   The working behind "cases each week" (detector value `extra_per_week`, unchanged): shares, change
   × last-4-weeks cases ÷ 4; counts, the change in events a week; waiting times, last-4-weeks cases
   measured ÷ 4; weekly snapshots, change in the past-due share × the average number of active loans
   in the last 4 weekly snapshots. The fold-out text is fixed and names no counts, so it stays true
   when the data changes (with today's data, no finding is Low priority). The tile note for High
   priority (MR-2b) is unchanged.

2. **Headlines (no change).** Headlines and management focus stay as approved in MR-2b, word for
   word. The shorter headlines proposed for #7 and #16 are deferred, to be reconsidered with M2-4 and
   BO-M2b. `headline()` and `display_title()` are unchanged, so AI Investigation's picker (AI-10) and
   the executive summary (EX-1) keep the approved headlines.

3. **Measure names on Business Opportunities (M2a-4).** A new page-only display name is used
   wherever this page shows a finding's measure name: the second line in the table, the Details
   picker, the Details chart title, the Details overlap list ("Overlap – do not add"), the Action
   tracking "Opportunity" column, and the confirmation shown after an action is created. With
   today's findings:

   | # | Measure name now | Shown on Business Opportunities |
   |---|---|---|
   | 1, 3, 4, 7, 8, 11 | unchanged | unchanged |
   | 2 | Stopped at step 4 (Bank & income verification) | Stopped at step 4 – bank & income verification (share of started applications) |
   | 5, 6 | CTQ poor rating rate · CTQ category: Negotiation / Education | Poor quality ratings · Category: Negotiation / Education |
   | 9 | CTQ poor rating rate · LOB / campaign: Collections | Poor quality ratings · Line of business: Collections |
   | 12 | CTQ poor rating rate · Team: Marcus Bennett | Poor quality ratings · Team: Marcus Bennett |
   | 10 | Start → complete · Device: Mobile | Started → completed (share of started applications) · Device: Mobile |
   | 13, 14 | Risk exception rate · Channel: Chat / Team: Natalie Brooks | Risk exceptions (share of evaluations) · Channel: Chat / Team: Natalie Brooks |
   | 15 | Promises kept · Delinquency bucket: 31-60 | Promises kept · Days past due: 31–60 |
   | 16 | Failed or cancelled: Bank details rejected | Failed or cancelled – bank details rejected (share of new loans with a funding outcome) |
   | 17 | Complaints per contact: Fees and charges · Contact reason: Complaint | Fee-and-charge complaints (share of complaint contacts) |

   - *How the mapping works:* the page looks up each finding by its identity (`problem_key`: measure
     + slice) and shows the display name for that identity. Nothing is renamed in storage. A new
     action is still saved with `finding_title()` as its title and its identity as its link (as
     today). In Action tracking, an action is matched to its finding by the saved identity and shown
     with that finding's display name; the saved title in `state/actions.json` is never rewritten,
     and it is shown, as today, only when the linked finding is no longer in the problem list.
   - *Definitions checked:* "Poor quality ratings" uses the same counting as MR-3's label of that
     name (every CTQ rating across the six categories, rated 1 = poor; `analysis.ctq_poor_counts`).
     "Risk exceptions (share of evaluations)" uses the same counting as MR-3's label (evaluations
     with Risk Exception Flag = Yes; `analysis.risk_exception_counts`). It is a different measure
     from "Risk item failure rate", which keeps its name. #3 keeps "Review turnaround (days)" as
     MR-3 decided.
   - The "set the … filter" hints in Details keep naming the linked page's real filters (CTQ
     category, LOB / Campaign, Supervisor, Delinquency bucket).
   - `finding_title()` (finding identity, saved actions, evidence pack, AI brief) and `display_title()`
     (AI Investigation's picker) are unchanged. The two pages may therefore show different measure
     lines for the same finding: AI Investigation's brief and chart use the technical title, and its
     picker line helps match them; Business Opportunities is the executive view. Watch-list and
     improvement tables keep their current titles (BO-M4).

4. **Estimates, what-if, assumptions and segment evidence (M2a-2).**
   - Details' estimate line and the what-if's estimated impact use the table's wording (MR-2b), in
     the estimate's own unit, with "per 4 weeks" (for example "≈ 39 more poor ratings per 4 weeks";
     "≈ 326 extra case-days of waiting per 4 weeks (1.93 days longer per case; waiting added up
     across cases, not calendar delay)"). The label from `impact.py` stays underneath in small text.
     Values are unchanged.
   - What-if, first figure: "Observed baseline (ACTUAL)" becomes "Current level (last 4 weeks)
     (ACTUAL)"; the value is unchanged.
   - Assumptions and calculation, first row: "Lost cases (last 4 weeks)" becomes "Gap to the previous
     level (last 4 weeks)"; working and result unchanged.
   - Segment evidence: a segment with no cases in the last 4 weeks shows "No cases in the last 4
     weeks" instead of "Change too small to list". The detector's result is unchanged.

5. **Rules checklist and statistical detail (M2a-3).**
   - "How it passed the rules" keeps its four tests and its ACTUAL label. Each line starts with a
     plain sentence using the same figures as today (change, before → after, last-4-weeks cases,
     weeks moved, value without the largest week) and the rule's threshold.
   - A closed fold-out "Statistical detail" holds the p-value and test name, both windows' cases and
     counts of the less common outcome, and the p-value rule.
   - When a share's relative change is measured on the less common outcome (the share was above 50%
     before), the line says so plainly with both values, as the metric notes already do.
   - Table evidence line: "4 of 4 weeks" becomes "above the previous level in 4 of 4 recent weeks",
     or "below …" when the measure fell. Fewer than 4 weeks stays emphasised.

6. **Minor labels (M2a-4).** Segment table: "Detector result" becomes "Result under the same rules";
   "Cases · events" becomes "Cases · events (previous / last)". "Actions for this opportunity":
   "realised results are measured by Python after implementation" becomes "realised results are
   measured automatically from the data after implementation". What-if: "Python recalculates the
   estimate" becomes "the estimate is recalculated". Action tracking: the column "Full opportunity"
   becomes "Estimated impact (full gap)", still ESTIMATE, violet and separate from Realised. The
   duplicated "No actions yet." is shown once.

7. **Unchanged.** Calculations, ranking logic, detector rules and thresholds (11.1), impact estimates
   (11.2), realised measurement (11.3) and synthetic data; finding order and numbers; shared wording
   functions (`finding_title`, `display_title`, `headline`, `checklist`, `estimate_full`,
   `estimate_short`, `strength`, `concentration_text`, `before_after`, `cases_text`, `fmt`,
   `fmt_change`); AI Investigation's picker wording, the AI brief, the evidence pack and its payload;
   saved action records, identities and action rules; the ACTUAL, ESTIMATE and HYPOTHETICAL labels;
   every overlap warning ("overlap – do not add"); and the disclaimer "Observed after the action; not
   proof that the action caused it."

8. **Steps.** M2a-0 this amendment; M2a-1 point 1; M2a-2 point 4; M2a-3 point 5; M2a-4 points 3 and
   6. Each step has its own implementation, tests, review, staging and commit approvals. Tests for
   every step: all check suites; every figure in new wording equals the detector's or `impact.py`'s
   value; the evidence pack for every finding, the finding order and numbers, and the underlying
   calculations are identical to the committed baseline immediately before that step (the HEAD
   commit when the step starts); no cause words; the disclaimer present; browser check at 1440px and
   1024px.

**Clarification to Amendment MR-4 (M2a-4; approved 4 December 2026).** Adds to points 4 and 6, for the Business
Opportunities page only. No calculation, ranking, estimate, finding identity, action record or realised
result changes. (1) Assumptions and calculation: figures are shown rounded to whole numbers (money to the
nearest $1,000 as elsewhere on the page; the funnel rates keep one decimal and the average funded loan stays in
whole dollars), including the first row's result; the calculation uses the unrounded values and a note under the
table says so. In the loan-volume "Result (ESTIMATE)" working, "lost cases" reads "additional cases with the
worse outcome (the gap above)", and "each rate above" is omitted when no funnel rate applies. For time, count and
share estimates the working reads "The gap above is the estimate: no funnel steps apply to this measure" and the
result uses the Details wording. (2) Segment evidence: a segment with no cases in the previous 8 weeks, and cases
in the last 4 weeks, reads "No cases in the previous 8 weeks". (3) What-if: the first box's note reads "previous
8 weeks: <value>"; the comparison sentence reads "Smaller than the full opportunity of <the full estimate in the
Details wording>: it assumes only N% of the gap is closed." (4) Action tracking: the column "Estimated impact
(full gap)" shows the Details wording for each action's opportunity, still ESTIMATE, violet and separate from
Realised.

**Amendment MR-5 (Business Opportunities final refinement; approved 4 December 2026).** Wording and presentation
for the Business Opportunities page only. It replaces text approved in MR-2b and MR-4 where stated. No detection
rule (11.1), ranking formula, calculation, estimate, overlap, finding number or order, evidence pack, action record
or other page changes. Reason: the page is the headline view for management, so its summary, labels and explanations
were made shorter, consistent and free of repeated text; the detector holds only the 12 weeks it compares, so no
"new", "continuing" or "worsening" labels are added. (1) Header: "Latest 4 weeks: 26 Oct – 22 Nov 2026 · Previous 8
weeks (baseline): 31 Aug – 25 Oct 2026". (2) Summary, from the counts: "17 operational findings identified against
the previous eight-week baseline: 7 high-priority findings requiring management attention and 10 medium-priority
findings to review. A further 50 early signals are being monitored and are not yet confirmed findings." (3) Tile
notes: "Operational changes identified against the previous eight-week baseline." / "Findings showing significant and
consistent adverse movement, requiring management attention." / "No confirmed improvements met the detection
criteria during this period." (if there are any: "Confirmed improvements against the previous eight-week
baseline.") / "Potential changes requiring further monitoring and validation." (4) The largest single loan-volume
estimate is a card headed "Largest estimated opportunity" (ESTIMATE): the figure (≈ $298k), "Potential additional
funded loan volume per 4 weeks", "Finding #2 · <approved headline>", and "Estimated opportunity, not realised
revenue, profit or savings. This estimate overlaps with Finding #10 (≈ $294k); the two estimates must not be added
together." It is the maximum of the estimates, never a sum. (5) Priority definitions. High: "Significant adverse
movement, consistently observed and supported by strong evidence. Requires investigation and management attention."
Medium: "Meaningful operational change that warrants review and closer monitoring." Under observation: "Early or
emerging signals that require further validation before being classified as confirmed findings." They sit under
the High heading, at the top of the Medium fold-out and under the Watch list heading. The fold-out is renamed "How
priority is decided (technical rules)"; its seven bullets are unchanged. (6) Why this order (replaces the MR-4
sentence): "Findings are ranked by how significant, consistent and well-evidenced the change is, then by the number
of cases involved. Estimated financial impact does not affect the order." (7) One legend above the findings: "ACTUAL
= change observed in operations · ESTIMATE = potential business impact over four weeks". (8) Table headers: "#",
"Finding", "Actual change vs baseline", "Estimated impact (4 weeks)", "Business area", "Management focus"; the change
cell shows the change, then "Last 4 weeks: <cases>", then the evidence line. The 17 management-focus lines are
unchanged. (9) Details: an "At a glance" strip (approved headline, change, area and segment, management focus), the
line "This page highlights observed changes. Use AI Investigation to explore potential causes.", and the chart key
reads "Previous 8 weeks (baseline)" and "Latest 4 weeks". (10) Known limitation, recorded for a possible later
amendment: inside a priority group the order uses "cases each week", which for waiting-time findings means all cases
measured, not the extra cases; the rule is frozen and is left unchanged.

**Clarification to Amendment MR-5 (approved 4 December 2026).** Business Opportunities landing section only;
wording and spacing. It replaces MR-5 points 2 and 3. No value, calculation, rule, ranking, estimate, filter or other
page changes. Reason: "against the previous eight-week baseline" in the headline could suggest that 17 is an increase;
the headline now says what was identified, while the two periods stay in the page header and each finding's row still
shows its change against the baseline. No new, continuing or worsening labels are added. (1) Summary, from the counts:
"17 operational findings identified in the last four weeks. Of these, 7 require management attention and 10 warrant
further review. Another 50 early signals are being monitored and need further validation." (2) Tile descriptions:
"Operational changes identified in the last four weeks." / "Significant changes requiring management attention." /
"No confirmed improvements identified this period." (if there are any: "Confirmed improvements identified this
period.") / "Early signals being monitored for further validation." (3) The shared tile style adds a 6px left margin to
a description so that it can follow a change figure; these tiles have none, so a page-only rule removes that margin and
the description starts under its value. The shared style in ui.py is unchanged.

**Amendment MR-6 (Business Opportunities CEO-level refinement; approved 4 December 2026).** Presentation and wording
for the Business Opportunities page only. No detection rule (11.1), ranking formula, calculation, estimate, overlap,
finding identity, finding number or order, evidence pack, assumption, action record or other page changes. Reason: the
six-column table was dense (its sixth column ran off the screen at 1024px) and could not hold a "why it matters" line
for each finding. It replaces MR-5 point 6 (the one-line "Why this order") and the High-priority table; the other MR-5
wording stands. (1) **Cards.** Each High finding is a card in rank order: its number (a Medium card also shows its
priority; a High card does not repeat what its section says), the approved headline, the technical measure, "Why it
matters", three boxes (Actual change, with a compact evidence line such as "Very strong evidence · 4 of 4 weeks";
Estimated impact (headed plainly "Estimated impact"; the figure is in the estimate colour with "≈", with its overlap warning); Business area) and the approved Management focus. The full
evidence line stays in the comparison table and Details. When a card is at least 1000px wide, why it matters and
management focus are on the left and the three boxes on the right; on a narrower card everything stacks, so there is
no sideways scrolling. The Medium findings are cards in the existing closed fold-out ("10 more problems (medium priority)"). The
earlier six-column table, with all findings, is kept under the closed fold-out "Compare all findings in a table"; the
cards and the table use the same values. (2) **Why it matters** (shown in each card only; every figure is filled in
from the finding, none is typed; no cause, benefit or outcome is stated): (#1) Customers whose request or notice
needs a specialist are waiting longer to reach one: 1.93 days longer on average, across 169 requests and notices in
the last 4 weeks. These include assistance requests, disputes, and bankruptcy and deceased notices. (#2) More
applicants are stopping at the bank and income verification step (18.5% against 11.9%). This may affect the number
progressing through the application funnel. The estimate shows the loan volume at stake if the share returned to its
previous level. (#3) Applications that need a manual review are waiting 1.90 days longer for it to finish. This is a
specific delay within the wider credit decision process. (#4) Customers are asking for assistance more often: 33.0 a
week against 21.8. This is a sign of customer need, not a problem to reduce; the question is whether support
capacity is keeping up. (#5) Quality reviews rate how customer contacts are handled, and 11.3% of negotiation ratings
are now poor against 6.3%. It shares ratings with #9 and #12, so read them together, not added up. (#6) Quality
reviews rate how customer contacts are handled, and 11.6% of customer-education ratings are now poor against 7.1%. It
shares ratings with #9 and #12, so read them together, not added up. (#7) Fewer new loans are being funded
successfully (88.7% against 96.0%). This means a smaller share of loans with a funding outcome are reaching
successful funding. It shares loans with #16. (#8) Customers are waiting 0.57 days longer for a credit decision,
across 634 decisions in the last 4 weeks. It is closely related to the manual-review delay in #3. (#9) Poor ratings in
collections quality reviews have risen to 10.1% from 7.0%, across 2,412 ratings, a large sample. It shares ratings
with #5, #6 and #12. (#10) Fewer mobile applicants are completing the application they started (51.6% against
62.9%). This identifies a drop-off before application completion and is closely related to the verification-step
finding in #2. (#11) Customers taking a debt-consolidation loan are waiting 2.30 days longer between approval and
receiving their funds. This counts funded loans only. (#12) 10.1% of one team's quality ratings are now poor against
6.5%. This is a team-level pattern to understand, not a judgement of individuals. It shares ratings with #5, #6 and
#9. (#13) 16.9% of chat quality reviews are now flagged with a risk exception against 7.5%. A reviewer raises the
flag; the data does not show what was flagged. (#14) 17.9% of one team's quality reviews are now flagged with a risk
exception against 8.7%. This is a team-level pattern, not a judgement of individuals. The data does not show what was
flagged. (#15) These customers kept 31.7% of their payment promises against 60.1% before. Only 41 promises are
involved, so treat this as an early indication. (#16) 8.2% of new loans now fail or are cancelled because bank details
were rejected, against 1.7%. It shares loans with #7, so read them together, not added up. (#17) Fees and charges now
account for 25.5% of complaint contacts against 6.5%. This is based on 47 complaint contacts in the last 4 weeks and
77 in the previous 8, so treat it as an early indication. (3) **How priority is decided**, in two visible parts, then
the technical rules. Part 1, "Why this issue comes before others": Management should look first at changes that are
large, that have been consistent week after week, and that are backed by solid evidence. Within each priority level,
findings affecting more cases come first. Estimated financial impact is shown separately and does not change the
order. It lists the four real ranking considerations in plain words: Size of the change, Consistency, Strength of
evidence and Cases involved. Part 2, "What management should weigh alongside the order", lists five management
questions that help interpret and act on findings and do not change the automated ranking: Business impact, Customer
impact, Risk and quality exposure, Evidence strength and Room to improve. "Risk and quality exposure" refers only to
the poor-rating and risk-exception measures; the data holds no regulatory-compliance measure and none is claimed. The
seven technical bullets approved in MR-4 are unchanged, in the closed fold-out "How priority is decided (technical
rules)". (4) **Page order:** summary and tiles, opportunity card, filters, High cards (Medium fold-out, comparison
table fold-out), How priority is decided, Details (supporting evidence), Action tracking, Watch list and
Improvements. (5) **Readability (this page only):** table text 14px with a little more row padding, finding
headlines 15–16px, secondary text 13px in a lighter grey (about 8.6:1 contrast on the panels), major section
headings 18px with a thin divider above each, tile values 28px. The shared styles in `ui.py` are unchanged.

**Amendment MR-7 (Business Opportunities: collapsed priority section and add-action control; approved 4 December 2026).**
Presentation only; no calculation, ranking, finding, estimate, action rule, status, storage, realised result or other page
changes (`actions.py` and `realised.py` are untouched). (1) The whole "How priority is decided" section (MR-6 point 3) is one
fold-out, closed by default like "Compare all findings in a table"; its text is unchanged: the introduction and four ranking
bases, the five management questions, and the seven technical bullets (now under the label "Technical rules" inside it,
because Streamlit cannot nest one fold-out inside another). The separate section heading is replaced by the fold-out label.
(2) In Details, "Actions for this opportunity": a finding with no action shows "No management actions created for this
opportunity yet." instead of an always-visible empty form. The existing form (Action description, Owner, Notes, "Create
action (starts as Proposed)", with the same limits, validation, owner help text and save call) opens only from the button
"+ Add management action", and a Cancel button closes it. Whether the form is open is remembered for each finding. A refused
entry keeps the form open with what was typed and shows the existing error; a successful create saves the same record as before,
shows the same confirmation and closes the form. A finding that already has actions keeps its table (details, status and
realised column) with the button below it. The Action tracking section and the Backup and reset section are unchanged.

**Amendment MR-8 (Business Opportunities: summary cards; approved 15 December 2026).** Wording and layout only; the
detector, priority rules, findings, estimates, overlap rule (9.3.2), underlying data, AI Investigation and every other page are
unchanged. *Old:* four cards (Findings identified, High priority, Improvements, Under observation) and a Medium fold-out
labelled "10 more problems (medium priority)". *New:* (1) the four cards are **Findings identified** (17), **High priority** (7),
**Medium priority** (10) and **Early signals** (50); every value is counted from the lists, and the Early signals note says
they are separate from the findings. *Reason:* the Medium findings were visible only in a closed fold-out, while "Improvements:
0" added little to an executive's first view. (2) "Improvements" has no card; the existing Improvements section (last on the
page, "None meet every rule in this period") is unchanged and still shows any improvement. (3) Two captions under the cards:
"Cards count all areas. The area filter below changes the lists only." (the cards, summary sentence and early-signals list stay
global when an area is chosen) and "Estimates from different findings may count some of the same cases, so do not add them
together. Overlaps identified so far are marked on each finding; this may not be a complete list." The overlap caption
deliberately does not say that every overlap is flagged: a read-only check found two measures on the same events table
(#1 Days to route and #4 Assistance requests, 103 shared events) that the overlap rule does not link, because it compares
record-source labels. The overlap rule itself is not changed here; a review of it is a separate decision. (4) The Medium
fold-out reads "N Medium-priority findings" (a Low fold-out, if ever shown, "N Low-priority findings"), where N is the filtered
group's size, so it follows the area filter like the High heading. The tile label "Under observation" is replaced on the
cards only; the Watch list section and the priority definition text keep their wording. Not included: a Low-priority card,
an Improvements mention in the summary sentence, and business-area categories (separate product decisions).

**Amendment MR-9 (Business Opportunities: introductory banner removed; approved 15 December 2026).** Presentation only; the
detector, priority rules, findings, estimates, overlap rule, underlying data, AI Investigation and every other page are
unchanged. *Old:* a large summary banner under the page header ("17 operational findings identified in the last four weeks.
Of these, 7 require management attention and 10 warrant further review. Another 50 early signals are being monitored and need
further validation."). *New:* the banner is removed and nothing replaces it; the page header (title, latest 4 weeks, previous
8 weeks, Synthetic data badge) is unchanged and the four MR-8 cards, with both captions, are the first content below it.
*Reason:* the cards already show the same four numbers, so the banner repeated them and used screen space. The text builder
`exec_summary` stays in `views/opportunities_content.py` (and its wording check) but is no longer shown on the page.

**Amendment MR-10 (overlap rule: account events; approved 15 December 2026).** Extends the overlap rule of 9.3.2 by one
record family and words one kind of overlap more precisely. The detector, priority rules, findings, estimates, underlying
data, the summary cards and the largest-opportunity calculation are unchanged; an overlap is a warning and changes no number.
*Principle (the rule as it has always worked, now stated):* **two findings overlap when they count the same record type
(the same table at the same row grain) and the cases they count intersect.** The rule is a hand-kept list of record families
(`findings.record_source`); the intersection test on the real records then decides each pair.
*Old:* "Days to route to a specialist" (#1) and "Assistance requests per week" (#4) were each their own family, so their
records were never compared. *New:* the family **account events** covers Days to route and every event-type measure
(`col_days_to_route`, `col_events_*`). *Why #1 and #4 are now flagged:* both count rows of the same account-events table;
in the last 4 weeks 103 events are in both (the assistance-request events that were routed to a specialist), recounted
independently from the events table. Of today's 17 findings only #1 and #4 are affected: the flagged pairs go from 9 to 10
(#1 and #4 added; #2/#10, #3/#8, #5/#9, #5/#12, #6/#9, #6/#12, #7/#16, #9/#12 and #13/#14 unchanged) and the findings
carrying an overlap note from 12 to 14.
*Different units.* #1 is measured in case-days of waiting and #4 in events, so their estimates can never be added or
combined. For an overlapping pair whose estimates use different units, the wording changes from "do not add / adding them would
double-count" to: **"These findings share 103 underlying account events and should be reviewed together. Their impact estimates
use different measurement units and should not be combined."** (the number is the counted shared events, never typed in).
Table and card notes read "Shares events with #4 – different units; do not combine"; the Details panel is headed "Overlap –
review together."; an action on such a finding is noted as "shares account events with action #x – different units, do not
combine". Every pair whose estimates use the same unit keeps the existing wording. In AI Investigation the evidence pack of
#1 and #4 gains one confirmed fact ("Shares 103 underlying account events with #…") and one overlap item with the sentence
above; the earlier sentence "No overlap with another finding's estimate has been identified" no longer applies to #1, which
removes a contradiction with its own statement that assistance requests account for almost all of the increase in waiting
time. The count is read from `findings.get_overlap_counts()` (one counted number per overlapping pair).
*Quality findings: the counted unit differs.* CTQ findings (#5, #6, #9, #12) count **rated items** (one CTQ rating in one
review); risk-exception findings (#13, #14) count **reviews**. Within each unit the existing test is correct: #5 and #6 share no
rated item, so they do not overlap (they do share 12 reviews, but a review can hold a poor Negotiation rating and a poor
Education rating, which are different items), while #9 and #12 contain the same rated items as #5 and #6. CTQ against risk
findings count different things (items against reviews; 1 to 5 reviews in common) and are therefore **not** flagged.
*Cross-table relationships remain thematic.* A shared loan, application, interaction or customer across different tables is not
a shared record: applying it would add 31 pairs to the 9 existing ones, most sharing one or a few identifiers (for example #8 and
#13 share one application), and #8, which covers almost every decided application, would touch most findings, so the warning
would lose its meaning. Such links are context for the investigation, not overlaps.
*Limitations.* (1) The families are a hand-kept list: servicing interactions (33 measure pairs, none of them a current finding
pair, as only #17 is a finding today) and approval rate against the two underwriting time measures (2 pairs; excluded by MR-2a)
share tables with unrelated labels and are **not** covered by this amendment; they should be added in the same way, with the same
intersection test, before such a pair becomes a finding. (2) For count and average measures the cases tested are the cases measured
(for #4 all assistance events of the last 4 weeks, 132, not only the extra ones). (3) Only the last 4 weeks of the current data
were checked, so other overlaps may exist that the families do not describe. (4) An overlap between different units does not say
that one finding's estimate contains the other's; it says the findings describe some of the same records and should be read
together. Not included: servicing-interaction and approval-rate families, business-area categories, changes to the AI Investigation
page file, and any other wording change.

**Amendment MR-11 (Business Opportunities: state hygiene; approved 15 December 2026).** Interaction and session-state
behaviour only; no wording, layout, calculation, finding, priority, estimate, overlap rule, saved action or other page changes.
*Problems found (audit, seen in the browser):* (1) the finding last shown in Details and (2) the open flags of the "+ Add
management action" forms survived leaving the page and coming back, while the area filter and the expanders reset; (3) an
expander lost its open state when content above it changed (opening the add form closed the Watch list expander below it).
*Cause:* the two remembered values are plain session-state keys, which Streamlit does not drop when a page is left (widget state is
dropped); and an expander without a key is identified by its position, so inserted elements above it shift its identity.
*Change.* (1) **Re-entry reset:** the first run after arriving on the page is recognised by the filter's own widget key
`opp_area` being missing (Streamlit drops a page's widget state when the page is left, so every ordinary rerun on the page
finds it); on arrival exactly two things are deleted: the key `opp_detail_finding` and every key starting `opp_add_open_`.
The Details picker then starts on the top-ranked finding of the area and every add form is closed. Nothing else is cleared,
including the counter `opp_form_n`, the one-time messages and every widget key; no saved action is read, written or deleted
(`state/actions.json` is not touched; only unsaved text typed into an open form is lost, as before). (2) **Stable expander
keys:** all 8 expander declaration sites have a fixed key, 9 unique values: `opp_exp_medium` and `opp_exp_low` (the Medium /
Low fold-out loop), `opp_exp_compare`, `opp_exp_priority`, `opp_exp_statdetail`, `opp_exp_assumptions`,
`opp_exp_metricnotes`, `opp_exp_backup` and `opp_exp_watch`. Each expander stays independent, starts closed, and keeps its
open or closed state when content above it changes (verified in Streamlit 1.67.0: a plain `key` is enough).
*Not used, and why:* `on_change="rerun"` / a callback (every open or close would rerun the whole page and the state would be
tied to the label, which changes for the Medium fold-out and the Watch list) and `bind="query-params"` (the state would be
written into the URL and survive a reload, the opposite of a reset). *Unchanged:* the area filter, the per-area Details
pickers and their behaviour within a visit (a finding chosen in one area is kept when it exists in the next; otherwise the
area's top finding is shown), and the form flags within a visit. *Limits:* Streamlit's offline page tester cannot reproduce
the browser's expander state or really leave a page, so the checks start a new visit with only the surviving plain keys and
the expander behaviour is verified in the browser; the reset relies on Streamlit dropping a page's widget state when it is
left, which is documented behaviour and was confirmed here. Not included: any restructuring, wording or navigation change.

**Amendment MR-12 (Business Opportunities: terminology and wording; approved 15 December 2026).** Wording and one note's
position only. No calculation, finding, estimate, priority, threshold, overlap rule, card value or note, expander, section order
or other page changes; no text shared with Business Overview, AI Investigation, evidence packs or prompts changes (those use
`checklist()`, `strength()`, `concentration_text`, `headline`, `finding_title` and the other shared functions, none of which is
touched; the 17 evidence packs and request payloads were compared before and after and are identical).
*Terms.* **Findings** is the one word for the 17: "No high-priority findings in this area", "Management actions for this
finding" (with "No management actions have been created for this finding yet." and "Create one from a finding's Details
above."), the action table's column "Finding", "no longer among the current findings", and "Finding" for a segment that is a
finding on its own. **Early signals** is the one word for the 50: the section heading (was "Watch list"), the fold-out label
"N early signals – changes that did not meet every rule" (the group counts are the headings inside), "No early signals.", the
tables' first column "Early signal" and "Early signal: too few cases" in Segment evidence (was "Watch: …"). The word
"opportunity" is kept wherever it means an estimated impact ("Largest estimated opportunity", "Full opportunity"), and the page
title and menu name "Business Opportunities" are unchanged. The four cards, including the Medium card's note, are unchanged.
*Early signals described.* "Changes large enough to notice, in either direction, that did not meet every rule to be confirmed."
*Reason:* an early signal passed the size test (at least 20%) but failed a later one, and it can be a change in the good
direction, which would become an improvement, not a finding; the earlier wording ("…classified as confirmed findings") was not
accurate for those. No count of the two directions is shown and nothing new is calculated.
*Priority in plain words.* High: "A large change, worse in each of the last four weeks and very unlikely to be chance.
Requires investigation and management attention." Medium: "A meaningful change that is either large or consistently worse with
very strong evidence. Warrants review and closer monitoring." *Reason:* the earlier High text said "strong evidence" where the
rule needs very strong (p below 0.001), and "consistently observed" for all four weeks; the page's own strength label is "Very
unlikely to be chance", so the wording does not say "not due to chance". Sizes and thresholds are deliberately left out of
these two sentences because for shares the size is measured on the less common outcome (for Funding success 96.0% to 88.7% is
a 184% change on failures). The exact rules (at least 50% / 30%, all four weeks, p below 0.001, the less-common-outcome rule) are
unchanged in "How priority is decided" and in each finding's Statistical detail.
*Other wording.* "Why this was flagged" (was "How it passed the rules"; the four rule rows and thresholds are unchanged) and the
Details subtitle; Segment evidence's last column is "Assessment" (was "Result under the same rules") with "each segment's own
assessment" in its subtitle; the metric note now reads "“Almost all of the increase” means this segment accounts for more than
100% of the change, because other segments moved the other way."; "Do quality reviews flag more issues?"; and the empty
Improvements line: "No improvements in the latest four weeks: no change in the good direction met every rule."
*Main note.* "Findings show what changed and where. Estimates are potential impact, not results already achieved. AI
Investigation suggests possible causes to check; it does not prove them." moves from the end of the page to directly below the
Largest estimated opportunity callout (the callout's own disclaimer and the two captions under the cards are unchanged, including
the exact MR-10 different-unit sentence for findings #1 and #4). It does not claim that AI Investigation establishes causes.
*Not changed:* the explanation of how the estimate is formed, "Details" and "At a glance", the scope and overlap captions,
section order, and every structural item in the audit (consolidations, moves, links, columns), which remain separate phases.

**Amendment MR-13 (Business Opportunities: Details structure; approved 15 December 2026).** Structure only. No calculation,
threshold, p-value, priority, estimate, overlap rule, finding classification, evidence sentence, widget key or other page changes;
no function shared with Business Overview, AI Investigation or the evidence packs is edited (the 17 packs and request payloads were
compared before and after and are byte-identical). *Reason (audit finding):* Details was a wall of ten blocks for one finding,
seven always open, and its "At a glance" block repeated the finding's card.
*New hierarchy inside "Details" (nothing nested, in this order).* (1) heading and subtitle; (2) the finding picker; (3) **one
identification line** - the finding's number, plain-English headline, business area and priority pill - which replaces the "At a
glance" block so that a Medium finding, whose card is inside a fold-out, can still be recognised at once (it repeats neither the
management focus nor the change); (4) the fixed note ("This page highlights observed changes. Use AI Investigation to explore
potential causes.") and the "Investigate in AI Investigation →" link to the selected finding, unchanged (required by AI-11);
(5) visible: the weekly trend beside "Why this was flagged"; (6) visible: Estimated impact with both overlap panels (the same-unit
warning and the MR-10 different-unit sentence stay outside any expander); then four independent expanders, closed by default and
kept by stable keys: (7) **Segment evidence** (`opp_exp_segments`: subtitle, segment selector, table); (8) **How this was
calculated** (`opp_exp_calc`: the labelled parts "Assumptions and calculation" with its table and rounding note, "Statistical
detail", and "Metric notes and limitations" when the finding has notes); (9) **What-if** (`opp_exp_whatif`: subtitle, slider, the three
boxes, the comparison note); (10) **Management actions for this finding** (`opp_exp_actions`: subtitle, the finding's actions or the
empty state, "+ Add management action" and its form). The earlier keys `opp_exp_statdetail`, `opp_exp_assumptions` and
`opp_exp_metricnotes` are retired; the page now has 9 expander declaration sites and 10 unique keys. The existing subtitles are the
first line inside their expanders. Widget keys (`opp_whatif_<finding>`, `opp_dim_<measure>`, `opp_add_open_N`, `opp_form_n`) and the
MR-11 re-entry reset are unchanged.
*Nothing is lost.* Compared before and after for all 17 findings, the only text that disappears from Details is the one "area and
segment" line of the removed block, and every part of it is still on the card or in "Why this was flagged"; every statistical-detail
line, metric note, assumption note, estimate, overlap panel and action control is still present. *Verification:* the offline checks
(`check_opportunities` 230, `check_ai_brief` 131, `check_live_trial` 82, `check_detector` 54, `check_quality_insights` 48,
`check_investigation` 103, `check_impact` 45, `check_business_overview` 110) pass; the new checks cover the order and the absence of
nesting, the content of each expander, the identification line and the note and link for each of the 17 findings, the overlap
panels staying visible, the slider, the segment selector and action creation (throwaway file only). Not changed: wording of the
evidence, the order of the sections below Details, the page header, cards, captions and callout. *One wording correction
(found in final verification):* the fourth row of "Why this was flagged" said the test name and p-value are "shown in Statistical
detail below", which was no longer accurate once that detail moved into the expander; it now reads "The statistical test meets
the required evidence threshold. The test name and p-value are shown under “How this was calculated”, in Statistical detail."
(page-only text: `EVIDENCE_SENTENCE`, used only by `business_checklist`; the shared `checklist()` and the evidence packs are
unchanged).

**Amendment MR-14 (Business Opportunities: navigation and comparison; approved 15 December 2026).** Navigation and presentation
only. No calculation, threshold, p-value, priority, estimate, overlap rule, classification, evidence sentence or widget key changes;
`analysis.py`, the detector, AI Investigation, Business Overview and the evidence packs are untouched (the 17 packs and request
payloads, estimates, priorities, overlap pairs and summary cards were compared before and after and are identical; the Business
Overview fingerprint is unchanged). *Reason (audit finding):* a card gave no way to reach the supporting evidence for its finding,
and the comparison table did not show priority.
*(1) "View evidence ↓" link.* Each of the 17 cards has a second link in its header, placed immediately before the unchanged
"Investigate →" link: `href='?evidence=N#details' target='_self'` (N is the finding's number). It is a plain link, as the AI link is:
the browser opens the same page again with that address, which starts a new session (the area filter, open expanders and unsaved
form text reset, exactly as on leaving and returning; MR-11). A card in the closed Medium fold-out works the same way. *On
arrival only,* inside the existing MR-11 block (`"opp_area" not in st.session_state`), the page reads `st.query_params["evidence"]`
and, when it is exactly the number of one of the findings shown (no sign, spaces, zeros or decimals), stores that finding as
`opp_detail_finding`, so the Details picker opens on it (the filter is All areas, which always contains it). Any other value (0,
18, text, empty) is ignored and Details shows the top finding as before. A later choice in the picker is never overwritten. The
reset block still deletes only `opp_detail_finding` and `opp_add_open_*`. The address keeps `?evidence=N`; a new session (browser
refresh) applies it again. The AI link and its markup (`ai-investigation?finding=N`) are unchanged. CSS: one rule keeps the two links
side by side.
*(2) Cold-start scroll.* The jump to `#details` is one attempt made when the heading appears. On the first load after a server
start, the detector is still running, the page arrives in pieces, and the heading used to appear while the page below it was
unfinished, so the browser stopped about 660 px short (measured: heading at y 3,253 with the page 3,925 px tall, growing to 4,637).
The Details heading's place is now reserved with `st.container()` where it always was, and the heading itself is drawn as the last
step of the page script (`details_heading` at the end of `views/opportunities.py`). The words, markup (`<h2>Details</h2>` with its
subtitle, which Streamlit gives the id `details`), position and spacing are unchanged (measured before and after: 18 px from the rule,
80 px to the picker, page height 5,230 px both). No JavaScript, component or dependency was added. Measured on fresh server
processes at 1440x900: findings #1 and #8 as the first load of the page each landed with the heading 60 px from the top (scroll
3,193 px of a 4,637 px page), the same as a warm load.
*(3) Priority column.* The comparison table has a second column, "Priority" (right after "#"), showing the finding's existing
priority through `ui.priority_pill` (the same pill as the Details identification line; 7 High, 10 Medium, no new logic). The other
six columns are word for word the same. To keep all seven columns visible without sideways scrolling at 1440 px (a measured need:
adding the column alone made the table 76 px wider than its box), the minimum widths of the cells were trimmed: Finding 210 to 180,
Actual change 150 to 140, Estimated impact 190 to 180, Business area 140 to 130, Management focus 210 to 180, Priority 62. Under 1,280 px
the table scrolls sideways inside its own box, as it already did.
*Tests:* the table checks look cells up by column name instead of position; ten new checks (N1-N10) cover the column, the 17 links,
the arrival rule for valid and invalid values, the one-time application, the single read point inside the MR-11 block, the unchanged
heading text and position, its late drawing and the absence of scripts. Verification: `check_opportunities` 240, `check_ai_brief` 131,
`check_live_trial` 82, `check_detector` 54, `check_quality_insights` 48, `check_investigation` 103, `check_impact` 45,
`check_business_overview` 110 and `check_actions` 76 pass.

### 9.4 AI Investigation (analysis workspace)

```
┌ AI Investigation      ← Business Opportunities · Open the what-if scenario →     Synthetic data ┐
├────────────────────┬──────────────────────────────────────────────────────────────────────────┤
│ Opportunity list   │ 1 Problem statement │ 2 Evidence – actual │ 3 Contributing factors        │
│ (select one)       │ 4 Proposed solution │ 5 Expected impact – estimate │ 6 Success measurement│
│                    ├──────────────────────────────────────────────────────────────────────────┤
│                    │ Evidence trend chart (e.g. the metric by segment, weekly)                │
└────────────────────┴──────────────────────────────────────────────────────────────────────────┘
```

- About 2–3 short bullets per step, key metrics highlighted.
- Contributing factors are tagged **Confirmed** (shown by the data), **Hypothesis** (plausible, not proven) or **Timing only** (coincides in time; not proof of cause).
- The expected impact links to its assumptions and scenarios.

#### 9.4.1 AI Investigation, Step 11: template brief (no AI yet)

- **Header:** "AI Investigation", with the label **"Template brief (no AI yet)"**, plus links
  "← Business Opportunities" and "Open the what-if →".
- **Left:** the detector's problems, with the same # numbers as Business Opportunities; choose one.
- **Right:** the six steps of 11.4, 2–3 bullets each, key numbers in bold, each item carrying its
  tag: ACTUAL, CONFIRMED, TIMING ONLY, HYPOTHESIS, RECOMMENDATION (FOR REVIEW), ESTIMATE.
- **Below:** the weekly trend chart (last 12 weeks) for the problem, and for its main segment
  when there is one.
- **Footer:** "Written by Python from the evidence pack; no AI model is used. Step 12 adds a
  Claude-written brief."

**Amendment AI-10 to 9.4.1 (wording; approved M2).** The bullets above stay word for word except:

1. **Header label:** "Template brief" (shown as the pill "TEMPLATE BRIEF"), replacing "Template brief
   (no AI yet)".
2. **Footer of the template brief:** "Written from the evidence pack by fixed rules; no AI model was
   used for this brief.", replacing "Written by Python from the evidence pack; no AI model is used.
   Step 12 adds a Claude-written brief."
3. **Problem list:** each problem shows its approved headline (Amendment MR-2b) with the measure name
   in small text, as on Business Opportunities and consistent with 9.4.3; numbers are unchanged.
4. **Unchanged and still distinguishable:** the simulated pill "AI-GENERATED BRIEF (SIMULATED — NO API
   CALL)" with its line and footer (9.4.2), the live pill "AI-GENERATED BRIEF (CLAUDE SONNET 5.5)" with
   its line and footer, and the state-aware notes of Amendment AI-9. Every tag, the evidence and
   causality rules (11.4, 11.5), AI-7 and the live-request controls (AI-8) are unchanged. The rule
   checks with p-values, test names and thresholds move into the "Method and statistics" section when
   Amendment AI-2 takes effect; nothing is removed.

#### 9.4.2 AI Investigation, Step 12: AI-written brief (button-triggered)

- **Default:** the Step 11 template brief, exactly as in 9.4.1.
- **Button "Write AI brief (Claude)":** sends one request for the selected problem only, with a
  spinner ("Claude is writing the brief…"). A small note says each AI brief is one paid request.
- **When the AI brief passes every check (11.5):** it replaces the template, with the pill
  **"AI-GENERATED BRIEF (CLAUDE SONNET 5.5)"** and the line "Wording by Claude; every figure
  inserted by Python from the evidence pack and checked." The six steps, tags and styles are the
  same as 9.4.1. A "Show template brief" button switches back. The brief is remembered for that
  problem until the browser session ends.
- **When it fails (after the one retry):** the template brief stays, with an amber note "AI brief
  not shown: <reason>. Showing the template brief." A partial AI brief is never shown.
- **Footer:** template: as 9.4.1; AI brief: "Wording by Claude Sonnet 5.5 from the evidence pack;
  every figure inserted and checked by Python."
- **Test-only simulated mode (Step 12d):** only in the 8504 test preview (setting
  `OPSTRACE_SIMULATED_AI=1` in the untracked `.claude/launch.json`), a simulated Claude replaces the
  request so the AI view can be checked without an API call; every such brief goes through all 11.5
  checks and carries the pill "AI-GENERATED BRIEF (SIMULATED — NO API CALL)". The normal app never
  uses it.

**Amendment AI-9 to 9.4.2 (presentation only; Step 12e Stage A).** The bullets above stay word for
word; for the small note beside the "Write AI brief (Claude)" button, this amendment replaces the
sentence "A small note says each AI brief is one paid request." The note now states what pressing
the button will actually do. The page checks the state in the same order as the AI brief engine and
shows exactly one of these notes:

1. **Test preview (simulated mode on, the 8504 preview only):** "Test preview: a simulated Claude
   writes this brief. No API request is sent and nothing is charged."
2. **Live AI switched off (the default; 11.5, Amendment AI-8 point 1):** "Live AI requests are
   switched off. Pressing the button shows the template brief below. No request is sent and nothing
   is charged."
3. **Live AI switched on (only when the private .env switch is on, after the owner's separate
   approval):** "Each AI brief starts with one API request, with up to one retry if needed. Each
   attempt may incur charges."

The page only reads the switch; it never changes it. Nothing else in 9.4.2 changes: the button,
spinner, amber note, labels, pills, toggles, footers and every safeguard stay as described above.

#### 9.4.3 AI Investigation, executive layout (approved M1; takes effect in M2–M4)

The page shows the conclusion first and technical detail only on request. Analytical rules are in
11.4 (amendments AI-1 to AI-6), 11.5 (amendment AI-7) and 11.6. Until M2 is implemented, the page
behaves as in 9.4.1 and 9.4.2.

- **Visible first, in this order:**
  1. **Header:** the MR-2b headline, "#N of 17", business area, technical finding title (small),
     reporting period, priority and type, a finding picker and a link back to Business
     Opportunities.
  2. **Executive summary:** at most three sentences (AI-4), with the estimate line labelled
     ESTIMATE below them.
  3. **Snapshot:** four compact tiles (Now, Before, Change with weeks moved, Evidence with sample
     size).
  4. **Performance trend** beside **"Where is it happening?"** (the 11.6 pattern sentence and its
     evidence level, the comparison line and the segment view).
  5. **"What the data confirms"** beside **"Still to verify"** (hypotheses with their AI-3
     testability labels). The two are visually distinct: confirmed items have a solid edge,
     hypotheses a dotted edge.
  6. **Recommended management actions** (a prominent panel, labelled FOR REVIEW), with **how
     success will be measured**.
  7. **Management brief** and **AI brief** buttons (simulated mode labelled as such).
- **Expandable, closed by default:** Limitations; Method and statistics (p-value, test, rule
  thresholds; AI-2); Timing (AI-1, when the first-week note applies).
- **Phone (375 px):** one column; no page-level sideways scrolling (wide tables scroll inside their
  own box); chart labels at least 11 px.
- **Unchanged:** every safeguard of 9.4.1, 9.4.2, 11.4 and 11.5; live requests stay switched off
  until separately approved.

**Amendment AI-11 (AI Investigation executive workspace; approved 4 December 2026, implemented in three stages).**
Presentation only. It builds the first part of 9.4.3 from existing content, with no new analysis. No evidence pack
(`investigation.py`), brief wording (`views/ai_investigation_content.py`), AI request or validation code (`ai_brief.py`),
calculation, finding, estimate, overlap, ranking or data changes, and the AI-9 and AI-10 wording and behaviour are
unchanged. Live requests stay switched off. Not included, because they belong to M3 and M4: testability labels (AI-3), a
generated executive summary (AI-4), implication lines (AI-5) and any new analysis or export.
(1) **Navigation (stage 1).** The side list is replaced by a rail of 17 numbered chips (the High findings with a red edge,
the rest amber), Previous and Next buttons and a dropdown listing every finding as "#N · approved headline". One value,
`st.session_state["inv_n"]` (the finding's # number), is shared by the chips, the buttons, the dropdown and the link
`ai-investigation?finding=N`; a missing, zero, too-large or non-numeric value opens #1. The selection is kept for the
browser session, and the AI brief a user wrote for one finding stays with that finding. At 1024px the chips wrap to a
second row; the dropdown is always there, so all 17 findings stay reachable at every width. Business Opportunities gains
"Investigate →" on every card and "Investigate in AI Investigation →" in Details, each opening this page on that
finding. The header links read "← Business Opportunities" and "Open {the underlying page} →" (a link straight to a
finding's Details on Business Opportunities is not part of this amendment), under the same periods line as Business
Opportunities ("Latest 4 weeks · Previous 8 weeks (baseline)").
(2) **Finding header and key numbers (stage 1, refined in stage 2).** A header card shows #N, priority, area and "N of 17",
the approved Business Opportunities headline with the measure name in small grey, "Why it matters" and the Management
focus (the approved Business Opportunities sentences, not new text; the focus sits beside the headline on a wide card
and under it on a narrow one). Four tiles follow: Now (latest 4 weeks), Before (previous 8 weeks, baseline), Change (with
the weeks moved) and Evidence (strength and sample size), all existing values. The tiles are one row on a wide area and 2 × 2
on a narrower one (a container query, so they follow the space available, not the window).
(3) **Body (stage 2).** The same six steps and the same items, regrouped; each item is drawn exactly once with its tag
(ACTUAL, CONFIRMED, TIMING ONLY, HYPOTHESIS, RECOMMENDATION (FOR REVIEW) or ESTIMATE), for the template brief and for the
AI brief alike. The trend chart (12 weeks, the baseline and latest periods shaded and keyed, the main segment dotted) sits
beside section 3 on a wide area and above it on a narrow one. Section 3 has two parts, "3a · What the data confirms"
(solid edge) and "3b · Still to verify" (dotted edge, the hypotheses). Section 4 shows the options to test, for review;
section 5 the estimate with its overlap warning; section 6 how success is measured, ending with the fixed disclaimer.
Two fold-outs are closed by default: "Problem statement and method (steps 1 and 2…)" holds the problem statement and the
statistical rules, and "Timing coincidences (part of step 3)" holds the timing items (the approved AI-1 and AI-2 placement).
(4) **The AI control (stage 3).** The "Write AI brief (Claude)" button and its note sit in one quiet bar. The note is 13px
in the secondary text colour (#A9B0CF) and sits beside the button (below it when the area is narrow). Its wording
(AI-9) and the button's behaviour, fallbacks and messages are unchanged, and the Template brief / AI brief label and
footer still show which kind of brief is on screen. The estimate box in section 5 is one rectangle instead of a wrapped
inline fragment.
(5) **Responsive behaviour.** At 1440px: chips on one row; tiles four across; chart (about 650px) beside section 3 (about
480px); sections 5 and 6 side by side. At 1024px: chips on two rows; tiles 2 × 2; one column (chart, then 3a, 3b and 4);
no horizontal scrolling at either width.
(6) **Tests.** `dev/check_investigation.py` checks all 17 findings (header, tiles, steps, every item once, placement by
tag), the rail, the dropdown, previous / next, the deep link, the per-finding AI button state, the closed fold-outs, the
simulated AI brief, and that the frozen files are unchanged.

**Amendment AI-12 (enriched template brief for Findings #1 and #2; approved 4 December 2026).** Presentation and fixed
wording only. It brings forward, for these two findings only, approved parts of AI-3 (testability labels), AI-4 (the
executive summary) and AI-5 (the implication line). It adds no calculation, no figure, no cause and no recommendation;
`investigation.py`, `ai_brief.py`, the evidence pack, the detector, the estimates and every other finding are unchanged,
and live requests stay switched off. Not adopted: the 11.6 pattern sentence and comparison (new calculations, M3), the
AI-7 brief restructure (M4), recommendation data labels (never approved), and "watch" measures.
(1) **Where it lives.** `views/ai_investigation_enrichment.py` (plain Python, no screen code) holds the explicit registry
`ENABLED` (the measure-and-slice keys of #1 and #2), the approved wording tables, and the supporting link; `brief()` in
`views/ai_investigation_content.py` calls it and adds the items below. For any finding outside `ENABLED` the helper returns
nothing and `brief()` is exactly as before. The AI brief (simulated or live) is built from the same `brief()` items, so it
follows with no change to the AI code; each added item keeps an existing step, tag and reference group.
(2) **What is added, in the existing six steps.** Step 1 (the executive summary, with the existing problem statement): one line
"What this means: …" (AI-5): #1 "requests wait longer before a specialist handles them."; #2 "applicants who stop at this step
do not submit an application." Step 3: each hypothesis keeps "Worth checking: …" and gains "Testability: …" (AI-3): #1 "more
requests of this type" is "Covered by existing evidence (finding #4 Assistance requests per week shows assistance-request volume
rose; supporting evidence only, not proof that higher volume caused longer routing)" and "routing or specialist capacity not
keeping up" is "Not testable (no capacity or staffing data recorded)"; #2 "a change in the step's design, wording or length" is
"Not testable (no change log)", "a technical issue on some devices or browsers" is "Partly testable (device recorded; browser and
error data not recorded)" and "a change in documents or checks required" is "Not testable (requirements are recorded only for
submitted applications)". Step 5: an assumptions sentence added to the estimate item, written for each kind of estimate from the
pack's own estimate fields so it agrees with the "Assumptions and calculation" table on Business Opportunities: for #1 (waiting
time) "Assumptions: the gap to the previous 8-week level is assumed to close completely; the estimate is the extra days per case
multiplied by the cases measured in the last 4 weeks, and no funnel steps apply to this measure."; for #2 (loan volume) the same
opening, then that the extra applicants who stopped at this step are assumed to have gone on as the earlier cohort did
(applications started 31 Aug–25 Oct 2026, with outcomes known on 22 Nov 2026): the share past step 4 who submit, the share approved
(of decided) and the share funded (of approved, loans still in progress left out), valued at the average funded loan (cohort's funded
new loans). The table's figures are not repeated, because the number safeguard allows only figures that are in the evidence pack.
Step 6, before the closing disclaimer: for #1 "Scope of the measure: " plus the measure's approved limit (customer requests and
notices routed to a specialist, not collections cases in general), and for both "Limit: two measures moving together never
establishes that one caused the other." (the AI-3 sentence). Steps 2 and 4 and the confirmed items are unchanged.
(3) **The #4 reference.** The helper resolves the supporting finding's number and title with the same two functions the page
uses for its own # numbers (`opportunities_content.findings` and `rank_numbers`) over the same cached `findings.get_results()`,
only for #1, so there is no second ranking and no extra detector run. If that finding were not among the current problems, the
label is left off rather than invented.
(4) **Page.** For #1 and #2 only (the same `ENABLED` registry) step 1 is shown openly above the chart and the first fold-out holds
step 2 ("Method and statistics (step 2: the statistical rules)"). Every other finding keeps the existing fold-out "Problem
statement and method (steps 1 and 2…)". The button, rail, header, tiles, chart and sections 3 to 6 are unchanged.
(5) **Tests.** `dev/check_investigation.py` group 11 compares the brief and the page of each of the other 15 findings with the
commit before this amendment (identical), checks the exact additions for #1 and #2 against separately typed text, reconciles the
assumptions sentences with the table, checks the #4 resolution and the single read of the cached results, runs the number and
cause-word safeguards, and runs the simulated AI brief (no API call) on both.

**Amendment UI-1 (the period switch is no longer clipped on narrower windows; approved 4 December 2026).** Layout only.
(1) **Problem.** On the six pages that carry the shared "Month to date | Last 4 weeks" switch (Business Overview, Acquisition,
Underwriting, Funding, Collections, Servicing) the header is two columns in a fixed 74% / 26% split. At a 1024px window the
switch's column is 181px wide while its two buttons need 221px, so "Last 4 weeks" was cut off by 40px (only 67 of its 107px
showed). It happens below about 1150px; at 1440px the column is wide enough. The Synthetic data badge is not the cause (it sits
in the other column); the split dates from the first pages.
(2) **Change.** One CSS block in `ui.py` (the shared styling), above 640px only: the column that contains the switch takes the
width its buttons need (`flex: 0 0 auto; min-width: fit-content`), the title column takes the rest and may shrink, and the row
does not wrap. The switch is found by its own key (`st-key-ot_period_widget`, verified on the rendered page), so no other
column or control is touched. Phone widths (640px and below) keep the existing stacked layout.
(3) **Not changed.** The buttons' wording, colours and behaviour, `period_selector()` and the period logic, every page file,
the badge rule, and all calculations. Side effect: where the title column becomes narrower (about 1024px and below) the period
text beside the title may wrap onto an extra short line; nothing is clipped.
(4) **Tests.** `dev/check_investigation.py` (G8) checks the block, its key, and that exactly the six pages use the switch;
the `ui.py` protection checks in it and in `dev/check_opportunities.py` now allow exactly these eight added lines and no
other change to `ui.py`.

**Amendment AI-13 (plain-English sections 3 to 6 for Findings #1 and #2; approved 4 December 2026).** Wording and
presentation only, for the findings in `ENABLED` (#1 and #2); the other 15 findings are unchanged. It changes no calculation,
figure, evidence item, assumption, detector rule or business rule, and the six-step structure, the data tags, the step
titles used by the AI layer, the fixed disclaimer constant (`realised.DISCLAIMER`) and every safeguard are unchanged. Live
requests stay switched off. Purpose: a reader with no lending background should follow what happened, what the data shows,
what still needs investigating, what could be tried and how success would be judged.
(1) **Rule change (the only one).** For these two findings a hypothesis is shown as a question, followed by how far it can be
tested today, and an option is shown without the "Option to test:" prefix; "Worth checking:" and "Option to test:" (DESIGN
11.4 / AI-3) remain the wording for every other finding. The tags HYPOTHESIS and RECOMMENDATION (FOR REVIEW) stay on the data.
(2) **Section 3 (shown as "What may be driving the change").** "3a · What the data shows" restates the confirmed facts in
plain words, with the figures read from the pack's own text: #1 "Assistance requests account for almost all of the increase in
waiting time. Average routing time for these requests increased from 1.29 to 4.55 days." (for a waiting-time measure the
detector's "extra cases" are extra waiting time, not extra requests); #2 the equivalent for mobile applicants, and "Some of these
same applications are also included in Finding #10, which tracks mobile application completion." for the overlap (used only when
the linked finding is that one; otherwise the original sentence stays). "3b · Questions to investigate" shows each hypothesis as a question with its explanation on a
separate line (existing evidence, partly testable or not currently testable), replacing the AI-12 "Testability:" suffix; #1's
first explanation names Finding #4 and says the evidence is consistent with the hypothesis but does not establish causation.
(3) **Section 4 ("Options to test").** Status FOR REVIEW, description "Potential approaches for further investigation", and
the approved options without a repeated pill. They are investigation options, not approved solutions or committed actions.
(4) **Section 5 ("Potential impact").** #1: "Estimated additional waiting time over four weeks: approximately 326 case-days.",
then that this is 1.93 additional waiting days per case accumulated across the cases measured and does not mean one customer
waited 326 days, then "Potential opportunity: the reduction in waiting time if performance returns to its previous 8-week
level." #2 keeps its estimate and says "Potential opportunity: the additional funded loan volume if the share returned to its
previous 8-week level." Where the app has found no overlap with another finding's estimate (#1) the item says "No overlap with
another finding's estimate has been identified." (the app compares only findings built from the same records, so the sentence
claims no more than that). For #2 the overlap item reads "Overlap with Finding #10: some applications are counted in both
estimates. Do not add the estimates." (again only for that finding; otherwise the original warning stays). The AI-12 assumptions
sentence stays inside the same estimate item. Estimates are never presented as revenue or profit.
(5) **Section 6 ("Success measurement", "How success will be evaluated", no "ACTUAL, LATER" pill).** Five labelled lines: TARGET
(return to the previous 8-week level, 1.34 days for #1 and 11.9% for #2, over the four complete weeks after the implementation
week), DATA AVAILABLE (outcome measurement is not yet available; data ends on 22 November 2026), MEASURE SCOPE (#1: the approved
scope wording; #2: the measure's own name in words, "Covers the share of started applications that stopped at step 4 (bank and
income verification)"; where neither exists the line reads "Not currently available."), INTERPRETATION LIMIT (two measures
moving together does not establish that one caused the other) and ATTRIBUTION LIMIT (the fixed disclaimer, verbatim). The
labels are display only: the lines keep their ACTUAL tag, the disclaimer stays last, and a line without a recognised text keeps
its tag.
(6) **Safeguards on the wording.** Each rule recognises the pack's text (a confirmed fact, a frozen hypothesis, a frozen
recommendation, the estimate text); where it does not, the original wording is kept rather than inventing any. Every figure
comes from the pack, so the number and cause-word safeguards still apply, and the simulated AI brief follows the same items.
(7) **Where.** `views/ai_investigation_enrichment.py` (the wording and the display headings), `views/ai_investigation_content.py`
(applies it in `brief()`), `views/ai_investigation.py` (headings, pills and the note line, for the same findings only).
(8) **Tests.** `dev/check_investigation.py` group 12 checks the headings, labels, note lines, complete population and the
fallback; group 11 and the earlier brief checks type the new wording separately; the other 15 findings are still compared with
the commit before AI-12 (identical brief and page).

**Amendment AI-14 (plain-English explanation of Finding #2's loan-volume estimate; approved 13 December 2026).** Wording and
presentation only, for Finding #2 (the verification drop-off). It changes no calculation, estimate, conversion rate,
assumption, cohort date, data source, detector rule or business rule; the estimate box ("≈ $298k per 4 weeks (≈ 23 loans)") is
read from the evidence pack exactly as before. It amends the step-5 wording recorded in AI-13 (4) and the assumptions sentence
recorded in AI-12 (2), for #2 only; AI-12 and AI-13 above are left as they were, as the history of what was approved then.
Live requests stay switched off, and no AI call is added.
(1) **Problem.** For #2 the step-5 text after the estimate was one long sentence ("Assumptions: the gap to the previous 8-week
level is assumed to close completely, so the extra applicants … the share past step 4 who submit, the share approved (of
decided) and the share funded (of approved, loans still in progress left out), valued at the average funded loan …") that a
manager found hard to follow.
(2) **New wording.** After the estimate box: "Potential opportunity: Estimated additional funded loan volume if the verification
drop-off rate returns to its previous 8-week level." Then, as separate lines: "How this is estimated: We assume the additional
applicants who stopped at verification during the last 4 weeks could progress in the same way as applicants in the previous
8-week period."; "The estimate applies the earlier cohort's conversion rates at each subsequent stage:" followed by three
bullets (the percentage of applicants who moved past verification and submitted an application; of decided applications that
were approved; of approved loans that were funded, excluding loans still in progress); "The resulting estimated number of
additional funded loans is then multiplied by the cohort's average funded loan amount."; and "Reference period: Previous 8
weeks: 31 August–25 October 2026. Outcomes measured as of 22 November 2026." The three bullets are the same three funnel steps,
in the same order, as the "Assumptions and calculation" table on Business Opportunities, and "the cohort's average funded loan"
is that table's average-loan row. The overlap item ("Overlap with Finding #10 … Do not add the estimates.") is unchanged and
still follows.
(3) **Dates.** The two dates are not typed: the helper reads them from the same constant the table uses
(`opportunities_content.COHORT_PERIOD`) and only writes them out in full ("31 Aug" as "31 August"), so there is still one source.
If that constant ever stops having the expected form, or the estimate is not #2's with its three funnel steps and an average
loan, the helper returns nothing for this wording and the earlier AI-12 / AI-13 sentence is shown instead (nothing is invented).
(4) **Presentation.** `views/ai_investigation.py` gains `lines_html()`: an estimate item whose text contains line breaks is
drawn as paragraphs (each line after the first is its own block) with consecutive "- " lines as one bullet list; the same
escaping as before applies to every piece of text. An item with no line break takes the original single-line path, so every
other item of every finding is drawn exactly as before. In the plain text of the brief (the safeguards, the AI layer's
references, the simulated brief) the item is the same words with line breaks and "- " at the start of each bullet.
(5) **What is not changed.** #1's step 5 and its assumptions sentence; sections 1 to 4 and 6; the other 15 findings' briefs and
pages; the estimate itself, its overlap with #10, and the Business Opportunities page and its table.
(6) **Where.** `views/ai_investigation_enrichment.py` (the wording and its guard), `views/ai_investigation.py` (the layout).
(7) **Tests.** `dev/check_investigation.py` types #2's new wording separately (as lines), checks the three bullets against the
table's three step names and average-loan row, rebuilds the two dates from `COHORT_PERIOD` and requires them in the text, looks
for each line on the page, and allows "8 weeks" in the helper's wording (the check that the helper holds no typed figure); the
check that every item is drawn exactly once ignores the line breaks and bullet markers. The other 15 findings are still
compared with the commit before AI-12 (identical brief and page).

**Amendment AI-15 (AI Investigation: presentation and navigation; approved 15 December 2026).** Presentation only. The six-step
template, `STEP_TITLES`, every item and tag, the evidence packs and request payloads (all 17 compared before and after: identical),
`ai_brief.py`, `investigation.py`, the number and cause-word safeguards, the validation and fallback logic, the live-AI switch
(still off; no request is made) and every Business Opportunities file are unchanged. *Reason (audit AI-1):* the statistical
evidence was hidden in a fold-out below step 6, steps 1 and 2 were laid out differently for #1 and #2 than for the other 15
findings, the switched-off state produced two messages (one in amber, as if it were a fault) and the back link lost the finding.
*(1) Steps 1 and 2 are open cards for all 17 findings,* in order, directly above the trend chart and step 3. Step 2 (the four
statistical rules) is no longer inside a fold-out; its text, tags and order are word for word the same, and so is step 1 (#1 and
#2 keep the extra "What this means" line from AI-12). The two old fold-outs ("Method and statistics" and "Problem statement and
method") are removed; "Timing coincidences" stays closed. *(2) Calm switched-off message.* When the reason for the template brief
is exactly `ai_brief.SWITCHED_OFF_REASON` (read only), no amber box is drawn: the approved note beside the button
(`NOTE_LIVE_OFF`) is the one message. The amber box and its text are unchanged for every real failure (a failed check, a bad
reply, the request limit, a missing key). *(3) Back link.* "← Business Opportunities" becomes "← Back to finding #N in Business
Opportunities", linking to `opportunities?evidence=N#details` (Amendment MR-14); the link to the underlying page is kept.
*(4) Fixed line under the header and periods:* "AI suggestions are not established causes." (shown for the template and the AI
brief alike). It is page text outside the brief, so no safeguard reads it; it has no figure and no cause word. The footer "Written
from the evidence pack by fixed rules; no AI model was used for this brief." (and the AI-brief footer when an AI brief is shown)
is kept unchanged, so the new line does not say or imply that an AI model wrote the brief. The header may wrap (a style
on the header only) so the longer back link does not split the "TEMPLATE BRIEF" label on a phone.
*Not done, on purpose:* the three mentions of a finding's overlap (the Business Opportunities "Why it matters" text, the CONFIRMED
item in step 3 and the ESTIMATE item in step 5) are separate tagged items that the AI-brief checks require exactly once, so none
is hidden; the blank band above the header is the shared page padding in `ui.py` (not changed); wording for findings other than
#1 and #2, and heading renames, are later phases. *Verification:* `check_investigation` 110 (seven new checks P1-P7; G6, H2, E8 and
E9 updated to the new layout), `check_ai_brief` 131 (the "button pressed, live off" check now expects no amber box and the note
once), `check_opportunities` 240 (N10 no longer lists the AI page as frozen) and the other six suites pass.

**Amendment AI-16 (AI Investigation: wording of titles, headings and labels; approved 16 December 2026).** Display wording only.
Item wording (every line of the brief, including "Worth checking:", "Option to test:", the step 6 status sentences and the
timing sentence), the tags (`ACTUAL`, `CONFIRMED`, `TIMING ONLY`, `HYPOTHESIS`, `RECOMMENDATION (FOR REVIEW)`, `ESTIMATE`), `STEP_TITLES`,
the six-step template and order, the evidence packs, the request payloads, the validation and fallback logic, the safeguards, the
calculations, priorities, overlap rules and every style are unchanged (the 17 packs and payload hashes were compared before and
after: identical; the page's style block is identical to AI-15). The live-AI switch stays off. *Reason (audit AI-1):* #1 and #2
had plain-English headings (AI-13) and the other 15 findings had the template's own titles, and two headings ("What may be driving
the change", "Contributing factors") leaned toward cause.
*One set of headings for all 17 findings (`enrichment.DISPLAY`, read only by the page):* step 1 "What changed"; step 2 "Why this
was flagged" (the heading the same four rules carry on Business Opportunities); step 3 "What the data shows, and what to
investigate" (step 3 holds confirmed facts and unverified questions; its sub-headings are 3a "What the data confirms" and 3b
"Still to verify"); step 4 "Options to test" with the sub-line "Options to test, for review"; step 5 "Potential impact"; step 6
keeps "Success measurement" with the sub-line "How success will be measured". *Chips and pills (labels only; every item keeps its
tag):* the card chip of step 4 reads "FOR REVIEW" and that of step 6 "TO BE MEASURED" (all 17, including #1 and #2, whose five
labelled step 6 lines are unchanged); steps 1, 2, 4 and 6 are single-class cards, so their lines draw no repeated pill (the chip
carries the class); step 3 keeps CONFIRMED, TIMING ONLY and HYPOTHESIS on every line and step 5 keeps ESTIMATE on every line, so
the separation of actual, hypothetical and estimated stays visible. *Not changed, on purpose:* the step 6 status sentences
("Not measurable yet: ..." for most findings against "Outcome measurement is not yet available" for #1 and #2), the
hypothesis and option prefixes and the timing and overlap sentences, because they are item wording that the AI-brief checks and
the request payloads use; unifying them needs a later amendment that accepts new payloads. The recommended single expression for
that later change is "Not measurable yet: the data ends on 22 Nov 2026", the term used across Business Opportunities. Visual
refinement (spacing, alignment, contrast, typography, colour) belongs to a separate audit (AI-3A). *Verification:* `check_investigation`
117 (seven new checks Q1-Q7; G1, H1, H3, E8, F1 and F3 updated to the new wording), `check_ai_brief` 131 (two checks updated),
and the other seven suites pass.

**Amendment AI-17 (AI Investigation: visual polish; approved 16 December 2026).** Presentation only, for this page only. Item
wording, tags, `STEP_TITLES`, the evidence packs, request payloads, safeguards and calculations are unchanged (the 17 pack and payload
hashes were compared before and after: identical), live AI stays off, and `ui.py`, Business Opportunities and every other page are
untouched. *Reason (audit AI-3A, from measurements of the rendered page):* the page title was declared 22px but drew at 14px; the
step 6 card was stretched to the height of step 5 (on #2: 526px holding about 270px of content); step 4 said the same thing three
times; at 375px Previous and Next stacked as two full-width buttons; and small labels used a grey (`#7D84A8`, 5.1:1 on the cards)
that was the weakest text on the page. *Changes:* (E1) the title is drawn by two shared rules (`.ot-sec h2 { font-size:14px
!important }` and `.ot-sec span { font-size:13px; color:#7D84A8 }` for the heading's inner span); Streamlit drops an inline
`!important`, so the page adds one rule scoped to its own heading, `.ot-sec h2:has(.inv-template,.inv-ai,.inv-simulated)>span`
(and the h2 itself) with `font-size:22px!important`; `ui.py` is not edited and no other page has such a heading. A second rule on
the same selector gives the title the primary text colour `#ECEEFA` (it was the shared muted grey `#7D84A8`; contrast 17:1 on the page
background); the TEMPLATE BRIEF pill beside it keeps its own neutral `#A9B0CF`; (H1) `.inv-two` aligns its cards to the
top, so each of steps 5 and 6 is as tall as its own content; (H2) `enrichment.DISPLAY` no longer lists a step 4 sub-line (the title
"Options to test", the FOR REVIEW chip and every item are unchanged); (H3) the Previous, Next and dropdown controls sit in a
container keyed `inv_nav`, and below 640px Previous and Next share one row with the dropdown on its own row; (H4) tile labels, the
chart key, the footer and the five step 6 labels of #1 and #2 use `#A9B0CF` (8.7:1 on the cards, 9.3:1 on the page), scoped as
`.inv-tiles .ot-lbl`, `.st-key-inv_body .ot-period-key`, `.inv-actual .inv-tag` and the footer's own inline colour. *Colours:* the
FOR REVIEW chip is blue (`#8EA2FF`) and the TEMPLATE BRIEF pill is neutral instead of amber (its text colour needed the rule
`.ot-sec .inv-template`, because the shared `.ot-sec span` rule outranks a plain class). Green (confirmed), the dashed grey
hypotheses, violet estimates, grey limits, amber (timing only, Medium priority, failures), red (High priority) and the dark theme are
unchanged. *Not changed, on purpose:* the blank area beside a taller step 3 (page background under the trend chart: about 220px on
#2, 36px on #7, 13px on #8 and #16), which alignment cannot remove because the chart is not a card; the Timing coincidences
position; any colour legend; the AI button's prominence. *Verification:* `check_investigation` (the style-freeze check is re-based
on the AI-16 commit with an allow-list of the approved rules, and new checks cover the title, the chips, contrast ratios and the
navigation), all nine suites and a browser pass on #1, #2, #7, #8 and #16 at 1440 and 375px.

**Amendment AI-18 (AI Investigation: visual hierarchy, Stage 1 of AI-3B Direction B; approved 18 December 2026).** Presentation
only, for this page only. Item wording, tags, `STEP_TITLES`, the evidence packs, request payloads, safeguards, calculations,
priorities, overlaps and navigation are unchanged (the 17 pack and payload hashes and the Business Overview fingerprint were compared
before and after: identical; the page text of all 17 findings equals the AI-17 text once styles, arrows and spacing are ignored),
live AI stays off, and `ui.py`, Business Overview, Business Opportunities and every other file outside the page and its checks are
untouched. *Reason (assessment AI-3B):* every card shared one fill and a faint border, KPI values were the same white and nearly the
same size as body text, the steps looked alike, and the semantic colours appeared only in small tags. *Changes (all style rules are
scoped to this page's own classes, in its own style block):* (1) the page title is 28px bold white (24px on a phone, with the
TEMPLATE BRIEF pill on its own line below it) and the finding title is 26px bold white (23px on a phone); (2) the four key-number
tiles show 34px values (26px on a phone, where a value may wrap) with the unit in a smaller `#B7BEDD`, and a 3px top bar each: blue for
Now, grey for Before, the movement tone for Change and green for Evidence; the Evidence value is green `#34D399`; (3) the
Change tile shows an arrow for the DIRECTION of the move (up or down) and a tone for whether that move is FAVOURABLE, taken from the
detector's own `better` direction through the existing `ui.change_tone()` (the rule Business Overview uses): good = green `#34D399`,
bad = rose `#FF7C92`, zero, unknown or a change that rounds to zero = grey `#9AA3C7` with no arrow. All 17 findings are problems, so
all 17 are unfavourable; the green and grey cases are covered by synthetic checks; (4) each step card has a 4px left rail (3px on a
phone): grey for steps 1, 2 and 6, green for 3, blue `#8EA2FF` for 4, violet `#8B5CF6` for 5, with a faint blue wash on step 4 and a
faint violet wash on step 5, a soft shadow and a hairline border; (5) the tile subtitle may wrap (it was clipped at 375px:
"previous 8 weeks (baseline)"). *Colours:* the red, green, violet, blue and amber meanings and the priority pills are unchanged; the
rose `#FF7C92` is lighter than the High pill's `#F2637A` on purpose, so a bad change is not read as a High priority. Every text and
background pair is at least 4.5:1 (checked from the style values). *Not included (Stage 2, not approved):* hero priority bar, solid
step circles, gradient button, stronger estimate callout, chart card, background glow, hover effects. *Verification:*
`check_investigation` (new group 14, R1 to R9: the arrow and tone on all 17 real findings, synthetic favourable, unfavourable, zero,
unknown, NaN and rounds-to-zero cases, unchanged wording against the AI-17 page, step classes and rails, contrast, style scope and
byte-identical shared files, the phone rules, and no Stage 2 rule; Q6, Q6b and Q10 now compare the AI-17 commit with AI-16 as fixed
history), all nine suites, and a browser pass on #1, #2, #7, #8 and #16 (and #4 and #15 for the longest values) at 1440 and 375px.

### 9.5 Module pages (2–6 and 8)

Same frame (sidebar, header, filter toolbar, KPI tile style). The body is built
for the area's job, using the metrics in section 10. Quality Insights keeps its
existing calculations; only the presentation changes.

Module pages show facts only until problem detection exists (Step 9): no findings,
causes, recommendations, Attention labels or estimated impacts.

**Page filters** (`ui.filter_bar`) sit in one row under the header and apply to that
page only; they reset when the user leaves the page. A choice that no longer fits
another filter (e.g. a campaign outside a newly chosen traffic source) goes back to
"All". Every rate uses the filtered records as its denominator.

#### 9.5.1 Acquisition & Application (Step 6a)

```
┌ Acquisition & Application · period label ················ [Synthetic data] [MTD | Last 4 weeks] ┐
│ [All traffic sources ▾]   [All campaigns ▾]   [All devices ▾]                                   │
│ Website visits │ Visit → start │ Starts │ Start → complete │ Completions │ Not submitted         │
│ Drop-off by application step: bars, Mobile (blue) vs Desktop (orchid), current period            │
│ Campaigns table: visits, starts, visit → start (+ change), start → complete, approved            │
│ Weekly visit → start | weekly start → complete (26 weeks, selected periods shaded)               │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

| Measure | Definition (all after the page filters) | Basis |
|---|---|---|
| Website visits | Sessions with Visit Date in the period | Flow: total (MTD) / per week (Last 4 weeks); change on the per-day rate |
| Visit → start | Of those visits, the share with Application Started = Yes (same visits above and below the line) | Rate |
| Starts | Applications with Start Date in the period (= Business Overview "Applications started") | Flow |
| Start → complete | Of the applications started in the period, the share submitted (application cohort) | Rate |
| Completions | Applications with Submit Date in the period (= Business Overview funnel "Applications completed") | Flow |
| Not submitted (was "Abandoned starts"; Amendment MR-1) | Applications started in the period and never submitted. Shown as a count, because as a rate it would be exactly 1 − start → complete. A note under the tiles shows started = submitted + not submitted (the same applications) and explains that completions count by submission date | Flow |
| Drop-off by step | Of the applications started in the period on that device, the share that stopped at each of the 5 steps without submitting; hover shows the comparison period | Rate |
| Campaign table | Current-period totals per campaign; visits with no campaign form one row ("No campaign (direct / organic)"); approved = applications started in the period and approved by the data cut-off | Totals and rates |
| Weekly trend | Visit → start by week of visit; start → complete by week started | Rate per week |

The Business Overview's "Mobile drop-off" card is a different, narrower measure (of
mobile applications that reached step 4, the share that stopped there).

**Period kept when following a link:** Business Overview card links carry the period
(`acquisition?period=rolling`), and the period selector reads it when a page opens in
a new session; the page address is kept up to date with the selector. Quality Insights
links carry no period (it keeps its own windows).

Implemented in `acquisition_metrics.py`, `views/acquisition_content.py` and
`views/acquisition.py`; checked by `dev/check_acquisition.py` (independent pandas
recalculation in both modes and for several filter choices, filter and funnel
consistency, content and safety checks).

#### 9.5.2 Underwriting & Decisioning (Step 6b)

```
┌ Underwriting & Decisioning · period label ················ [Synthetic data] [MTD | Last 4 weeks] ┐
│ [All traffic sources ▾]   [All devices ▾]   [All verification types ▾]                           │
│ Decisions │ Approval rate (of decisions) │ Pending now │ Manual reviews │ Review turnaround │ Time to decision │
│ Pending applications on the reporting date: by age  |  by pending reason                        │
│ Decline reasons (% of declines in the period)                                                   │
│ Decisions per week (approved / declined, stacked) | Manual review turnaround per week            │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

All measures use submitted applications only, after the page filters.

| Measure | Definition | Basis |
|---|---|---|
| Decisions | Approved or declined, by Decision Date (= Business Overview "Decisions a week" card) | Flow: total (MTD) / per week (Last 4 weeks); change on the per-day rate |
| Approval rate | Approved ÷ decisions in the period, labelled **"of decisions"**. Since Amendment MR-1 the Business Overview uses the same definition (labelled "of decided applications") | Rate |
| Pending now | **Point in time**: submitted on or before the date and not decided by it. Current = reporting date (22 Nov); comparison = the comparison period's last day (22 Oct for MTD, 25 Oct for Last 4 weeks). Change shown as a count difference | Count on a date |
| Manual reviews | Decisions in the period that went through manual review ÷ decisions | Rate |
| Review turnaround | Average Review Turnaround Days of manual reviews ending in the period (= Business Overview card) | Average days |
| Time to decision | Average days from Submit Date to Decision Date, for decisions in the period | Average days |
| Pending by age | Days since submission on the date: 0–2, 3–7, 8–14, 15+; the buckets add up to the pending total | Count on a date |
| Pending by reason | Recorded pending reason of the applications pending **on that date only** (not every application that ever waited); adds up to the pending total. Missing reason = "No reason recorded" | Count on a date |
| Decline reasons | Declines in the period by reason, as % of all declines; hover shows the comparison period | Rate |
| Weekly charts | Approved and declined per decision week; average review turnaround per week the review ended | Per week |

No decline-rate tile: every decision is an approval or a decline, so it would always
equal 100% − approval rate. "Time to decision" takes its place.

**Verification type filter** (column "Verification Needed", checked in the data):
"Income check", "Bank check", "Identity check" (an application needing several checks
counts under each), "No verification needed" (blank: always approved or still pending,
never declined), "Not assessed" (a credit decline before verification was considered:
never approved).

Implemented in `underwriting_metrics.py`, `views/underwriting_content.py` and
`views/underwriting.py`; checked by `dev/check_underwriting.py` (independent pandas
recalculation in both modes and for nine filter choices, a day-by-day rebuild of the
pending counts, reconciliation of age buckets and reasons, filter and Overview
consistency, content and safety checks).

#### 9.5.3 Funding (Step 7a)

```
┌ Funding · period label ··································· [Synthetic data] [MTD | Last 4 weeks] ┐
│ [All payment methods ▾]                    [All loan purposes ▾]                                 │
│ Offers accepted │ Loans funded │ New loan funding │ Funding success │ Days to fund │ In progress now │
│ Days to fund by payment method          | Failed and cancelled loans by reason                    │
│ Amount funded per week                  | Days to fund per week                                   │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

New loans only. loans.csv holds **accepted offers only** (1,591 of 1,904 approvals).

| Measure | Definition (after the page filters) | Basis |
|---|---|---|
| Offers accepted | Of the approvals decided from the period's first day to **5 days before its last day**, the share that became a loan. Customers accept within 0–5 days, so younger approvals are left out; the same rule applies to both periods and the tile names the last approval date counted ("approved to 17 Nov") | Rate |
| Loans funded | Funded, by Outcome Date (= Business Overview tile) | Flow |
| New loan funding | Funded amount of those loans (= Business Overview tile) | Current-period total; change on the per-day rate |
| Funding success | Funded ÷ (funded + failed + cancelled), by Outcome Date (= Business Overview card). Labelled "of final outcomes", with a note: loans still in progress and offers never accepted are excluded; the Business Overview's Approved → Funded follows approvals instead (Amendment MR-1; calculation unchanged) | Rate |
| Days to fund | Average days from approval to funding, loans funded in the period (for "Direct pay to creditors" this equals the Business Overview "Direct-pay funding time" card) | Average days |
| In progress now | **Point in time**: accepted on or before the date, not yet funded, failed or cancelled on it. Reporting date vs the comparison period's last day; on 22 Nov it equals the Overview "+40 still in progress" pill | Count on a date |
| Days by payment method | Average days to fund per method, current period; hover shows the comparison period | Average days |
| Failed and cancelled loans | By reason and outcome (failed / cancelled), current period; hover compares **per week** in both periods (Step 7b fix: the periods can differ in length, so raw counts are never set side by side) | Counts; per week in the hover |
| Weekly charts | Amount funded and average days to fund, by week funded | Per week |

**Filters:** Payment method and Loan purpose (Loan purpose matches between applications
and loans). The payment method is chosen when an offer is accepted, so approvals that
were never accepted have none: with a payment-method filter, Offers accepted shows
"n/a: method filtered". A "Funding status" filter was not used, because one status alone
would make Funding success meaningless.

Implemented in `funding_metrics.py`, `views/funding_content.py` and `views/funding.py`;
checked by `dev/check_funding.py` (independent pandas recalculation in both modes and for
six filter choices, a loan-by-loan rebuild of the in-progress counts, the 5-day rule,
filter and Overview consistency, content and safety checks).

#### 9.5.4 Customer Servicing (Step 7b)

```
┌ Customer Servicing · period label ························ [Synthetic data] [MTD | Last 4 weeks] ┐
│ [All channels ▾]          [All teams ▾]          [All contact reasons ▾]                          │
│ Contacts │ Resolved first time │ Repeat contacts │ Resolution time │ Complaints │ Open complaints  │
│ Contacts by reason (8 largest + other) | Complaint categories table                               │
│ Contacts per week                      | Repeat contacts per week (% of tracked)                  │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

Contacts are interactions.csv (three teams: Customer Servicing, Collections, Application
Support). Every complaint links to one contact (same date and channel), so complaints
follow the contact filters.

| Measure | Definition (after the page filters) | Basis |
|---|---|---|
| Contacts | Contacts by Interaction Date | Flow |
| Resolved first time | "Resolved first contact" ÷ contacts, **Customer Servicing and Application Support teams only** (Collections contacts end in payment outcomes, never "Resolved"); tile unit "servicing teams" | Rate |
| Repeat contacts | Repeat within 7 days ÷ contacts **where repeats are tracked** (the column is blank for every Collections and Application Support contact); tile unit "of tracked". Same definition as the Business Overview card | Rate |
| Resolution time | Average Resolution Time (hours) of the contacts in the period | Average hours |
| Complaints | Complaints by Complaint Date per 1,000 contacts (= Business Overview card) | Rate per 1,000 |
| Open complaints | **Point in time**: raised on or before the date, not resolved by it (reporting date vs the comparison period's last day) | Count on a date |
| Contacts by reason | The 8 largest reasons in the current period plus "Other reasons (n reasons)"; rows add up to all contacts; hover compares **shares** of contacts (never raw totals of periods of different length) | Counts; shares in the hover |
| Complaint categories | Raised in the period, share of complaints (with change in points against the comparison period's share), open on the reporting date, average days to resolve (complaints resolved in the period) | Counts, shares, average days |
| Weekly charts | Contacts per week; repeat contacts as a % of tracked contacts per week | Per week |

With a filter that leaves no contacts the rate applies to (e.g. Team = Collections),
"Resolved first time" shows "n/a for this team", "Repeat contacts" shows "n/a: not tracked",
and the weekly repeat chart is replaced by a short muted note.

When a filter leaves three reasons or fewer (e.g. Team = Collections, where every contact is
"Past-due payment"), the reason chart switches to a compact style: a slim rounded bar with the
label inside it ("409 contacts · 100% of these contacts"), and a height fitted to the bars and
the table beside it. Display only; with more reasons the chart is unchanged.

**Approved formula change (Step 7b): the Business Overview "Repeat contacts" card** used to
divide by all contacts, including the Collections and Application Support contacts where
repeats are never recorded, which understated the rate. It now divides by tracked contacts
only and is labelled "Repeat contacts (of tracked)": Last 4 weeks 12.7% → 15.6% (was shown as
10.4% → 12.9%); month to date 12.8% → 15.6%. `lending_metrics.py` and
`dev/check_lending_metrics.py` were updated together, each with a note explaining the change.

Implemented in `servicing_metrics.py`, `views/servicing_content.py` and
`views/servicing.py`; checked by `dev/check_servicing.py` (independent pandas recalculation
in both modes and for eight filter choices, a complaint-by-complaint rebuild of the open
counts, definition, filter, breakdown and Overview consistency, content and safety checks).

#### 9.5.5 Collections & Recovery (Step 8a)

```
┌ Collections & Recovery · period label ···················· [Synthetic data] [MTD | Last 4 weeks] ┐
│ [All delinquency buckets ▾]    [All attempt types ▾]    [All event types ▾]                       │
│ 30+ days past due │ Customers reached │ Promise rate │ Promises kept │ Collected │ Accounts cured   │
│ Past-due accounts by bucket (point in time) | Special events table                                │
│ Collected per week (by date received)       | Promises kept per week                              │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

| Measure | Definition | Basis |
|---|---|---|
| 30+ days past due | Share of active loans more than 30 days past due, averaged over the weekly snapshots in the period (= Business Overview tile). **Whole portfolio** | Average of snapshots |
| Customers reached | Attempts that reached the customer ÷ attempts, by Attempt Date | Rate |
| Promise rate | Promises to pay ÷ attempts that reached the customer | Rate |
| Promises kept | Kept ÷ promises whose due date has passed ("Yes" or "No"; "Not yet due" left out), by Attempt Date (= Business Overview card) | Rate |
| Collected | Money received from collection activity, **counted on the day it was received**: a payment taken during an attempt on the attempt date, a kept promise on its promise date (it is paid in full). Counting kept promises on the call date would make recent weeks look low, because recent promises are not yet due. Collection activity only: the data has no full payments history | Current-period total; change on the per-day rate |
| Accounts cured | Active accounts past due in one weekly snapshot and current in the next, counted at the later snapshot, **per weekly snapshot in the period** (month to date holds 4 snapshots, the comparison 3), like the Overview charge-off card. **Whole portfolio** | Per week |
| Past-due accounts | Active accounts and balance in the 1–30, 31–60, 61–90 and 90+ buckets on the latest snapshot on or before the reporting date (Current is named in the subtitle, as its bar would dwarf the others); hover compares shares with the comparison date. **Whole portfolio** | Point in time |
| Special events | Per event type: events raised in the period, share (change vs the comparison period's share, never raw totals), share routed to a specialist, average days to route (for assistance requests = Business Overview "Assistance routing time" card), waiting to be routed on the reporting date (point in time) | Counts, shares, average days |
| Weekly charts | Amount collected per week by date received; promises kept per week by the week the promise was made | Per week |

**Filters:** Delinquency bucket (at the attempt) and Attempt type (call / text / email) apply
to collection attempts; Event type applies to the special-events table only. 30+ days past due,
accounts cured and the bucket chart always cover all accounts, and the filter note says so. A
"contact outcome" filter was not used, because one outcome alone would make Promise rate
meaningless.

Implemented in `collections_metrics.py`, `views/collections_content.py` and
`views/collections.py`; checked by `dev/check_collections.py` (independent pandas
recalculation in both modes and for six filter choices, an account-by-account rebuild of the
cures, independent bucket and pending-event counts, filter and Overview consistency, content and
safety checks).

#### 9.5.6 Quality Insights restyle (Step 8b, presentation only)

```
┌ Quality Insights · Last 4 weeks: 26 Oct – 22 Nov 2026 · vs previous 8 weeks · fixed windows ··· [Synthetic data] ┐
│ synthetic-data notice (muted panel)                                                                │
│ [Supervisors ▾] [Agents ▾] [LOBs ▾] [Channels ▾] [CTQ ▾] [Risk item ▾]   (multi-select as before)  │
│ CTQ poor ratings │ Risk item failures │ Risk exceptions │ Evaluation score │ Final score │ Score gap │
│ Counts behind the figures (both windows)                                                          │
│ CTQ poor rating rate | Risk item failure rate                                                     │
│ Risk exception rate  | Evaluation score vs final score                                            │
│ How to read this page · Show the underlying evaluations                                           │
└──────────────────────────────────────────────────────────────────────────────────────────────────┘
```

What changed (presentation only):
- The filters moved from the sidebar into the page's own filter row: the same six filters,
  still multi-select for supervisors, agents, LOBs and channels, with the agent list still
  narrowed to the chosen supervisors.
- The six figures are Blue & Violet tiles (previous value and change in points, coloured as
  before: rates and the score gap lower-better, the two scores higher-better). A change that
  rounds to zero shows "no change", as on every other page (it used to show "-0.0 pts").
- The "Last 4 weeks: X of Y" captions became a "Counts behind the figures" table.
- The four weekly charts use the shared chart style; the same two windows are shaded.
- The synthetic-data notice is a muted panel; small-sample notes use the shared notice style.

What did not change: `analysis.py`; the calls to `filter_data`, `compare_windows` and
`weekly_trend` (same arguments); the fixed windows (the app-wide period setting does not apply
here); every figure shown (unfiltered: 8.7% / 2.3% / 10.0%, 2.61 / 2.36 / 0.26, and the same
counts). The figures-to-text mapping is in `views/quality_insights_content.py`;
`dev/check_quality_page.py` checks the page against `analysis.py` for eight filter choices and
against the figures typed in from the page before the restyle. The other check scripts'
safety rule now covers `analysis.py` only (it previously also froze the page itself).

### 9.6 Reporting periods

One app-wide reporting-period setting, chosen at the top of the page and kept while
moving between pages. Calculations receive the period; their formulas never change.

| | Month to date (**default**) | Last 4 weeks (alternative) |
|---|---|---|
| Current period | 1st of the month → reporting date (1–22 Nov 2026) | Last 28 days (26 Oct – 22 Nov 2026) |
| Comparison period | Same elapsed calendar days of the previous month (1–22 Oct 2026) | The 56 days before (31 Aug – 25 Oct 2026) |
| Label shown | "Month to date: 1–22 Nov 2026 · vs 1–22 Oct 2026" | "Last 4 weeks: 26 Oct – 22 Nov 2026 · vs previous 8 weeks" |

Rules:

- **Month-end rule:** if the current month is longer than the previous one, the
  comparison stops at the previous month's last day (e.g. 1–31 Mar vs 1–28 Feb).
- **Never compare raw totals across periods of different length.** Every change in a
  flow (counts, money) is worked out on the **per-day rate**. When both periods have
  the same number of days this equals the change in totals.
- **Early-month warning:** in Month to date, if fewer than 7 days of the month have
  passed, a volatility warning is shown and the Last 4 weeks view is offered.
- **Reporting date:** the data cut-off (22 Nov 2026) for this synthetic dataset.

Measurement basis for every Business Overview metric:

| Metric | Month to date | Last 4 weeks |
|---|---|---|
| Applications started, loans funded | Total for the period | Per week |
| New loan funding | Total for the period | Total for the last 4 weeks; change on the weekly rate |
| Approval rate, funnel conversions, mobile drop-off, funding success, promises kept, repeat contacts (of tracked contacts, since Step 7b) | Rate | Rate |
| Funnel stage counts | Totals for the current period | Totals for the last 4 weeks |
| Outstanding principal | Latest weekly snapshot on or before the period end, vs the same for the comparison period (22 Nov vs 18 Oct) | Same rule (22 Nov vs 25 Oct) |
| 30+ and 60+ days past due | Average of the weekly snapshots taken inside each period | Same |
| Visits, decisions (area cards) | Per week (total ÷ days × 7) | Per week |
| Charge-offs (area card) | Per weekly snapshot inside the period | Same |
| Review turnaround, direct-pay funding time, assistance routing | Average days | Average days |
| Complaints per 1,000 contacts | Rate per 1,000 | Rate per 1,000 |
| Quality card (Poor skill ratings, compliance exceptions) | Rate, using the QA scoring rules of `analysis.py` on reviews inside the period | Same (equals Quality Insights) |
| Weekly charts | All 26 weeks; comparison days shaded grey, current month shaded violet | All 26 weeks; previous 8 weeks grey, last 4 weeks violet |

Which pages follow the setting:

| Page | Period |
|---|---|
| Business Overview, Acquisition, Underwriting, Funding, Customer Servicing, Collections | The shared setting (default Month to date) |
| Business Opportunities, problem detection, impact estimates, what-if | **Always Last 4 weeks vs previous 8 weeks** (stable whole weeks), labelled on the page |
| Quality Insights | Its own fixed Last 4 weeks vs previous 8 weeks windows for now; moving it onto the shared setting is a later, separate step |

Implemented in `lending_metrics.py` (`reporting_period()`, `FIXED_ROLLING`) and
checked by `dev/check_lending_metrics.py` (rolling, Month-to-date and period-rule checks).

---

## 10. Metrics and charts per module

| Module | KPI cards | Charts | Page filters |
|---|---|---|---|
| Acquisition & Application (built, Step 6a; see 9.5.1) | website visits, visit→start %, starts, start→complete %, completions, not submitted (a count, formerly "abandoned starts": the rate equals 1 − start→complete) | bar: drop-off by step, Mobile vs Desktop; campaign table; line: weekly visit→start and start→complete | campaign, traffic source, device |
| Underwriting & Decisioning (built, Step 6b; see 9.5.2) | decisions, approval rate (of decisions), pending now (point in time), manual reviews %, review turnaround (days), time to decision (days); no decline % (it equals 100% − approval rate) | bars: pending by age and by reason; bar: decline reasons; stacked bars: decisions by week; line: turnaround | traffic source, device, verification type |
| Funding (built, Step 7a; see 9.5.3) | offers accepted % (approvals at least 5 days old), loans funded, new loan funding, funding success %, days to fund, in progress now (point in time) | bar: days to fund by payment method; bar: failed and cancelled by reason; bar: amount funded by week; line: days to fund by week | payment method, loan purpose |
| Customer Servicing (built, Step 7b; see 9.5.4) | contacts, resolved first time % (servicing teams), repeat contacts % (of tracked), resolution time (hours), complaints per 1,000 contacts, open complaints (point in time) | bar: contacts by reason; table: complaint categories; bar: contacts by week; line: repeat % by week | channel, team, contact reason |
| Collections & Recovery (built, Step 8a; see 9.5.5) | 30+ days past due %, customers reached %, promise rate %, promises kept %, collected $ (by date received), accounts cured (per weekly snapshot) | bar: past-due accounts by bucket (point in time); table: special events; bar: collected by week; line: promises kept by week | delinquency bucket, attempt type, event type (events table only) |
| Business Opportunities | opportunities, high priority, largest estimated gain, actions implemented | ranked table; what-if comparison; action tracking | area, priority, sort |
| Quality Insights (restyled, Step 8b; see 9.5.6) | existing 3 QA metrics + 3 scores (unchanged); calibration gap not added yet (a new metric, to be proposed separately) | existing 4 weekly charts in the shared style; counts table | supervisor, agent, LOB / campaign, channel, CTQ category, risk item (unchanged); evaluator not added yet |

---

## 11. Findings, opportunities, what-if and investigation

The capability runs across all modules. Who does what:

| Step | Done by | Output |
|---|---|---|
| 1. Detect problems | **Python** change detector, one shared rule: big enough, enough cases, not a single-week spike | A list of findings with their actual evidence and sample sizes |
| 2. Rank and describe | **Python** (priority from size, evidence strength and estimated impact) | Opportunity records for Business Opportunities |
| 3. Estimate impact | **Python**, from explicit assumptions | Full-opportunity estimate, with its assumptions stored alongside |
| 4. What-if scenarios | **Python**, same assumptions, user-chosen improvement size | Baseline, projected outcome, incremental impact |
| 5. Investigate | **AI** writes the six-step brief from an evidence pack prepared by Python | Problem, evidence, contributing factors, proposed solution, impact, success measure |
| 6. Track actions | User marks actions Proposed → Approved → Implemented | Action status |
| 7. Measure realised improvement | **Python**, from data after implementation | Realised result, shown beside (never replacing) the estimate |

Rules:

- **Python calculates every number.** The AI interprets the evidence, explains
  possible causes and recommends actions. It never invents a number; every
  number in a brief must appear in the evidence pack (automatic check).
- **The answer key is never read** by the app, the detector or the AI. Only test
  scripts may read it, to check that the detector finds the planted patterns and
  labels the traps inconclusive.
- **Nothing is hard-coded.** The opportunities in the mockup are illustrative;
  the app lists whatever the detector finds in the data.
- **Contributing factors** are tagged Confirmed, Hypothesis or Timing only.
  Correlation and coincidental timing are never presented as proof of cause.
- **Actual, estimate and realised stay separate** (section 9.1). An estimate is
  never presented as an achieved result.

Impact estimate rule (used by both the full opportunity and what-if):

- Flow the improvement through each later funnel step at its **observed
  previous-period rate**, using one consistent group of applications (for
  example, applications started in the previous 8 weeks). Never assume every
  recovered application becomes a funded loan.
- State every assumption next to the result (rates, average loan, period).
- Validated example (opportunity "mobile drop-off at the bank & income step",
  computed from the data during the mockup review): 522 mobile applicants reached
  the step; restoring drop-off from 32.0% to 16.5% → +81 pass the step → × 94.3%
  submit → +76 completed → × 37.7% approved → +29 → × 80.3% funded → **+23 loans
  ≈ $0.30M per 4 weeks** (average loan $13,127). A 25% reduction (32.0% → 24.0%)
  closes about half the gap → **+12 loans ≈ $157k**. (Illustration from the mockup review: it
  counts applicants reaching the step and uses a mobile-only step rate, so the Step 10 real-data
  figure may differ; see 11.2.)

Briefs are built in two stages: a template brief (no AI, no cost) first, then a
Claude-written brief (needs an Anthropic API key stored in the ignored `.env`
file).

### 11.1 Change detector rules (Step 9a) — frozen before the first run

These rules were written down **before the detector was run for the first time**. They come
from general principles, not from the planted patterns: the answer key is not read, and the
rules are not adjusted to make particular findings appear. Any later change to a number in this
section must be explained and approved first, and recorded here with its reason.

**Windows.** Always the last 4 weeks (26 Oct – 22 Nov 2026) vs the previous 8 weeks
(31 Aug – 25 Oct 2026), whole Monday–Sunday weeks, whatever period a page is set to.

**Measure types and the test used for each** (a different kind of data gets a different test):

| Type | What it is | Value compared | Statistical test (two-sided) | "Cases" |
|---|---|---|---|---|
| Rate | Each case either has the outcome or not (e.g. an application abandoned at a step) | Share of cases with the outcome | Two-proportion z-test (pooled) | Cases in the denominator |
| Average | A measured amount per case (days, hours) | Mean per case | Welch's t-test on the individual values (unequal variances) | Cases measured |
| Count | Events with no natural denominator (e.g. assistance requests) | Events per week | Exact conditional binomial test for two Poisson rates (given the total, the share falling in the last 4 of 12 weeks is compared with 4/12) | Events |
| Snapshot rate | A share measured on weekly portfolio snapshots (e.g. 30+ days past due); the same loans appear every week, so loan-weeks are not independent | Mean of the weekly shares | Welch's t-test on the weekly shares (4 vs 8 values), not on loan-weeks | Loans per snapshot |

The tests are implemented in plain Python (no extra package) and checked against published
reference values in `dev/check_detector.py`.

**Four gates.** A change is only a finding if it passes all four:

1. **Big enough.** Relative change of at least 20%. For rates and snapshot rates also at least
   2 percentage points, and the relative change is measured on the **rarer outcome** (e.g.
   funding failures 4.0% → 11.3%, not funding success 96.0% → 88.7%), so rates near 100% are
   not ignored.
2. **Enough cases.** At least 30 cases in each window (snapshot rates: at least 30 loans in every
   weekly snapshot).
3. **Sustained, not a one-week spike.** At least 3 of the 4 last weeks individually moved the
   same way as the overall change, **and** the change still passes gate 1 after removing the
   single most extreme of the last 4 weeks.
4. **Unlikely to be chance.** The test above gives p < 0.01.

**Classification.**
- Fails gate 1: ignored (not listed).
- Passes gate 1, fails gate 2, 3 or 4: **Inconclusive (watch list)**, with the first failed gate
  as the reason: "too few cases", "too few events" (Amendment 1), "not sustained" /
  "one-week spike", or "could be chance".
- Passes all four: **Problem** if it moved in the measure's bad direction, **Improvement** if in
  its good direction. Measures with no good or bad direction (e.g. website visits) are not scanned.

**Segments and "where it's concentrated".** Every measure is also scanned within each value of
its page's filter dimensions (and, for portfolio measures, the loan's origination: campaign and
month). For a problem or improvement on the whole measure, a segment is reported as "mainly
there" when it holds at least 50% of the extra cases and moved the same way; this is a fact
shown by the data, never a cause. A segment-level finding is listed on its own only when the
whole measure has no finding in the same direction. Segment watch-list items are listed only
for segments with at least 30 cases in each window (smaller segments are not listed).

**Extra cases a week** (used for ranking, no money involved): rates — change × last-window
cases ÷ 4; counts — change in events per week; averages — cases affected per week (with the
change per case shown); snapshot rates — change × average loans per snapshot.

**Priority.** High: relative change (rarer outcome) at least 50%, all 4 last weeks moved the
same way, and p < 0.001. Medium: relative change at least 30%, or all 4 weeks and p < 0.001.
Low: otherwise. Within a priority band, findings are ranked by extra cases a week.
Step 10 will add estimated money impact to the ranking.

**Measures scanned (Step 9a)** — the measures already on the pages, same definitions:

| Area | Measure | Type | Better | Segments |
|---|---|---|---|---|
| Acquisition | Visit → start | Rate | Higher | Device, traffic source, campaign |
| Acquisition | Start → complete | Rate | Higher | Device, traffic source, campaign |
| Acquisition | Stopped at step 1–5 (one measure per step) | Rate | Lower | Device, traffic source, campaign |
| Underwriting | Approval rate (of decisions) | Rate | Higher | Traffic source, device, verification type |
| Underwriting | Review turnaround (days) | Average | Lower | Traffic source, device, verification type |
| Underwriting | Time to decision (days) | Average | Lower | Traffic source, device, verification type |
| Funding | Funding success | Rate | Higher | Payment method, loan purpose |
| Funding | Failed or cancelled for each recorded reason | Rate | Lower | Payment method, loan purpose |
| Funding | Days to fund | Average | Lower | Payment method, loan purpose |
| Servicing | Resolved first time (servicing teams) | Rate | Higher | Channel, team, contact reason |
| Servicing | Repeat contacts (of tracked) | Rate | Lower | Channel, team, contact reason |
| Servicing | Resolution time (hours) | Average | Lower | Channel, team, contact reason |
| Servicing | Complaints per contact, overall and for each category | Rate | Lower | Channel, team, contact reason |
| Collections | Customers reached | Rate | Higher | Delinquency bucket, attempt type |
| Collections | Promise rate | Rate | Higher | Delinquency bucket, attempt type |
| Collections | Promises kept | Rate | Higher | Delinquency bucket, attempt type |
| Collections | Special events per week, for each event type | Count | Lower (more events = more pressure) | Source |
| Collections | Days to route to a specialist | Average | Lower | Event type |
| Portfolio | 30+ and 60+ days past due | Snapshot rate | Lower | Origination campaign, origination month |
| Quality | CTQ poor rating rate (per rating) | Rate | Lower | Team, channel, LOB / campaign, CTQ category |
| Quality | Risk item failure rate (per applicable check) | Rate | Lower | Team, channel, LOB / campaign, risk item |
| Quality | Risk exception rate (per evaluation) | Rate | Lower | Team, channel, LOB / campaign |

Quality measures use `analysis.py`'s own counting rules (unchanged).

**Amendment 1 (approved after the first run, Step 9a): minimum events.** The first run showed
that the "enough cases" gate counts the denominator (loans, contacts, applications), not how
often the outcome actually happened, so some findings rested on 0–4 events, and a snapshot share
that is 0% in every last week has no variation, which makes Welch's test give a near-zero
p-value. The z-test and the t-test on shares need roughly 5 or more events to be reliable, so
gate 2 now also requires, for **rates**, at least **5 cases of the rarer outcome in each window**
(e.g. at least 5 funding failures, or at least 5 kept promises when kept is the rarer outcome),
and for **snapshot rates**, on average at least **5 loans with the rarer outcome per weekly
snapshot in each window**. Failing it gives "Inconclusive: too few events". This follows the
standard rule for these tests; it was not chosen to keep or remove particular findings.
Averages and counts are unchanged (their gates already count what is measured).

**Not scanned in Step 9a** (and why): measures with no good or bad direction (visits,
contacts, decisions, manual-review share); point-in-time counts (pending, in progress, open
complaints), which have no sampling basis for these tests; offers accepted (its final week is
not yet complete under the 5-day rule); money totals (collected, funding amounts); QA evaluator
calibration (a new measure, deferred); links between areas (an investigation task, Step 11).

### 11.2 Impact estimate rules (Step 10a) — frozen before the first run

Estimates answer "what is this problem costing?" from stated assumptions. They are labelled
ESTIMATE, never mixed with ACTUAL figures, and never imply a cause or a fix. `detector.py` is
unchanged; estimates start from its results.

1. **Scope:** only detector problems. Watch-list items and improvements get no estimate.
2. **Lost cases (last 4 weeks, 26 Oct–22 Nov 2026), by measure kind:**
   - Rate: change in points × the measure's own count (visits; applications started; decisions;
     finished new loans; or the area's own count).
   - Average: change in average × cases measured.
   - Count: change per week × 4.
   - Snapshot: change in points × average active loans per weekly snapshot. This is a level
     "at any one time", never multiplied by 4.

   Any other kind, or a missing funnel path in rule 3, stops with an error; it is never
   estimated as zero.
3. **Estimated additional funded loan volume** (Acquisition, Underwriting and Funding rate
   measures only): lost cases pass once through each later funnel stage. This is not revenue,
   profit or money saved.

   Each stage rate is taken from one group (the cohort): **applications started in the previous
   8 weeks (31 Aug–25 Oct 2026)**, whole business, using outcomes known on 22 Nov 2026:

   | Stage rate | Eligible population (denominator) | Counted (numerator) | Left out (outcome not yet known) |
   |---|---|---|---|
   | % complete | cohort applications started | of those, submitted | — |
   | % past step N who submit | cohort applications that got past step N (submitted, or last step reached later than N) | of those, submitted | — |
   | % approved | cohort applications submitted and decided (approved + declined) | of those, approved | pending (no decision yet) |
   | % funded | cohort applications approved | of those, with a funded new loan; approvals whose offer was never taken up count as not funded | approvals whose loan is still in progress |
   | Average funded loan | cohort's funded new loans | mean funded amount | — |

   Paths:
   - Visit → start: lost starts × % complete × % approved × % funded.
   - Start → complete: lost completions × % approved × % funded.
   - Stopped at step N: lost cases × % past step N who submit × % approved × % funded.
   - Approval rate: lost approvals × % funded.
   - Funding success and failure reasons: already loans.

   Loans × average funded loan = estimated additional funded loan volume per 4 weeks. Each rate
   is shown with its numerator and denominator, so it can be reproduced by hand.
4. **Own units** (all other measures, including time measures in any area):
   - Time: "estimated cumulative additional waiting time per 4 weeks" in case-days or
     case-hours. This is waiting added up across cases, not calendar delay.
   - Rates: extra cases per 4 weeks.
   - Counts: extra events per 4 weeks.
   - Snapshots: extra loans past due at any one time.
5. **Full opportunity** = the gain if the measure returns to its previous 8-week level.
6. **What-if:** a chosen share (0–100%) of the gap is applied once to the lost cases, then
   passed through the rule-3 stages. 0% gives 0; 100% equals the full opportunity.
7. **Display:** rounded only at the end (whole loans; dollars to the nearest $1,000, with "≈").
   Every rate (with its numerator and denominator), average and period is listed beside the
   result.

*Arithmetic check:* the section 11 mobile example's own inputs must give +23 loans ≈ $0.30M.
Real-data results follow these rules and are not tuned to match it.

### 11.3 Realised measurement rules (Step 10c) — frozen before the first run

Realised results show what the data did *after* an action. They are ACTUAL figures, calculated
by Python, never typed in and never taken from an estimate.

1. **Action status and realised measurement are separate.**
   - Status moves Proposed → Approved → Implemented, and only a user changes it.
   - The realised measurement is either "Not measurable yet" or "Measured", and only Python
     sets it. It never changes the status.
2. **Once per opportunity.** Realised is measured for an opportunity (one detector problem) that
   has at least one Implemented action. Several actions on one opportunity share one result,
   which is never repeated or added up.
3. **Implementation date** must be after 22 Nov 2026 (the end of the data used for detection).
   An earlier date is rejected. When several actions on one opportunity are Implemented, the
   earliest implementation date is used.
4. **Measurement window:** the 4 complete weeks after the week that contains the implementation
   date. Weeks are the detector's Monday-to-Sunday weeks.
   - Until the data covers the whole window, it shows "Not measurable yet: needs data through
     <last day of the window>".
   - With the current data (ending 22 Nov 2026), every action shows this.
5. **Same measure, same counting.** The same measure, slice and records as the problem
   (`detector.catalogue()`, unchanged), counted the detector's way: rate = pooled share;
   average = mean; count = per week; snapshot share = mean of the weekly shares.
6. **Result (ACTUAL), in the measure's own unit:**
   - baseline = the problem's last-4-week value;
   - after = the window value;
   - observed change = after − baseline, with the window's cases, and the previous 8-week level
     shown for context.

   It says whether the change is in the better or the worse direction. No statistical test is
   applied, and the result is not converted to loans or dollars.
7. **Disclaimer, always shown with a realised result:** "Observed after the action; not proof
   that the action caused it."
8. **Overlap:** realised results for overlapping opportunities (9.3.2) share cases. They are
   never added together, and the overlap note is shown.
9. **Measurement limitation:** if the 4-week window is complete but any of its 4 weeks has no
   records, or the whole window has fewer than 30 cases (the detector's existing minimum; for
   snapshot measures, every weekly snapshot needs at least 30 loans), the result is "Measurement
   limitation" with the reason. No realised figure is shown, and it is never treated as zero or as
   an improvement.

*Test check:* the calculation is tested only on made-up test records; the synthetic source data
is never changed.

### 11.4 Investigation brief rules (Step 11) — frozen before the first run

1. **Evidence pack.** For one problem, Python collects every fact and number the brief may use:
   - from the detector (11.1): before / after, change, cases, events, weeks moved, p-value,
     concentration, segment results;
   - from `impact.py` (11.2): the estimate and its assumptions;
   - the overlap lookup (9.3.2);
   - the realised rules (11.3).

   Every number in the brief must appear in the pack as written; an automatic check enforces
   this. The brief uses no other source, and no answer key.
2. **Six steps:**
   1. **Problem statement (ACTUAL):** measure, slice, area, before → after, change, periods,
      priority.
   2. **Evidence (ACTUAL):** how it passed the four rules, with its numbers.
   3. **Contributing factors,** in three separate groups that are never merged:
      - **Confirmed:** only facts shown by the data: where the change is concentrated (≥ 50% of
        the extra cases, from the detector); segments that are problems themselves; cases shared
        with other problems (overlap).
      - **Timing only:** other detector problems whose first moved week is the same. Shown as
        "also started in the week of …; this is timing only, not proof of cause". At most 3, plus
        a count of the rest. *First moved week:* the first of the last 4 weeks (26 Oct–22 Nov
        2026) whose weekly value moved the same way as the problem, using the detector's existing
        weekly values and its "moved the same way" test (11.1 gate 3); no detection rule is added
        or changed. When the shared first moved week is the first week of the comparison window
        (26 Oct 2026), the brief adds: "Most problems first moved in this week, the first week of
        the comparison window, so this coincidence says little."
      - **Hypothesis:** the frozen list below for the measure's family, each worded "Worth
        checking: …". Never stated as a cause.
   4. **Proposed solution, RECOMMENDATION (FOR REVIEW):** the frozen options for the family, each
      worded "Option to test: …". Never an instruction.
   5. **Expected impact (ESTIMATE):** the full opportunity from 11.2 with its period, a link to the
      what-if, and the overlap note. Never added to other estimates.
   6. **Success measurement (ACTUAL, later):** the same measure and slice, the 11.3 window, the
      target "back to the previous 8-week level (value)", today's status ("Not measurable yet"
      until data exists), and the disclaimer "Observed after the action; not proof that the action
      caused it."
3. **Wording:** the brief's generated content contains no cause words ("because", "caused by",
   "due to", "led to"). The only exception is the fixed 11.3 disclaimer, which is kept word for
   word: "Observed after the action; not proof that the action caused it."
4. **Unknown family:** a measure with no family below stops with an error; it never gets an empty
   or invented list.

**Frozen lists** (H = hypothesis, "Worth checking: …"; R = recommendation, "Option to test: …").
They are written from what each measure is, not from any answer key.

| Family (measures) | Hypotheses | Recommendations |
|---|---|---|
| Visit → start | a change in traffic mix (sources or campaigns); a change to the landing or start page | compare start rates by source and campaign; review recent page changes and test the previous version |
| Application steps (start → complete, stopped at step N) | a change in the step's design, wording or length; a technical issue on some devices or browsers; a change in documents or checks required | review errors and drop-off at that step by device; test a simpler version of the step with a small group; check whether a service used at the step changed |
| Approval rate | a change in applicant mix; a change in decision rules or scoring | compare approval by source and verification type; review recent rule or model changes with the credit team |
| Decision time (review turnaround, time to decision) | more applications needing manual review; lower reviewer capacity; slower verification responses | compare manual-review share and queue size by week; review staffing against volume; check verification response times |
| Funding outcome (funding success, failure reasons) | a change in a payment method or provider; account details captured incorrectly; customers cancelling before funding | compare failures by payment method and reason; review how account details are captured and checked; contact a sample of cancelling customers |
| Days to fund | a slower payment method or provider; delays in final checks | compare days to fund by payment method; map the steps between approval and funding |
| Servicing resolution (first-time resolution, repeat contacts, resolution time) | a new or changed issue agents cannot resolve at first contact; a change in guidance, tools or staffing | review top reasons for repeat contacts; check recent guidance and tool changes with team leaders |
| Complaints (per contact, by category) | a change in a product feature, fee or communication; a service failure in one channel or team | read a sample of complaints in the category; compare complaint rates by channel and team |
| Collections contact (reached, promise rate, promises kept) | a change in contact strategy, timing or channel; a change in the mix of overdue accounts | compare outcomes by attempt type and overdue bucket; review recent strategy or script changes |
| Collections workload (special events, days to route) | more requests of this type; routing or specialist capacity not keeping up | compare volumes and routing times by event type; review specialist capacity against volume |
| Portfolio past due | earlier weakness in collections contact or promises; a change in the mix of loans | compare movement between overdue buckets; compare past-due rates by loan age and purpose |
| Quality (CTQ poor, risk failure, risk exception) | agents unsure of a new or changed procedure; inconsistent scoring between evaluators | review a sample of failed evaluations with the QA lead; run a calibration session for the item; offer targeted coaching where it is concentrated |

**Amendments to 11.4 (approved M1).** The rules above and the frozen lists stay word for word;
these amendments add presentation and labelling only. Each states the milestone in which it takes
effect; until then the page behaves as described above.

- **AI-1 Timing collapsed (M2).** When the first-week note applies, the timing-only items are shown
  in a collapsed "Timing" section. Their wording stays exactly as above and is written by Python.
- **AI-2 Method in an expandable section (M2).** The four rule checks of step 2 (with the p-value,
  the test name and the rule thresholds) are shown in an expandable "Method and statistics"
  section. The plain-language strength (for example "Very strong evidence") and the evidence line
  (strength · weeks moved · sample size) stay visible. The content of step 2 does not change.
- **AI-3 Testability labels (M3–M4).** Every frozen hypothesis keeps its wording and, once its
  family's labels are approved, carries one fixed label:
  - **Covered by existing evidence:** the relevant observation already exists in approved
    analysis. This does not prove the hypothesis or its cause; two measures moving together never
    establishes that one caused the other.
  - **Partly testable:** relevant data exists, but further analysis, validation or additional
    data is required.
  - **Not testable:** the required data is not recorded.

  No hypothesis is labelled "Testable" until its analysis has been approved, built and validated.
  Labels for the families used by the current findings (data reviewed for completeness; data
  through 22 Nov 2026):
  - Collections workload, for days to route to a specialist (currently #1): "more requests of this
    type" - Covered by existing evidence (assistance requests per week, currently #4, shows
    assistance-request volume rose; supporting evidence only, not proof that higher volume caused
    longer routing).
  - Collections workload, for assistance requests per week (currently #4): "more requests of this
    type" - Covered by existing evidence (the rise in requests is the finding itself; why requests
    rose is not recorded).
  - Collections workload, days to route to a specialist and assistance requests per week (currently
    #1 and #4): "routing or specialist capacity not keeping up" - Not testable (no capacity or
    staffing data recorded).
  - Application steps, stopped at step 4 (Bank & income verification) and start → complete for
    mobile (currently #2 and #10): "a change in the step's design, wording or length" - Not testable
    (no change log); "a technical issue on some devices or browsers" - Partly testable (device
    recorded; browser and error data not recorded); "a change in documents or checks required" -
    Not testable (requirements are recorded only for submitted applications).
  - Decision time, review turnaround and time to decision (currently #3 and #8): "more
    applications needing manual review" - Partly testable (the manual-review flag is complete; the
    weekly analysis is not yet validated); "lower reviewer capacity" - Not testable (no staffing or
    reviewer data); "slower verification responses" - Partly testable (pending reasons recorded; no
    response times; verification is blank for 22.6% of submitted applications).
  - Quality, CTQ poor rating rate (negotiation, education, collections line of business, one
    team) and risk exception rate (chat, one team) (currently #5, #6, #9, #12, #13 and #14):
    "agents unsure of a new or changed procedure" - Not testable (no procedure or training log);
    "inconsistent scoring between evaluators" - Partly testable (evaluator ID complete for 4
    evaluators and 61 disputes recorded; method not defined).
  - Funding outcome, funding success and failed or cancelled with "bank details rejected"
    (currently #7 and #16): "a change in a payment method or provider" - Partly testable (method
    recorded; provider and change dates not recorded); "account details captured incorrectly" -
    Partly testable (the "Bank details rejected" reason is recorded; the capture process is not);
    "customers cancelling before funding" - Partly testable ("Customer cancelled" recorded; weekly
    analysis not built).
  - Days to fund, debt-consolidation loans (currently #11): "a slower payment method or provider" -
    Partly testable (method recorded; provider not recorded); "delays in final checks" - Not
    testable (no step timestamps).
  - Collections contact, promises kept by customers 31–60 days past due (currently #15): "a change
    in contact strategy, timing or channel" - Partly testable (attempt type and dates recorded;
    strategy and scripts not recorded); "a change in the mix of overdue accounts" - Partly testable
    (bucket complete; mix analysis not built).
  - Complaints, fees-and-charges complaints within complaint contacts (currently #17): "a change in
    a product feature, fee or communication" - Not testable (no change log); "a service failure in
    one channel or team" - Partly testable (channel recorded, but every channel is below the sample
    minimum; one team handles all complaint contacts).

  Families with no current finding (Visit → start, Approval rate, Servicing resolution, Portfolio
  past due) receive their labels by amendment before AI-3 applies to them. Until then, their
  hypotheses are shown as in 11.4, without a testability label. Each recommendation carries one of
  three data labels: "Uses recorded data · analysis to be built", "Process review outside the data"
  or "Needs data not recorded"; the label for each recommendation is presented for approval in M3
  planning and recorded here by amendment.
- **AI-4 Executive summary (M2, M4).** At most three sentences, built by Python from fixed
  templates, most important first and without repetition:
  1. the conclusion and its strength: "{headline}: {before} → {now} ({change value}), {weeks moved}
     of 4 recent weeks, {strength}", adding the sample size when it is small ({change value} is the
     measured change, for example in points or days; it is not the 11.6 {change} word);
  2. where it is happening: the 11.6 pattern sentence;
  3. why it matters: the AI-5 line.

  Below them, the estimate line, labelled ESTIMATE, with any overlap ("not added"). Every number
  comes from the evidence pack; the number check and the cause-word check of this section apply.
- **AI-5 Implications (M2).** One fixed line per family; operational meaning only, never revenue,
  profit, savings or loss, and no money beyond the labelled loan-volume estimate of 11.2:
  - Application steps: applicants who stop at this step do not submit an application.
  - Decision time: customers wait longer for a credit decision (for review turnaround: review time
    is part of decision time).
  - Funding outcome: each failed or cancelled loan is an approved loan that was not funded.
  - Days to fund: funded customers wait longer for their money.
  - Collections workload: for routing, requests wait longer before a specialist handles them; for
    assistance requests, more customers are asking for hardship support, a need to meet and not a
    volume to reduce.
  - Collections contact: fewer payment promises are kept as agreed.
  - Quality: quality reviews rated more interactions poor in this area (for risk exceptions: more
    reviews flagged with a risk exception).
  - Complaints: a larger share of complaints concern this category.
- **AI-6 Success measure for assistance requests per week (currently #4) (M2).** "No reduction
  target." Available proxy: the routing time for assistance requests (days to route to a
  specialist, currently #1) back to its previous 8-week level. The page states that the proxy
  covers routing only, not resolution, support capacity or customer outcomes, which are not
  recorded, and that routings still pending are excluded. Every other finding keeps step 6 above.

### 11.5 AI-written brief rules (Step 12) — frozen before the first run

Claude writes the wording of the six-step brief (11.4); Python keeps every fact and number. If
anything fails, the Step 11 template brief is shown.

1. **Model and calls.** Claude Sonnet 5.5 (`claude-sonnet-5-5`) through the official `anthropic`
   Python package. One request per brief, only when the user presses the button. **One retry
   only:** if the first request fails (error, 60-second time limit, refusal, cut-off reply) or its
   reply fails validation, one more request is made; if that fails too, the template brief is
   shown with the reason. The package's own automatic retries are switched off. A brief that
   passes is kept until the browser session ends. Changing the model needs approval and an
   amendment here.
2. **What Claude receives (minimum evidence).** Only the selected problem's trimmed evidence
   pack: title, area, priority, periods and kind of measure; the four rule checks (E1…), confirmed
   facts (C1…), timing items (T1…), hypotheses (H1…), recommendations (R1…), overlap titles (O1…),
   the success rule and the disclaimer, each with its reference; and the names of the figure
   placeholders it may use in each step (for example `{before_after}`, `{change}`, `{estimate}`,
   `{target}`). Never sent: raw data, other problems' details (beyond overlap and timing titles),
   action records or owners, files, answer keys or the API key. A check records exactly what is
   sent.
3. **Output structure.** Claude returns only the fixed JSON structure: six steps in 11.4 order,
   each a list of items `{tag, source, wording}`. The tags allowed in each step are those of 11.4;
   `source` is a pack reference (required on every item); `wording` is Claude's plain-English
   sentence.
4. **Numbers come only from Python.**
   - Claude's wording contains **no digits** and none of the frozen **quantity words**, matched as
     whole words only (so ordinary words that merely contain them, such as "often" or "someone",
     are not affected): two, three, four, five, six, seven, eight, nine, ten, eleven, twelve,
     twenty, thirty, forty, fifty, hundred, thousand, million, billion, dozen, double, doubled,
     twice, triple, tripled, half, halved, percent, percentage. Ordinary words such as "one",
     "first", "second", "single", "few", "several" and "most" are allowed.
   - Every figure appears only as a placeholder from the list allowed for that step; Python
     replaces each placeholder with the exact pack text. An unknown placeholder rejects the brief.
   - Confirmed facts, the estimate and the success target are always shown in the pack's own
     wording, inserted verbatim by Python beside Claude's sentence.
5. **Timing wording is Python's.** Every timing-only item is shown exactly as in the Step 11
   brief: the pack's timing text, "this is timing only, not proof of cause" and, when it applies,
   the first-week note, all inserted verbatim by Python. Claude may add a short neutral sentence
   citing the T reference; it cannot change or replace the fixed wording.
6. **Validation (all must pass).**
   1. The reply is complete: normal stop, not cut off or declined.
   2. Fixed structure: six steps, allowed tags per step, and step 3 holds Confirmed, Timing only and
      Hypothesis.
   3. **Coverage:** every required evidence item is represented exactly once, under its own step
      and tag: the four rule checks (E), every confirmed fact (C), every timing item (T), every
      hypothesis (H), every recommendation (R), every overlap (O), the estimate and the success
      rule. Nothing is missing, repeated or added.
   4. **References match their group:** C only on CONFIRMED, T only on TIMING ONLY, H only on
      HYPOTHESIS, R only on RECOMMENDATION. A hypothesis is never cited as Confirmed.
   5. **Claude's own wording** has no digits, no quantity words and no cause words ("because",
      "caused by", "due to", "led to", "resulted in", "drove").
   6. **Python's insertions are exact:** each inserted figure equals its pack value character for
      character, and each fixed text (confirmed facts, timing wording and note, estimate, success
      rule, disclaimer) equals the Step 11 text. Every number in the final brief comes from one of
      these insertions, none from Claude's wording.
   7. The final displayed text passes the 11.4 number check and cause-word check.
   8. Step 5 is labelled ESTIMATE; nothing estimated or hypothetical is labelled ACTUAL; step 6 ends
      with the exact disclaimer "Observed after the action; not proof that the action caused it."
7. **Fallback.** Any failure, including no API key, a missing package, a network error or a rate
   limit, shows the template brief with the reason. A partial AI brief is never shown.
8. **Security.** The key is read only from `ANTHROPIC_API_KEY` in `.env` (ignored by Git) when a
   request is made; it is never in code, logs, the page or the chat. AI replies are not saved to
   disk. All data is synthetic.
9. **Tests.** Offline tests use made-up replies for every check (no cost). Live requests run only
   with the owner's approval.

**Amendment AI-7 to 11.5 (approved M1; takes effect in M4).** Rules 1-9 above stay word for word;
this amendment adds to them.

1. **New references.** Besides the references of rule 2, Claude may receive: the executive-summary
   sentences (Y1…), the implication line (I1) and the pattern sentence of 11.6 (W1), plus the AI-3
   testability label attached to each hypothesis (H) reference.
2. **What Claude may reword.** Claude may reword only the summary (Y) and implication (I)
   references, one short sentence each, with figures written as placeholders. The pattern sentence
   (W), the testability labels and the Case A / Case B wording of 11.6 are inserted verbatim by
   Python; Claude may add a short neutral sentence citing them but cannot change or replace them.
3. **Extra banned words.** In addition to rule 4 and rule 6.5, Claude's own wording contains none of
   these words (whole words only): "confirm", "confirmed", "prove", "proven", "proves",
   "demonstrates", "statistically".
4. **Coverage.** Every W, Y and I reference is used exactly once, under its own step and tag. The
   pattern sentence carries its own tag, **PATTERN**, with its 11.6 evidence level; it is never
   tagged CONFIRMED. Where W, Y and I appear in the brief's structure is fixed in M4 planning and
   recorded by amendment before M4 is implemented.
5. **Unchanged.** The model, the single retry, the fallback to the template brief, security and the
   offline tests. Live requests stay switched off until separately approved; simulated mode stays
   test-only.

**Amendment AI-8 to 11.5 (approved Step 12e Stage A).** Rules 1-9 above and Amendment AI-7 stay
word for word; this amendment adds the controls for live requests. Approving this amendment
approves the documented controls only: the code that implements them, every live trial and
enabling live requests in the app each need the owner's separate approval in the chat.

1. **Live switch.** The code setting `LIVE_REQUESTS_ENABLED` stays `False`. Live requests from the
   app are possible only when the project's private `.env` file (ignored by Git) contains exactly
   the line `OPSTRACE_LIVE_AI=1`. Any other value, a missing line, a missing `.env` or a setting
   made only in the terminal means off. `.env` is read again at every button press, so removing
   the line switches live requests off from the next press. The test-only simulated mode (9.4.2)
   takes priority and never makes a request. The private `.env` is the only place where the live
   switch can be turned on: no committed configuration file (for example `.env.example`, which
   holds `OPSTRACE_LIVE_AI=0`) contains an active setting that turns it on, and no code turns it
   on by itself. The offline tests may name the setting and write it to temporary files outside
   the project, which they delete afterwards, in order to check the switch; this rule names it in
   the same way. Neither turns live requests on.
2. **App request limit.** At most 10 live requests per server run. Every attempt counts, including
   the retry of rule 1, and is counted before it is sent, so a failed or timed-out attempt still
   counts. A lock lets only one request at a time pass the count. When the limit is reached, no
   request is made (a retry is not made if it would exceed the limit) and the template brief is
   shown with the reason. This is a per-process safeguard, not a spending limit: it starts again
   when the server restarts or the code reloads, and it does not see requests made by other
   programs. The owner turns the live switch on only after approving live use in the chat (point
   7).
3. **Effort.** Requests set the effort level to `medium` (`output_config.effort`), a setting the
   official documentation lists for Claude Sonnet 5.5. Claude Sonnet 5.5 always thinks before
   answering; its thinking counts within the 8,000-token limit and is billed as output. Changing
   the effort level needs approval and an amendment here.
4. **Usage and estimated cost.** For each attempt, the input tokens, output tokens (thinking
   included), seconds taken, result and estimated cost are kept in memory only: never written to
   disk, and never with the API key or request headers. Estimated cost = input tokens × $2 per
   million + output tokens × $10 per million (official Claude Sonnet 5.5 prices, checked
   2 Dec 2026). An attempt with no usage report is counted at its maximum estimated cost. These
   are estimates; Anthropic's own billing is the record.
5. **Trial script (`dev/live_brief_trial.py`).** Live trials run only from this script, never
   through the app's switch. The script's `--confirm` flag is a technical safety catch, not an
   approval: it never authorizes a live request on its own. The script is run with `--confirm`
   only after the owner has approved that specific trial in the chat (point 7). It:
   - runs only for named problems, only with `--confirm` (without it, it shows what would be sent
     and the estimated maximum cost, and makes no request), within a request maximum (default 2)
     and a planned budget (`--max-cost`, default $0.18);
   - refuses to run if `.env` contains `OPSTRACE_LIVE_AI=1`, and reports at the end that the app
     switch is still off;
   - reads the API key as rule 8 says and prints only whether a key was found; on a failure it
     prints the error type and status code, not the error text;
   - never writes `.env` or any other file.
6. **Estimated-cost check (trial).** Before each attempt, the trial estimates that attempt's
   maximum cost:
   - input: for the first attempt, the measured size of the request text in bytes plus an
     allowance of 2,000 tokens for instructions the API adds; for the retry, the first attempt's
     actual input tokens, because the retry sends the same request;
   - output: the full 8,000 tokens, thinking included.

   The attempt is sent only if the amount already counted plus this estimate stays within the
   planned budget, so a retry is blocked whenever it could exceed what remains. If the first
   attempt reports more input tokens than its estimate, the trial stops without retrying and
   reports it. **This is an application-level estimated-cost safeguard, not a guaranteed billing
   ceiling:** the full billable input, including instructions the API adds, is not published and
   cannot be counted beforehand.
7. **Owner approval and spending limit.** No live request is made, from the trial script or the
   app, without the owner's explicit approval in the chat for that specific trial or use. Neither
   the `--confirm` flag nor the `.env` switch is a substitute for that approval. Before any live
   request, the owner also confirms in the chat that a spending limit is set in the Anthropic
   Console; that limit is the essential financial safeguard.
8. **Offline tests.** In addition to rule 9, the offline tests block every network connection,
   never read the real `.env`, and check every control above with made-up replies.

### 11.6 Pattern and evidence-level rules (approved M1) — frozen before the first run

These rules say where a detector problem's change is happening, for AI Investigation (9.4.3). They
take effect in M3. They are presentation and evidence only: they never create, merge, renumber or
re-rank findings, never change an estimate or an overlap, and never state a cause. They reuse
`detector.evaluate()` and the detector's existing constants (11.1).

1. **Records and periods.** The finding's own records, built exactly as the detector builds them
   (filtered to the finding's segment when it has one), in the detector's windows: the previous 8
   weeks (31 Aug–25 Oct 2026) and the last 4 weeks (26 Oct–22 Nov 2026).
2. **The two groups.**
   - A whole-measure finding with a detector concentration (11.1): the segment compared (S) is the
     concentration segment; the comparison group (C) is the finding's other records. Where segments
     can overlap (verification types), C is the records that do not carry that label.
   - A finding that is itself a segment: S is the finding; C is the same measure outside that
     segment, on the same dimension.
   - A whole-measure finding with no detector concentration: no comparison (rule 7, step 1).
3. **Like-for-like calculation.** d = +1 when the finding's change is upward, −1 when it is
   downward. aS = d × (S after − S before) and aC = d × (C after − C before), in the measure's own
   units (points for rates, days, events a week). The starting level is the detector's own: for
   rates the smaller of p and 1 − p before, otherwise the before value as a positive number.
   rS = aS ÷ starting level of S and rC = aC ÷ starting level of C; a relative change is undefined
   when its starting level is 0 or missing.
4. **Material change.** The detector's size test (`_big_enough`, 11.1 gate 1): at least a 20%
   relative change and, for rates, at least 2 percentage points, in the finding's direction.
5. **Sample requirement.** The detector's existing minimum (11.1 gate 2), applied to both S and C:
   at least 30 cases in each period and, for rates, at least 5 cases of the less common outcome in
   each period.
6. **The consistency and chance tests.** Read separately from `detector.evaluate()`'s own outputs,
   with the detector's own rules, never from its single first-failure reason:
   - consistency passes only when at least 3 of the 4 last weeks moved the same way and the change
     still passes the size test without the most extreme week (the detector's "one-week spike" and
     "not sustained" checks);
   - chance passes only when the p-value is below 0.01.
7. **Decision order** (the first step that applies decides):
   1. **Not applicable:** a whole-measure finding with no detector concentration; or structural, when
      C has no records with the measured outcome in both periods (for example a rate that is 0% in
      both periods; the measure only exists within S).
   2. **Insufficient evidence:** S or C is below the sample requirement (rule 5) in either period.
   3. **Mixed – observed,** only when all of these hold:
      1. S and C both meet the sample requirement;
      2. both move in the finding's direction: aS > 0 and aC > 0;
      3. C passes the material-change size test (rule 4);
      4. S passes the material-change size test (rule 4);
      5. both relative changes are defined: rS and rC;
      6. aS ≥ 2 × aC;
      7. rS ≥ 2 × rC.

      If any condition is not met, Mixed is not assigned and the decision continues to step 4. A
      failed or incalculable Mixed check never decides the result on its own.
   4. **Widespread:** aC > 0 and C passes the size test. Confirmed when C passes all four detector
      tests; Indicative when C fails the consistency test, the chance test or both.
   5. **Otherwise:**
      1. S does not show a material change in the finding's direction: **Not determined**.
      2. S passes all four detector tests: **Concentrated – observed**.
      3. S fails the consistency test, the chance test or both: **Concentrated – indicative**.

      For Concentrated, **Case A** applies when C moved the same way, or not at all, below the
      material-change threshold; **Case B** applies when C moved in the opposite direction (aC < 0).
8. **Evidence levels.**
   - **Confirmed:** a test directly supports the claim. Available only for Widespread, when C passes
     all four detector tests on its own.
   - **Observed:** both groups meet the sample requirement; the classification rests on each group's
     own results; the difference between S and C has not been tested directly.
   - **Indicative:** the deciding group meets the sample requirement and the material-change
     threshold in the finding's direction, but fails the consistency test, the chance test or both.
     Every failed test is named. Never used when the size test fails.
   - **Insufficient evidence:** a group is below the sample requirement. Never observed, indicative
     or confirmed.
   - **Not applicable** and **Not determined:** as in rule 7.
   - "Concentrated – confirmed" and "Mixed – confirmed" are not available. They need a separately
     approved, frozen direct-comparison method, which does not exist.
9. **Wording.** {change} is "increase" or "decrease", following the finding's own direction; {S} is
   the segment part of the approved "Where" wording (9.3.1, Amendment MR-2b), without the business
   area or the share of the increase; {C before} → {C after} and {S before} → {S after} use the
   page's own formatting. {failed tests} is one of: "does not pass the consistency test on its
   own"; "does not pass the chance test on its own"; "fails both the consistency test and the
   chance test on its own".
   - Concentrated – observed, Case A: "The {change} is concentrated in {S} (observed). The
     comparison group did not meet the material-change threshold ({C before} → {C after}). The
     difference between the two groups has not been tested directly."
   - Concentrated – observed, Case B: "The {change} is concentrated in {S} (observed). The
     comparison group moved in the opposite direction ({C before} → {C after}). The difference
     between the two groups has not been tested directly."
   - Concentrated – indicative, Case A: "The {change} appears concentrated in {S} (indicative). {S}
     meets the material-change threshold ({S before} → {S after}) but {failed tests}. The
     comparison group did not meet the material-change threshold ({C before} → {C after}). The
     difference between the two groups has not been tested directly."
   - Concentrated – indicative, Case B: "The {change} appears concentrated in {S} (indicative). {S}
     meets the material-change threshold ({S before} → {S after}) but {failed tests}. The
     comparison group moved in the opposite direction ({C before} → {C after}). The difference
     between the two groups has not been tested directly."
   - Not determined: "No pattern can be determined: neither {S} ({S before} → {S after}) nor the
     comparison group ({C before} → {C after}) shows a material {change} on its own."
   - Widespread – confirmed: "The {change} is widespread (confirmed): outside {S}, the comparison
     group also moved ({C before} → {C after}) and passes all four tests on its own."
   - Widespread – indicative: "The {change} appears widespread (indicative): outside {S}, the
     comparison group also moved ({C before} → {C after}) and meets the material-change threshold,
     but {failed tests}."
   - Mixed – observed: "The {change} is present outside {S} but at least twice as large within it
     (observed): {S before} → {S after} versus {C before} → {C after}. The difference between the
     two groups has not been tested directly."
   - Insufficient evidence: "Whether the {change} is specific to {S} cannot be confirmed:
     {short group} {is/are} below the sample minimum ({detail})." followed by "Observation only:
     the comparison group moved {C before} → {C after}." ({short group} is "the comparison group",
     "the segment" or "both groups". {detail} names each shortfall in the form "{n} cases in the
     {period}; minimum 30" or "{n} cases of the less common outcome in the {period}; minimum 5".)
   - Not applicable, structural: "Not applicable: this measure only occurs within {S}, so there is
     no comparison group."
   - Not applicable, no concentration: "No single segment holds most of the {change}."
10. **Supporting figures.** Share of the increase (the detector's own share), share of recent cases
    and breadth (how many segments of the dimension show a material change the same way) may be
    shown; they never decide the classification.
11. **Segment view.** `detector.evaluate()`, unchanged, on each segment of each of the measure's
    dimensions, within the finding's records. The finding's own segment and dimensions with only one
    segment that has data are not shown. Results use the detector's own wording. Fixed caption:
    "Supporting evidence, not new findings. Many segments are tested, so an occasional pass can be
    chance."
12. **Required tests (M3, `dev/check_patterns.py`).**
    - Sample: too few cases or too few events, in S or in C, in either period, gives Insufficient
      evidence.
    - Structural: C has no records with the measured outcome in both periods gives Not applicable.
    - Segment findings: a finding that is itself a segment, with no detector concentration, is
      compared (rule 2) and is never Not applicable for that reason; a whole-measure finding with
      no detector concentration is Not applicable.
    - Mixed: all seven conditions met gives Mixed – observed; failing each condition in turn gives
      no Mixed; C below the size test with both 2× ratios met gives Concentrated, not Mixed; an
      undefined starting level continues to step 4.
    - Widespread: confirmed; indicative with consistency, chance or both failing.
    - Concentrated: observed Case A (including aC = 0); observed Case B; indicative with
      consistency, chance or both failing, including a detector first reason of "one-week spike"
      with a p-value of 0.01 or more.
    - Not determined: S fails the size test, or S moved against the finding's direction.
    - "Not sustained" and "one-week spike" both count as consistency failures.
    - Wording: decreases say "decrease"; the both-tests phrase is used exactly; "Not determined" is
      never worded as concentrated; "indicative" never follows a size failure; "confirmed" never
      appears for Concentrated or Mixed.
    - Real data: every result matches an independent recount from the raw records; this section is
      unchanged since its commit.

---

## 12. Preserving the existing QA work

- The current QA dashboard becomes the Quality Insights page, keeping its
  calculations; its presentation is restyled to the Navy & Teal design.
- The new QA data keeps all 24 existing columns and adds link, evaluator,
  calibration and dispute fields, so the existing calculations keep working.
- The QA calculation checks are re-run (adapted) against the new data.
- The existing QA data, answer key and generator stay in place until a switch
  is approved, and remain recoverable from Git history.

---

## 13. Implementation plan

| Phase | Work | Preserves existing work by… |
|---|---|---|
| 0 | Step 2 checkpoint (done: commit `f0dd41e`) | — |
| 1 | This design document (done) | new file only |
| 2a | Generate journey data: campaigns → loans, with checks | writing only into `data/lending/` |
| 2b | Generate after-funding data: status, servicing, complaints, collections, events | same |
| 2c | Generate linked QA data + calibrations; re-run adapted QA checks | old QA data kept until a switch is approved |
| 3a | App shell: Navy & Teal theme, nine-page menu in five groups, placeholders, QA dashboard moved in unchanged | QA page runs on the old data; numbers checked identical |
| 3b | Shared screen components (KPI tile, funnel, area card, actual / estimate / realised styles, chart style) | screen code only |
| 3c | Quality Insights switched to the linked QA file; adapted QA checks | old QA files kept; same calculations |
| 4 | Lending calculations layer + check script (no screens) | new files only |
| 4b | Shared reporting periods: Month to date (default) and Last 4 weeks; checks extended | formulas unchanged; rolling results unchanged |
| 5 | Business Overview page | uses the calculations layer |
| 6a | Acquisition & Application page; Overview card links keep the reporting period | uses the shared periods; Overview figures unchanged |
| 6b | Underwriting & Decisioning page | uses the shared periods; Overview figures unchanged |
| 7a | Funding page | uses the shared periods; Overview figures unchanged |
| 7b | Customer Servicing page; Overview "Repeat contacts" card counts tracked contacts only (approved formula change) | the change is listed and checked |
| 8a | Collections & Recovery page | uses the shared periods; Overview figures unchanged |
| 8b | Quality Insights restyle (presentation only) | QA calculations and every shown figure unchanged |
| 9a | Change detector with frozen rules (no screens) | detector never reads the answer key; rules frozen before the first run |
| 9b | Business Opportunities page (detector findings only; see 9.3.1) | displays the detector's output; detector and its rules unchanged |
| 9c | Overview: Attention / Stable card labels and "Biggest opportunity" from the detector | Overview figures unchanged |
| 10 | Impact estimates, what-if and action tracking | estimates kept separate from actuals |
| 11 | AI Investigation: template six-step brief | no AI cost |
| 12 | Claude-written brief with number checks | API key only in ignored `.env` |
| 13 | Polish, testing against the answer key (test scripts only), README, demo script | — |

Each phase follows the same routine: explain → approval → do → check →
summarize → stage → commit (each with approval). The Business Overview comes
after the calculations layer because it summarises them.

---

## 14. Limitations and risks

- **Scale:** this is several times larger than the original QA prototype.
  Small phases keep it manageable.
- **Regulation:** lending is heavily regulated (prescreened marketing, debt
  collection, decline notices). The rules here are simplified illustrations,
  not compliance guidance.
- **Synthetic causes:** we know the "true" causes only because we planted
  them. The app shows evidence and suggests what to check; it cannot prove
  cause.
- **AI wording:** safety checks reduce overclaiming but do not eliminate it.
  Briefs should be read critically.
- **Speed:** larger data may slow the app; sizes are kept moderate.
- **Look:** Streamlit can be clean and corporate, but it is not a full BI
  tool. The app will be close to the mockup, not pixel-identical. Custom styling
  relies on Streamlit's page structure and may need adjusting after Streamlit
  updates.
- **Estimates:** impact estimates assume previous-period conversion rates hold
  and treat improvements as straight-line. They are hypotheses for discussion,
  not forecasts.
- **Outstanding principal** is approximated from the synthetic balance field,
  which assumes straight-line repayment.
- **Detector results may differ from the mockup:** the app lists what the
  detector finds, which may not match the five illustrative opportunities.
- **Action tracking** needs the app to remember user choices (a small local
  file); realised improvement can only be measured on data after the action date,
  which this fixed synthetic dataset does not contain.
