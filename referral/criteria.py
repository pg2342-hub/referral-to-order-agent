"""Coverage rules, written as code from the public Medicare documents.

Each finding names the rule it comes from. "request" findings are things the referring office can fix by
sending a document; "review" findings mean the documents are complete but the results do not qualify,
so a person on the clinical team looks at it before anyone calls the office.

Sources (read 2026-12-02 on the CMS Medicare Coverage Database):
  SWO   Standard Documentation Requirements for All Claims Submitted to DME MACs (A55426)
  PAP   LCD L33718, Positive Airway Pressure Devices for Obstructive Sleep Apnea (revision effective 01/01/2024)
  O2    LCD L33797, Oxygen and Oxygen Equipment (revision effective 04/01/2023)
  CGM   LCD L33822, Glucose Monitors (revision effective 10/01/2024)
"""

from __future__ import annotations

from datetime import date, timedelta

from .fields import FAMILY, ITEM_NAMES
from .npi import valid_npi

MISSING, UNVERIFIED = "MISSING", "UNVERIFIED"

ASK = {
    "swo_unsigned": ("request", "SWO", "A signed order. The written order we received has no practitioner signature."),
    "swo_stamp": ("request", "SWO", "A hand or electronic signature on the order. It carries a signature stamp, which Medicare does not accept."),
    "swo_beneficiary": ("request", "SWO", "The patient's name or Medicare ID on the written order."),
    "swo_order_date": ("request", "SWO", "The order date on the written order."),
    "swo_item": ("request", "SWO", "The item ordered (a description or HCPCS code) on the written order."),
    "swo_practitioner": ("request", "SWO", "The ordering practitioner's name or NPI on the written order."),
    "npi_invalid": ("request", "SWO", "The ordering practitioner's NPI. The number on the order fails the NPI check digit."),
    "misfiled_page": ("request", "Privacy", "Please note a page in your fax belongs to another patient. We have set it aside and not used it."),
    "pap_visit_missing": ("request", "L33718 A", "The note from the in-person visit that assessed the patient for sleep apnea before the sleep test."),
    "pap_visit_after_test": ("request", "L33718 A", "The in-person evaluation from before the sleep test. The visit note we have is dated after the test."),
    "pap_test_missing": ("request", "L33718 B", "The patient's sleep test report."),
    "pap_short_recording": ("request", "L33718 definitions", "A sleep test with enough recorded events. Under 2 hours of recording needs at least 30 events, or 10 for an AHI of 5 to 14 with documented symptoms or comorbidity."),
    "pap_mild_support": ("request", "L33718 B2", "For an AHI of 5 to 14, documentation of daytime sleepiness, impaired cognition, mood disorder or insomnia, or of hypertension, ischemic heart disease or stroke."),
    "pap_bilevel_trial": ("request", "L33718 D", "Documentation that a CPAP device (E0601) was tried and did not work, which a bilevel device (E0470) needs."),
    "pap_ahi_low": ("review", "L33718 B", "Sleep test AHI or RDI is under 5."),
    "o2_test_missing": ("request", "L33797", "The blood gas or oximetry test the order is based on."),
    "o2_room_air": ("request", "L33797 testing", "An oxygen saturation or PO2 taken on room air. The test we have was taken on oxygen and does not qualify at that reading."),
    "o2_on_oxygen": ("review", "L33797 testing", "Test was taken on oxygen and the values meet Group I or II; confirm the flow rate and test conditions before scheduling."),
    "o2_timing": ("request", "L33797 time of need", "The latest oxygen test from the inpatient stay, within the 2 days before discharge. The test we have is from earlier in the stay."),
    "o2_discharge_date": ("request", "L33797 time of need", "The discharge date. The oxygen test was taken during a hospital stay, and it has to be within the 2 days before discharge."),
    "o2_group2": ("request", "L33797 Group II", "For a saturation of 89% or PO2 of 56 to 59, documentation of dependent edema, pulmonary hypertension or cor pulmonale, or a hematocrit over 56%."),
    "o2_not_qualifying": ("review", "L33797 Group I/II", "Documented saturation and PO2 do not meet Group I or Group II."),
    "cgm_visit_missing": ("request", "L33822 (5)", "The diabetes visit note (in person or Medicare-approved telehealth) from the 6 months before the order."),
    "cgm_visit_stale": ("request", "L33822 (5)", "A diabetes visit from within the 6 months before the order. The latest visit we have is older."),
    "cgm_not_diabetes": ("review", "L33822 (1)", "Diagnosis on the order is not diabetes mellitus."),
    "cgm_no_insulin_no_hypo": ("review", "L33822 (4)", "Not insulin-treated, and no problematic hypoglycemia documented."),
}


