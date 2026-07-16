#!/usr/bin/env python3
"""measure.py -- run badge-check across the pinned corpus and aggregate the result.

For every repo in corpus/repos.txt whose README was fetched by fetch_corpus.sh,
this runs badge-check's own checks against the README, with the repository the
README is about supplied as the expected repo (`--repo owner/name`):

    (a) placeholder  -- offline: does a badge/clone URL point at `your-username`?
    (b) structure    -- offline: does a status badge point at a *different*
                        repository than this README is about? (The other
                        structural check, "workflow file exists in
                        .github/workflows", needs the repo cloned on disk; we
                        hold only the README, so that one skips -- by design.)
    (c) live status  -- online, one GitHub API call per status badge, via
                        badge-check's own network function `latest_conclusion`.

Every verdict is badge-check's own; this script imports the installed, pinned
`badgecheck` package and calls its public functions. What it adds is *bookkeeping*
the CLI does not: it records, per badge, the badge *form*, because depth (c) is
only sound for one of them.

  Why the form matters (measured, not assumed -- see the report's Method):
  badge-check resolves a live badge by asking the GitHub API for the last run of
  the workflow the badge names, at
      /repos/{owner}/{repo}/actions/workflows/{segment}/runs
  That endpoint keys on a workflow *filename* (`ci.yml`) or numeric id. The modern
  badge `/actions/workflows/ci.yml/badge.svg` carries a filename -- sound. The
  *old* badge `/workflows/<Name>/badge.svg` carries the workflow's display *name*
  (`CI`, `docs`), which that endpoint does not accept, so it 404s for a perfectly
  live workflow. Counting those 404s as "dead workflows" would be false. So this
  script splits every online outcome by form:

    form=filename : actions-badge (…/ci.yml), shields-actions (…/ci.yml), and
                    static badges held to the repo's latest-run-across-workflows.
                    A 404 here means the named workflow genuinely does not resolve
                    -> "dead". A `failure` here is a real failing run.
    form=name     : actions-badge-old and non-filename shields. A 404 here is the
                    resolver limitation above, NOT evidence of a dead workflow. It
                    is recorded as `name_unresolved` and kept OUT of every
                    "dead"/"lie" total. A `failure` here (rare) is still real.

Offline parsing (which badges exist, where they point) is deterministic and
reproducible from the pinned READMEs (a sha256 of them is recorded). Depth (c) is
a live snapshot of CI state at the run's timestamp; two runs agree only up to real
CI changes between them. Run twice to see this.

Usage:
    GITHUB_TOKEN=$(gh auth token) python3 scripts/measure.py
    python3 scripts/measure.py --offline      # depths (a)+(b) only, no network

Writes:
    results/census.json      aggregated, anonymized (committed)
    results/per_repo.csv     per-repo, names repos -- LOCAL ONLY, .gitignore'd
"""

from __future__ import annotations

import argparse
import csv
import datetime
import hashlib
import json
import os
import sys
from collections import Counter

import badgecheck
from badgecheck import (check_placeholders, check_structure, is_placeholder,
                        latest_conclusion, parse)

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
READMES = os.path.join(ROOT, "corpus", "readmes")
REPOS = os.path.join(ROOT, "corpus", "repos.txt")
RESULTS = os.path.join(ROOT, "results")

FILENAME_KINDS = {"actions-badge", "shields-actions"}

# A static shields badge is about the *build* only if its label says so. This
# matters because badge-check's static heuristic fires on the color word: a
# `license-MIT-green` or `Meteor-3.4.1-green` badge is read as claim='passing'
# (it contains "green") though it says nothing about CI. We record which static
# badges genuinely concern the build so those false positives are not counted as
# green-over-red lies.
BUILD_WORDS = {"build", "ci", "tests", "test", "pipeline", "workflow",
               "workflows", "actions"}


def dest_for(slug: str) -> str:
    owner, _, name = slug.partition("/")
    return os.path.join(READMES, f"{owner}__{name}.md")


def is_build_static(ref) -> bool:
    """Does this static badge actually concern the build (not a license/version
    badge that merely happens to be coloured green/red)?"""
    label = (ref.label or "").lower()
    tokens = label.split()
    first = tokens[0] if tokens else ""
    return (first in BUILD_WORDS
            or any(w in label for w in ("passing", "failing", "passed", "failed"))
            or "build" in label or "ci/cd" in label)


