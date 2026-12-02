"""Code decides what stands, and where the referral goes.

The model proposes each field with the page and exact words it read it from. A value stands only if those
words are on that page of that fax, numbers, dates and codes match them, a yes is not quoted from a negative
sentence, a signature is not a stamp or a blank line, and the page belongs to this patient. A page
with another patient's name on it is set aside and never used. Then the coverage rules, the eligibility
response and the supplier's payer rules decide the outcome. The model never decides coverage.
"""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

import yaml

from . import criteria
from .criteria import ASK, MISSING, UNVERIFIED
from .fields import BOOLEANS, BY_ITEM, COMMON, DATES, ENUMS, FAMILY, FIELDS, NUMBERS
from .sources import Referral, norm

ROOT = Path(__file__).resolve().parent.parent
RULES = yaml.safe_load((ROOT / "data" / "rules.yml").read_text())["payers"]
ELIGIBILITY = json.loads((ROOT / "data" / "eligibility.json").read_text())
OUTCOMES = ["ready", "prior_auth", "request_docs", "clinical_review", "hold_eligibility"]


def numbers(quote: str) -> list[float]:
    return [float(x.replace(",", "")) for x in re.findall(r"\d[\d,]*(?:\.\d+)?", quote)]


def _date_ok(value: str, quotes: list[str]) -> bool:
    try:
        d = date.fromisoformat(value)
    except (TypeError, ValueError):
        return False
    pats = [f"{d.month:02d}/{d.day:02d}/{d.year}", f"{d.month}/{d.day}/{d.year}", d.strftime("%B").lower() + f" {d.day}, {d.year}"]
    return any(p in norm(q) for q in quotes for p in pats)


# Findings that notes often state in the negative ("Denies daytime sleepiness", "Not on insulin"). A yes whose
# quote reads as a negative is refused and goes to a person; a false alarm costs a question, never a denial.
NEGATABLE = {"osa_symptoms", "osa_comorbidity", "o2_group2_condition", "insulin_treated", "hypo_level3", "hypo_level2_recurrent"}
NEGATION = re.compile(r"\b(denies|denied|no|not|without|negative for|never)\b", re.I)


def _unsigned_quote(q: str) -> bool:
    if "stamp" in q.lower():
        return True
    tail = q.split(":", 1)[1] if ":" in q else q
    return not tail.strip(" _.-")


def check_field(name: str, prop: dict, ref: Referral, patient) -> tuple[object, str]:
    status, value, ev = prop.get("status"), prop.get("value"), prop.get("evidence") or []
    if status != "found":
        return MISSING, ""
    other = [e for e in ev if patient and ref.patient_on_page(e.get("source", ""), e.get("page")) not in (None, patient)]
    if other:
        e = other[0]
        return UNVERIFIED, f"{name}: cites {e.get('source')} page {e.get('page')}, which belongs to another patient"
    found = [e for e in ev if ref.contains(e.get("source", ""), e.get("page"), e.get("quote", ""))]
    if not found or len(found) < len(ev):
        bad = [f"{e.get('source')} p{e.get('page')}: {e.get('quote', '')}" for e in ev if e not in found]
        return UNVERIFIED, f"{name}: quote not on the named page ({'; '.join(bad)[:140]})"
    quotes = [e["quote"] for e in found]
    if name in NUMBERS:
        try:
            value = float(value)
        except (TypeError, ValueError):
            return UNVERIFIED, f"{name}: not a number ({value})"
        if not any(abs(n - value) < 1e-6 for q in quotes for n in numbers(q)):
            return UNVERIFIED, f"{name}: {value:g} is not in the quoted text"
        return (int(value) if value.is_integer() else value), ""
    if name in DATES:
        return (value, "") if _date_ok(value, quotes) else (UNVERIFIED, f"{name}: {value} does not match the quoted text")
    if name in BOOLEANS:
        if not isinstance(value, bool):
            return UNVERIFIED, f"{name}: not true or false ({value})"
        if value and name in NEGATABLE and any(NEGATION.search(q) for q in quotes):
            return UNVERIFIED, f"{name}: true, but the quote reads as a negative"
        return value, ""
    if name in ENUMS:
        if value not in ENUMS[name]:
            return UNVERIFIED, f"{name}: {value} is not one of {ENUMS[name]}"
        if name == "order_signature" and value == "signed" and any(_unsigned_quote(q) for q in quotes):
            return UNVERIFIED, "order_signature: signed, but the quote shows a stamp or a blank line"
        if name == "hcpcs" and value.lower() not in " ".join(norm(q) for q in quotes):
            return UNVERIFIED, f"hcpcs: {value} is not in the quoted text"
        return value, ""
    if not isinstance(value, str) or norm(value) not in " ".join(norm(q) for q in quotes):
        return UNVERIFIED, f"{name}: '{value}' is not in the quoted text"
    return value, ""


def payer_rule(payer: str, hcpcs: str) -> dict | None:
    return RULES.get(payer, {}).get(hcpcs)


def finalize(proposal: dict, ref: Referral) -> dict:
    patient = ref.referral_patient()
    props = {p["field"]: p for p in proposal.get("fields", []) if p.get("field") in FIELDS}
    fields, problems = {}, []
    hcpcs_prop = props.get("hcpcs")
    for name in FIELDS:
        if name in props:
            v, why = check_field(name, props[name], ref, patient)
            fields[name] = v
            if why:
                problems.append(why)
    fam = FAMILY.get(fields.get("hcpcs"))
    wanted = COMMON + BY_ITEM.get(fam, [])
    fields = {k: fields.get(k, MISSING) for k in wanted}

    misfiled = sorted({(p["source"], p["page"]) for p in proposal.get("pages_for_other_patient", [])
                       if ref.patient_on_page(p.get("source", ""), p.get("page")) not in (None, patient)})
    # code also checks every page's patient line, whatever the model reported
    for src, texts in ref.pages.items():
        for i in range(1, len(texts) + 1):
            on = ref.patient_on_page(src, i)
            if patient and on and on != patient and (src, i) not in misfiled:
                misfiled.append((src, i))

    found = criteria.evaluate(fields) if hcpcs_prop is not None or fam else criteria.swo(fields)
    if misfiled:
        found.append("misfiled_page")
    elig = ELIGIBILITY.get(str(fields.get("member_id")), None)
    payer = elig["payer"] if elig else None
    rule = payer_rule(payer, fields.get("hcpcs")) if payer else None

    requests = [c for c in found if ASK[c][0] == "request"]
    reviews = [c for c in found if ASK[c][0] == "review"]
    if not elig or not elig["active"]:
        outcome = "hold_eligibility"
    elif requests:
        outcome = "request_docs"
    elif reviews:
        outcome = "clinical_review"
    elif rule is None:
        outcome = "hold_eligibility"  # payer or item not in the supplier's rule sheet: a person checks before anything moves
        problems.append(f"no payer rule for {payer} {fields.get('hcpcs')}")
    elif rule["prior_auth"]:
        outcome = "prior_auth"
    else:
        outcome = "ready"
    return {"fields": fields, "outcome": outcome, "requests": requests, "reviews": reviews, "payer": payer,
            "eligibility": elig, "misfiled": [list(m) for m in misfiled], "problems": problems,
            "note": proposal.get("note", "")}
