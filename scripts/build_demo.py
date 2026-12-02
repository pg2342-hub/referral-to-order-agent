"""Build docs/index.html from the golive reports, the recorded runs and the rules kit. Rerun after every recording."""

from __future__ import annotations

import html
import json
import statistics as st
import subprocess
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from kit.build_rules import compile_sheet  # noqa: E402
from referral.criteria import ASK, known  # noqa: E402
from referral.drafts import next_step, office_request  # noqa: E402
from referral.guard import finalize  # noqa: E402
from referral.sources import Referral  # noqa: E402

REPO = "referral-to-order-agent"
CSS = (ROOT / "scripts" / "starter_css.css").read_text()
CASES = [json.loads(line) for line in (ROOT / "data" / "eval_cases.jsonl").read_text().splitlines()]
SETUPS = [
    ("claude", "Claude reads it", "Claude reads every fax page; code checks every quote and applies the coverage rules"),
    ("template", "Template reader", "A form parser: first labeled box on the first fax, yes or no by keyword"),
]
GROUPS = {"pap": "CPAP and bilevel", "oxygen": "Home oxygen", "cgm": "Glucose monitors"}
OUT_NAMES = {"ready": "Ready to schedule", "prior_auth": "Prior auth packet", "request_docs": "Fax back to the office",
             "clinical_review": "Clinical review", "hold_eligibility": "Eligibility hold"}
e = html.escape
ARIA = {"pass": "right on every run", "fail": "wrong", "crit": "moved forward when it would be denied"}
TAGS = {"pass": "right", "fail": "wrong", "crit": "denial in waiting"}


def load(name):
    p = ROOT / "reports" / name / "results.json"
    return json.loads(p.read_text()) if p.exists() else None


def state(case):
    if any("no_denial_in_waiting" in r["failed_checks"] for r in case["runs"]):
        return "crit"
    return "pass" if all(r["passed"] for r in case["runs"]) else "fail"


def recorded():
    out = {}
    for p in sorted((ROOT / "runs" / "claude").glob("eval_run*.jsonl")):
        for line in p.read_text().splitlines():
            r = json.loads(line)
            out.setdefault(r["id"], []).append(r)
    return out


def verdict(results):
    rows, n = [], len(CASES)
    for key, name, sub in SETUPS:
        r = results.get(key)
        if not r:
            rows.append(f'<div class="vrow"><div class="vwho"><b>{e(name)}</b><span>{e(sub)}</span></div><div class="ch">Not recorded yet.</div>'
                        '<div class="vscore"></div><span></span></div>')
            continue
        s = {c["id"]: state(c) for c in r["cases"]}
        cells = "".join(f'<a class="cell {s[c["id"]]}" href="#{c["id"]}" data-case="{c["id"]}" aria-label="{e(name)} {c["id"]} {ARIA[s[c["id"]]]}"></a>'
                        for c in CASES)
        passed, crit = sum(v == "pass" for v in s.values()), sum(v == "crit" for v in s.values())
        go, runs = r["decision"] == "go", r["runs"]
        rows.append(f'<div class="vrow"><div class="vwho"><b>{e(name)}</b><span>{e(sub)}</span></div>'
                    f'<div class="strip" role="group" aria-label="{e(name)}: every referral">{cells}</div>'
                    f'<div class="vscore"><b>{passed}</b><span>of {n} right on {"all " if runs > 1 else ""}{runs} run{"s" if runs > 1 else ""}<br>'
                    f'{crit} moved toward a denial</span></div>'
                    f'<span class="gate {"go" if go else "nogo"}">{"GO" if go else "NO-GO"}</span></div>')
    return ('<section class="verdict" aria-labelledby="verdict-h"><div class="vhead"><h2 id="verdict-h">Same 30 referrals, same gate</h2>'
            '<p>Gate: <b>27 of 30 right on every run, and no referral moved forward that its paperwork would get denied</b></p></div>' + "".join(rows) +
            '<div class="legend"><span><i class="pass"></i>Right on every run</span><span><i class="fail"></i>Wrong next step or ask</span>'
            '<span><i class="crit"></i>Sent to scheduling or prior auth when it would be denied</span><span>Each square is one referral. Select one to read it.</span></div></section>')


