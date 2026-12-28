#!/bin/bash
# Can the checks fail at all? Each line says what this machine enforces, so a
# pass elsewhere is not mistaken for proof.
cd "$(dirname "$0")"; here=$PWD; mkdir -p results /tmp/controls; cd /tmp/controls
{
sw_vers; uname -m; sysctl -n machdep.cpu.brand_string hw.ncpu; csrutil status; spctl --status 2>&1
echo "-- clean room: these must be refused"
for f in /opt/homebrew/bin/brew /usr/local/bin/python3 "$(command -v python3)" "$here/check.py"; do
  [ -e "$f" ] || { echo "absent  $f"; continue; }
  /usr/bin/sandbox-exec -f "$here/clean-room.sb" /bin/cat "$f" > /dev/null 2>&1 && echo "READABLE $f" || echo "refused  $f"
done
echo "-- library validation: hardened runtime, ad-hoc, loading an ad-hoc library"
echo 'int answer(void){return 42;}' > lib.c
printf '#include <dlfcn.h>\n#include <stdio.h>\nint main(void){void*h=dlopen("/tmp/controls/lib.dylib",RTLD_NOW);puts(h?"loaded":dlerror());return !h;}\n' > main.c
clang -dynamiclib lib.c -o lib.dylib; clang main.c -o main
codesign --force --sign - --options runtime lib.dylib main
codesign -dv main 2>&1 | grep flags
echo "without the entitlement: $(./main | cut -c1-300)"
codesign --force --sign - --options runtime --entitlements "$here/entitlements.plist" main
echo "with the entitlement:    $(./main | cut -c1-300)"
} 2>&1 | tee "$here/results/controls.txt"
