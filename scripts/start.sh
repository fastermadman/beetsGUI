#!/usr/bin/env bash
# Fetch, build and start the app (#237). Run from anywhere:
#   bash ~/Developer/beetsGUI/scripts/start.sh
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

port="${BEETSGUI_PORT:-1612}"
if curl -fs -m 2 -o /dev/null "http://localhost:$port/status"; then
  echo "The app is already running on port $port. Stop it first, then run this again."
  exit 1
fi

# Newest version of the branch you are on. A branch without one is built as it is.
if git rev-parse --abbrev-ref '@{upstream}' >/dev/null 2>&1; then
  git pull --ff-only
fi

command -v npm >/dev/null || { echo "Node is missing. Install it with: brew install node"; exit 1; }
npm --prefix ui ci --no-audit --no-fund
npm --prefix ui run build

# The waveform and analysis programs (#239, #137) and the sound engine for Two decks.
# Without them the rest of the app works.
if command -v cargo >/dev/null; then
  cargo build --release --locked --manifest-path engine/Cargo.toml -p peaks -p keytempo -p decks
else
  echo "No waveforms, analysis or sound engine: Rust is missing. Install it with: brew install rust"
fi

python="$HOME/.local/pipx/venvs/beets/bin/python"
[ -x "$python" ] || python=python3
echo "Segue: http://localhost:$port/"
exec "$python" server.py