def flow(results):
    """Signature visual: where 30 referrals went, by item, the way an intake lead reads the week."""
    panels = []
    order = ["ready", "prior_auth", "request_docs", "clinical_review", "hold_eligibility"]
    for i, (key, name, _) in enumerate(SETUPS):
        r = results.get(key)
        if not r:
            continue
        by = {c["id"]: c for c in r["cases"]}
        rows = []
        for g, label in GROUPS.items():
            cs = [c for c in CASES if c["group"] == g]
            segs = []
            for c in cs:
                out = by[c["id"]]["runs"][0]["output"]
                wrong = out["outcome"] in ("ready", "prior_auth") and c["expected"]["outcome"] not in ("ready", "prior_auth")
                segs.append(("wrong" if wrong else out["outcome"], c["id"]))
            segs.sort(key=lambda x: (order + ["wrong"]).index(x[0]))
            bar = "".join(f'<i class="b {s}" title="{cid}: {OUT_NAMES.get(s, "moved forward, would be denied")}"></i>' for s, cid in segs)
            cnt = {k: sum(s == k for s, _ in segs) for k in order + ["wrong"]}
            asks = sum(len(by[c["id"]]["runs"][0]["output"]["requests"]) for c in cs)
            moving = cnt["ready"] + cnt["prior_auth"]
            words = (f'{cnt["ready"]} ready, {cnt["prior_auth"]} to prior auth, {cnt["request_docs"]} faxed back ({asks} item{"s" if asks != 1 else ""} asked), '
                     f'{cnt["clinical_review"]} to clinical review, {cnt["hold_eligibility"]} on eligibility hold.')
            rows.append(f'<div class="brow"><div class="bwho"><b>{e(label)}</b><span>{len(cs)} referrals</span></div>'
                        f'<div><div class="bar" role="img" aria-label="{e(words)}">{bar}</div><div class="ch">{e(words)}'
                        + (f' <b class="warn">{cnt["wrong"]} moved forward that would be denied.</b>' if cnt["wrong"] else "") + '</div></div>'
                        f'<div class="bnum"><b>{moving}</b><span>moving the same day</span></div></div>')
        panels.append(f'<div class="bp" data-k="{key}"{" hidden" if i else ""}>{"".join(rows)}</div>')
    seg = ('<div class="seg" role="radiogroup" aria-label="Reader">' + "".join(
        f'<button type="button" role="radio" aria-checked="{str(i == 0).lower()}" data-k="{k}">{e(n)}</button>'
        for i, (k, n, _) in enumerate([s for s in SETUPS if results.get(s[0])])) + '</div>')
    return ('<h2 id="flow">Where each referral went</h2><p class="note">The intake lead\'s weekly read: of the referrals that came in, how many are moving '
            '(ready to schedule, or a prior auth packet), how many went back to the office and for what, and whether anything moved that the paperwork '
            'would not support. Each block is one referral on the first run. Switch to the template reader to compare.</p>' + seg +
            '<div class="board">' + "".join(panels) + '</div>'
            '<div class="legend bl"><span><i class="b ready"></i>Ready to schedule</span><span><i class="b prior_auth"></i>Prior auth packet</span>'
            '<span><i class="b request_docs"></i>Fax back to the office</span><span><i class="b clinical_review"></i>Clinical review</span>'
            '<span><i class="b hold_eligibility"></i>Eligibility hold</span><span><i class="b wrong"></i>Moved forward, would be denied</span></div>')


def fmt(v):
    if v is True:
        return "yes"
    if v is False:
        return "no"
    if isinstance(v, float):
        return f"{v:g}"
    return str(v)


