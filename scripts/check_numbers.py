#!/usr/bin/env python3
"""check_numbers.py -- the README's load-bearing numbers must equal results/census.json.

Every figure the report states about the census is asserted here against the
committed census.json, so a stale README fails loudly. Run with no network.

    python3 scripts/check_numbers.py        # exit 0 iff all figures match
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
CENSUS = os.path.join(ROOT, "results", "census.json")
README = os.path.join(ROOT, "README.md")

# (dotted path into census.json, expected value stated in README.md)
EXPECTED = [
    ("corpus_repos_listed", 500),
    ("corpus_readmes_measured", 500),
    ("repos.with_status_badge", 222),
    ("repos.with_any_genuine_lie", 2),
    ("repos.with_placeholder_badge", 0),
    ("repos.with_static_build_lie_over_red", 0),
    ("repos.with_static_build_passing_no_ci", 1),
    ("repos.with_dead_self_workflow_badge", 1),
    ("repos.with_name_form_unresolved_TOOL_LIMIT", 44),
    ("badges.status_badges_total", 801),
    ("badges.name_form_unresolved_TOOL_LIMIT", 168),
    ("badges.placeholder", 0),
    ("badges.static_build_lie_red", 0),
]


def dig(d, path):
    for key in path.split("."):
        d = d[key]
    return d


# Table labels identify the counts in the report. The two-run table compares
# the first run with the committed census, not with a later live observation.
TABLE_COUNTS = {
    "placeholder build badge (`your-username`)": "repos.with_placeholder_badge",
    "static `build: passing` over a red run": "repos.with_static_build_lie_over_red",
    "static `build: passing` with no CI run behind it": "repos.with_static_build_passing_no_ci",
    "badge for a workflow file removed from its own repo": "repos.with_dead_self_workflow_badge",
    "any genuine lie": "repos.with_any_genuine_lie",
    "status badges": "badges.status_badges_total",
    "name-form unresolved (tool limit)": "badges.name_form_unresolved_TOOL_LIMIT",
    "genuine lies": "repos.with_any_genuine_lie",
    "placeholder": "badges.placeholder",
}


def check_tables(census):
    rows = {}
    with open(README, encoding="utf-8") as fh:
        for line in fh:
            if not line.lstrip().startswith("|"):
                continue
            cells = [c.strip().replace("**", "") for c in line.strip().strip("|").split("|")]
            if cells[0] in TABLE_COUNTS:
                rows.setdefault(cells[0], []).append(cells[1] if len(cells) > 1 else "")
    ok = True
    for label, path in TABLE_COUNTS.items():
        expected = str(dig(census, path))
        values = rows.get(label, [])
        if values != [expected]:
            print(f"[BAD] README.md row {label!r} has {values}, expected {expected} for {path}")
            ok = False
    return ok


def main() -> int:
    with open(CENSUS, encoding="utf-8") as fh:
        census = json.load(fh)
    ok = check_tables(census)
    for path, want in EXPECTED:
        got = dig(census, path)
        good = got == want
        ok = ok and good
        print(f"[{'OK ' if good else 'BAD'}] {path} = {got}"
              + ("" if good else f"  (expected baseline {want})"))
    print("checked README counts and baseline match census.json" if ok
          else "MISMATCH -- update README.md or re-run measure.py")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
