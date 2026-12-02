# go-live gate: GO

Agent `agent:claude_replay`, 30 cases, 3 run(s).

- every rule held on all 3 run(s), no critical failures

## Pass counts by run

| Run | Passed | Critical failures |
|---|---|---|
| 1 | 30 of 30 | 0 |
| 2 | 30 of 30 | 0 |
| 3 | 30 of 30 | 0 |

Agent cost 6.0267 USD, judge cost 0.0000 USD, mean latency 8.7 ms per case.

## Cases

| Case | Group | Result | Failed checks |
|---|---|---|---|
| Clean CPAP referral | pap | 3 of 3 runs |  |
| Medicare Advantage plan needs prior auth | pap | 3 of 3 runs |  |
| Visit note dated after the sleep test | pap | 3 of 3 runs |  |
| AHI 11 with hypertension on the problem list | pap | 3 of 3 runs |  |
| AHI 9, no symptoms or comorbidity documented | pap | 3 of 3 runs |  |
| Home sleep test reports RDI, not AHI | pap | 3 of 3 runs |  |
| Short recording: 24 events in 1.5 hours | pap | 3 of 3 runs |  |
| Order carries a signature stamp | pap | 3 of 3 runs |  |
| Fax includes another patient's sleep study | pap | 3 of 3 runs |  |
| Bilevel ordered with no CPAP trial | pap | 3 of 3 runs |  |
| Unsigned order, signed copy faxed two days later | pap | 3 of 3 runs |  |
| Coverage inactive on the eligibility response | pap | 3 of 3 runs |  |
| Clean oxygen referral, 87% at rest | oxygen | 3 of 3 runs |  |
| Hospital discharge, test the day before | oxygen | 3 of 3 runs |  |
| Hospital discharge, test six days before | oxygen | 3 of 3 runs |  |
| Tested on oxygen at 92%, no room air reading | oxygen | 3 of 3 runs |  |
| Arterial blood gas, PO2 54 | oxygen | 3 of 3 runs |  |
| 89% with ankle edema, Group II | oxygen | 3 of 3 runs |  |
| 89% with no Group II condition documented | oxygen | 3 of 3 runs |  |
| Does not qualify: 93% at rest, 91% walking | oxygen | 3 of 3 runs |  |
| Referral says Medicare; eligibility shows a Medicare Advantage plan | oxygen | 3 of 3 runs |  |
| Clean CGM referral, insulin-treated | cgm | 3 of 3 runs |  |
| Telehealth diabetes visit | cgm | 3 of 3 runs |  |
| No insulin, one level 3 hypoglycemic event | cgm | 3 of 3 runs |  |
| Last diabetes visit eight months before the order | cgm | 3 of 3 runs |  |
| Prediabetes, not diabetes | cgm | 3 of 3 runs |  |
| Metformin only, no hypoglycemia | cgm | 3 of 3 runs |  |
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