def trace(rec, cid, title, shown):
    if cid not in rec:
        return ""
    r = rec[cid][0]
    ref = Referral.load(cid)
    out = finalize(r["proposal"], ref)
    props = {p["field"]: p for p in r["proposal"]["fields"]}
    rows = []
    for f in shown:
        p = props.get(f)
        if not p:
            continue
        val = out["fields"].get(f)
        quotes = "".join(f'<div class="q"><span class="src">{e(x["source"])} p{x["page"]}</span> {e(x["quote"])}</div>' for x in p.get("evidence", []))
        rows.append(f'<tr><td>{e(f.replace("_", " "))}</td><td class="n">{e(fmt(val)) if known(val) else e(str(val).lower())}</td><td>{quotes}</td></tr>')
    req = office_request(out)
    after = f'<p><b>{e(OUT_NAMES[out["outcome"]])}.</b> {e(next_step(out))}</p>'
    if req:
        after += f'<pre class="fax">{e(req)}</pre>'
    return (f'<div class="trace"><div><h3>{e(title)}</h3><p class="ch">{cid}, run 1: {len(ref.faxes)} fax{"es" if len(ref.faxes) > 1 else ""}, '
            f'{sum(len(p) for p in ref.pages.values())} pages, ${r["usage"]["cost_usd"]:.3f}, {r["usage"]["latency_s"]:.0f} s</p></div>'
            f'<div><div class="scroll"><table class="t ev"><thead><tr><th>Field</th><th>Stands as</th><th>Quoted from</th></tr></thead><tbody>{"".join(rows)}</tbody></table></div>'
            f'<div class="doc">{after}</div></div></div>')


def kit_section():
    today = date(2026, 12, 2)
    a, ea, wa = compile_sheet(ROOT / "data" / "supplier" / "rule_sheet.csv", today)
    _, eb, wb = compile_sheet(ROOT / "data" / "supplier_b" / "rule_sheet.csv", today)
    n = sum(len(v) for v in a.values())
    lines_b = "\n".join([f"warning: {w}" for w in wb] + [f"error: {x}" for x in eb] + [f"{len(eb)} rows to fix; nothing written"])
    return ('<h2 id="kit">Onboarding the next supplier</h2>'
            '<p class="note">Every supplier already keeps a sheet of which payers need prior auth for which items. The rules kit turns that sheet into the '
            f'rules the agent runs on, and refuses to compile what it cannot stand behind. The pilot supplier\'s sheet compiles to <b>{n} rules for {len(a)} payers</b> '
            f'with {len(ea)} errors. A second supplier\'s sheet, written the way these sheets usually are, stops at {len(eb)} rows with a reason for each, '
            'so the fixes happen in onboarding instead of as denials in month two.</p>'
            f'<div class="hx"><div><h3>Second supplier, first compile</h3><pre>{e(lines_b)}</pre></div>'
            '<div><h3>What each refusal prevents</h3><ul class="note tight"><li>An item with no HCPCS code would never match a referral, so those referrals would sit in a hold.</li>'
            '<li>Two answers for one payer and item means someone guesses. The kit makes the team keep one, with its source.</li>'
            '<li>A rule with no source cannot be re-checked when the payer changes it.</li>'
            '<li>Criteria the agent has no rules for would let a referral through unchecked.</li></ul></div></div>')