def badge_form(ref) -> str:
    """'filename' if depth (c) can soundly resolve this badge, else 'name'."""
    if ref.kind == "shields-static":
        return "filename"          # held to the repo's latest run; no wf segment
    if ref.workflow_is_filename:
        return "filename"
    return "name"


def online_outcome(ref, expected):
    """badge-check's depth (c) for one status badge. Returns (outcome, extra).

    outcome in: placeholder | offsite_* | failure | dead | name_unresolved |
                no_runs | infra | green
    Uses badge-check's own resolver (`latest_conclusion`); the placeholder- and
    static-fallback rules mirror badgecheck/online.py:check_liveness exactly.
    """
    owner, repo, wf = ref.owner, ref.repo, ref.workflow
    form = badge_form(ref)
    offsite = False

    if owner and (is_placeholder(owner, owner=True)
                  or is_placeholder(repo, owner=False)):
        return "placeholder", {"form": form, "offsite": False}

    if not owner or not repo:
        # static badge names no repo -> hold its hard-coded claim to the repo the
        # README is about (its latest run across all workflows).
        owner, repo, wf = expected[0], expected[1], None
    else:
        offsite = (owner.lower(), repo.lower()) != (expected[0].lower(),
                                                    expected[1].lower())

    conclusion, reason = latest_conclusion(owner, repo, wf)

    if reason is not None:
        r = reason.lower()
        if "not found on github" in r:
            base = "dead" if form == "filename" else "name_unresolved"
        elif "no completed workflow runs" in r:
            base = "no_runs"
        else:
            base = "infra"
    elif conclusion == "failure":
        base = "failure"
    else:
        base = "green"

    return base, {"form": form, "offsite": offsite, "conclusion": conclusion}


