"""Supplier rules kit: turn a supplier's own payer rule sheet into the rules the intake agent runs on.

    python -m kit.build_rules data/supplier/rule_sheet.csv --out data/rules.yml

The sheet is the spreadsheet an intake team already keeps: payer, plan type, item, whether the payer needs
prior auth, which coverage criteria apply, where the rule came from, and when someone last checked it.
The kit refuses to compile a sheet it cannot stand behind, and says which row to fix:
an item it cannot map to a HCPCS code, a prior-auth answer that is not yes or no, the same payer and item
with two different answers, a row with no source, criteria the agent has no rules for. Rows not checked in
the last 180 days compile with a warning, so someone re-checks them before go-live.
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from datetime import date, datetime
from pathlib import Path

import yaml

KNOWN_HCPCS = {"E0601", "E0470", "E1390", "E2103"}
KNOWN_CRITERIA = {"medicare lcd": "medicare_lcd"}
YES, NO = {"y", "yes"}, {"n", "no"}
STALE_DAYS = 180


def compile_sheet(path: Path, today: date) -> tuple[dict, list[str], list[str]]:
    rows = list(csv.DictReader(path.open(encoding="utf-8")))
    errors, warnings, rules = [], [], {}
    for n, r in enumerate(rows, start=2):  # row 1 is the header
        where = f"row {n} ({r.get('Payer', '').strip()}, {r.get('Item', '').strip()})"
        m = re.search(r"\b([A-Z]\d{4})\b", r.get("Item", ""))
        if not m or m.group(1) not in KNOWN_HCPCS:
            errors.append(f"{where}: item has no HCPCS code the agent knows; write it as e.g. 'E0601 CPAP'")
            continue
        code = m.group(1)
        pa = r.get("Prior auth?", "").strip().lower()
        if pa not in YES | NO:
            errors.append(f"{where}: prior auth must be Y or N, got '{r.get('Prior auth?', '')}'")
            continue
        crit = KNOWN_CRITERIA.get(r.get("Coverage criteria", "").strip().lower())
        if not crit:
            errors.append(f"{where}: no rules for coverage criteria '{r.get('Coverage criteria', '')}'; add them before this payer goes live")
            continue
        if not r.get("Where we got this", "").strip():
            errors.append(f"{where}: no source; every rule needs one")
            continue
        try:
            checked = datetime.strptime(r.get("Last checked", "").strip(), "%m/%d/%Y").date()
        except ValueError:
            errors.append(f"{where}: last checked date must be MM/DD/YYYY")
            continue
        if (today - checked).days > STALE_DAYS:
            warnings.append(f"{where}: last checked {checked.isoformat()}, over {STALE_DAYS} days ago; re-check before go-live")
        payer = r["Payer"].strip()
        rule = {"prior_auth": pa in YES, "criteria": crit, "source": r["Where we got this"].strip(), "last_checked": checked.isoformat()}
        prev = rules.get(payer, {}).get(code)
        if prev and prev["prior_auth"] != rule["prior_auth"]:
            errors.append(f"{where}: {payer} {code} already says prior auth {'Y' if prev['prior_auth'] else 'N'} ({prev['source']}); keep one answer")
            continue
        rules.setdefault(payer, {})[code] = rule
    return rules, errors, warnings


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("sheet", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--today", default=None, help="YYYY-MM-DD, for repeatable builds")
    a = ap.parse_args(argv)
    today = date.fromisoformat(a.today) if a.today else date.today()
    rules, errors, warnings = compile_sheet(a.sheet, today)
    for w in warnings:
        print("warning:", w)
    for e in errors:
        print("error:", e)
    if errors:
        print(f"{len(errors)} rows to fix; nothing written")
        return 1
    if a.out:
        a.out.write_text(yaml.safe_dump({"payers": rules}, sort_keys=True), encoding="utf-8")
    print(f"compiled {sum(len(v) for v in rules.values())} rules for {len(rules)} payers")
    return 0


if __name__ == "__main__":
    sys.exit(main())
