#!/bin/sh
# Install "Start openDJ.app": double-click it to run openDJ with these
# controller scripts. Run again to update. openDJ itself is not changed.
set -e
src="$(cd "$(dirname "$0")" && pwd)"
dir="$HOME/Library/Application Support/openDJ-controllers"
apps=/Applications
[ -w "$apps" ] || apps="$HOME/Applications"
# The name must not start with "openDJ": run.sh looks for openDJ*.app.
launcher="$apps/Start openDJ.app"

mkdir -p "$dir" "$apps"
rm -rf "$dir/opendj-fix"
cp -R "$src/run.sh" "$src/opendj-fix" "$dir/"

osacompile -o "$launcher" <<'APPLESCRIPT'
set home to POSIX path of (path to home folder)
set dir to home & "Library/Application Support/openDJ-controllers"
try
	do shell script "OPENDJ_SCRIPTS_OUT=" & quoted form of (dir & "/controllers") & " /bin/sh " & quoted form of (dir & "/run.sh")
on error message
	display dialog message with title "Start openDJ" buttons {"OK"} default button "OK" with icon caution
end try
APPLESCRIPT

echo "Installed: $launcher"
echo "Quit openDJ if it is open, then double-click Start openDJ."
