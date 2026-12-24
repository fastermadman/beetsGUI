#!/usr/bin/env python3
"""Segue's engine as one self-contained program (packaging spike, #183).

    sidecar serve [--watch-parent]   the current Flask server, unchanged
    sidecar fastapi [--watch-parent] a minimal FastAPI app: ranges and events
    sidecar probe OUT.json           what works from inside this bundle

Every route in the spike runs this same file, so a difference in results is
a difference between routes. server.py is imported as it is; the things it
cannot do from inside a bundle are replaced here, one function each, and are
the "named conditions" in docs/packaging-spike.md.

Talks to its parent in JSON lines on stdout: a message code plus values,
never a finished sentence. The English lives in locales/en.json.
"""
import argparse
import json
import locale
import os
import signal
import socket
import sys
import threading
import time
from pathlib import Path

STARTED = time.monotonic()
HERE = Path(__file__).parent.resolve()   # the unpacked bundle when frozen


def say(code, **values):
    print(json.dumps({'code': code, **values}), flush=True)
    ready_file = os.environ.get('SPIKE_READY_FILE')
    if ready_file and code == 'sidecar.ready':
        # An .app opened by Finder has no stdout anyone reads.
        Path(ready_file).write_text(json.dumps({'code': code, **values}))


def find_dir(*names):
    """First existing folder with one of `names`, next to this file. Source
    checkouts keep app code two levels up; bundles keep everything flat."""
    for base in (HERE, HERE.parent.parent):
        for name in names:
            if (base / name).is_dir():
                return base / name
    raise FileNotFoundError(names)


# ── Life and death ────────────────────────────────────────────────────────────

def stop_everything(code):
    """Abort the running job at beets' next checkpoint, take helper programs
    (ffmpeg) along, and go. Exiting must not depend on anything answering."""
    jobs = sys.modules.get('jobs')
    try:
        if jobs:
            for queued in jobs.queued():
                jobs.dequeue(queued.id)
            job = jobs.current()
            if job:
                job.abort()
                job.done.wait(timeout=5)
        say(code)
    except Exception:
        pass    # stdout may be a pipe nobody reads any more
    try:
        os.killpg(0, signal.SIGTERM)    # ffmpeg, and this process with it
    finally:
        os._exit(0)


def watch_parent():
    """Exit when the parent is gone, however it went.

    The parent holds the other end of our stdin and never writes to it. The
    kernel closes that end on a clean quit, a force quit and a crash alike,
    so there is one way to stop and it is always the tested one.
    """
    os.setpgid(0, 0)     # so killpg above reaches our helpers and only them
    # Move the pipe away from stdin. Some plugins (discogs, bpsync) ask for a
    # code on stdin while loading; with the pipe there they would wait for an
    # answer nobody can give, and take the start of the app with them. On
    # /dev/null they fail at once and beets carries on without them.
    pipe = os.dup(0)
    null = os.open(os.devnull, os.O_RDONLY)
    os.dup2(null, 0)
    os.close(null)

    def wait():
        while os.read(pipe, 4096):
            pass
        stop_everything('sidecar.parent_gone')

    threading.Thread(target=wait, name='parent-watch', daemon=True).start()


def lock_library(beetsdir):
    """One engine per library. jobs.py's single-flight rule only holds inside
    one process; the kernel drops this lock however the holder dies."""
    import fcntl
    handle = open(Path(beetsdir) / '.segue-engine.lock', 'w')
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        say('sidecar.already_running', library=str(beetsdir))
        sys.exit(75)
    return handle


# ── What server.py expects from a developer's machine ─────────────────────────

def use_bundled_tools():
    tools = find_dir('tools')
    os.environ['PATH'] = os.pathsep.join(
        p for p in (str(tools), os.environ.get('PATH', '')) if p)
    os.environ['FPCALC'] = str(tools / 'fpcalc')
    # A bundled Python looks for certificates where its builder kept them.
    # `requests` brings its own list; the standard library needs to be told.
    import certifi
    os.environ.setdefault('SSL_CERT_FILE', certifi.where())
    return tools


def answer_config_in_process(server):
    """server.py runs `beet config --path` and reads the answer. There is no
    `beet` in a bundle, and when that call fails server.py falls back to
    ~/.config/beets. Ask the beets we already have loaded instead."""
    import functools
    from beets import config

    @functools.lru_cache(maxsize=1)
    def config_path():
        return config.user_config_path()

    @functools.lru_cache(maxsize=2)
    def config_key(key):
        return config[key].as_filename()

    server._resolve_config_path = config_path
    server._resolve_config_key = config_key


def import_server(port):
    os.environ['BEETSGUI_PORT'] = str(port)   # read at import time
    os.environ['BEETSGUI_NO_OPEN'] = '1'
    if not getattr(sys, 'frozen', False):
        # Next to this file in a bundle, two levels up in a checkout.
        sys.path.insert(0, str(HERE if (HERE / 'server.py').exists() else HERE.parent.parent))
    import server
    if os.environ.get('SPIKE_UNPATCHED') != '1':
        answer_config_in_process(server)
    return server


def listen():
    """Bind first and tell the parent the port afterwards: choosing a free
    port and binding it later leaves a gap another program can take."""
    sock = socket.socket()
    sock.bind(('127.0.0.1', int(os.environ.get('SPIKE_PORT', 0))))
    sock.listen(128)
    return sock, sock.getsockname()[1]


def cmd_serve(args):
    from beets import config
    lock = lock_library(config.config_dir())
    use_bundled_tools()
    sock, port = listen()
    server = import_server(port)
    from werkzeug.serving import ThreadedWSGIServer
    httpd = ThreadedWSGIServer('127.0.0.1', port, server.app, fd=sock.fileno())
    say('sidecar.ready', port=port, pid=os.getpid(),
        seconds=round(time.monotonic() - STARTED, 2))
    httpd.serve_forever()
    del lock


