#!/usr/bin/env bash
# A test library of your own, built from copies, and the new app on top of it.
# Your real library and beets config are never read or written. The first run
# builds it in ../segue-test-library; later runs keep it. To start over, delete
# that folder. Usage: bash scripts/test-library.sh [web]
set -euo pipefail
repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd -P)"
sb="$(dirname "$repo")/segue-test-library"
tracks="${SEGUE_TRACKS:-$(dirname "$repo")/segue-poc/tracks}"
port=1699
url="http://localhost:$port"
real="$HOME"

die() { echo "STOP: $*" >&2; exit 1; }

# macOS itself refuses to touch the real music and config, whatever the app does.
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

command -v npm >/dev/null || die "Node is missing. Run: brew install node"
! curl -s -m 2 -o /dev/null "$url/status" || die "the test app is already open. Quit it first (Cmd+Q)."

if [ ! -f "$sb/.ready2" ]; then   # 2: with cover pictures
  [ -d "$tracks" ] || die "no folder $tracks"
  [ ! -e "$sb" ] || [ -f "$sb/.segue-test" ] || die "$sb exists and was not made by this script."
  rm -rf "$sb"
  mkdir -p "$sb"/{home,beets,music,inbox,support,cache}
  touch "$sb/.segue-test"
  printf 'directory: %s\nlibrary: %s\nimport:\n  copy: no\n  move: yes\n  write: no\n  duplicate_action: keep\nplugins: musicbrainz fetchart\nfetchart:\n  auto: yes\n  sources: filesystem\n' \
    "$sb/music" "$sb/beets/library.db" > "$sb/beets/config.yaml"

  echo "Copying your test tracks…"
  n=0
  while IFS= read -r -d '' f; do
    to="$sb/inbox/${f#"$tracks"/}"
    mkdir -p "$(dirname "$to")"
    cp -c "$f" "$to" 2>/dev/null || cp "$f" "$to"   # -c: an APFS clone takes no extra space
    n=$((n+1))
  done < <(find "$tracks" -type f \( -iname '*.aif*' -o -iname '*.wav' -o -iname '*.flac' -o -iname '*.mp3' -o -iname '*.m4a' \) -print0)
  [ "$n" -gt 0 ] || die "no audio files in $tracks"
  while IFS= read -r -d '' f; do
    to="$sb/inbox/${f#"$tracks"/}"
    mkdir -p "$(dirname "$to")"
    cp "$f" "$to"
  done < <(find "$tracks" -type f \( -iname '*.jpg' -o -iname '*.jpeg' -o -iname '*.png' \) -print0)

  base="$real/.local/pipx/venvs/beets/bin/python"
  [ -x "$base" ] || base=python3
  "$base" -m venv "$sb/venv"
  "$sb/venv/bin/pip" install -q beets==2.14.1 flask pywebview
fi

# Look releases up online, also in a test library made before that was the default.
sed -i.bak 's/^plugins: fetchart$/plugins: musicbrainz fetchart/' "$sb/beets/config.yaml"

# Proof that beets reads the test library and nothing else.
(cd "$repo" && safe "$sb/venv/bin/python" -c '
import sys, beetspaths
for key in ("library", "directory"):
    path = beetspaths.read_key(key)
    if not path.startswith(sys.argv[1]):
        sys.exit("STOP: not inside the test folder: " + path)
' "$sb/")

if [ ! -f "$sb/.ready2" ]; then
  echo "Adding them to the test library…"
  safe "$sb/venv/bin/beet" import -A -q "$sb/inbox"
  touch "$sb/.ready2"
fi

# The waveform reader. Without Rust the app works, with a dashed line in the player.
if command -v cargo >/dev/null; then
  cargo build --release --locked --manifest-path "$repo/engine/Cargo.toml" -p peaks
else
  echo "No waveforms: Rust is missing. Install it with: brew install rust"
fi

(cd "$repo" && npm --prefix ui ci --no-audit --no-fund && npm --prefix ui run build)
cd "$repo"
if [ "${1:-}" = web ]; then
  echo "Open $url/#/library   Stop with Ctrl+C."
  safe "$sb/venv/bin/python" server.py
else
  echo "Segue opens in its own window. Choose Library on the left. Quit with Cmd+Q."
  safe "$sb/venv/bin/python" app.py
fi
