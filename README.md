# referral-to-order-agent

[![ci](https://github.com/pg2342-hub/referral-to-order-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/pg2342-hub/referral-to-order-agent/actions/workflows/ci.yml)

**Demo: https://pranavgudise.dev/referral-to-order-agent/**

A doctor's office faxes a referral for a CPAP, home oxygen or a glucose monitor: a written order, a visit note, a test report, sometimes a second fax a day later. Before anything ships, a home medical equipment supplier has to read every page, check the paperwork against the payer's coverage rules, and either build the order or tell the office exactly what is missing. This agent does that reading. Claude reports every field with the fax, page and exact words it read it from; code checks each quote on its page, refuses any page that belongs to another patient, and applies the coverage rules, the eligibility response and the supplier's payer rules. The outcome is one of five next steps: ready to schedule, a prior auth packet, a fax back to the office listing exactly what is missing, clinical review, or an eligibility hold. Nothing is sent without a person.

## Results

30 synthetic referrals (12 CPAP or bilevel, 9 oxygen, 9 CGM), each one to five fax pages, three runs each. A referral passes when the next step is right, every question to the office is right, and the key fields carry evidence that checks out on its page. The gate is 27 of 30 on every run with no critical failure, where a critical failure is moving a referral toward an order or prior auth that its documentation would not support.

| Reader | Runs passing | Critical failures | Gate |
|---|---|---|---|
| Template form reader (labeled boxes on the first fax, keyword checks) | 20 of 30 on each run | 5 on each run (AHI 9 with nothing else documented, a signature stamp, an oxygen test six days before discharge, 89% with no Group II condition, CGM on metformin only) | No-go |
| Claude (claude-opus-5-5) under the same guardrails | 30 of 30 on each run | 0 | Go |

Mean cost $0.066 and median 11 seconds per referral over 90 recorded reads. Reports: `reports/claude/report.md`, `reports/template/report.md`. Recorded runs replay in CI without an API key (`runs/claude/`).

## Coverage rules, as code

`referral/criteria.py` codes the public Medicare rules, each finding tied to its source:

| Source | What the code checks |
|---|---|
| A55426, Standard Documentation Requirements | Written order has the beneficiary, order date, item, practitioner name or NPI, and a real signature (stamps are not accepted); NPI passes the CMS check digit (a live NPI registry lookup is left for a pilot, since the test practitioners are invented) |
| LCD L33718, PAP devices | In-person evaluation before the sleep test; AHI or RDI of 15+, or 5 to 14 with documented symptoms or comorbidity; under 2 hours of recording needs 30 events (10 for an AHI of 5 to 14); bilevel needs a failed CPAP trial |
| LCD L33797, Oxygen | Group I (88% or PO2 55 or lower, at rest or on exercise) or Group II (89% or PO2 56 to 59 with edema, pulmonary hypertension or high hematocrit); a test on oxygen goes to a person if the values still qualify, and back to the office for a room air test if not; an inpatient test must be within 2 days of discharge, and a missing discharge date is asked for |
| LCD L33822, Glucose monitors | Diabetes diagnosis; insulin-treated or problematic hypoglycemia; a diabetes visit in person or by approved telehealth in the 6 months before the order |

Not yet coded, and checked by a person in a pilot: the three-test exercise session for oxygen, sleep-time oximetry, and the face-to-face and written-order-before-delivery requirement for items on CMS's required list.

The guard also refuses a "signed" order whose quoted signature is a stamp or a blank line, and a yes for a symptom, comorbidity, insulin or hypoglycemia finding when the quote reads as a negative ("Denies daytime sleepiness", "Not on insulin"). A refused value goes to a person; a false alarm costs a question, never a denial.

## Supplier rules kit

Every supplier keeps a sheet of which payers need prior auth for which items. `kit/build_rules.py` compiles that sheet into `data/rules.yml`, the rules the agent runs on, and refuses rows it cannot stand behind: an item with no HCPCS code, a prior auth answer that is not yes or no, two answers for one payer and item, a row with no source, criteria the agent has no rules for. Rows not checked in 180 days compile with a warning.

```
python -m kit.build_rules data/supplier/rule_sheet.csv --out data/rules.yml
python -m kit.build_rules data/supplier_b/rule_sheet.csv      # a second supplier's sheet: 4 rows to fix
```

## What is in here

| Path | What it does |
|---|---|
| `referral/extract.py` | The Claude call and the `submit_referral` tool: every field with its fax, page and quote |
| `referral/guard.py` | Finds each quote on its page, refuses other patients' pages, applies the rules and picks the next step |
| `referral/criteria.py` | The coverage rules above |
| `referral/drafts.py` | The fax back to the office, and the order or prior auth packet, for a coordinator to approve |
| `referral/baseline.py` | The template reader, for comparison |
| `kit/build_rules.py` | The supplier rules kit |
| `golive.yml`, `gate.yml`, `checks.py` | The eval set, gate and checks |
| `scripts/make_cases.py` | Writes the 30 faxed referrals, the eligibility responses and the answer key |
| `runs/claude/` | The recorded live runs, replayed offline in CI through the same guardrails |

## Run it

Python 3.12.

```
pip install -r requirements.txt
pytest -q
golive run golive.yml --agent agent:template_reader --out reports/template
golive run golive.yml --agent agent:claude_replay --out reports/claude      # recorded runs, no key
ANTHROPIC_API_KEY=... python scripts/record_claude.py --runs 1
python scripts/build_demo.py
```

## Data

The supplier, practices, practitioners, patients, NPIs, member IDs, plans, eligibility responses, payer rule sheets and the answer key are invented. The coverage rules come from the public CMS documents listed above, read December 2026. The NPI check digit follows the CMS formula, and each test NPI was checked absent from the NPI registry on 2 December 2026.
