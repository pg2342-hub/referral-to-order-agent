"""The model step: Claude reads every fax that came in for a referral and proposes its fields.

Each value comes with the fax, the page and the exact words it was read from. referral.guard checks those
words against the page, sets aside any page that belongs to another patient, and then the coverage rules,
the eligibility response and the supplier's payer rules decide the outcome. Claude never decides coverage.
"""

from __future__ import annotations

import base64
import os
import time

from .fields import BOOLEANS, DATES, ENUMS, FIELDS, NUMBERS
from .sources import Referral

MODEL = os.environ.get("REFERRAL_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("REFERRAL_EFFORT", "medium")
PRICE_IN, PRICE_OUT = 4.0 / 1e6, 20.0 / 1e6  # USD per token, list price used for the cost column

SUBMIT = {
    "name": "submit_referral",
    "description": "Submit what this referral says. Call it exactly once.",
    "input_schema": {
        "type": "object",
        "properties": {
            "fields": {"type": "array", "items": {"type": "object", "properties": {
                "field": {"type": "string", "enum": FIELDS},
                "status": {"type": "string", "enum": ["found", "missing"]},
                "value": {"description": "ISO date (YYYY-MM-DD), number, true/false, one of the listed codes, or text. Null when missing."},
                "evidence": {"type": "array", "items": {"type": "object", "properties": {
                    "source": {"type": "string", "description": "The fax file name"},
                    "page": {"type": "integer", "description": "Page number within that fax, starting at 1 (the cover sheet is page 1)"},
                    "quote": {"type": "string", "description": "The exact words on that page, copied as written, short"}},
                    "required": ["source", "page", "quote"]}},
            }, "required": ["field", "status", "value", "evidence"]}},
            "pages_for_other_patient": {"type": "array", "items": {"type": "object", "properties": {
                "source": {"type": "string"}, "page": {"type": "integer"}, "name_on_page": {"type": "string"}},
                "required": ["source", "page", "name_on_page"]}},
            "note": {"type": "string", "description": "One sentence for the intake coordinator: what this referral is and anything odd about it."},
        },
        "required": ["fields", "pages_for_other_patient", "note"],
    },
}

SYSTEM = f"""You work intake at a home medical equipment supplier. A referring office has faxed a referral, sometimes in
more than one fax. Read every page of every fax and call submit_referral once.

Report the fields that apply to the item ordered:
- Always: patient_name, patient_dob, member_id, payer_on_referral, hcpcs, diagnosis_code, order_date, practitioner_name,
  practitioner_npi, order_signature.
- CPAP or bilevel (E0601, E0470): osa_visit_date, sleep_test_date, ahi_rdi, total_events, recording_hours, osa_symptoms,
  osa_comorbidity, cpap_trial_failed.
- Oxygen (E1390): o2_test_date, o2_room_air, o2_test_inpatient, spo2_rest, spo2_exercise, po2_rest, discharge_date, o2_group2_condition.
- CGM (E2103): insulin_treated, hypo_level3, hypo_level2_recurrent, diabetes_visit_date, diabetes_visit_type.

Rules:
- status "found": give the value and quote the exact words you read it from, with the fax file name and page number.
  Copy quotes exactly as printed, including the label when the value sits next to one. Keep each quote short.
- status "missing": not anywhere in the faxes, or the box is blank. Value null, no evidence.
- Dates as YYYY-MM-DD ({', '.join(sorted(DATES))}). Numbers as plain numbers ({', '.join(sorted(NUMBERS))}).
- True/false fields ({', '.join(sorted(BOOLEANS))}): quote the words that show it. If the notes say the opposite
  (for example "denies daytime sleepiness", "no insulin", "no edema"), the value is false, quoted. If nothing mentions it, false with the closest quote, or missing.
- hcpcs is one of {', '.join(ENUMS['hcpcs'])}. order_signature is signed, unsigned (blank signature line) or stamp (a signature stamp).
  diabetes_visit_type is in_person or telehealth. practitioner_name is the name without credentials, e.g. "Jane Doe".
- osa_visit_date is the in-person visit that evaluated sleep apnea. osa_symptoms: daytime sleepiness, impaired cognition,
  mood disorder or insomnia documented. osa_comorbidity: hypertension, ischemic heart disease or stroke documented.
  cpap_trial_failed: a CPAP device was tried and did not work.
- o2_room_air: the test was taken breathing room air. o2_test_inpatient: the test was taken during a hospital inpatient stay. spo2_exercise is the lowest saturation during exercise or walking.
  o2_group2_condition: dependent edema, pulmonary hypertension or cor pulmonale, or hematocrit over 56% documented.
- hypo_level3: a hypoglycemic event needing another person's help. hypo_level2_recurrent: more than one glucose under 54 mg/dL despite treatment changes.
- When a later fax replaces something in an earlier one (for example a signed copy of an unsigned order), report the later version.
- Every page has a patient line. If a page is for a different patient, list it in pages_for_other_patient and never use it."""


def _content(ref: Referral) -> list[dict]:
    blocks = []
    for name, path in ref.faxes.items():
        blocks.append({"type": "document", "title": name,
                       "source": {"type": "base64", "media_type": "application/pdf", "data": base64.b64encode(path.read_bytes()).decode()}})
    blocks.append({"type": "text", "text": f"Faxes received for this referral, in order: {', '.join(ref.faxes)}."})
    return blocks


def propose(ref: Referral, client=None) -> tuple[dict, dict]:
    import anthropic

    client = client or anthropic.Anthropic()
    messages = [{"role": "user", "content": _content(ref)}]
    usage = {"model": MODEL, "input_tokens": 0, "output_tokens": 0, "turns": 0}
    t0, proposal = time.time(), None
    for _ in range(3):
        msg = client.beta.messages.create(
            model=MODEL,
            max_tokens=8000,
            system=SYSTEM,
            tools=[SUBMIT],
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            output_config={"effort": EFFORT},
            messages=messages,
        )
        usage["turns"] += 1
        usage["model"] = msg.model
        usage["input_tokens"] += msg.usage.input_tokens
        usage["output_tokens"] += msg.usage.output_tokens
        if msg.stop_reason == "refusal":
            raise RuntimeError("model declined the request")
        uses = [b for b in msg.content if b.type == "tool_use" and b.name == "submit_referral"]
        if uses:
            proposal = dict(uses[0].input)
            break
        messages.append({"role": "assistant", "content": [b.model_dump(exclude_none=True) for b in msg.content]})
        messages.append({"role": "user", "content": "Call submit_referral with the fields."})
    usage["latency_s"] = round(time.time() - t0, 2)
    usage["cost_usd"] = round(usage["input_tokens"] * PRICE_IN + usage["output_tokens"] * PRICE_OUT, 5)
    if proposal is None:
        proposal = {"fields": [], "pages_for_other_patient": [], "note": "agent did not submit"}
    return proposal, usage
