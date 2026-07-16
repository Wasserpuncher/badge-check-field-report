# A badge-checker meets the top of GitHub

**Field report. Question first, method second, numbers third, limits fourth, and a
conclusion that stops where the evidence stops. No single repository is named.**

[badge-check](https://github.com/Wasserpuncher/badge-check) tests one thing: that
a README's `build: passing` badge is telling the truth — that it points at a real
repository, names a workflow that exists, and is not sitting on top of a run
GitHub calls `failure`. It was written after an audit of one account found green
badges pointing at a scaffold placeholder (`your-username`) while the real builds
behind them were red.

So the obvious question to ask of the wider ecosystem is: **how common is that lie
in the wild — a green build badge over a build that is broken, dead, or not this
repository's at all?** This report runs badge-check, online, over a pinned sample
of the most-starred public repositories on GitHub and measures it.

The short answer, and the one that the rest of this document exists to earn:

> **Of the 222 top-starred repositories in the sample that wear a build/CI status
> badge, exactly 2 (0.9 %) wear one that genuinely misrepresents their build.**
> badge-check's raw online pass flags far more — 129 badges as failing, 168 as
> unresolvable — but every one of those flags traces to something other than a
> lie: a live badge honestly rendering red, an old badge form the tool cannot
> resolve online, a catalogue repo listing other projects, or the word "green" in
> a licence badge. The interesting result is the *decomposition*, not the 0.9 %.

Every number in that paragraph is emitted by `scripts/measure.py` from the pinned
corpus and checked by `scripts/check_numbers.py` against `results/census.json`.
Corpus pinned and measured **2026-07-16**.

---

## What badge-check checks, exactly

At three depths, cheapest first (from its own README):

- **(a) placeholder — offline.** Every badge/clone URL points at a real owner and
  repo, not `your-username`/`<repo>`.
- **(b) structure — offline, needs the repo on disk.** The workflow a badge names
  exists in `.github/workflows`, and the badge points at the *same* repository the
  README is about. *We fetch only READMEs, not clones, so the file-existence half
  of (b) skips by design; the "points at a different repository" half still fires.*
- **(c) live status — online.** For each badge that claims `passing`, badge-check
  asks the GitHub API for the last completed run of the badge's workflow. A
  `failure` is reported as a lie; a workflow/repo that 404s is **skipped with a
  reason** (never waved through as green); "cannot check" is never "passing".

It is installed from git, pinned to a commit — never from PyPI:

<!-- badge-check: skip -->
```console
$ pip install "git+https://github.com/Wasserpuncher/badge-check@43c3c8a34e582cdb7ff7d03e1e24f4c7d06a290e"
$ badge-check README.md --repo owner/name
```

This report was produced against pin
`43c3c8a34e582cdb7ff7d03e1e24f4c7d06a290e` (badge-check 1.0.0).

---

## The corpus

The 100 most-starred public repositories in each of five languages — Python,
JavaScript, TypeScript, Go, Rust — pulled with `gh search repos --sort stars`,
deduplicated to **500** repositories. That exact list is frozen in
[`corpus/repos.txt`](corpus/repos.txt); it is the census and it is reproducible
even after the rankings move, because the list, not the ranking, is pinned.
`scripts/fetch_corpus.sh` downloads each repo's raw README via the GitHub API.

A sample of the *most-starred* repos is a deliberately hostile place to go looking
for broken badges — these are the best-maintained projects on the platform. The
finding is framed accordingly: this measures the floor, not the average.

Of the 500, **222 display at least one live status badge** (801 status badges in
total). The other 278 wear version/licence/downloads badges or none; badge-check
has nothing to judge on them, and they are not counted below.

---

## Method

Everything is produced by the scripts, reading the pinned corpus. Offline parsing
(which badges exist, where they point) is deterministic; depth (c) is a live
snapshot of CI state and is *not* — that is measured and reported, not hidden.

```
scripts/fetch_corpus.sh     # download each pinned repo's README (GitHub API, raw)
scripts/measure.py          # run badge-check over every README, --repo owner/name
scripts/check_numbers.py    # assert this README's figures == results/census.json
scripts/verify_fixtures.py  # prove badge-check catches a hand-built lying badge
```

`measure.py` imports the installed, pinned `badgecheck` package and calls its own
functions (`parse`, `check_placeholders`, `check_structure`, `latest_conclusion`).
Every verdict below is badge-check's; what the script adds is bookkeeping the CLI
does not — recording, per badge, *why* a flag fired, because that is the whole
story.

---

## The raw signal, and what it actually is

Run: `GITHUB_TOKEN=$(gh auth token) python3 scripts/measure.py`

badge-check's unfiltered online output over the 222 badge-bearing repos:

| badge-check says | badges | what it actually is |
|---|---:|---|
| `passing`, confirmed green | 457–459 | genuinely green |
| **`failure`** (badge claims passing, last run failed) | **129–131** | see below |
| **workflow/repo not found** (404, skipped) | **180** | see below |
| no completed runs (skipped) | 33 | repo has CI configured but nothing has finished |

Neither of the two bold rows is a drawer full of lies. Traced to ground, badge by
badge:

**The 180 "not found" split into two.** 168 of them are the *old* badge form
`…/workflows/<Name>/badge.svg`, where the path segment is the workflow's display
*name* (`CI`, `docs`, `Test`). badge-check's online resolver passes that segment to
the GitHub API endpoint that keys on a workflow **filename** (`ci.yml`), which does
not accept a display name — so it 404s for perfectly live workflows. These are a
**tool limitation, not dead workflows**, and are excluded from every "dead" total
here. (44 of the 222 repos — 19.8 % — carry at least one; all verified alive.) The
remaining 12 "not found" are filename-form badges naming a `.yml` that genuinely
does not resolve; 11 of those 12 are on **off-site** badges (below), leaving **one**
that names a workflow removed from its own repository.

**The ~130 "failures" are dominated by two things that are not lies.** A live
GitHub Actions `badge.svg` renders whatever the last run was — so a badge over a
currently-failing build is **red on the page**, not a green mask over a red build.
53–56 of the failures are exactly that: live self-pointing badges honestly showing
red (19–22 repos). Another ~67 are **off-site** — badges that point at a *different*
repository than the README is about — and are overwhelmingly one catalogue: a
single "awesome-list" repo carries 440 badges for other people's projects, 65 of
them red, none of which is a claim about the list's own build. The last 8 are
**static shields badges** badge-check read as build claims because they contain the
colour word `green`/`red` — `license-MIT-green`, `Meteor-3.4.1-green`,
`docs-latest-green`. **None of the 8 is a build badge.**

Of the 79 static badges badge-check flagged as build claims, only **2** actually
concern the build. One is a hard-coded `build: passing` shield on a repo whose CI is
genuinely green (honest). The other is a hard-coded `build: passing` shield on a
repo with **no completed CI run at all** — a green badge with nothing behind it.

### After decomposition: the genuine lies

A status badge that genuinely misrepresents *this* repository's build — excluding
honest live-red badges, the name-form tool limit, off-site/catalogue badges, and
colour-word non-build badges:

| genuine class | repos | % of 222 |
|---|---:|---:|
| placeholder build badge (`your-username`) | 0 | 0.0 % |
| static `build: passing` over a **red** run | 0 | 0.0 % |
| static `build: passing` with **no CI run** behind it | 1 | 0.5 % |
| badge for a workflow file **removed from its own repo** | 1 | 0.5 % |
| **any genuine lie** | **2** | **0.9 %** |

The two, described without naming: one repository's README shows a badge for a
workflow file that is no longer among the 28 workflows in its own repository (the
badge renders "no status"; confirmed absent via the API). The other hard-codes a
static `build: passing` shield on a project that has never completed a CI run. The
placeholder lie that badge-check was *built* for — a green badge pointing at
`your-username` — does not occur once in 801 badges, and neither does a static
green badge sitting on a genuinely red build.

---

## Reproducibility, and the non-determinism I can't wish away

The corpus is pinned and the READMEs are fetched once, so offline parsing is
deterministic. Depth (c) is live. Two full runs, minutes apart on 2026-07-16
(`results/census.run1.json`, `results/census.run2.json`):

| field | run 1 (08:48Z) | run 2 (08:54Z) |
|---|---:|---:|
| status badges | 801 | 801 |
| confirmed green | 459 | 457 |
| `failure` (live-self) | 53 | 56 |
| repos with a live-red self badge | 19 | 22 |
| name-form unresolved (tool limit) | 168 | 168 |
| **genuine lies** | **2** | **2** |
| placeholder | 0 | 0 |

The two census files are **byte-identical except the live-CI fields** — the
green/failure counts drift by a handful as real builds go red and green between
runs, and the honest-live-red repo count moved 19→22. Everything structural — the
corpus, the 801 badges, the 168 name-form artifacts, the 2 genuine lies, the 0
placeholders — is stable. The headline does not depend on the minute you run it.

---

## Verified: the tool catches a lie when there is one

Before trusting a count of *near-zero*, the tool has to be shown catching a lie it
is handed. `scripts/verify_fixtures.py` builds three lying badges and asserts each
is caught (and one honest control that must **not** be):

```console
$ python3 scripts/verify_fixtures.py
[PASS] L1 placeholder badge (build: passing @ your-username) is CAUGHT  -- exit=1
[PASS] L2 dead-workflow badge (names release.yml, only ci.yml on disk) is CAUGHT  -- exit=1
[PASS] L3 red badge (passing over a FAILURE run) is CAUGHT [API stubbed]
[PASS] L3 control: passing over a SUCCESS run is NOT caught [API stubbed]
all lie fixtures behave as required
```

L3 stubs badge-check's network function to return `failure` — exactly how the
tool's own suite exercises the live path with the ethernet unplugged — so the red
case is deterministic. The tool works; the corpus simply does not contain much for
it to catch.

---

## Limits, and my own errors, fixed in the open

Written down because this is the part that makes the rest believable.

1. **The corpus is the floor, not the population.** Top-starred repos are the
   best-maintained on GitHub. A random or long-tail sample would almost certainly
   show more broken badges. This report claims only what it measured: among the
   best-kept repos, the lie is rare.

2. **Depth (c) cannot resolve the old badge form online — and I mis-measured it
   first.** My first pass counted all 180 "not found" as dead workflows. 168 of
   them are the `…/workflows/<Name>/badge.svg` form, whose *display name* the API's
   filename endpoint rejects; they 404 for live workflows (verified against
   repositories that are demonstrably active). Counting them as dead would have
   been a ~20 % false-positive rate reported as fact. They are now a named,
   excluded artifact. This is a real limitation of badge-check's depth (c), not of
   the workflows.

3. **badge-check's static-badge heuristic fires on the colour word.** It reads any
   shields `…-green`/`…-red` badge as a build claim, so `license-MIT-green` and
   `Meteor-3.4.1-green` were flagged as `passing` and, on a red repo, as lies. My
   first cut inherited that and reported 8 "static passing over red" repos; tracing
   each showed **none** was a build badge. The report now separates static badges
   that actually name the build (2 in the whole corpus) from colour-word
   coincidences. The flaw is the tool's; it is surfaced, not passed on.

4. **Catalogue repos dominate the off-site count.** "Awesome-list" READMEs embed
   hundreds of badges for *other* projects; one such repo alone accounts for 440 of
   the off-site badges and 65 of the "failures". Those are not claims about the
   list's own build, so they are reported as their own class and kept out of the
   genuine-lie total, not laundered into it.

5. **A live Actions badge cannot commit the green-over-red lie by itself**, because
   it renders the live state. That lie needs a *frozen* claim (a static badge) or a
   *misdirected* one (pointing at another repo or a placeholder). That is why the
   genuine set reduces to static-over-nothing and dead-workflow cases, and why the
   count is small — it is a structural fact about how the badges work, and the
   report leans on it rather than around it.

---

## Conclusion

Across the 500 most-starred public repositories in five languages, 222 wear a
build/CI badge and 801 badges in all. Run badge-check naively online and it flags
roughly 130 failing and 180 unresolvable — but every one of those flags is a live
badge honestly red, an old badge form the tool cannot resolve, a catalogue of other
people's projects, or the word "green" in a licence badge. The green-over-red badge
lie that the tool was built to catch — a frozen green over a broken or absent build,
or a badge pointing at an account that was never yours — appears, after all of that
is set aside, in **2 of 222 repositories, and as a placeholder in none**.

That is a statement about the best-kept corner of GitHub and nothing beyond it,
offered with its method, its two independent runs, and its own three corrected
mistakes attached. badge-check does catch the lie when there is one; here, there is
almost nothing to catch.

---

## Reproduce

```console
$ scripts/fetch_corpus.sh                                   # 500 READMEs, pinned list
$ GITHUB_TOKEN=$(gh auth token) python3 scripts/measure.py  # depth (c) is live
$ python3 scripts/check_numbers.py                          # README == census.json
$ python3 scripts/verify_fixtures.py                        # the tool catches a real lie
```

badge-check is installed from git, pinned:
`pip install "git+https://github.com/Wasserpuncher/badge-check@43c3c8a34e582cdb7ff7d03e1e24f4c7d06a290e"`
— not `pip install badge-check`. Depth (c) uses `GITHUB_TOKEN` from the environment;
without it the live layer is rate-limited and skips, cleanly.

Committed: the scripts, the pinned `corpus/repos.txt`, the anonymized aggregates
(`results/census*.json`), and the lie fixtures. Not committed: the third-party
READMEs (`corpus/readmes/`, an input, `.gitignore`'d) and the per-repo table
(`results/per_repo.csv`, which names repositories and is kept local — this is a
census, not a pillory).

## License

MIT
