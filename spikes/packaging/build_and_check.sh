#!/bin/bash
# Build one route on macOS, sign it, move it to a clean place, check it there.
#   build_and_check.sh onedir|onefile|relocatable|naive|pywebview|tauri|autobpm
set -euo pipefail
cd "$(dirname "$0")"
[ "$1" = controls ] && exec ./controls.sh
route=$1; clean=/tmp/clean; out=$PWD/results; root=$(cd ../.. && pwd)
export SPIKE_TOOLS=$PWD/tools
mkdir -p "$clean" "$out" dist
python fetch_tools.py tools

freeze() { SPIKE_SHAPE=$1 pyinstaller --noconfirm --log-level WARN --distpath dist --workpath build sidecar.spec; }
measure() {   # installed size, download size, newest macOS any part asks for
  local mb zip min list=$out/$route.minos.txt
  mb=$(du -sm "$1" | cut -f1)
  ditto -c -k --keepParent "$1" /tmp/size.zip; zip=$(du -sm /tmp/size.zip | cut -f1); rm /tmp/size.zip
  { find "$1" -type f -print0 | xargs -0 file --no-pad | grep Mach-O | sed 's/ (for arch.*//; s/: *Mach-O.*//' | sort -u \
    | while IFS= read -r f; do otool -l "$f" 2>/dev/null | awk -v f="${f#"$1"}" '$1=="minos"{print $2, f; exit}'; done; } | sort -rV > "$list.all"
  min=$(head -1 "$list.all" | cut -d' ' -f1); head -8 "$list.all" > "$list"; rm "$list.all"
  echo "{\"route\": \"$route\", \"installed_mb\": $mb, \"zip_mb\": $zip, \"needs_macos\": \"$min\"}" | tee "$out/$route.size.json"
}
gatekeeper() { { codesign -dv --verbose=2 "$1" 2>&1 | grep -E 'Signature|flags|TeamIdentifier'; spctl --assess --type execute -vv "$1" 2>&1; } | tee "$out/$route.gatekeeper.txt" || true; }

mkdir -p /tmp/bd; echo 'plugins: []' > /tmp/bd/config.yaml
BEETSDIR=/tmp/bd python sidecar.py probe /tmp/baseline.json 2> /dev/null
export SPIKE_EXPECT_LANGUAGE=da-DK
defaults write -g AppleLanguages -array da-DK en-US
common=(--ffmpeg "$PWD/tools/ffmpeg")
engine=(--sandbox "$PWD/clean-room.sb" --baseline /tmp/baseline.json)

case $route in
  onedir|naive)
    if [ $route = naive ]; then export SPIKE_NAIVE=1; engine+=(--probe-only); fi
    freeze onedir; ditto dist/segue-engine "$clean/engine"; ./sign.sh "$clean/engine"; measure "$clean/engine"
    python check.py $route "$out/$route.json" "${common[@]}" "${engine[@]}" --engine "$clean/engine/segue-engine"
    if [ $route = onedir ]; then   # does the entitlement matter?
      ditto dist/segue-engine "$clean/strict"; ./sign.sh "$clean/strict" none
      BEETSDIR=/tmp/bd "$clean/strict/segue-engine" probe /tmp/strict.json > "$out/onedir.no-entitlement.txt" 2>&1 \
        && echo "runs without the entitlement" | tee -a "$out/onedir.no-entitlement.txt" || tail -3 "$out/onedir.no-entitlement.txt"
    fi;;
  onefile)
    freeze onefile; cp dist/segue-engine "$clean/segue-engine"; ./sign.sh "$clean/segue-engine"; measure "$clean/segue-engine"
    python check.py $route "$out/$route.json" "${common[@]}" "${engine[@]}" --engine "$clean/segue-engine";;
  relocatable)
    ./build_relocatable.sh "$PWD/dist/relocatable" tools; ditto dist/relocatable "$clean/engine"
    ./sign.sh "$clean/engine"; measure "$clean/engine"
    python check.py $route "$out/$route.json" "${common[@]}" "${engine[@]}" --engine "$clean/engine/segue-engine";;
  autobpm)      # size and loading only: what librosa costs
    SPIKE_MACOS=14.0 ./build_relocatable.sh "$PWD/dist/relocatable" tools 'librosa>=0.11' 'numba>=0.65.1' 'resampy>=0.4.3'
    ditto dist/relocatable "$clean/engine"; ./sign.sh "$clean/engine"; measure "$clean/engine"
    python check.py $route "$out/$route.json" "${common[@]}" "${engine[@]}" --probe-only --engine "$clean/engine/segue-engine";;
  pywebview)
    mkdir -p build/window; git show 5f1c7fa439abaa0da297774ac894e882a1b6655a:app.py > build/window/app.py
    SPIKE_WINDOW_SRC=$PWD/build/window freeze pywebview; ditto dist/Segue.app "$clean/Segue.app"
    ./sign.sh "$clean/Segue.app"; measure "$clean/Segue.app"; gatekeeper "$clean/Segue.app"
    SPIKE_SCREENSHOT=$out/$route.png python check.py $route "$out/$route.json" "${common[@]}" \
      --baseline /tmp/baseline.json --inner Contents/MacOS/Segue --app "$clean/Segue.app" --bundle-id com.segue.spike.pywebview;;
  tauri)
    ./build_relocatable.sh "$PWD/dist/relocatable" tools
    (cd tauri && npx --yes @tauri-apps/cli@2.13.1 build --bundles app)
    ditto tauri/target/release/bundle/macos/SegueTauri.app "$clean/SegueTauri.app"
    # Copied in afterwards: Tauri's own resource copy follows symlinks.
    ditto dist/relocatable "$clean/SegueTauri.app/Contents/Resources/engine"
    ./sign.sh "$clean/SegueTauri.app"; measure "$clean/SegueTauri.app"; gatekeeper "$clean/SegueTauri.app"
    SPIKE_SCREENSHOT=$out/$route.png python check.py $route "$out/$route.json" "${common[@]}" \
      --baseline /tmp/baseline.json --inner Contents/Resources/engine/segue-engine --app "$clean/SegueTauri.app" --bundle-id com.segue.spike.tauri;;
esac
# Running the app must not change it: one stray .pyc breaks the signature.
for app in "$clean"/*.app "$clean/segue-engine"; do
  [ -e "$app" ] || continue
  codesign --verify --deep --strict "$app" && echo "still validly signed after use" || echo "SIGNATURE BROKEN BY USE"
done 2>&1 | tee "$out/$route.after.txt"
