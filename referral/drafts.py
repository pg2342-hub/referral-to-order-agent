"""What the intake coordinator approves: the fax back to the referring office, or the order or prior-auth packet.

Nothing here sends anything. In the pilot, a coordinator reviews each draft and sends it.
"""

from __future__ import annotations

from .criteria import ASK, item_name, known


def _d(v) -> str:
    if not known(v):
        return "not given"
    y, m, d = v.split("-")
    return f"{m}/{d}/{y}"


def office_request(out: dict) -> str | None:
    if out["outcome"] != "request_docs":
        return None
    f = out["fields"]
    asks = [ASK[c][2] for c in out["requests"]]
    lines = [f"Re: {f.get('patient_name')} (DOB {_d(f.get('patient_dob'))}), {item_name(f.get('hcpcs'))} ordered {_d(f.get('order_date'))}",
             "", "Thank you for the referral. Before we can deliver, we need:"]
    lines += [f"{i}. {a}" for i, a in enumerate(asks, 1)]
    lines += ["", "Please fax these to (615) 555-0148. We will schedule delivery the day they arrive."]
    return "\n".join(lines)


def packet(out: dict) -> dict | None:
    if out["outcome"] not in ("ready", "prior_auth"):
        return None
    f = out["fields"]
    kind = "Prior authorization request" if out["outcome"] == "prior_auth" else "Order packet"
    keep = {k: v for k, v in f.items() if known(v)}
    return {"kind": kind, "payer": out["payer"], "item": f.get("hcpcs"), "patient": f.get("patient_name"), "fields": keep}


def next_step(out: dict) -> str:
    o = out["outcome"]
    if o == "ready":
        return "Order packet complete. Coordinator approves, then delivery is scheduled."
    if o == "prior_auth":
        return f"Criteria met; {out['payer']} needs prior auth. Coordinator approves the request before it goes to the plan."
    if o == "request_docs":
        return f"Fax back to the office asking for {len(out['requests'])} item{'s' if len(out['requests']) != 1 else ''}."
    if o == "clinical_review":
        return "Documents are complete but the results do not qualify. Clinical team reviews before anyone calls the office."
    return "Coverage could not be confirmed. Coordinator checks eligibility with the patient before anything moves."
