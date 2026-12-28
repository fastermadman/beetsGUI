#!/usr/bin/env python3
"""
The server as its own process (#194): nothing is left running when the window
goes, however it goes, also in the middle of a conversion; and there is one
server per library.

The "ffmpeg" of the conversion is a script that only sleeps, so it is certain
to be running when the window dies. Throwaway BEETSDIR and support dir.

Run: ~/.local/pipx/venvs/beets/bin/python test_server_process.py
"""
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent.resolve()
TMP = Path(tempfile.mkdtemp(prefix='beetsgui-process-'))
os.environ['BEETSGUI_SUPPORT_DIR'] = str(TMP / 'support')
os.environ.pop('BEETSGUI_PORT', None)
os.environ.pop('BEETSGUI_WINDOW', None)

import app  # noqa: E402

# Stands in for the window: starts the server as app.py does, then waits to be
# quit (SIGTERM), force-quit (SIGKILL) or to crash (SIGUSR1).
WINDOW = '''
import os, signal, sys, time
sys.path.insert(0, sys.argv[1])
import app
url, srv = app.start_backend(int(sys.argv[2]))
def quit(*_):
    srv.stop()
    sys.exit(0)
signal.signal(signal.SIGTERM, quit)
signal.signal(signal.SIGUSR1, lambda *_: os.abort())
print(srv._process.pid, flush=True)
while True:
    time.sleep(1)
'''


def make_library(name: str) -> Path:
    """A BEETSDIR with one track and a conversion that never finishes."""
    from beets.library import Item, Library
    d = TMP / name
    (d / 'music').mkdir(parents=True)
    slow = d / 'slow.sh'
    slow.write_text(f'#!/bin/sh\necho $$ > "{d}/ffmpeg.pid"\nexec sleep 120\n')
    slow.chmod(0o755)
    (d / 'config.yaml').write_text(
        f'directory: {d / "music"}\n'
        f'library: {d / "library.db"}\n'
        'plugins: convert\n'
        'convert:\n'
        f'  dest: {d / "out"}\n'
        '  formats:\n'
        '    slow:\n'
        f'      command: {slow} $source $dest\n'
        '      extension: slow\n')
    track = d / 'music' / 'a.mp3'
    subprocess.run(['ffmpeg', '-loglevel', 'error', '-f', 'lavfi', '-i',
                    'sine=duration=1', str(track)], check=True)
    lib = Library(str(d / 'library.db'), str(d / 'music'))
    lib.add(Item(path=os.fsencode(track), title='A', artist='B', format='MP3'))
    return d


def alive(pid: int) -> bool:
    r = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)],
                       capture_output=True, text=True)
    return bool(r.stdout.strip()) and not r.stdout.strip().startswith('Z')


def wait_for(check, seconds: float, what: str):
    end = time.monotonic() + seconds
    while not check():
        assert time.monotonic() < end, what
        time.sleep(0.1)


def post(url: str, path: str, body: dict):
    req = urllib.request.Request(
        url + path, data=json.dumps(body).encode(),
        headers={'Content-Type': 'application/json'})
    with urllib.request.urlopen(req, timeout=10) as r:
        return json.loads(r.read())


def start_converting(url: str, d: Path) -> int:
    """Start the conversion and return the pid of its "ffmpeg"."""
    pidfile = d / 'ffmpeg.pid'
    pidfile.unlink(missing_ok=True)
    post(url, 'convert/start',
         {'scope': {'query': ''}, 'format': 'slow', 'pretend': False})
    wait_for(lambda: pidfile.exists() and pidfile.read_text().strip(), 30,
             'the conversion never started')
    return int(pidfile.read_text())


def window(d: Path, port: int):
    proc = subprocess.Popen(
        [sys.executable, '-c', WINDOW, str(HERE), str(port)],
        env={**os.environ, 'BEETSDIR': str(d)}, stdout=subprocess.PIPE,
        text=True)
    for line in proc.stdout:            # the server logs to the same pipe
        if line.strip().isdigit():
            return proc, int(line)
    raise AssertionError('the window never started its server')


def test_nothing_left_after_the_window_goes():
    d = make_library('gone')
    for how in (signal.SIGTERM, signal.SIGKILL, signal.SIGUSR1):
        port = app.free_port()
        proc, server_pid = window(d, port)
        try:
            ffmpeg = start_converting(f'http://localhost:{port}/', d)
            proc.send_signal(how)
            proc.wait(timeout=15)
        finally:
            proc.kill()     # a failed run must not leave the window behind
        wait_for(lambda: not alive(server_pid) and not alive(ffmpeg), 10,
                 f'{how.name}: still running: server {alive(server_pid)}, '
                 f'ffmpeg {alive(ffmpeg)}')


def test_server_crash_takes_ffmpeg_along():
    d = make_library('crash')
    os.environ['BEETSDIR'] = str(d)
    url, srv = app.start_backend(app.free_port())
    died = []
    srv.on_died = lambda: died.append(True)
    ffmpeg = start_converting(url, d)
    assert app.running_job_kind(srv) == 'convert'
    os.kill(srv._process.pid, signal.SIGKILL)
    wait_for(lambda: died and not alive(ffmpeg), 10, 'ffmpeg outlived a crash')


def terminal_server(d: Path):
    port = app.free_port()
    env = {**os.environ, 'BEETSDIR': str(d), 'BEETSGUI_PORT': str(port),
           'BEETSGUI_NO_OPEN': '1'}
    proc = subprocess.Popen(
        [sys.executable, str(HERE / 'server.py')], env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    wait_for(lambda: proc.poll() is not None or app.probe(port) != 'free', 30,
             'server.py neither served nor exited')
    return proc, port


def test_one_server_per_library():
    d, other = make_library('one'), make_library('two')
    first, _ = terminal_server(d)
    procs = [first]
    try:
        second, _ = terminal_server(d)
        procs.append(second)
        assert second.wait(timeout=10) == 75, 'a second server was let in'

        os.environ['BEETSDIR'] = str(d)
        try:
            app.start_backend(app.free_port())
            raise AssertionError('a second copy of the app was let in')
        except app.AlreadyOpen:
            pass

        third, port = terminal_server(other)
        procs.append(third)
        assert third.poll() is None and app.probe(port) == 'beetsgui'

        first.kill()                    # a crash leaves no stale lock
        first.wait()
        fourth, port = terminal_server(d)
        procs.append(fourth)
        assert fourth.poll() is None and app.probe(port) == 'beetsgui'
    finally:
        for p in procs:
            p.kill()
            p.wait()


def test_second_copy_of_the_window_on_the_same_port():
    d = make_library('window')
    os.environ['BEETSDIR'] = str(d)
    port = app.free_port()
    _, srv = app.start_backend(port)
    try:
        assert app.probe(port) == 'window'
        try:
            app.start_backend(port)
            raise AssertionError('a second window attached')
        except app.AlreadyOpen:
            pass
    finally:
        srv.stop()
    assert app.probe(port) == 'free'


def main():
    tests = [v for k, v in globals().items() if k.startswith('test_')]
    for t in tests:
        t()
        print(f'ok  {t.__name__}')
    print(f'\nall {len(tests)} passed')


if __name__ == '__main__':
    sys.exit(main())