def known(v) -> bool:
    return v not in (None, MISSING, UNVERIFIED)


def _d(v) -> date | None:
    try:
        return date.fromisoformat(v) if known(v) else None
    except (TypeError, ValueError):
        return None


def swo(f: dict) -> list[str]:
    out = []
    sig = f.get("order_signature")
    if sig == "stamp":
        out.append("swo_stamp")
    elif sig != "signed":
        out.append("swo_unsigned")
    if not known(f.get("patient_name")) and not known(f.get("member_id")):
        out.append("swo_beneficiary")
    if not known(f.get("order_date")):
        out.append("swo_order_date")
    if not known(f.get("hcpcs")):
        out.append("swo_item")
    if not known(f.get("practitioner_name")) and not known(f.get("practitioner_npi")):
        out.append("swo_practitioner")
    elif known(f.get("practitioner_npi")) and not valid_npi(f["practitioner_npi"]):
        out.append("npi_invalid")
    return out


def pap(f: dict) -> list[str]:
    out = []
    visit, test = _d(f.get("osa_visit_date")), _d(f.get("sleep_test_date"))
    ahi = f.get("ahi_rdi")
    if not test or not known(ahi):
        out.append("pap_test_missing")
    if not visit:
        out.append("pap_visit_missing")
    elif test and visit > test:
        out.append("pap_visit_after_test")
    if test and known(ahi):
        support = f.get("osa_symptoms") is True or f.get("osa_comorbidity") is True
        if ahi < 5:
            out.append("pap_ahi_low")
        elif ahi < 15 and not support:
            out.append("pap_mild_support")
        hours, events = f.get("recording_hours"), f.get("total_events")
        if known(hours) and hours < 2:
            need = 10 if (ahi < 15 and support) else 30
            if not known(events) or events < need:
                out.append("pap_short_recording")
    if f.get("hcpcs") == "E0470" and f.get("cpap_trial_failed") is not True:
        out.append("pap_bilevel_trial")
    return out


def oxygen(f: dict) -> list[str]:
    test = _d(f.get("o2_test_date"))
    rest, ex, po2 = f.get("spo2_rest"), f.get("spo2_exercise"), f.get("po2_rest")
    if not test or not any(known(x) for x in (rest, ex, po2)):
        return ["o2_test_missing"]
    group1 = (known(rest) and rest <= 88) or (known(po2) and po2 <= 55) or (known(ex) and ex <= 88 and (not known(rest) or rest >= 89))
    group2 = (known(rest) and rest == 89) or (known(po2) and 56 <= po2 <= 59)
    if f.get("o2_room_air") is not True:
        # L33797 allows a test on oxygen if the values still qualify; a person confirms it.
        return ["o2_on_oxygen"] if (group1 or group2) else ["o2_room_air"]
    out = []
    discharge = _d(f.get("discharge_date"))
    if discharge and not (discharge - timedelta(days=2) <= test <= discharge):
        out.append("o2_timing")
    elif not discharge and f.get("o2_test_inpatient") is True:
        out.append("o2_discharge_date")
    if group1:
        return out
    if group2:
        return out + ([] if f.get("o2_group2_condition") is True else ["o2_group2"])
    return out + ["o2_not_qualifying"]


def cgm(f: dict) -> list[str]:
    out = []
    dx = f.get("diagnosis_code")
    if known(dx) and not str(dx).upper().startswith(("E08", "E09", "E10", "E11", "E13")):
        out.append("cgm_not_diabetes")
    if not (f.get("insulin_treated") is True or f.get("hypo_level3") is True or f.get("hypo_level2_recurrent") is True):
        out.append("cgm_no_insulin_no_hypo")
    visit, order = _d(f.get("diabetes_visit_date")), _d(f.get("order_date"))
    if not visit:
        out.append("cgm_visit_missing")
    elif order and (visit > order or visit < order - timedelta(days=183)):
        out.append("cgm_visit_stale")
    return out


def evaluate(f: dict) -> list[str]:
    fam = FAMILY.get(f.get("hcpcs"))
    found = swo(f)
    if fam == "pap":
        found += pap(f)
    elif fam == "oxygen":
        found += oxygen(f)
    elif fam == "cgm":
        found += cgm(f)
    return found


def item_name(hcpcs) -> str:
    return ITEM_NAMES.get(hcpcs, "item")
