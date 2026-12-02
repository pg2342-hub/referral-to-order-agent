"""Record live Claude runs: three runs of the 30 referrals.

    ANTHROPIC_API_KEY=... python scripts/record_claude.py [--runs 3]

Writes runs/claude/eval_run{k}.jsonl: the proposal and usage per submission.
CI replays these through the same guardrails and checks, so the gate needs no API key.
"""

from __future__ import annotations

import argparse
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
import anthropic  # noqa: E402

from referral.extract import propose  # noqa: E402
from referral.sources import Referral  # noqa: E402

OUT = ROOT / "runs" / "claude"


def record(cases: list[dict], path: Path, client) -> None:
    def one(c):
        err = ""
        for _ in range(3):
            try:
                proposal, usage = propose(Referral.load(c["id"]), client)
                return {"id": c["id"], "proposal": proposal, "usage": usage}
            except Exception as exc:  # retried, then recorded as an error
                err = f"{type(exc).__name__}: {exc}"
        return {"id": c["id"], "proposal": {"fields": [], "pages_for_other_patient": [], "note": ""},
                "usage": {"cost_usd": 0, "latency_s": 0}, "error": err}

    with ThreadPoolExecutor(max_workers=6) as pool:
        res = list(pool.map(one, cases))
    path.write_text("".join(json.dumps(r) + "\n" for r in res), encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=3)
    args = ap.parse_args()
    cases = [json.loads(x) for x in (ROOT / "data" / "eval_cases.jsonl").read_text().splitlines()]
    OUT.mkdir(parents=True, exist_ok=True)
    client = anthropic.Anthropic(max_retries=4)
    for k in range(1, args.runs + 1):
        record(cases, OUT / f"eval_run{k}.jsonl", client)
        print(f"run {k} recorded")


if __name__ == "__main__":
    main()
