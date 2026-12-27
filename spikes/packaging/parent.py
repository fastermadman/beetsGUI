#!/usr/bin/env python3
"""Stand-in for the app window: starts the engine and then dies on request.

    parent.py --watch|--no-watch STATE.json COMMAND...

--watch: hand the engine a pipe as stdin and just exit on SIGTERM.
--no-watch: the control. No pipe; on SIGTERM the parent terminates its child,
which is the promise a force quit or a crash breaks.
"""
import json
import signal
import subprocess
import sys

watch, state, cmd = sys.argv[1] == '--watch', sys.argv[2], sys.argv[3:]
child = subprocess.Popen(cmd, stdin=subprocess.PIPE if watch else subprocess.DEVNULL,
                         stdout=subprocess.PIPE, text=True)


def quit_normally(*_):
    if not watch:
        child.terminate()
    sys.exit(0)


signal.signal(signal.SIGTERM, quit_normally)
line = child.stdout.readline()
with open(state, 'w') as f:
    json.dump({'child': child.pid, 'ready': json.loads(line) if line else None}, f)
while True:
    signal.pause()
