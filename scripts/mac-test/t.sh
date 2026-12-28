#!/usr/bin/env bash
# Throwaway test of the drafts on a Mac. Everything lives in ../segue-test-sandbox.
# Usage: bash t.sh setup | web | window | drive-off | drive-on | clean
set -euo pipefail

{ # read the whole file before running: "clean" removes it
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd -P)"
sb="$(dirname "$repo")/segue-test-sandbox"
tracks="$(dirname "$repo")/segue-poc/tracks"
port=1699
url="http://localhost:$port"
real="$HOME"

die() { echo "STOP: $*" >&2; exit 1; }

# macOS itself refuses writes to the real music, config and vaults, whatever the app does.
guard=()
if [ "$(uname)" = Darwin ]; then
  profile="(version 1)(allow default)
(deny file-read* file-write* (subpath \"/Volumes\") (subpath \"$real/.config/beets\"))
(deny file-write* (subpath \"$real/.config\") (subpath \"$real/Music\") (subpath \"$real/Downloads\")
  (subpath \"$real/Documents\") (subpath \"$real/ValdiVault\") (subpath \"$real/ViaVault\")
  (subpath \"$tracks\") (subpath \"$real/Library/Application Support/beetsgui\"))"
  guard=(sandbox-exec -p "$profile")
fi

# Every program that can touch a library is started through this.
safe() {
  ${guard[@]+"${guard[@]}"} env HOME="$sb/home" BEETSDIR="$sb/beets" \
    BEETSGUI_SUPPORT_DIR="$sb/support" BEETSGUI_CACHE_DIR="$sb/cache" \
    BEETSGUI_PORT="$port" BEETSGUI_NO_OPEN=1 PYTHONDONTWRITEBYTECODE=1 \
    PATH="$sb/venv/bin:$PATH:/opt/homebrew/bin:/usr/local/bin" "$@"
}

ready() { [ -f "$sb/.ready" ] || die "run setup first (step 1)."; }
port_free() { ! curl -s -m 2 -o /dev/null "$url/status" || die "something already runs on port $port. Press Ctrl+C in that Terminal window."; }

case "${1:-}" in
setup)
  command -v npm >/dev/null || die "Node is missing. Run: brew install node"
  [ -d "$tracks" ] || die "no folder $tracks"
  port_free
  [ ! -e "$sb" ] || [ -f "$sb/.segue-test" ] || die "$sb exists and was not made by this script."
  rm -rf "$sb"
  mkdir -p "$sb"/{home,beets,drive,music,inbox,support,cache}
  touch "$sb/.segue-test"
  printf 'directory: %s\nlibrary: %s\nimport:\n  copy: yes\n  move: no\n  write: no\n  duplicate_action: keep\n' \
    "$sb/music" "$sb/drive/library.db" > "$sb/beets/config.yaml"

  n=0
  while IFS= read -r -d '' f; do
    n=$((n+1)); mkdir -p "$sb/inbox/$n"; cp "$f" "$sb/inbox/$n/"
    [ "$n" -lt 6 ] || break
  done < <(find "$tracks" -type f \( -iname '*.aif*' -o -iname '*.wav' -o -iname '*.flac' -o -iname '*.mp3' -o -iname '*.m4a' \) -print0)
  [ "$n" -gt 0 ] || die "no audio files in $tracks"

  base="$real/.local/pipx/venvs/beets/bin/python"
  [ -x "$base" ] || base=python3
  "$base" -m venv "$sb/venv"
  "$sb/venv/bin/pip" install -q beets==2.14.1 flask pywebview
  (cd "$repo" && npm --prefix ui ci --no-audit --no-fund && npm --prefix ui run build)

  safe "$sb/venv/bin/beet" import -A -q "$sb/inbox"
  # Proof that beets reads the throwaway library and nothing else.
  (cd "$repo" && safe "$sb/venv/bin/python" -c '
import sys, beetspaths
for key in ("library", "directory"):
    path = beetspaths.read_key(key)
    print(key, "=", path)
    if not path.startswith(sys.argv[1]):
        sys.exit("STOP: not inside the test folder")
' "$sb/")
  touch "$sb/.ready"
  echo; echo "OK: $n test tracks ready. Go to step 2."
  ;;
web)
  ready; port_free
  ( for _ in $(seq 100); do
      sleep 0.3
      curl -s -m 2 -o /dev/null "$url/status" || continue
      command -v open >/dev/null && open "$url/"
      break
    done ) &
  echo "Open: $url/   Stop with Ctrl+C."
  cd "$repo"; safe "$sb/venv/bin/python" server.py
  ;;
window)
  ready; port_free
  echo "A window opens. Quit it with Cmd+Q."
  cd "$repo"; safe "$sb/venv/bin/python" app.py
  ;;
drive-off)
  ready
  [ ! -d "$sb/drive" ] || mv "$sb/drive" "$sb/drive-unplugged"
  echo "Test drive unplugged. Reload the page."
  ;;
drive-on)
  ready
  [ ! -d "$sb/drive-unplugged" ] || mv "$sb/drive-unplugged" "$sb/drive"
  echo "Test drive back. Press Retry on the page."
  ;;
clean)
  port_free
  [ ! -f "$sb/.segue-test" ] || rm -rf "$sb"
  git -C "$(dirname "$repo")/beetsGUI" worktree remove --force "$repo"
  echo "Gone. Your own checkout and library were not changed."
  ;;
*) die "use: setup | web | window | drive-off | drive-on | clean" ;;
esac
exit 0
}
