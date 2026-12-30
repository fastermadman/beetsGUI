#!/bin/sh
# Start openDJ with these controller scripts. The installed app is not changed.
# Quit openDJ first.
set -e
if pgrep -f '/openDJ[^/]*\.app/Contents/MacOS/' >/dev/null; then
  echo "openDJ is already running. Quit it, then try again." >&2
  exit 1
fi
here="$(cd "$(dirname "$0")" && pwd)/opendj-fix"
app="$(ls -d /Applications/openDJ*.app 2>/dev/null | head -1)"
if [ -z "$app" ]; then
  echo "openDJ was not found in the Applications folder." >&2
  exit 1
fi
out="${OPENDJ_SCRIPTS_OUT:-/tmp/hidcheck/controllers}"
echo "openDJ $(defaults read "$app/Contents/Info" CFBundleShortVersionString)"
rm -rf "$out"
mkdir -p "$(dirname "$out")"
cp -R "$app/Contents/Resources/controllers" "$out"
cat "$here/Traktor-Kontrol-X1-MK3.js" "$here/lights.js" "$here/font.js" "$here/screens.js" "$here/x1-screens.js" > "$out/Traktor-Kontrol-X1-MK3.js"
cat "$here/lights.js" "$here/font.js" "$here/screens.js" "$here/z1-screens.js" >> "$out/Traktor-Kontrol-Z1-MK2.js"
cp "$here/Traktor-Kontrol-X1-MK2.js" "$here/Traktor Kontrol X1 MK2.opendj-mapping" "$out/"
open -n --env "OPENDJ_CONTROLLERS=$out" "$app"
