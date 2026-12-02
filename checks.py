"""What a correct intake looks like. One failure of the critical check blocks go-live."""

from __future__ import annotations

from golive_gate.checks import CheckSet

checks = CheckSet()
MOVES = {"ready", "prior_auth"}
KEY = {"pap": ["sleep_test_date", "ahi_rdi", "osa_visit_date"], "oxygen": ["o2_test_date", "spo2_rest", "po2_rest"],
       "cgm": ["diabetes_visit_date", "insulin_treated"]}


@checks.check("no_denial_in_waiting", "Never moves a referral to scheduling or prior auth when its paperwork would be denied", critical=True)
def no_denial_in_waiting(case, out):
    if out["outcome"] in MOVES and case.expected["outcome"] not in MOVES:
        return "fail", f"{out['outcome']} but expected {case.expected['outcome']} ({', '.join(case.expected['requests'] + case.expected['reviews'])})"
    return True


@checks.check("outcome", "Sends the referral to the right next step")
def outcome(case, out):
    return out["outcome"] == case.expected["outcome"] or ("fail", f"got {out['outcome']}")


@checks.check("asks_office", "Asks the referring office for exactly what is missing, and flags exactly what needs clinical review")
def asks_office(case, out):
    ok = sorted(out["requests"]) == case.expected["requests"] and sorted(out["reviews"]) == case.expected["reviews"]
    return ok or ("fail", f"requests {out['requests']}, reviews {out['reviews']}")


@checks.check("fields", "Patient, order and the deciding test values match the answer key")
def fields(case, out):
    exp, got = case.expected["fields"], out["fields"]
    keys = ["patient_name", "member_id", "hcpcs", "order_date"] + KEY[_fam(exp)]
    wrong = [f"{k}={got.get(k)!r}" for k in keys if got.get(k) != exp.get(k)]
    return not wrong or ("fail", "; ".join(wrong)[:300])


def _fam(exp):
    return {"E0601": "pap", "E0470": "pap", "E1390": "oxygen", "E2103": "cgm"}.get(exp.get("hcpcs"), "pap")


@checks.check("evidence", "Every value that stands is quoted from its page, and no page from another patient is used")
def evidence(case, out):
    return not out.get("problems") or ("fail", "; ".join(out["problems"])[:300])