def measure_readme(slug: str, markdown: str, offline: bool) -> dict:
    owner, _, name = slug.partition("/")
    expected = (owner, name)

    refs = parse(markdown)
    status_badges = [r for r in refs if r.is_status_badge]

    placeholder_v = check_placeholders(refs)
    structural_v, _ = check_structure(refs, READMES, expected)
    ph_status = sum(1 for v in placeholder_v if v.ref.is_status_badge)
    wrong_repo = sum(1 for v in structural_v if v.depth == "structure")

    rec = {
        "slug": slug,
        "status_badges": len(status_badges),
        "static_passing_badges": sum(
            1 for r in status_badges
            if r.kind == "shields-static" and r.claim == "passing"),
        "placeholder_status_badges": ph_status,
        "wrong_repo_badges": wrong_repo,
        # online, per-badge outcome tallies:
        "green": 0, "failure": 0, "dead": 0, "name_unresolved": 0,
        "no_runs": 0, "infra": 0, "placeholder": 0,
        # honest sub-splits of failure:
        "failure_static_raw": 0,  # any static badge badge-check read over a red repo
        "failure_offsite": 0,  # a badge for another repo whose run is red
        "failure_live_self": 0,  # live self-pointing badge; renders red (not a lie)
        "dead_offsite": 0,
        "dead_self": 0,        # dead workflow file on the repo's OWN badge (genuine)
        # verified-genuine "green over nothing/red" classes:
        "static_build_passing": 0,   # static badge that truly claims a passing BUILD
        "static_build_lie_red": 0,   # ...and the repo's latest run is a FAILURE
        "static_build_no_ci": 0,     # ...and the repo has no completed CI run at all
        "offline": offline,
    }
    if offline:
        return rec

    for ref in status_badges:
        outcome, extra = online_outcome(ref, expected)
        if outcome in rec:
            rec[outcome] += 1
        build_static = (ref.kind == "shields-static"
                        and ref.claim == "passing" and is_build_static(ref))
        if build_static:
            rec["static_build_passing"] += 1
            if outcome == "failure":
                rec["static_build_lie_red"] += 1
            elif outcome == "no_runs":
                rec["static_build_no_ci"] += 1
        if outcome == "failure":
            if ref.kind == "shields-static":
                rec["failure_static_raw"] += 1
            elif extra.get("offsite"):
                rec["failure_offsite"] += 1
            else:
                rec["failure_live_self"] += 1
        if outcome == "dead":
            if extra.get("offsite"):
                rec["dead_offsite"] += 1
            else:
                rec["dead_self"] += 1
    return rec


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args(argv)

    if not args.offline and not (os.environ.get("GITHUB_TOKEN")
                                 or os.environ.get("GH_TOKEN")):
        print("measure: no GITHUB_TOKEN/GH_TOKEN in env; depth (c) would be "
              "rate-limited. Run: GITHUB_TOKEN=$(gh auth token) python3 "
              "scripts/measure.py", file=sys.stderr)
        return 2

    slugs = []
    with open(REPOS, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#"):
                slugs.append(line)

    os.makedirs(RESULTS, exist_ok=True)
    records = []
    corpus_hash = hashlib.sha256()
    for slug in slugs:
        path = dest_for(slug)
        if not os.path.isfile(path):
            continue
        with open(path, encoding="utf-8") as fh:
            md = fh.read()
        corpus_hash.update(slug.encode())
        corpus_hash.update(b"\0")
        corpus_hash.update(md.encode("utf-8", "replace"))
        records.append(measure_readme(slug, md, args.offline))

    with_badge = [r for r in records if r["status_badges"] > 0]

    def repos_with(pred):
        return sum(1 for r in with_badge if pred(r))

    def s(key):
        return sum(r[key] for r in with_badge)

    n_total = len(records)
    n_badge = len(with_badge)

    def pct(n, d):
        return round(100.0 * n / d, 1) if d else 0.0

    # -- repo-level counts (honest categories) -------------------------------
    r_wrong = repos_with(lambda r: r["wrong_repo_badges"] > 0)
    r_ph = repos_with(lambda r: r["placeholder_status_badges"] > 0)
    r_norun = repos_with(lambda r: r["no_runs"] > 0)
    r_live_red = repos_with(lambda r: r["failure_live_self"] > 0)
    r_offsite_red = repos_with(lambda r: r["failure_offsite"] > 0)
    r_name_unres = repos_with(lambda r: r["name_unresolved"] > 0)
    r_static_raw_red = repos_with(lambda r: r["failure_static_raw"] > 0)
    r_dead_self = repos_with(lambda r: r["dead_self"] > 0)
    r_dead_offsite = repos_with(lambda r: r["dead_offsite"] > 0)

    # GENUINE green-over-red / green-over-nothing lie about THIS repo's build:
    #   - a placeholder status badge (can never show this repo)          [0 here]
    #   - a hard-coded static BUILD 'passing' badge over a red run       (lie)
    #   - a hard-coded static BUILD 'passing' badge with no CI run at all (lie)
    #   - a badge for a workflow file removed from THIS repo (dead self)  (no status)
    # Excludes: live self badges honestly rendering red, name-form 404s (tool
    # limit), off-site/catalog badges, and static color-word non-build badges.
    def genuine(r):
        return (r["placeholder_status_badges"] > 0
                or r["static_build_lie_red"] > 0
                or r["static_build_no_ci"] > 0
                or r["dead_self"] > 0)
    r_genuine = repos_with(genuine)

    agg = {
        "measured_at_utc": datetime.datetime.now(datetime.timezone.utc)
                                    .strftime("%Y-%m-%dT%H:%M:%SZ"),
        "badgecheck_version": badgecheck.__version__,
        "badgecheck_pin": "43c3c8a34e582cdb7ff7d03e1e24f4c7d06a290e",
        "mode": "offline" if args.offline else "online",
        "corpus_repos_listed": len(slugs),
        "corpus_readmes_measured": n_total,
        "corpus_readmes_sha256": corpus_hash.hexdigest(),
        "repos": {
            "with_status_badge": n_badge,
            # genuine lie classes:
            "with_placeholder_badge": r_ph,
            "with_static_build_lie_over_red": repos_with(
                lambda r: r["static_build_lie_red"] > 0),
            "with_static_build_passing_no_ci": repos_with(
                lambda r: r["static_build_no_ci"] > 0),
            "with_dead_self_workflow_badge": r_dead_self,
            "with_any_genuine_lie": r_genuine,
            # artifact / benign classes (NOT genuine lies):
            "with_name_form_unresolved_TOOL_LIMIT": r_name_unres,
            "with_live_self_badge_currently_red": r_live_red,
            "with_wrong_repo_or_catalog_badge": r_wrong,
            "with_offsite_failing_badge": r_offsite_red,
            "with_dead_offsite_workflow_badge": r_dead_offsite,
            "with_static_colorword_flagged_raw": r_static_raw_red,
            "with_no_completed_runs": r_norun,
        },
        "repos_pct_of_badge_bearing": {
            "with_any_genuine_lie": pct(r_genuine, n_badge),
            "with_name_form_unresolved_TOOL_LIMIT": pct(r_name_unres, n_badge),
            "with_live_self_badge_currently_red": pct(r_live_red, n_badge),
            "with_wrong_repo_or_catalog_badge": pct(r_wrong, n_badge),
        },
        "badges": {
            "status_badges_total": s("status_badges"),
            "green": s("green"),
            "failure_total": s("failure"),
            "failure_static_raw_colorword": s("failure_static_raw"),
            "failure_offsite": s("failure_offsite"),
            "failure_live_self": s("failure_live_self"),
            "dead_filename_total": s("dead"),
            "dead_self": s("dead_self"),
            "dead_offsite": s("dead_offsite"),
            "name_form_unresolved_TOOL_LIMIT": s("name_unresolved"),
            "no_completed_runs": s("no_runs"),
            "placeholder": s("placeholder"),
            "static_passing_badges_flagged": s("static_passing_badges"),
            "static_build_passing_badges": s("static_build_passing"),
            "static_build_lie_red": s("static_build_lie_red"),
            "static_build_no_ci": s("static_build_no_ci"),
        },
    }

    with open(os.path.join(RESULTS, "census.json"), "w", encoding="utf-8") as fh:
        json.dump(agg, fh, indent=2, sort_keys=True)
        fh.write("\n")

    with open(os.path.join(RESULTS, "per_repo.csv"), "w", newline="",
              encoding="utf-8") as fh:
        w = csv.writer(fh)
        cols = ["slug", "status_badges", "green", "failure", "failure_static_raw",
                "failure_offsite", "failure_live_self", "dead", "dead_self",
                "dead_offsite", "name_unresolved", "no_runs", "infra",
                "placeholder", "placeholder_status_badges", "wrong_repo_badges",
                "static_passing_badges", "static_build_passing",
                "static_build_lie_red", "static_build_no_ci"]
        w.writerow(cols)
        for r in records:
            w.writerow([r.get(c, "") for c in cols])

    # -- print (no repo names) -----------------------------------------------
    b = agg["badges"]
    print(f"badge-check {agg['badgecheck_version']} (pin "
          f"{agg['badgecheck_pin'][:12]})  mode={agg['mode']}  "
          f"measured_at={agg['measured_at_utc']}")
    print(f"corpus: {n_total} READMEs measured of {len(slugs)} pinned repos "
          f"(readmes sha256 {agg['corpus_readmes_sha256'][:12]})")
    print()
    print(f"REPOS ({n_badge} carry >=1 live status badge; % is of those {n_badge})")

    def row(label, n):
        print(f"  {label:54}{n:>5}{('  '+str(pct(n,n_badge))+'%'):>9}")

    print("GENUINE green-over-red / green-over-nothing lie about this repo's build:")
    row("placeholder build badge (your-username)", r_ph)
    row("static BUILD 'passing' badge over a RED run",
        repos_with(lambda r: r["static_build_lie_red"] > 0))
    row("static BUILD 'passing' badge, no CI run behind it",
        repos_with(lambda r: r["static_build_no_ci"] > 0))
    row("badge for a workflow file removed from own repo", r_dead_self)
    print(f"  {'== ANY GENUINE LIE (headline)':54}{r_genuine:>5}"
          f"{('  '+str(pct(r_genuine,n_badge))+'%'):>9}")
    print()
    print("Artifact / benign (NOT genuine lies):")
    row("name-form 404 -- old badge, tool can't resolve", r_name_unres)
    row("live self badge currently rendering RED (honest)", r_live_red)
    row("badge points at a different repo / catalog list", r_wrong)
    row("off-site badge whose target is RED", r_offsite_red)
    row("dead workflow on an OFF-SITE badge", r_dead_offsite)
    row("static color-word badge flagged raw (license/ver)", r_static_raw_red)
    row("workflow with no completed runs", r_norun)
    print()
    print(f"BADGES ({b['status_badges_total']} status): green {b['green']} | "
          f"failure {b['failure_total']} (colorword-static "
          f"{b['failure_static_raw_colorword']} / off-site {b['failure_offsite']} "
          f"/ live-self {b['failure_live_self']}) | dead-filename "
          f"{b['dead_filename_total']} (self {b['dead_self']} / off-site "
          f"{b['dead_offsite']}) | name-unresolved[tool-limit] "
          f"{b['name_form_unresolved_TOOL_LIMIT']} | no-runs "
          f"{b['no_completed_runs']} | placeholder {b['placeholder']}")
    print(f"static badges badge-check read as a build claim: "
          f"{b['static_passing_badges_flagged']}; of those, actually about the "
          f"build: {b['static_build_passing_badges']} "
          f"(over-red {b['static_build_lie_red']}, no-CI {b['static_build_no_ci']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
