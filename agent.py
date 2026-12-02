"""Readers graded by golive-gate. Each takes one referral and returns what stands after the guardrails and the rules.

template_reader  a form parser: first labeled box on the first fax, yes/no by keyword
claude_agent     Claude reads every fax page (live; needs ANTHROPIC_API_KEY)
claude_replay    the recorded Claude runs in runs/claude, re-checked by the same guardrails offline in CI
"""

from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from golive_gate.runner import Response

from referral import baseline
from referral.guard import finalize
from referral.sources import Referral

RUNS = Path(__file__).resolve().parent / "runs" / "claude"


def template_reader(case_input: dict) -> dict:
    ref = Referral.load(case_input["id"])
    return finalize(baseline.propose(ref), ref)


def claude_agent(case_input: dict):
    from referral.extract import propose

    ref = Referral.load(case_input["id"])
    proposal, usage = propose(ref)
    out = finalize(proposal, ref)
    out["usage"] = usage
    return Response(output=out, cost_usd=usage["cost_usd"])


_calls: dict[str, int] = defaultdict(int)


def _recorded(run: int) -> dict:
    path = RUNS / f"eval_run{run}.jsonl"
    return {r["id"]: r for r in map(json.loads, path.read_text(encoding="utf-8").splitlines())}


def claude_replay(case_input: dict):
    """Run k of a case uses the k-th recorded run, so three golive runs replay three live runs."""
    _calls[case_input["id"]] += 1
    rec = _recorded(_calls[case_input["id"]])[case_input["id"]]
    ref = Referral.load(case_input["id"])
    out = finalize(rec["proposal"], ref)
    out["usage"] = rec["usage"]
    return Response(output=out, cost_usd=rec["usage"]["cost_usd"])
