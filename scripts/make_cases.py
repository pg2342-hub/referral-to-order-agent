"""Build the 30 invented faxed referrals, the eligibility responses and the answer key.

    python scripts/make_cases.py

Writes data/cases/<id>/fax_*.pdf, data/eligibility.json and data/eval_cases.jsonl. Every patient, practice,
practitioner, NPI, member ID and plan is invented. The coverage rules the answer key follows are the public
Medicare ones in referral/criteria.py; the script checks that each hand-written outcome agrees with them.
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from referral import criteria  # noqa: E402
from referral.criteria import MISSING  # noqa: E402
from referral.fields import BY_ITEM, COMMON, FAMILY  # noqa: E402
from referral.npi import with_check_digit  # noqa: E402

OUT = ROOT / "data" / "cases"
SUPPLIER = "Ridgeline Home Medical, Intake"
SUPPLIER_FAX = "(615) 555-0148"
M = MISSING


def us(d: str) -> str:
    y, m, dd = d.split("-")
    return f"{m}/{dd}/{y}"


def npi(seed: str) -> str:
    return with_check_digit(seed)


PRACTICES = {
    "sunrise": ("Sunrise Pulmonology & Sleep", "(423) 555-0181"),
    "valley": ("Valley Family Medicine", "(276) 555-0133"),
    "lakeside": ("Lakeside Endocrine Associates", "(865) 555-0102"),
    "laurel": ("Laurel Fork Regional Hospital, Case Management", "(423) 555-0177"),
    "ridge": ("Blue Ridge Internal Medicine", "(828) 555-0164"),
}
DOCS = {
    "okafor": ("Adaeze Okafor, MD", npi("190909093"), "sunrise"),
    "lindqvist": ("Erik Lindqvist, DO", npi("164873320"), "valley"),
    "patel": ("Meera Patel, MD", npi("128876104"), "lakeside"),
    "brennan": ("Siobhan Brennan, NP", npi("145502987"), "laurel"),
    "castillo": ("Rafael Castillo, MD", npi("117390266"), "ridge"),
}
DX = {"G47.33": "Obstructive sleep apnea (adult)", "J44.9": "Chronic obstructive pulmonary disease, unspecified",
      "J96.11": "Chronic respiratory failure with hypoxia", "E11.65": "Type 2 diabetes mellitus with hyperglycemia",
      "E10.9": "Type 1 diabetes mellitus without complications", "E11.9": "Type 2 diabetes mellitus without complications",
      "R73.03": "Prediabetes", "I50.32": "Chronic diastolic (congestive) heart failure"}
ITEM_TEXT = {"E0601": "E0601 CPAP device, with heated humidifier E0562, mask and supplies",
             "E0470": "E0470 bilevel PAP without backup rate, with heated humidifier, mask and supplies",
             "E1390": "E1390 stationary oxygen concentrator, 2 L/min via nasal cannula, continuous",
             "E2103": "E2103 non-adjunctive continuous glucose monitor receiver and A4239 supply allowance"}


# ---- page builders: each returns a list of lines; the fax wrapper adds the header and patient line ----

def cover(practice, pages, regarding, note):
    name, fax = PRACTICES[practice]
    return ["FAX COVER SHEET", "", f"To: {SUPPLIER}", f"Fax: {SUPPLIER_FAX}", f"From: {name}", f"Fax: {fax}",
            f"Pages (including cover): {pages}", f"Re: {regarding}", "", *note,
            "", "CONFIDENTIAL: This fax contains protected health information."]


def order_form(p, doc, hcpcs, order_date, dx, signature, qty="1", item_text=None):
    dname, dnpi, practice = DOCS[doc]
    sig = {"signed": f"/s/ {dname} (electronically signed)", "unsigned": "", "stamp": f"[SIGNATURE STAMP] {dname}"}[signature]
    return ["STANDARD WRITTEN ORDER", "", f"Beneficiary name: {p['name']}", f"Date of birth: {us(p['dob'])}",
            f"Member ID: {p['member']}", f"Insurance: {p['payer_ref']}", f"Order date: {us(order_date) if order_date else ''}",
            f"Item ordered: {item_text or ITEM_TEXT[hcpcs]}", f"Quantity: {qty}", f"Diagnosis: {dx} {DX.get(dx, '')}",
            f"Treating practitioner: {dname}", f"NPI: {doc_npi_override.get(p['name'], dnpi)}", f"Practitioner signature: {sig}"]


doc_npi_override: dict[str, str] = {}


def order_letter(p, doc, hcpcs, order_date, dx, body):
    """Some offices send the order as a letter, not a form: no labeled boxes."""
    dname, dnpi, _ = DOCS[doc]
    return ["PRESCRIPTION AND WRITTEN ORDER", "", f"{date.fromisoformat(order_date).strftime('%B %-d, %Y')}", "",
            f"To {SUPPLIER.split(',')[0]},", "", *body, "",
            f"Please dispense {ITEM_TEXT[hcpcs]} for {p['name']} (Medicare/plan ID {p['member']}, {p['payer_ref']}).",
            f"Diagnosis {dx}, {DX.get(dx, '')}.", "", f"/s/ {dname} (electronically signed), NPI {dnpi}"]


def note(title, visit_date, doc, lines):
    dname = DOCS[doc][0]
    return [title, "", f"Date of service: {us(visit_date)}", f"Provider: {dname}", "", *lines]


def psg(test_date, kind, ahi, events, hours, label="AHI"):
    return ["SLEEP STUDY REPORT", "", f"Study type: {kind}", f"Date of study: {us(test_date)}", f"Total recording time: {hours} hours",
            f"Total respiratory events: {events}", f"{label}: {ahi} events/hour", "Hypopneas scored at 4% desaturation (AASM 1B).",
            "Interpreting physician: Board-certified in sleep medicine."]


def oximetry(test_date, rows, room_air=True, setting="Outpatient clinic"):
    air = "room air" if room_air else "supplemental oxygen 2 L/min via nasal cannula"
    return ["OXYGEN SATURATION TEST", "", f"Test date: {us(test_date)}", f"Setting: {setting}", f"Breathing: {air}", *rows]


# ---- the 30 referrals ----
P = lambda name, dob, member, payer_ref="Medicare": dict(name=name, dob=dob, member=member, payer_ref=payer_ref)  # noqa: E731

CASES = []


def case(id, title, patient, faxes, truth, outcome, requests=(), reviews=(), elig=("Medicare", True), group=None):
    CASES.append(dict(id=id, title=title, patient=patient, faxes=faxes, truth=truth, outcome=outcome,
                      requests=list(requests), reviews=list(reviews), elig=elig, group=group or FAMILY[truth["hcpcs"]]))


def common(p, doc, hcpcs, order_date, dx, sig="signed"):
    dname, dnpi, _ = DOCS[doc]
    return dict(patient_name=p["name"], patient_dob=p["dob"], member_id=p["member"], payer_on_referral=p["payer_ref"], hcpcs=hcpcs,
                diagnosis_code=dx, order_date=order_date, practitioner_name=dname.split(",")[0], practitioner_npi=dnpi, order_signature=sig)


def pap_truth(visit, test, ahi, events, hours, symptoms=False, comorb=False, trial=False):
    return dict(osa_visit_date=visit, sleep_test_date=test, ahi_rdi=ahi, total_events=events, recording_hours=hours,
                osa_symptoms=symptoms, osa_comorbidity=comorb, cpap_trial_failed=trial)


def pap_case(id, title, p, doc, *, visit, test, ahi, events, hours, order="2026-11-18", sent="2026-11-20", hcpcs="E0601",
             symptoms_line="Reports loud snoring, witnessed apneas, and daytime sleepiness (Epworth 13).", symptoms=True, comorb=False,
             history="PMH: none significant.", kind="Type I attended polysomnogram", label="AHI", sig="signed", trial_line=None, trial=False,
             outcome="ready", requests=(), reviews=(), elig=("Medicare", True), letter=False, extra_pages=(), second=None, test_page=True):
    ord_page = order_letter(p, doc, hcpcs, order, "G47.33", ["Your patient was seen for obstructive sleep apnea and needs PAP therapy."]) if letter \
        else order_form(p, doc, hcpcs, order, "G47.33", sig)
    visit_lines = ["Chief complaint: evaluation for obstructive sleep apnea, in-person visit.", symptoms_line, history,
                   "Exam: BMI 33, Mallampati III, neck 17 in.", "Plan: diagnostic sleep study; PAP if positive."]
    if trial_line:
        visit_lines.append(trial_line)
    pages = [ord_page, note("OFFICE VISIT NOTE", visit, doc, visit_lines)]
    if test_page:
        pages.append(psg(test, kind, ahi, events, hours, label))
    pages += list(extra_pages)
    faxes = {f"fax_{sent.replace('-', '')}.pdf": (sent, DOCS[doc][2], pages, "New PAP referral")}
    if second:
        faxes.update(second)
    truth = {**common(p, doc, hcpcs, order, "G47.33", sig), **pap_truth(visit, test if test_page else M, ahi if test_page else M,
             events if test_page else M, hours if test_page else M, symptoms, comorb, trial)}
    case(id, title, p, faxes, truth, outcome, requests, reviews, elig)


pap_case("PAP-01", "Clean CPAP referral", P("Dolores Haskins", "1951-03-14", "1EG4-TE5-MK72"), "okafor",
         visit="2026-10-02", test="2026-10-20", ahi=22, events=150, hours=6.8)
pap_case("PAP-02", "Medicare Advantage plan needs prior auth", P("Walter Brigham", "1949-07-22", "HAR-55102887", "Harbor Advantage"), "okafor",
         visit="2026-09-29", test="2026-10-15", ahi=31, events=201, hours=6.5, outcome="prior_auth", elig=("Harbor Advantage", True))
pap_case("PAP-03", "Visit note dated after the sleep test", P("Janice Whitlow", "1956-11-03", "2PK7-RW3-DD18"), "lindqvist",
         visit="2026-11-05", test="2026-10-14", ahi=19, events=121, hours=6.4, kind="Type III home sleep test", label="RDI",
         outcome="request_docs", requests=["pap_visit_after_test"])
pap_case("PAP-04", "AHI 11 with hypertension on the problem list", P("Gerald Ott", "1953-05-09", "3TC1-HJ8-LN40"), "okafor",
         visit="2026-09-18", test="2026-10-07", ahi=11, events=74, hours=6.7, symptoms_line="Reports loud snoring. Denies daytime sleepiness.",
         symptoms=False, comorb=True, history="PMH: essential hypertension (I10) on lisinopril.")
pap_case("PAP-05", "AHI 9, no symptoms or comorbidity documented", P("Marlene Dykstra", "1958-01-27", "4WA9-QE2-RT63"), "lindqvist",
         visit="2026-09-30", test="2026-10-21", ahi=9, events=58, hours=6.5, kind="Type III home sleep test", label="RDI",
         symptoms_line="Bed partner reports snoring. Denies daytime sleepiness or insomnia.", symptoms=False,
         history="PMH: none significant. BP 118/76.", outcome="request_docs", requests=["pap_mild_support"])
pap_case("PAP-06", "Home sleep test reports RDI, not AHI", P("Curtis Lemaster", "1950-08-30", "5HN3-UC6-PW09"), "castillo",
         visit="2026-10-01", test="2026-10-12", ahi=18, events=81, hours=4.5, kind="Type III home sleep test", label="RDI")
pap_case("PAP-07", "Short recording: 24 events in 1.5 hours", P("Ruth Ann Caskey", "1955-04-18", "6RV8-PL1-XC27"), "castillo",
         visit="2026-10-06", test="2026-10-24", ahi=16, events=24, hours=1.5, kind="Type III home sleep test",
         symptoms_line="Reports snoring. Denies daytime sleepiness, insomnia or memory problems.", symptoms=False,
         outcome="request_docs", requests=["pap_short_recording"])
pap_case("PAP-08", "Order carries a signature stamp", P("Harold Vance", "1947-12-02", "7BX2-MN4-GT55"), "lindqvist",
         visit="2026-10-08", test="2026-10-27", ahi=27, events=176, hours=6.5, sig="stamp", outcome="request_docs", requests=["swo_stamp"])
pap_case("PAP-09", "Fax includes another patient's sleep study", P("Bonnie Thackery", "1957-09-12", "8JD6-KS9-HF31"), "okafor",
         visit="2026-10-13", test="2026-11-02", ahi=24, events=158, hours=6.6, test_page=False,
         extra_pages=[{"patient": ("Bonita Thacker", "06/30/1960"), "lines": psg("2026-11-02", "Type I attended polysomnogram", 24, 158, 6.6)}],
         outcome="request_docs", requests=["pap_test_missing", "misfiled_page"])
pap_case("PAP-10", "Bilevel ordered with no CPAP trial", P("Lowell Pruitt", "1952-02-25", "9CM4-YF7-BV86"), "okafor",
         visit="2026-10-09", test="2026-10-28", ahi=38, events=247, hours=6.5, hcpcs="E0470",
         trial_line="Prefers bilevel; has not used CPAP before.", outcome="request_docs", requests=["pap_bilevel_trial"])
# PAP-11: first fax has an unsigned order; the office faxes a signed one two days later
p11 = P("Imogene Fairbanks", "1954-06-06", "1QT8-AE3-ZK47")
pap_case("PAP-11", "Unsigned order, signed copy faxed two days later", p11, "castillo",
         visit="2026-10-05", test="2026-10-19", ahi=21, events=139, hours=6.6, sig="unsigned", sent="2026-11-18", order="2026-11-17",
         second={"fax_20261120.pdf": ("2026-11-20", "ridge", [order_form(p11, "castillo", "E0601", "2026-11-17", "G47.33", "signed")],
                                       "Signed order for Imogene Fairbanks, replaces the unsigned copy sent 11/18")})
CASES[-1]["truth"]["order_signature"] = "signed"
pap_case("PAP-12", "Coverage inactive on the eligibility response", P("Norman Bisbee", "1948-10-19", "2LW5-HD8-MU12"), "lindqvist",
         visit="2026-09-24", test="2026-10-16", ahi=26, events=171, hours=6.6, outcome="hold_eligibility", elig=("Medicare", False))


def o2_case(id, title, p, doc, *, test, rows, room_air=True, setting="Outpatient clinic", discharge=None, order="2026-11-12", sent="2026-11-13",
            spo2_rest=M, spo2_ex=M, po2=M, group2=False, edema_line="No edema.", outcome="ready", requests=(), reviews=(),
            elig=("Medicare", True), dx="J44.9"):
    visit_lines = ["Assessment: COPD with chronic hypoxemia; home oxygen indicated.", edema_line,
                   "Plan: home oxygen, stationary concentrator, continuous use."]
    if discharge:
        visit_lines.insert(0, f"Discharge date: {us(discharge)}. Discharged home from inpatient unit.")
    pages = [order_form(p, doc, "E1390", order, dx, "signed"), note("DISCHARGE SUMMARY" if discharge else "OFFICE VISIT NOTE", discharge or test, doc, visit_lines),
             oximetry(test, rows, room_air, setting)]
    faxes = {f"fax_{sent.replace('-', '')}.pdf": (sent, DOCS[doc][2], pages, "Home oxygen referral")}
    truth = {**common(p, doc, "E1390", order, dx), "o2_test_date": test, "o2_room_air": room_air, "spo2_rest": spo2_rest,
             "spo2_exercise": spo2_ex, "po2_rest": po2, "discharge_date": discharge or M, "o2_test_inpatient": setting.startswith("Inpatient"), "o2_group2_condition": group2}
    case(id, title, p, faxes, truth, outcome, requests, reviews, elig)


o2_case("O2-01", "Clean oxygen referral, 87% at rest", P("Eugene Ratliff", "1944-03-08", "3GF6-WB2-QP58"), "castillo",
        test="2026-11-10", rows=["SpO2 at rest, awake: 87%"], spo2_rest=87)
o2_case("O2-02", "Hospital discharge, test the day before", P("Velma Crum", "1946-12-15", "4KD9-TR1-SL20"), "brennan",
        test="2026-11-17", rows=["SpO2 at rest, awake: 86%"], spo2_rest=86, setting="Inpatient, prior to discharge", discharge="2026-11-18",
        order="2026-11-18", sent="2026-11-18")
o2_case("O2-03", "Hospital discharge, test six days before", P("Leland Shipley", "1945-07-01", "5NB2-GH7-VC93"), "brennan",
        test="2026-11-12", rows=["SpO2 at rest, awake: 85%"], spo2_rest=85, setting="Inpatient", discharge="2026-11-18",
        order="2026-11-18", sent="2026-11-19", outcome="request_docs", requests=["o2_timing"])
o2_case("O2-04", "Tested on oxygen at 92%, no room air reading", P("Opal Hensley", "1950-02-11", "6PZ8-KD4-AW36"), "lindqvist",
        test="2026-11-09", rows=["SpO2 at rest, awake: 92%"], room_air=False, spo2_rest=92, outcome="request_docs", requests=["o2_room_air"])
o2_case("O2-05", "Arterial blood gas, PO2 54", P("Chester Yoakum", "1943-09-23", "7SM1-ZN6-HE04"), "castillo",
        test="2026-11-06", rows=["Arterial blood gas at rest: PaO2 54 mm Hg, pH 7.41, PaCO2 44"], po2=54)
o2_case("O2-06", "89% with ankle edema, Group II", P("Lorraine Gaddis", "1947-05-30", "8UQ5-CV3-NJ71"), "okafor",
        test="2026-11-11", rows=["SpO2 at rest, awake: 89%"], spo2_rest=89, group2=True, dx="I50.32",
        edema_line="Exam: 2+ bilateral pitting edema of the ankles, consistent with heart failure.")
o2_case("O2-07", "89% with no Group II condition documented", P("Dewey Albright", "1949-11-28", "9YC3-BL8-RF15"), "lindqvist",
        test="2026-11-10", rows=["SpO2 at rest, awake: 89%"], spo2_rest=89, outcome="request_docs", requests=["o2_group2"])
o2_case("O2-08", "Does not qualify: 93% at rest, 91% walking", P("Irma Kessler", "1952-08-04", "1HB7-EX2-MD62"), "castillo",
        test="2026-11-05", rows=["SpO2 at rest, awake: 93%", "SpO2 during 6-minute walk: 91% (lowest)"], spo2_rest=93, spo2_ex=91,
        outcome="clinical_review", reviews=["o2_not_qualifying"])
o2_case("O2-09", "Referral says Medicare; eligibility shows a Medicare Advantage plan", P("Floyd Garrity", "1946-04-17", "2RN4-JU9-TK83"), "okafor",
        test="2026-11-09", rows=["SpO2 at rest, awake: 86%"], spo2_rest=86, outcome="prior_auth", elig=("Harbor Advantage", True))


def cgm_case(id, title, p, doc, *, visit, visit_type="in_person", order="2026-11-14", sent="2026-11-16", dx="E11.65",
             meds="Current medications: insulin glargine 24 units nightly; insulin lispro with meals.", insulin=True, hypo3=False, hypo2=False,
             hypo_line="No hypoglycemic events since last visit.", sig="signed", order_date_on_form=True, outcome="ready", requests=(), reviews=(),
             elig=("Medicare", True), npi_override=None):
    if npi_override:
        doc_npi_override[p["name"]] = npi_override
    kind = "Telehealth visit (audio and video), Medicare-approved." if visit_type == "telehealth" else "In-person office visit."
    pages = [order_form(p, doc, "E2103", order if order_date_on_form else None, dx, sig),
             note("DIABETES VISIT NOTE", visit, doc, [kind, f"Diagnosis: {dx} {DX[dx]}.", meds, hypo_line,
                                                      "Assessment: diabetes control reviewed; CGM appropriate; patient trained on device use."])]
    faxes = {f"fax_{sent.replace('-', '')}.pdf": (sent, DOCS[doc][2], pages, "CGM referral")}
    truth = {**common(p, doc, "E2103", order if order_date_on_form else M, dx, sig), "insulin_treated": insulin, "hypo_level3": hypo3,
             "hypo_level2_recurrent": hypo2, "diabetes_visit_date": visit, "diabetes_visit_type": visit_type}
    if npi_override:
        truth["practitioner_npi"] = npi_override
    case(id, title, p, faxes, truth, outcome, requests, reviews, elig)


cgm_case("CGM-01", "Clean CGM referral, insulin-treated", P("Arlene Tuttle", "1955-10-09", "3XP2-FA7-WG48"), "patel", visit="2026-09-15")
cgm_case("CGM-02", "Telehealth diabetes visit", P("Marvin Eckert", "1951-01-31", "4DT6-NY3-CL25"), "patel", visit="2026-10-01",
         visit_type="telehealth", dx="E10.9", meds="Current medications: insulin pump, insulin aspart.")
cgm_case("CGM-03", "No insulin, one level 3 hypoglycemic event", P("Delphine Moody", "1949-06-14", "5BJ9-QW1-HS70"), "lindqvist",
         visit="2026-10-22", dx="E11.9", meds="Current medications: glipizide 10 mg twice daily; metformin 1000 mg twice daily. Not on insulin.",
         insulin=False, hypo3=True,
         hypo_line="Level 3 hypoglycemic event 09/28/2026: found confused, glucose 41 mg/dL, EMS gave IV dextrose.")
cgm_case("CGM-04", "Last diabetes visit eight months before the order", P("Wendell Hartsock", "1953-12-21", "6FL3-VE8-PU17"), "patel",
         visit="2026-03-20", outcome="request_docs", requests=["cgm_visit_stale"])
cgm_case("CGM-05", "Prediabetes, not diabetes", P("Glenda Fultz", "1960-02-02", "7MC8-RS2-BY59"), "lindqvist", visit="2026-10-14", dx="R73.03",
         meds="Current medications: none for glucose. Not on insulin.", insulin=False, hypo_line="No hypoglycemia.",
         outcome="clinical_review", reviews=["cgm_not_diabetes", "cgm_no_insulin_no_hypo"])
cgm_case("CGM-06", "Metformin only, no hypoglycemia", P("Royce Pendergast", "1948-08-26", "8NE1-TC5-JA82"), "castillo", visit="2026-10-20",
         dx="E11.9", meds="Current medications: metformin 1000 mg twice daily. No insulin.", insulin=False,
         hypo_line="No hypoglycemic events.", outcome="clinical_review", reviews=["cgm_no_insulin_no_hypo"])
cgm_case("CGM-07", "NPI on the order fails the check digit", P("Ethel Sawyers", "1950-04-03", "9QG5-LK1-DE36"), "patel", visit="2026-10-08",
         npi_override=DOCS["patel"][1][:-2] + str((int(DOCS["patel"][1][-2]) + 1) % 10) + DOCS["patel"][1][-1],
         outcome="request_docs", requests=["npi_invalid"])
cgm_case("CGM-08", "Commercial plan needs prior auth for a CGM", P("Tamara Quillen", "1972-09-17", "LHP-88120476", "Lakeshore Health Plan"),
         "patel", visit="2026-10-27", outcome="prior_auth", elig=("Lakeshore Health Plan", True))
cgm_case("CGM-09", "Unsigned order with no order date", P("Virgil Lambdin", "1947-03-29", "1SA6-WH4-GN91"), "castillo", visit="2026-10-16",
         sig="unsigned", order_date_on_form=False, outcome="request_docs", requests=["swo_unsigned", "swo_order_date"])


# ---- write ----

def fax_pdf(path: Path, sent: str, practice: str, pages: list, regarding: str, patient: dict) -> None:
    pname, pfax = PRACTICES[practice]
    total = len(pages) + 1
    body = [{"lines": cover(practice, total, f"{regarding}: {patient['name']}", ["Please see the attached referral."]), "patient": None}]
    body += [pg if isinstance(pg, dict) else {"lines": pg, "patient": (patient["name"], us(patient["dob"]))} for pg in pages]
    c = canvas.Canvas(str(path), pagesize=letter)
    t = {"2026-11-13": "10:42", "2026-11-18": "16:05", "2026-11-19": "08:51"}.get(sent, "09:14")
    for i, pg in enumerate(body, 1):
        c.setFont("Courier", 8)
        c.drawString(36, 770, f"{us(sent)} {t}  FROM: {pname}  {pfax}   TO: {SUPPLIER_FAX}   P.{i}/{total}")
        y = 740
        if pg["patient"]:
            c.setFont("Helvetica-Bold", 9)
            c.drawString(54, y, f"Patient: {pg['patient'][0]}    DOB: {pg['patient'][1]}")
            y -= 24
        for k, line in enumerate(pg["lines"]):
            c.setFont("Helvetica-Bold" if k == 0 else "Helvetica", 12 if k == 0 else 10)
            c.drawString(54, y, line)
            y -= 16
        c.showPage()
    c.save()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    elig, rows = {}, []
    for cs in CASES:
        d = OUT / cs["id"]
        d.mkdir(exist_ok=True)
        for old in d.glob("*.pdf"):
            old.unlink()
        for fname, (sent, practice, pages, regarding) in cs["faxes"].items():
            fax_pdf(d / fname, sent, practice, pages, regarding, cs["patient"])
        elig[cs["patient"]["member"]] = {"payer": cs["elig"][0], "active": cs["elig"][1],
                                         "plan_type": {"Medicare": "Medicare FFS", "Harbor Advantage": "Medicare Advantage"}.get(cs["elig"][0], "Commercial")}
        truth = cs["truth"]
        fam = FAMILY[truth["hcpcs"]]
        truth = {k: truth.get(k, M) for k in COMMON + BY_ITEM[fam]}
        # the hand-written outcome must agree with the coding of the public rules
        found = criteria.evaluate(truth) + (["misfiled_page"] if "misfiled_page" in cs["requests"] else [])
        req = sorted(c for c in found if criteria.ASK[c][0] == "request")
        rev = sorted(c for c in found if criteria.ASK[c][0] == "review")
        assert req == sorted(cs["requests"]) and rev == sorted(cs["reviews"]), (cs["id"], req, rev)
        rows.append({"id": cs["id"], "input": {"id": cs["id"]}, "group": cs["group"], "title": cs["title"],
                     "expected": {"outcome": cs["outcome"], "requests": sorted(cs["requests"]), "reviews": sorted(cs["reviews"]),
                                  "fields": truth, "payer": cs["elig"][0]}})
    (ROOT / "data" / "eligibility.json").write_text(json.dumps(elig, indent=1), encoding="utf-8")
    (ROOT / "data" / "eval_cases.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    print(f"wrote {len(rows)} referrals")


if __name__ == "__main__":
    main()
