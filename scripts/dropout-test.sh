#!/usr/bin/env bash
# Engine tests 4 and 6 (docs/design/build-plan.md): two decks play with key lock for
# 30 minutes, silently, while beets imports the same tracks over and over.
#   bash scripts/dropout-test.sh [--minutes 30] [--aloud] [folder with tracks]
# The import goes to a throwaway library in a temporary folder. Your tracks are only
# read, and your own library and beets config are never touched.
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
tracks="${SEGUE_TRACKS:-$(dirname "$repo")/segue-poc/tracks}"
minutes=30
aloud=()
while [ $# -gt 0 ]; do
  case "$1" in
    --minutes) minutes="$2"; shift 2 ;;
    --aloud) aloud=(--aloud); shift ;;
    *) tracks="$1"; shift ;;
  esac
done

die() { echo "STOP: $*" >&2; exit 1; }
command -v cargo >/dev/null || die "Rust is missing. Run: brew install rust"
[ -d "$tracks" ] || die "no folder $tracks"

python="$(dirname "$repo")/segue-test-library/venv/bin/python"
[ -x "$python" ] || python="$HOME/.local/pipx/venvs/beets/bin/python"
[ -x "$python" ] || python=python3
"$python" -c 'import beets' 2>/dev/null || die "beets was not found"

files=()
while IFS= read -r -d '' f; do files+=("$f"); done < <(
  find "$tracks" -type f -size +5M \( -iname '*.aif*' -o -iname '*.wav' -o -iname '*.flac' -o -iname '*.mp3' -o -iname '*.m4a' \) -print0)
[ "${#files[@]}" -ge 2 ] || die "two tracks are needed in $tracks"

cargo build --release --locked --manifest-path "$repo/engine/Cargo.toml"
bin="$repo/engine/target/release"

tmp="$(mktemp -d)"
load=
finish() {
  [ -z "$load" ] || { kill "$load" 2>/dev/null; wait "$load" 2>/dev/null; } || true
  rm -rf "$tmp"
}
trap finish EXIT
trap 'exit 130' INT TERM

# Copying, reading and writing tags, and reading every track for its waveform.
import_again_and_again() {
  local child= round=0
  trap '[ -z "$child" ] || kill "$child" 2>/dev/null; exit 0' TERM
  while true; do
    rm -rf "$tmp/beets"
    mkdir -p "$tmp/beets"
    printf 'directory: %s\nlibrary: %s\nplugins: []\nimport:\n  copy: yes\n  write: yes\n' \
      "$tmp/beets/music" "$tmp/beets/library.db" > "$tmp/beets/config.yaml"
    HOME="$tmp" BEETSDIR="$tmp/beets" "$python" -m beets import -A -q "$tracks" >"$tmp/import.log" 2>&1 & child=$!
    wait "$child" || { tail -3 "$tmp/import.log" > "$tmp/failed"; return; }
    for f in "${files[@]}"; do
      "$bin/peaks" "$f" "$tmp/wave" >/dev/null 2>&1 & child=$!
      wait "$child" || true
    done
    round=$((round + 1))
    echo "$round" > "$tmp/rounds"
  done
}
import_again_and_again & load=$!

awake=()
! command -v caffeinate >/dev/null || awake=(caffeinate -i)
result=0
${awake[@]+"${awake[@]}"} "$bin/decks" run "${files[0]}" "${files[1]}" --minutes "$minutes" ${aloud[@]+"${aloud[@]}"} || result=$?
[ ! -f "$tmp/failed" ] || die "the import failed, so this run does not count: $(cat "$tmp/failed")"
echo "Whole imports meanwhile: $(cat "$tmp/rounds" 2>/dev/null || echo 'less than one')"
exit "$result"
