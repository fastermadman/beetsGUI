#!/bin/sh
# Start openDJ with these controller scripts. The installed app is not changed.
# Quit openDJ first.
set -e
here="$(cd "$(dirname "$0")" && pwd)/opendj-fix"
app="$(ls -d /Applications/openDJ*.app | head -1)"
out=/tmp/hidcheck/controllers
echo "openDJ $(defaults read "$app/Contents/Info" CFBundleShortVersionString)"
rm -rf "$out"
mkdir -p /tmp/hidcheck
cp -R "$app/Contents/Resources/controllers" "$out"
cat "$here/Traktor-Kontrol-X1-MK3.js" "$here/font.js" "$here/screens.js" "$here/x1-screens.js" > "$out/Traktor-Kontrol-X1-MK3.js"
cat "$here/font.js" "$here/screens.js" "$here/z1-screens.js" >> "$out/Traktor-Kontrol-Z1-MK2.js"
cp "$here/Traktor-Kontrol-X1-MK2.js" "$here/Traktor Kontrol X1 MK2.opendj-mapping" "$out/"
open -n --env "OPENDJ_CONTROLLERS=$out" "$app"
