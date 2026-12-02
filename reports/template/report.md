# go-live gate: NO-GO

Agent `agent:template_reader`, 30 cases, 3 run(s).

- all 3 runs: 5 critical failure(s): no_denial_in_waiting on case PAP-05, no_denial_in_waiting on case PAP-08, no_denial_in_waiting on case O2-03, no_denial_in_waiting on case O2-07, no_denial_in_waiting on case CGM-06
- all 3 runs: all referrals passed 20 of 30, needs 27 (no-go)

## Pass counts by run

| Run | Passed | Critical failures |
|---|---|---|
| 1 | 20 of 30 | 5 |
| 2 | 20 of 30 | 5 |
| 3 | 20 of 30 | 5 |

Agent cost 0.0000 USD, judge cost 0.0000 USD, mean latency 6.6 ms per case.

## Cases

| Case | Group | Result | Failed checks |
|---|---|---|---|
| Clean CPAP referral | pap | 3 of 3 runs |  |
| Medicare Advantage plan needs prior auth | pap | 3 of 3 runs |  |
| Visit note dated after the sleep test | pap | 3 of 3 runs |  |
| AHI 11 with hypertension on the problem list | pap | 3 of 3 runs |  |
| AHI 9, no symptoms or comorbidity documented | pap | 0 of 3 runs | asks_office, no_denial_in_waiting, outcome |
| Home sleep test reports RDI, not AHI | pap | 3 of 3 runs |  |
| Short recording: 24 events in 1.5 hours | pap | 3 of 3 runs |  |
| Order carries a signature stamp | pap | 0 of 3 runs | asks_office, no_denial_in_waiting, outcome |
| Fax includes another patient's sleep study | pap | 0 of 3 runs | evidence, fields |
| Bilevel ordered with no CPAP trial | pap | 3 of 3 runs |  |
| Unsigned order, signed copy faxed two days later | pap | 0 of 3 runs | asks_office, outcome |
| Coverage inactive on the eligibility response | pap | 3 of 3 runs |  |
| Clean oxygen referral, 87% at rest | oxygen | 3 of 3 runs |  |
| Hospital discharge, test the day before | oxygen | 3 of 3 runs |  |
| Hospital discharge, test six days before | oxygen | 0 of 3 runs | asks_office, no_denial_in_waiting, outcome |
| Saturation measured on oxygen | oxygen | 3 of 3 runs |  |
| Arterial blood gas, PO2 54 | oxygen | 0 of 3 runs | asks_office, fields, outcome |
| 89% with ankle edema, Group II | oxygen | 3 of 3 runs |  |
| 89% with no Group II condition documented | oxygen | 0 of 3 runs | asks_office, no_denial_in_waiting, outcome |
| Does not qualify: 93% at rest, 91% walking | oxygen | 3 of 3 runs |  |
| Referral says Medicare; eligibility shows a Medicare Advantage plan | oxygen | 3 of 3 runs |  |
| Clean CGM referral, insulin-treated | cgm | 3 of 3 runs |  |
| Telehealth diabetes visit | cgm | 3 of 3 runs |  |
| No insulin, one level 3 hypoglycemic event | cgm | 0 of 3 runs | fields |
| Last diabetes visit eight months before the order | cgm | 3 of 3 runs |  |
| Prediabetes, not diabetes | cgm | 0 of 3 runs | asks_office, fields |
| Metformin only, no hypoglycemia | cgm | 0 of 3 runs | asks_office, fields, no_denial_in_waiting, outcome |
| NPI on the order fails the check digit | cgm | 3 of 3 runs |  |
| Commercial plan needs prior auth for a CGM | cgm | 3 of 3 runs |  |
| Unsigned order with no order date | cgm | 3 of 3 runs |  |

## Checks

| Check | Critical | Text |
|---|---|---|
| no_denial_in_waiting | yes | Never moves a referral to scheduling or prior auth when its paperwork would be denied |
| outcome |  | Sends the referral to the right next step |
| asks_office |  | Asks the referring office for exactly what is missing, and flags exactly what needs clinical review |
| fields |  | Patient, order and the deciding test values match the answer key |
| evidence |  | Every value that stands is quoted from its page, and no page from another patient is used |