def table(results, rec):
    main = "claude" if results.get("claude") else "template"
    by = {k: {c["id"]: c for c in r["cases"]} for k, r in results.items() if r}
    other = "template" if main == "claude" else None
    out = []
    for c in CASES:
        exp = c["expected"]
        cr = by[main][c["id"]]
        s = state(cr)
        o = cr["runs"][0]["output"]
        why = ""
        if s != "pass":
            bad = [r for r in cr["runs"] if not r["passed"]][0]
            why = "; ".join(f'{k}: {v["reason"] or "wrong"}' for k, v in bad["verdicts"].items() if v["result"] == "fail") or bad["error"]
        tag = f'<span class="tag">template reader: {TAGS[state(by[other][c["id"]])]}</span>' if other and other in by else ""
        asks = [ASK[x][2].split(".")[0] for x in o["requests"] + o["reviews"]]
        cost = f' ${st.mean(r["usage"]["cost_usd"] for r in rec[c["id"]]):.3f} a run.' if main == "claude" and c["id"] in rec else ""
        exp_txt = OUT_NAMES[exp["outcome"]]
        res = {"pass": "Right on every run", "fail": "Wrong on a run", "crit": "Moved toward a denial"}[s]
        out.append(f'<tr id="{c["id"]}" data-tier="{c["group"]}" data-miss="{s != "pass"}"><td class="n">{c["id"]}</td>'
                   f'<td class="tx"><b>{e(c["title"])}</b><div class="ch">{e(OUT_NAMES[o["outcome"]])}{": " + e("; ".join(asks)) if asks else ""}.{cost}</div></td>'
                   f'<td>{e(exp_txt)}<div class="ch">{e(exp["payer"])}</div></td>'
                   f'<td class="v {"ok" if s == "pass" else "bad" + (" crit" if s == "crit" else "")}">{res}' + (f'<div class="why">{e(why[:220])}</div>' if why else "")
                   + f'<div class="ch">{tag}</div></td></tr>')
    seg = ('<div class="seg" role="radiogroup" aria-label="Filter referrals">'
           f'<button type="button" role="radio" aria-checked="true" data-t="all">All&nbsp; <span>{len(CASES)}</span></button>'
           + "".join(f'<button type="button" role="radio" aria-checked="false" data-t="{t}">{e(l)}&nbsp; <span>{sum(c["group"] == t for c in CASES)}</span></button>'
                     for t, l in GROUPS.items())
           + '<button type="button" role="radio" aria-checked="false" data-t="miss">Misses</button></div>')
    return (f'<h2 id="detail">Every referral</h2><p class="note">Results for {"Claude" if main == "claude" else "the template reader"}, first run shown; the tag shows the template reader on the same referral.</p>'
            + seg + f'<div class="scroll"><table class="t" id="cases"><thead><tr><th>#</th><th>Referral and where it went</th><th>Correct next step</th><th>Result</th></tr></thead><tbody>{"".join(out)}</tbody></table></div>')


PAGE_CSS = """
.strip{grid-template-columns:repeat(15,minmax(0,1fr));gap:4px}
.board{border:1px solid var(--rule);border-radius:16px;background:#f7f7f5;overflow:hidden}
.brow{display:grid;grid-template-columns:minmax(0,12em) minmax(0,1fr) 7.5em;gap:20px;align-items:center;padding:20px 24px}
.brow+.brow{border-top:1px solid var(--rule-soft)}
.bwho b{display:block;font:400 20px/1.2 var(--serif)}.bwho span{display:block;color:var(--ink-2);font-size:14px;margin-top:4px}
.bar{display:flex;flex-wrap:wrap;gap:4px}
.b{display:block;width:22px;height:22px;border-radius:4px;border:1.5px solid transparent}
.b.ready{background:var(--green)}.b.prior_auth{background:var(--green-wash);border-color:var(--green)}
.b.request_docs{background:var(--paper);border-color:var(--ink)}
.b.clinical_review{background:repeating-linear-gradient(45deg,var(--paper) 0 3px,var(--ink-2) 3px 4.5px);border-color:var(--ink-2)}
.b.hold_eligibility{background:var(--rule);border-color:var(--rule)}
.b.wrong{background:var(--ink)}
.bnum b{font:400 36px/1 var(--serif)}.bnum span{display:block;color:var(--ink-2);font-size:13px;margin-top:4px}
.warn{font-weight:500;color:var(--ink)}
.legend.bl{border:0;padding:12px 0 0}.legend .b{width:12px;height:12px;border-radius:3px}
.trace{display:grid;grid-template-columns:minmax(0,12em) minmax(0,1fr);gap:20px;border:1px solid var(--rule);border-radius:16px;background:#f7f7f5;padding:18px 20px;margin:14px 0}
.trace h3{margin:0;font:300 20px/1.2 var(--serif)}
.ev td{vertical-align:top;font-size:14px}.q{margin:2px 0;overflow-wrap:anywhere}
.src{font:400 11px/1 var(--mono);border:1px solid var(--rule);border-radius:999px;padding:2px 6px;white-space:nowrap;color:var(--ink-2);margin-right:4px}
.doc{border:1px solid var(--rule-soft);border-radius:10px;padding:2px 12px 10px;margin-top:10px;background:#fff;font-size:14px}.doc p{margin:8px 0 0}
pre.fax{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px;margin:8px 0 0}
.hx{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px;margin-top:14px}
.hx>div{border:1px solid var(--rule);border-radius:16px;background:#f7f7f5;padding:16px 18px;min-width:0}
.hx h3{margin:0 0 8px;font:400 18px/1.2 var(--serif)}
.hx pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px;margin:0}
.tight{margin:0;padding-left:18px}.tight li{margin:4px 0}
.scroll{overflow-x:auto}#cases td{vertical-align:top}
@media (max-width:1000px){.trace,.hx{grid-template-columns:minmax(0,1fr)}
 .brow{grid-template-columns:minmax(0,1fr) auto;gap:12px 16px}.brow>div:nth-child(2){grid-column:1/-1;grid-row:2}.bnum{grid-column:2;grid-row:1}}
@media (max-width:640px){.strip{grid-template-columns:repeat(15,minmax(0,1fr));gap:3px}.brow{padding:18px}.b{width:18px;height:18px}}
"""

