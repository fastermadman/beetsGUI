#!/bin/bash
# Ad-hoc signature with the hardened runtime, inside out, then verify.
# Notarisation requires the hardened runtime, so everything is tested under it.
#   sign.sh PATH [entitlements|none]
set -euo pipefail
target=$1; ent=${2:-$(cd "$(dirname "$0")" && pwd)/entitlements.plist}
args=(--force --sign - --options runtime --timestamp=none)
[ "$ent" = none ] || args+=(--entitlements "$ent")
if [ -d "$target" ]; then
  find "$target" -type f -print0 | xargs -0 file --no-pad | grep 'Mach-O' | grep -v 'for architecture' \
    | sed 's/: *Mach-O.*//' | sort -r > /tmp/macho.txt
  echo "$(wc -l < /tmp/macho.txt) Mach-O files"
  tr '\n' '\0' < /tmp/macho.txt | xargs -0 -n 50 codesign "${args[@]}" 2>/dev/null
  find "$target" -type d -name '*.framework' -print0 | while IFS= read -r -d '' f; do codesign "${args[@]}" "$f"; done
fi
case "$target" in *.app|*[!/]) [ -d "$target" ] && [[ "$target" != *.app ]] || codesign "${args[@]}" "$target";; esac
if [[ -f "$target" || "$target" == *.app ]]; then codesign --verify --deep --strict --verbose=1 "$target"; fi
