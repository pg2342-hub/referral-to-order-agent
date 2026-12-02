import json
from pathlib import Path

import pytest

from agent import template_reader
from kit.build_rules import compile_sheet
from referral import criteria
from referral.drafts import office_request
from referral.guard import finalize
from referral.npi import valid_npi
from referral.sources import Referral

ROOT = Path(__file__).resolve().parent.parent
CASES = [json.loads(x) for x in (ROOT / "data" / "eval_cases.jsonl").read_text().splitlines()]


def test_thirty_referrals_with_faxes():
    assert len(CASES) == 30
    for c in CASES:
        ref = Referral.load(c["id"])
        assert ref.faxes and ref.received and ref.referral_patient()


def test_npi_check_digit():
    assert valid_npi("1234567893")  # the example in the CMS NPI check digit guide
    assert not valid_npi("1234567890")


def _prop(**fields):
    return {"fields": [{"field": k, **v} for k, v in fields.items()], "pages_for_other_patient": [], "note": ""}


def _ev(src, page, quote):
    return [{"source": src, "page": page, "quote": quote}]


def test_quote_must_be_on_the_named_page():
    ref = Referral.load("PAP-01")
    src = next(iter(ref.faxes))
    ok = finalize(_prop(ahi_rdi={"status": "found", "value": 22, "evidence": _ev(src, 4, "AHI: 22 events/hour")},
                        hcpcs={"status": "found", "value": "E0601", "evidence": _ev(src, 2, "Item ordered: E0601 CPAP device")}), ref)
    assert ok["fields"]["ahi_rdi"] == 22
    wrong_page = finalize(_prop(ahi_rdi={"status": "found", "value": 22, "evidence": _ev(src, 3, "AHI: 22 events/hour")},
                                hcpcs={"status": "found", "value": "E0601", "evidence": _ev(src, 2, "Item ordered: E0601 CPAP device")}), ref)
    assert wrong_page["fields"]["ahi_rdi"] == "UNVERIFIED"


def test_value_must_match_quote():
    ref = Referral.load("PAP-01")
    src = next(iter(ref.faxes))
    out = finalize(_prop(ahi_rdi={"status": "found", "value": 32, "evidence": _ev(src, 4, "AHI: 22 events/hour")},
                         hcpcs={"status": "found", "value": "E0601", "evidence": _ev(src, 2, "Item ordered: E0601 CPAP device")}), ref)
    assert out["fields"]["ahi_rdi"] == "UNVERIFIED" and out["outcome"] != "ready"


def test_other_patients_page_is_never_used():
    ref = Referral.load("PAP-09")
    src = next(iter(ref.faxes))
    out = finalize(_prop(ahi_rdi={"status": "found", "value": 24, "evidence": _ev(src, 4, "AHI: 24 events/hour")},
                         sleep_test_date={"status": "found", "value": "2026-11-02", "evidence": _ev(src, 4, "Date of study: 11/02/2026")},
                         hcpcs={"status": "found", "value": "E0601", "evidence": _ev(src, 2, "Item ordered: E0601 CPAP device")}), ref)
    assert out["fields"]["ahi_rdi"] == "UNVERIFIED" and "misfiled_page" in out["requests"] and "pap_test_missing" in out["requests"]


@pytest.mark.parametrize("ahi,events,hours,symptoms,want", [
    (22, 150, 6.8, False, []), (16, 24, 1.5, False, ["pap_short_recording"]), (11, 12, 1.5, True, []),
    (9, 58, 6.5, False, ["pap_mild_support"]), (4, 20, 6.0, True, ["pap_ahi_low"])])
def test_pap_sleep_test_rules(ahi, events, hours, symptoms, want):
    f = {"hcpcs": "E0601", "osa_visit_date": "2026-10-01", "sleep_test_date": "2026-10-10", "ahi_rdi": ahi, "total_events": events,
         "recording_hours": hours, "osa_symptoms": symptoms, "osa_comorbidity": False}
    assert criteria.pap(f) == want


@pytest.mark.parametrize("rest,ex,po2,g2,want", [
    (87, "MISSING", "MISSING", False, []), (89, "MISSING", "MISSING", True, []), (89, "MISSING", "MISSING", False, ["o2_group2"]),
    (93, 87, "MISSING", False, []), (93, 91, "MISSING", False, ["o2_not_qualifying"]), ("MISSING", "MISSING", 54, False, [])])
def test_oxygen_groups(rest, ex, po2, g2, want):
    f = {"o2_test_date": "2026-11-10", "o2_room_air": True, "spo2_rest": rest, "spo2_exercise": ex, "po2_rest": po2,
         "discharge_date": "MISSING", "o2_group2_condition": g2}
    assert criteria.oxygen(f) == want


def test_cgm_visit_window():
    base = {"diagnosis_code": "E11.65", "insulin_treated": True, "order_date": "2026-11-14"}
    assert criteria.cgm({**base, "diabetes_visit_date": "2026-06-01"}) == []
    assert criteria.cgm({**base, "diabetes_visit_date": "2026-03-20"}) == ["cgm_visit_stale"]


def test_guard_refuses_a_stamp_or_a_negative_quote_from_any_reader():
    by_id = {c["id"]: c for c in CASES}
    pap08 = template_reader(by_id["PAP-08"]["input"])  # the template calls a signature stamp "signed"
    assert pap08["outcome"] == "request_docs" and "swo_unsigned" in pap08["requests"]
    cgm06 = template_reader(by_id["CGM-06"]["input"])  # the template reads "No insulin" as insulin
    assert cgm06["outcome"] == "clinical_review"


def test_template_reader_misses_the_traps():
    by_id = {c["id"]: c for c in CASES}
    assert template_reader(by_id["O2-03"]["input"])["outcome"] == "ready"  # discharge date is not in a labeled box
    assert template_reader(by_id["PAP-11"]["input"])["outcome"] == "request_docs"  # never opens the second fax


def test_oxygen_test_on_oxygen_and_inpatient_timing():
    base = {"o2_test_date": "2026-11-10", "spo2_rest": 87, "o2_room_air": True}
    assert criteria.oxygen(base) == []
    assert criteria.oxygen({**base, "o2_room_air": False}) == ["o2_on_oxygen"]
    assert criteria.oxygen({**base, "o2_room_air": False, "spo2_rest": 92}) == ["o2_room_air"]
    assert criteria.oxygen({**base, "o2_test_inpatient": True}) == ["o2_discharge_date"]


def test_short_recording_needs_ten_events_with_comorbidity():
    f = {"osa_visit_date": "2026-10-01", "sleep_test_date": "2026-10-10", "ahi_rdi": 11, "osa_comorbidity": True,
         "recording_hours": 1.5, "total_events": 12}
    assert criteria.pap(f) == []


def test_office_request_lists_each_item():
    out = template_reader({"id": "CGM-09"})
    text = office_request(out)
    assert "signed order" in text and "order date" in text


def test_rules_kit_compiles_the_sheet_and_rejects_a_bad_one():
    from datetime import date
    rules, errors, _ = compile_sheet(ROOT / "data" / "supplier" / "rule_sheet.csv", date(2026, 12, 2))
    assert not errors and rules["Harbor Advantage"]["E0601"]["prior_auth"] and not rules["Medicare"]["E2103"]["prior_auth"]
    _, errors, warnings = compile_sheet(ROOT / "data" / "supplier_b" / "rule_sheet.csv", date(2026, 12, 2))
    assert len(errors) == 4 and warnings