def cmd_fastapi(args):
    import uvicorn
    from fastapi import FastAPI
    from fastapi.responses import FileResponse, StreamingResponse
    api = FastAPI()

    @api.get('/health')
    def health():
        return {'ok': True}

    @api.get('/stream/{item_id}')
    def stream(item_id: int):
        return FileResponse(os.environ['SPIKE_MEDIA'], media_type='audio/flac')

    @api.get('/events')
    def events():
        def generate():
            for n in range(3):
                yield f'data: {json.dumps({"n": n})}\n\n'
                time.sleep(0.4)
        return StreamingResponse(generate(), media_type='text/event-stream')

    sock, port = listen()
    say('sidecar.ready', port=port, pid=os.getpid(),
        seconds=round(time.monotonic() - STARTED, 2))
    uvicorn.Server(uvicorn.Config(api, log_level='warning')).run(sockets=[sock])


# ── Probe ─────────────────────────────────────────────────────────────────────

def system_languages():
    """The user's language list from macOS itself. LANG is not set for an app
    opened from Finder, so the environment cannot answer this."""
    if sys.platform != 'darwin':
        return None
    import ctypes
    cf = ctypes.CDLL('/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation')
    for name, res, argt in (
            ('CFLocaleCopyPreferredLanguages', ctypes.c_void_p, []),
            ('CFArrayGetCount', ctypes.c_long, [ctypes.c_void_p]),
            ('CFArrayGetValueAtIndex', ctypes.c_void_p, [ctypes.c_void_p, ctypes.c_long]),
            ('CFStringGetCString', ctypes.c_bool,
             [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long, ctypes.c_uint32])):
        getattr(cf, name).restype, getattr(cf, name).argtypes = res, argt
    langs = cf.CFLocaleCopyPreferredLanguages()
    out = []
    for i in range(cf.CFArrayGetCount(langs)):
        buf = ctypes.create_string_buffer(64)
        if cf.CFStringGetCString(cf.CFArrayGetValueAtIndex(langs, i), buf, 64, 0x08000100):
            out.append(buf.value.decode())
    return out


def attempt(fn):
    try:
        return {'ok': True, 'value': fn()}
    except BaseException as e:      # a plugin may call sys.exit()
        return {'ok': False, 'value': f'{type(e).__name__}: {e}'}


def cmd_probe(args):
    import importlib
    import subprocess
    tools = use_bundled_tools()
    media = os.environ.get('SPIKE_MEDIA')
    import_server(1)
    out = {
        'python': sys.version.split()[0],
        'frozen': bool(getattr(sys, 'frozen', False)),
        'default_text_encoding': locale.getpreferredencoding(False),
        'utf8_mode': sys.flags.utf8_mode,
        'filesystem_encoding': sys.getfilesystemencoding(),
        'languages': attempt(system_languages),
        'catalogue': attempt(lambda: json.loads(
            (find_dir('locales') / 'en.json').read_text(encoding='utf-8'))['spike.non_latin']),
    }

    from configwriter import PLUGIN_PRESETS
    out['plugin_import'] = {
        name: attempt(lambda: importlib.import_module(f'beetsplug.{name}') and True)
        for name in PLUGIN_PRESETS}

    def load_like_the_app():
        from beets import config, plugins
        config['plugins'].set(list(PLUGIN_PRESETS) + config['plugins'].as_str_seq())
        plugins.load_plugins()
        return sorted(p.name for p in plugins.find_plugins())
    out['plugins_loaded'] = attempt(load_like_the_app)

    def run(tool, *argv):
        r = subprocess.run([tool, *argv], capture_output=True, text=True, timeout=60)
        return (r.stdout or r.stderr).splitlines()[0]
    out['tools_dir'] = str(tools)
    out['ffmpeg'] = attempt(lambda: run('ffmpeg', '-version'))
    out['fpcalc'] = attempt(lambda: run('fpcalc', '-version'))

    if media:
        def read_tag():
            from mediafile import MediaFile
            return MediaFile(media).title

        def acoustic_fingerprint():
            import acoustid
            seconds, value = acoustid.fingerprint_file(media)
            return [round(seconds), len(value)]
        out['mediafile'] = attempt(read_tag)
        out['fingerprint'] = attempt(acoustic_fingerprint)

    def https_with_requests():
        import requests
        return requests.get('https://pypi.org/simple/beets/', timeout=20).status_code

    def https_with_stdlib():
        import urllib.request
        return urllib.request.urlopen('https://pypi.org/simple/beets/', timeout=20).status
    out['https_requests'] = attempt(https_with_requests)
    out['https_stdlib'] = attempt(https_with_stdlib)
    Path(args.out).write_text(json.dumps(out, indent=1, ensure_ascii=False), encoding='utf-8')


def main():
    ap = argparse.ArgumentParser(prog='sidecar')
    sub = ap.add_subparsers(dest='cmd', required=True)
    for name, fn in (('serve', cmd_serve), ('fastapi', cmd_fastapi)):
        p = sub.add_parser(name)
        p.add_argument('--watch-parent', action='store_true')
        p.add_argument('--tag', help='ignored; lets the checker find every process of one run')
        p.set_defaults(fn=fn)
    p = sub.add_parser('probe')
    p.add_argument('out')
    p.set_defaults(fn=cmd_probe, watch_parent=False)
    args = ap.parse_args()
    if args.watch_parent:
        watch_parent()
    args.fn(args)


if __name__ == '__main__':
    main()
