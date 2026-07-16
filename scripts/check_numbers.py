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


def main() -> int:
    with open(CENSUS, encoding="utf-8") as fh:
        census = json.load(fh)
    ok = True
    for path, want in EXPECTED:
        got = dig(census, path)
        good = got == want
        ok = ok and good
        print(f"[{'OK ' if good else 'BAD'}] {path} = {got}"
              + ("" if good else f"  (README says {want})"))
    print("all README figures match census.json" if ok
          else "MISMATCH -- update README.md or re-run measure.py")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