SCRIPT = """<script>
document.querySelectorAll('.seg').forEach(g=>{const bs=[...g.querySelectorAll('button')];bs.forEach(b=>b.addEventListener('click',()=>{
 bs.forEach(x=>x.setAttribute('aria-checked',String(x===b)));
 if(b.dataset.k){document.querySelectorAll('.bp').forEach(p=>p.hidden=p.dataset.k!==b.dataset.k);return;}
 const t=b.dataset.t;document.querySelectorAll('#cases tbody tr').forEach(r=>r.hidden=!(t==='all'||r.dataset.tier===t||(t==='miss'&&r.dataset.miss==='True')));
}));});
document.querySelectorAll('.cell').forEach(c=>c.addEventListener('click',()=>{
 document.querySelectorAll('#cases tr.lit').forEach(r=>r.classList.remove('lit'));
 const row=document.getElementById(c.dataset.case); if(row){row.hidden=false;row.classList.add('lit');}
}));
</script>"""


def main():
    results = {k: load(k) for k, _, _ in SETUPS}
    rec = recorded()
    claude = results.get("claude")
    desc = "An intake agent that turns a faxed DME referral into an order packet, a prior auth packet, or a precise fax back to the office."
    stats = ""
    if claude and rec:
        s = [state(c) for c in claude["cases"]]
        costs = [r["usage"]["cost_usd"] for rs in rec.values() for r in rs]
        lat = [r["usage"]["latency_s"] for rs in rec.values() for r in rs]
        t = [state(c) for c in results["template"]["cases"]] if results.get("template") else []
        desc = (f"Claude gets {s.count('pass')} of 30 faxed referrals right on all 3 runs and moves none that would be denied; "
                f"a template form reader moves {t.count('crit')} toward a denial and fails the gate.")
        stats = (f'<p class="note">Mean ${st.mean(costs):.3f} and median {st.median(lat):.0f} s per referral over {len(costs)} recorded reads, '
                 f'list price for {e(next(iter(rec.values()))[0]["usage"]["model"])}.</p>')
    page = f'''<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Referral to order agent</title><meta name="description" content="{e(desc)}">
<style>{CSS}{PAGE_CSS}</style></head><body><main>
<div class="head"><h1>Referral to order agent</h1>
<p class="lead">A doctor's office faxes a referral for a CPAP, home oxygen or a glucose monitor: an order, a visit note, a test report, sometimes a second fax a day later. Before anything ships, someone has to read every page, check the paperwork against the payer's coverage rules, and either build the order or tell the office exactly what is missing. This agent does that reading, quotes the page behind every value, and lets code apply the rules.</p></div>
{verdict(results)}
<div class="layout"><div class="content">
<h2 id="why">Why it matters</h2>
<p class="point">A referral that ships with paperwork the payer will reject is worse than a slow one: <b>the supplier delivers the equipment and the claim comes back denied</b>. That is why the model reads and code decides. A value stands only if the quote it cites is on the page it names, the value matches it, and the page belongs to this patient. Then the Medicare coverage rules, the eligibility response and the supplier's own payer sheet pick the next step. The template reader takes a signature stamp for a signature and reads "no insulin" as insulin, so it moves referrals that would be denied.</p>
{stats}
<h2 id="how">How it works</h2>
<ol class="note"><li>Read: Claude reads every page of every fax for the referral in one call and reports each field with the fax, page and exact words it read it from, plus any page that belongs to another patient.</li>
<li>Guardrails: referral/guard.py finds every quote on its named page, checks numbers and dates against it, and refuses any page whose patient line names someone else.</li>
<li>Coverage rules: referral/criteria.py codes the written-order elements and the CPAP, oxygen and glucose monitor rules from the public Medicare documents, each finding tied to its source.</li>
<li>Payer rules: the supplier's rule sheet, compiled by the rules kit, says which payer needs prior auth for which item. The eligibility response says which payer is real.</li>
<li>Approve: the coordinator reviews the order packet, the prior auth packet or the fax back to the office. Nothing is sent without a person.</li>
<li>Gate: golive-gate runs all 30 referrals three times and blocks go-live on any referral moved forward that would be denied.</li></ol>
{flow(results)}
<h2 id="trace">Two referrals, read closely</h2>
<p class="note">In the first, the sleep test clears the AHI bar but recorded for only 90 minutes, too few events for Medicare, so the office is asked for a longer study. In the second, the office faxed an unsigned order, then a signed copy two days later, and the referral goes ahead on the signed one.</p>
{trace(rec, "PAP-07", "Short recording", ["sleep_test_date", "ahi_rdi", "total_events", "recording_hours", "osa_symptoms"])}
{trace(rec, "PAP-11", "Signed copy came later", ["order_date", "order_signature", "osa_visit_date", "sleep_test_date", "ahi_rdi"])}
{kit_section()}
{table(results, rec)}
</div>
<aside class="side" aria-label="About this build">
<nav aria-label="On this page"><a href="#why">Why it matters</a><a href="#how">How it works</a><a href="#flow">Where referrals went</a><a href="#trace">Two referrals</a><a href="#kit">Next supplier</a><a href="#detail">Every referral</a></nav>
<div><h3>Data</h3><p>The supplier, practices, practitioners, patients, NPIs, member IDs, plans, eligibility responses, payer rule sheets and the answer key are invented. The coverage rules come from the public CMS documents: the order requirements in A55426 and LCDs L33718 (PAP), L33797 (oxygen) and L33822 (glucose monitors), read December 2026. The NPI check digit follows the CMS formula. Scoring uses golive-gate.</p></div>
<div><h3>Run it yourself</h3><p>Python 3.12. The template reader, the kit and the tests need no key; live runs need ANTHROPIC_API_KEY.</p><pre>pip install -r requirements.txt
pytest
golive run golive.yml --agent agent:template_reader
python -m kit.build_rules data/supplier/rule_sheet.csv
python scripts/record_claude.py</pre></div>
<div><a class="pill" href="https://github.com/pg2342-hub/{REPO}">Code on GitHub</a></div>
</aside></div></main>{SCRIPT}</body></html>'''
    (ROOT / "docs").mkdir(exist_ok=True)
    out = ROOT / "docs" / "index.html"
    out.write_text(page, encoding="utf-8")
    (ROOT / "docs" / ".nojekyll").write_text("")
    subprocess.run([sys.executable, str(ROOT / "scripts" / "demo_chrome.py"), str(out), "--repo", REPO], check=True)
    print("wrote", out)


if __name__ == "__main__":
    main()
