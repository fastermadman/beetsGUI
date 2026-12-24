#!/bin/bash
# Route 3: no freezing. A standalone CPython (python-build-standalone, the
# builds uv installs) with ordinary packages in it, plus the app's files.
#   build_relocatable.sh OUTDIR TOOLSDIR [extra pip packages...]
set -euo pipefail
cd "$(dirname "$0")"
root=$(cd ../.. && pwd); out=$1; tools=$2; shift 2
rm -rf "$out"; mkdir -p "$out/app"
uv python install --quiet --install-dir "$out/.uv" 3.12
mv "$(find "$out/.uv" -maxdepth 1 -type d -name 'cpython-3.12.*' | head -1)" "$out/python"
rm -rf "$out/.uv" "$out/python/lib/python3.12/EXTERNALLY-MANAGED"
grep -vE '^(pyinstaller|pyinstaller-hooks-contrib|pywebview|imageio-ffmpeg)==' requirements.txt > "$out/req.txt"
# Ask for packages built for an older macOS than this machine's. Left alone, the
# installer picks the newest build and the app quietly stops opening on older Macs.
platform=()
if [ "$(uname)" = Darwin ]; then
  export MACOSX_DEPLOYMENT_TARGET=${SPIKE_MACOS:-12.0}
  platform=(--only-binary :all: --python-platform "$(uname -m | sed s/arm64/aarch64/)-apple-darwin")
fi
uv pip install --quiet ${platform[@]+"${platform[@]}"} --python "$out/python/bin/python3.12" --break-system-packages -r "$out/req.txt" "$@"
rm "$out/req.txt"
# Not needed at run time.
rm -rf "$out"/python/{include,share} "$out"/python/lib/{tcl*,tk*,itcl*,thread*,libtcl*,libtk*,pkgconfig} \
       "$out"/python/lib/python3.12/{test,idlelib,tkinter,ensurepip,turtledemo,lib2to3} \
       "$out"/python/lib/python3.12/config-3.12-* "$out"/python/lib/python3.12/lib-dynload/_tkinter*
find "$out/python" -depth \( -name tests -o -name __pycache__ \) -type d -path '*site-packages*' -exec rm -rf {} +
find "$out/python/bin" -mindepth 1 ! -name 'python3.12' -delete
cp "$root"/*.py "$root/beetsgui.html" sidecar.py "$out/app/"; rm -f "$out"/app/test_*.py
cp -R "$root/assets" locales "$out/app/"; cp -RL "$tools" "$out/app/tools"
# Compiled ahead of time: a signed app must not write into itself later.
"$out/python/bin/python3.12" -m compileall -q --invalidation-mode unchecked-hash "$out/python/lib" "$out/app" || true
cat > "$out/segue-engine" <<'S'
#!/bin/sh
# -I: ignore PYTHON* variables and the user's own site-packages.
here=$(cd "$(/usr/bin/dirname "$0")" && pwd -P)
exec "$here/python/bin/python3.12" -I -X utf8 "$here/app/sidecar.py" "$@"
S
chmod +x "$out/segue-engine"
