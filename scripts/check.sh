#!/usr/bin/env bash
# One command that checks Segue, with throwaway libraries only. Your beets
# config, library and music are not used. It keeps its own Python and logs in
# ../segue-check; the first run takes a few minutes to set that up.
#
#   bash scripts/check.sh               everything except the slow engine tests
#   bash scripts/check.sh all           the engine tests too
#   bash scripts/check.sh failed        only what failed last time
#   bash scripts/check.sh test_add      only the named ones
#   bash scripts/check.sh pr 264        the above, on a pull request's code
#   bash scripts/check.sh try <folder>  what Segue makes of your own files
#
# A new test_*.py at the top of the repo is picked up by itself.
set -uo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
work="${SEGUE_CHECK_DIR:-$(dirname "$here")/segue-check}"
repo="${SEGUE_CHECK_REPO:-$here}"
export PATH="$PATH:/opt/homebrew/bin:/usr/local/bin"
die() { echo "STOP: $*" >&2; exit 1; }
[ "$(basename "$here")" != code ] || work="$(dirname "$here")"

if [ "${1:-}" = pr ]; then
  [ -n "${2:-}" ] || die "which pull request? e.g. check.sh pr 264"
  git -C "$here" fetch -q origin "pull/$2/head" || die "could not fetch pull request $2"
  mkdir -p "$work"
  # The checkout below may replace or remove this very script, so run a copy.
  cp "${BASH_SOURCE[0]}" "$work/runner.sh" || die "could not write to $work"
  if [ -e "$work/code/.git" ]; then
    git -C "$work/code" checkout -q --detach -f "$(git -C "$here" rev-parse FETCH_HEAD)" || die "could not switch to it"
  else
    git -C "$here" worktree add -q --detach "$work/code" FETCH_HEAD || die "could not check it out"
  fi
  shift 2
  SEGUE_CHECK_DIR="$work" SEGUE_CHECK_REPO="$work/code" exec bash "$work/runner.sh" "$@"
fi

for tool in npm ffmpeg git; do
  command -v "$tool" >/dev/null || die "$tool is missing. Run: brew install node ffmpeg"
done
mkdir -p "$work/logs" "$work/home"
cd "$repo" || die "no folder $repo"

python="$work/venv/bin/python"
packages="beets==2.14.1 flask playwright==1.63.0 pyacoustid pywebview jsonschema"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$work/browsers}"
if [ "$(cat "$work/venv/.packages" 2>/dev/null)" != "$packages" ]; then
  echo "Setting up (first time only)…"
  base="$HOME/.local/pipx/venvs/beets/bin/python"
  [ -x "$base" ] || base="$(command -v python3.12)" || die "Python 3.12 is missing. Run: brew install python@3.12"
  "$base" -m venv "$work/venv" &&
    "$python" -m pip install -q $packages &&
    "$python" -m playwright install chromium >"$work/logs/browsers.log" 2>&1 &&
    { [ "$(uname)" != Darwin ] || "$python" -m playwright install webkit >>"$work/logs/browsers.log" 2>&1; } ||
    die "setup failed, see $work/logs/browsers.log"
  echo "$packages" >"$work/venv/.packages"
fi

# Tests get an empty home, so nothing of yours can be read by accident.
isolated() {
  env HOME="$work/home" BEETSDIR="$work/home/beets" BEETSGUI_SUPPORT_DIR="$work/home/support" \
    BEETSGUI_CACHE_DIR="$work/home/cache" PYTHONDONTWRITEBYTECODE=1 \
    PATH="$work/venv/bin:$PATH" "$@"
}

if [ "${1:-}" = try ]; then
  [ -n "${2:-}" ] || die "which folder? e.g. check.sh try ~/Downloads/promos"
  folder="$(cd "$OLDPWD" && cd "$2" 2>/dev/null && pwd)" || die "no folder $2"
  [ -f scripts/try_folder.py ] || die "this code has no try command yet"
  isolated "$python" scripts/try_folder.py "$folder"
  exit
fi

passed=0
failed=()
step() { # name, command...
  local name="$1" log="$work/logs/${1// /-}.log" start=$SECONDS
  shift
  if "$@" >"$log" 2>&1; then
    printf 'ok    %-28s %3ss\n' "$name" $((SECONDS - start))
    passed=$((passed + 1))
  else
    printf 'FAIL  %-28s %3ss\n' "$name" $((SECONDS - start))
    grep -v '^[[:space:]]*$' "$log" | tail -n 8 | cut -c1-200 | sed 's/^/      /'
    echo "      full log: $log"
    failed+=("$name")
  fi
}

page() {
  npm --prefix ui ci --no-audit --no-fund && npm --prefix ui run build || return
  # test_analysis needs the waveform reader, as in CI.
  ! command -v cargo >/dev/null || cargo build --release --locked --manifest-path engine/Cargo.toml -p peaks
}

run_one() {
  case "$1" in
    page-checks) step page-checks npm --prefix ui run check ;;
    repo-guards) step repo-guards isolated "$python" scripts/check_repo.py ;;
    engine) step engine cargo test --locked --manifest-path engine/Cargo.toml ;;
    mac-engine) step mac-engine isolated env SEGUE_BROWSER=webkit "$python" test_promos.py ;;
    *) [ -f "$1.py" ] || die "no test called $1"
       step "$1" isolated "$python" "$1.py" ;;
  esac
}

case "${1:-}" in
  "" | all)
    names=(repo-guards page-checks)
    for file in test_*.py; do
      name="${file%.py}"
      [ "$name" = test_keylock ] && [ "${1:-}" != all ] && continue
      names+=("$name")
    done
    [ "$(uname)" != Darwin ] || [ ! -f test_promos.py ] || names+=(mac-engine)
    [ "${1:-}" != all ] || ! command -v cargo >/dev/null || names+=(engine)
    ;;
  failed)
    [ -s "$work/failed" ] || die "nothing failed last time"
    names=($(cat "$work/failed"))
    ;;
  *) names=("$@") ;;
esac

echo "Checking $(git log -1 --format='%h %s' | cut -c1-60)"
step build page
[ ${#failed[@]} -eq 0 ] || exit 1
for name in "${names[@]}"; do run_one "$name"; done

printf '%s\n' ${failed[@]+"${failed[@]}"} >"$work/failed"
echo
if [ ${#failed[@]} -eq 0 ]; then
  echo "All $passed passed."
else
  echo "${#failed[@]} failed, $passed passed. Again, only those: bash scripts/check.sh failed"
  exit 1
fi
