#!/usr/bin/env bash
# Try builds on a fresh throwaway library of copies (scripts/test-library.sh).
# Your real library and beets config are never read or written.
#   bash scripts/try.sh            everything on this branch
#   bash scripts/try.sh 258        one pull request alone, in ../segue-one
#   bash scripts/try.sh keep       keep the test library from last time
#   bash scripts/try.sh web        in the browser instead of the Mac window
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
sb="$(dirname "$repo")/segue-test-library"
pr= keep= web=
for arg in "$@"; do
  case "$arg" in
    keep) keep=1 ;;
    web) web=web ;;
    *[!0-9]*|'') echo "STOP: use a pull request number, keep or web" >&2; exit 1 ;;
    *) pr="$arg" ;;
  esac
done

if curl -s -m 2 -o /dev/null http://localhost:1699/status; then
  echo "STOP: the test app is already open. Quit it first (Cmd+Q)." >&2
  exit 1
fi

if [ -n "$pr" ]; then
  one="$(dirname "$repo")/segue-one"
  git -C "$repo" fetch origin "pull/$pr/head"
  commit="$(git -C "$repo" rev-parse FETCH_HEAD)"
  if [ -d "$one" ]; then
    git -C "$one" checkout -q --force --detach "$commit"
  else
    git -C "$repo" worktree add --detach "$one" "$commit"
  fi
  repo="$one"
fi

# A fresh library each time: an older build cannot read a newer build's data.
if [ -z "$keep" ] && [ -f "$sb/.segue-test" ]; then rm -rf "$sb"; fi
exec bash "$repo/scripts/test-library.sh" $web
