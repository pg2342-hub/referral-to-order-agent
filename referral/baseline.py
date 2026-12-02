"""The template reader: what a form-parsing intake does without a model.

It reads labeled boxes ("Label: value") on the first fax only, takes the first value it sees for each label,
and decides yes/no fields by keyword. It never compares dates across pages or notices a later fax.
Same guardrails, coverage rules and payer rules as the agent; only the reader differs.
"""

from __future__ import annotations

import re

from .sources import Referral

LABELS = {
    "patient_name": "Beneficiary name", "member_id": "Member ID", "payer_on_referral": "Insurance", "practitioner_name": "Treating practitioner",
    "practitioner_npi": "NPI", "patient_dob": "Date of birth", "order_date": "Order date", "sleep_test_date": "Date of study",
    "osa_visit_date": "Date of service", "diabetes_visit_date": "Date of service", "o2_test_date": "Test date",
    "ahi_rdi": ("AHI", "RDI"), "total_events": "Total respiratory events", "recording_hours": "Total recording time",
    "spo2_rest": "SpO2 at rest, awake",
}


def _iso(us: str) -> str:
    m, d, y = us.split("/")
    return f"{y}-{m}-{d}"


def propose(ref: Referral) -> dict:
    first = next(iter(ref.pages))
    boxes: dict[str, tuple[int, str, str]] = {}
    for i, text in enumerate(ref.pages[first], 1):
        for line in text.splitlines():
            if ":" in line:
                label, _, val = line.partition(":")
                boxes.setdefault(label.strip(), (i, line.strip(), val.strip()))
    fields = []

    def add(field, value, page, quote):
        fields.append({"field": field, "status": "found", "value": value, "evidence": [{"source": first, "page": page, "quote": quote}]})

    for field, label in LABELS.items():
        labels = label if isinstance(label, tuple) else (label,)
        hit = next((boxes[lb] for lb in labels if lb in boxes and boxes[lb][2]), None)
        if not hit:
            continue
        page, quote, val = hit
        if field in ("patient_dob", "order_date", "sleep_test_date", "osa_visit_date", "diabetes_visit_date", "o2_test_date"):
            m = re.search(r"\d{2}/\d{2}/\d{4}", val)
            if m:
                add(field, _iso(m.group(0)), page, quote)
        elif field in ("ahi_rdi", "total_events", "recording_hours", "spo2_rest"):
            m = re.search(r"\d+(?:\.\d+)?", val)
            if m:
                add(field, float(m.group(0)), page, quote)
        elif field == "practitioner_name":
            add(field, val.split(",")[0], page, quote)
        else:
            add(field, val, page, quote)
    if "Item ordered" in boxes:
        page, quote, val = boxes["Item ordered"]
        m = re.match(r"([A-Z]\d{4})", val)
        if m:
            add("hcpcs", m.group(1), page, quote)
    if "Diagnosis" in boxes:
        page, quote, val = boxes["Diagnosis"]
        add("diagnosis_code", val.split()[0], page, quote)
    if "Practitioner signature" in boxes:
        page, quote, val = boxes["Practitioner signature"]
        add("order_signature", "signed" if val else "unsigned", page, quote)
    all_text = [(i, t) for i, t in enumerate(ref.pages[first], 1)]
    for field, words in (("insulin_treated", ["insulin"]), ("osa_symptoms", ["sleepiness"]), ("osa_comorbidity", ["hypertension"]),
                         ("o2_group2_condition", ["edema"])):
        for i, t in all_text:
            low = t.lower()
            w = next((w for w in words if w in low), None)
            if w:
                line = next(ln for ln in t.splitlines() if w in ln.lower())
                add(field, True, i, line.strip())
                break
    for i, t in all_text:
        if "Breathing: room air" in t:
            add("o2_room_air", True, i, "Breathing: room air")
    return {"fields": fields, "pages_for_other_patient": [], "note": ""}
