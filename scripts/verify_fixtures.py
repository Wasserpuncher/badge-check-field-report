#!/usr/bin/env python3
"""verify_fixtures.py -- prove badge-check catches a deliberately lying badge.

Three synthetic READMEs, each carrying a green "passing" badge that is a lie, and
the assertion that badge-check reports each as a Fund. This is the control for the
census: if the tool cannot catch a hand-built lie, none of its counts mean
anything.

  L1  placeholder  -- a `build: passing` badge pointing at `your-username`
                      (depth a, offline, deterministic). Must be CAUGHT.
  L2  dead workflow -- a `build: passing` badge naming a workflow file that is
                      absent from a repo we put on disk (depth b, offline,
                      deterministic). This is the "Workflow existiert nicht"
                      lie. Must be CAUGHT.
  L3  red build    -- a `build: passing` badge whose workflow's last real run
                      was a FAILURE (depth c). Driven with badge-check's network
                      function stubbed to return 'failure' -- exactly how the
                      tool's own suite exercises this path with the ethernet
                      unplugged. Must be CAUGHT; and the honesty control, a
                      stub returning 'success', must NOT be caught.

Exit 0 iff every assertion holds.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile

import badgecheck
from badgecheck import check_liveness, parse

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
FIX = os.path.join(ROOT, "fixtures")
BC = [sys.executable, "-m", "badgecheck", "--no-color"]

ok = True


def report(name: str, passed: bool, detail: str = "") -> None:
    global ok
    ok = ok and passed
    mark = "PASS" if passed else "FAIL"
    print(f"[{mark}] {name}" + (f"  -- {detail}" if detail else ""))


def run_cli(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(BC + args, capture_output=True, text=True)


# -- L1: placeholder badge, offline, must be caught -------------------------
l1 = os.path.join(FIX, "lie_placeholder.md")
r = run_cli([l1, "--offline"])
caught = r.returncode == 1 and "[placeholder]" in r.stdout
report("L1 placeholder badge (build: passing @ your-username) is CAUGHT",
       caught, f"exit={r.returncode}")
print("     " + "\n     ".join(l for l in r.stdout.splitlines() if l.strip()))
print()

# -- L2: dead workflow, offline against a repo on disk, must be caught -------
with tempfile.TemporaryDirectory() as d:
    os.makedirs(os.path.join(d, ".github", "workflows"))
    # a real workflow exists on disk...
    with open(os.path.join(d, ".github", "workflows", "ci.yml"), "w") as fh:
        fh.write("name: CI\non: [push]\njobs:\n  t:\n    runs-on: ubuntu-latest\n"
                 "    steps: [{run: 'true'}]\n")
    # ...but the badge names a *different*, absent workflow file.
    readme = os.path.join(d, "README.md")
    with open(readme, "w") as fh:
        fh.write(
            "# demo\n\n"
            "[![build](https://github.com/acme/demo/actions/workflows/"
            "release.yml/badge.svg)](https://github.com/acme/demo/actions)\n")
    r = run_cli([readme, "--repo", "acme/demo", "--offline"])
    caught = r.returncode == 1 and "does not exist in .github/workflows" in r.stdout
    report("L2 dead-workflow badge (names release.yml, only ci.yml on disk) is CAUGHT",
           caught, f"exit={r.returncode}")
    print("     " + "\n     ".join(l for l in r.stdout.splitlines() if l.strip()))
    print()

# -- L3: red build, depth (c), network function stubbed ---------------------
red_md = ("# demo\n\n[![build](https://github.com/acme/demo/actions/workflows/"
          "ci.yml/badge.svg)](https://github.com/acme/demo/actions)\n")
refs = parse(red_md)


def stub_failure(owner, repo, workflow, timeout=15.0):
    return "failure", None


def stub_success(owner, repo, workflow, timeout=15.0):
    return "success", None


viol, skipped, notes = check_liveness(refs, ("acme", "demo"), fetch=stub_failure)
caught = len(viol) == 1 and viol[0].depth == "liveness" and "FAILURE" in viol[0].reason
report("L3 red badge (passing over a FAILURE run) is CAUGHT [API stubbed]",
       caught, viol[0].reason if viol else "no violation")

viol2, _, _ = check_liveness(refs, ("acme", "demo"), fetch=stub_success)
control = len(viol2) == 0
report("L3 control: passing over a SUCCESS run is NOT caught [API stubbed]",
       control, f"{len(viol2)} violation(s)")

print()
print(f"badgecheck {badgecheck.__version__}")
print("all lie fixtures behave as required" if ok else "SOME FIXTURES FAILED")
sys.exit(0 if ok else 1)
