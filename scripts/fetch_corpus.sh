#!/usr/bin/env bash
#
# fetch_corpus.sh -- download the raw README of every repo in the pinned corpus.
#
# Reads corpus/repos.txt (owner/name per line, the frozen census) and writes
# each README to corpus/readmes/<owner>__<name>.md via the GitHub API. Idempotent:
# a README already on disk is left alone unless --force is passed. Uses the gh
# auth token (core API, 5000/h); one request per repo.
#
# The downloaded READMEs are third-party content and are .gitignore'd -- they are
# an input to the measurement, not part of it. Only the pinned list, the scripts,
# and the aggregated results are committed.
#
# Usage:  scripts/fetch_corpus.sh [--force]
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(dirname "$here")"
repos="$root/corpus/repos.txt"
out="$root/corpus/readmes"
force=0
[ "${1:-}" = "--force" ] && force=1

mkdir -p "$out"

if [ ! -f "$repos" ]; then
  echo "fetch_corpus: $repos not found" >&2
  exit 1
fi

total=0
fetched=0
missing=0
skipped=0

while IFS= read -r slug; do
  # one variable per `local`-style line is irrelevant here (top-level), but keep
  # each assignment independent so nothing references an as-yet-unset value.
  [ -z "$slug" ] && continue
  case "$slug" in \#*) continue ;; esac
  total=$((total + 1))

  owner="${slug%%/*}"
  name="${slug##*/}"
  dest="$out/${owner}__${name}.md"

  if [ "$force" -eq 0 ] && [ -f "$dest" ]; then
    skipped=$((skipped + 1))
    continue
  fi

  # -H "Accept: application/vnd.github.raw" returns the README bytes verbatim.
  if gh api "repos/${owner}/${name}/readme" \
       -H "Accept: application/vnd.github.raw" > "$dest" 2>/dev/null; then
    fetched=$((fetched + 1))
  else
    rm -f "$dest"
    missing=$((missing + 1))
    echo "  no README: $slug" >&2
  fi
done < "$repos"

echo "corpus: $total listed, $fetched fetched, $skipped already present, $missing without a README"
