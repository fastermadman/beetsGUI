#!/usr/bin/env python3
"""The same checks on every route (packaging spike, #183).

    python check.py ROUTE OUT.json --engine CMD... [--sandbox PROFILE]
    python check.py ROUTE OUT.json --app Segue.app --inner Contents/MacOS/Segue --bundle-id ID

Runs outside the bundle, with the build Python. The bundle under test runs
with an environment like the one Finder gives an app (no LANG, no shell
PATH; --engine routes get an empty PATH) and, with --sandbox, with
Homebrew and every other Python hidden. Everything happens in a throwaway
BEETSDIR and HOME; a decoy library sits where ~/.config/beets would be, to
catch a bundle that quietly opens the wrong one.
"""
import argparse
import hashlib
import json
import os
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time
import unicodedata
import urllib.error
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).parent.resolve()
MAC = sys.platform == 'darwin'
results = []

# The metadata source is also the "external plugin" check: it sits in a
# pluginpath folder and imports standard library modules the app never uses.
PLUGIN = '''
import mailbox, colorsys, xmlrpc.client, wave
from beets.autotag.hooks import AlbumInfo, TrackInfo
from beets.metadata_plugins import MetadataSourcePlugin

class SpikesourcePlugin(MetadataSourcePlugin):
    def album_for_id(self, album_id): return None
    def track_for_id(self, track_id): return None
    def item_candidates(self, item, artist, title): return []
    def candidates(self, items, artist, album, va_likely):
        return [AlbumInfo(album='Ærø 音楽', album_id='spike', artist='Bjørk Музыка', artist_id='spike',
            data_source='Spikesource', year=1999,
            tracks=[TrackInfo(title=f'Café {i} 曲', track_id=f's{i}', artist='Bjørk Музыка',
                              index=i, length=3.0) for i in range(1, len(items) + 1)])]
'''


def record(name, status, detail=''):
    results.append({'check': name, 'status': status, 'detail': detail})
    print(f'{status:11} {name}  {detail}', flush=True)


def check(name, fn):
    try:
        ok, detail = fn()
        record(name, 'pass' if ok else 'fail', detail)
        return ok
    except Exception as e:
        record(name, 'fail', f'{type(e).__name__}: {e}')
        return False


def same(a, b):
    return unicodedata.normalize('NFC', str(a)) == unicodedata.normalize('NFC', str(b))


class World:
    """Throwaway home, library and audio."""

    def __init__(self, ffmpeg):
        self.tmp = Path(tempfile.mkdtemp(prefix='segue-spike-')).resolve()
        self.home = self.tmp / 'home'
        self.beetsdir = self.tmp / 'Bibliotek Ærø 音楽'
        self.music = self.tmp / 'Musik Ærø 音楽'
        self.src = self.tmp / 'Nyt – Ærø 音楽'
        plugins = self.beetsdir / 'plugins'
        for d in (self.home, plugins, self.music, self.src, self.home / '.config/beets'):
            d.mkdir(parents=True)
        (plugins / 'spikesource.py').write_text(PLUGIN, encoding='utf-8')
        (self.home / '.config/beets/config.yaml').write_text('library: ~/.config/beets/library.db\n')
        (self.beetsdir / 'config.yaml').write_text(
            f'directory: {self.music}\nlibrary: {self.beetsdir / "library.db"}\n'
            f'pluginpath: [{plugins}]\nplugins: [spikesource, convert, duplicates, missing]\n'
            'import:\n    copy: yes\n    write: yes\n    resume: no\n'
            f'convert:\n    dest: {self.tmp / "Konverteret Ærø"}\n    format: alac\n    never_convert_lossy_files: yes\n'
            "    formats:\n        alac: {command: ffmpeg -i $source -c:a alac -map_metadata 0 $dest, extension: m4a}\n"
            # A conversion that takes a minute, to be interrupted.
            "        slow: {command: ffmpeg -re -stream_loop 20 -i $source -c:a alac $dest, extension: mov}\n",
            encoding='utf-8')
        for n in (1, 2):
            subprocess.run([ffmpeg, '-loglevel', 'error', '-y', '-f', 'lavfi', '-i',
                            f'sine=frequency={330 * n}:duration=3', '-metadata', 'artist=x',
                            '-metadata', 'album=y', '-metadata', f'title=Søndag {n}', '-metadata',
                            f'track={n}', str(self.src / f'0{n} Søndag {n}.flac')], check=True)
        self.media = self.src / '01 Søndag 1.flac'

    def env(self, path=''):
        return {'HOME': str(self.home), 'BEETSDIR': str(self.beetsdir), 'PATH': path,
                'TMPDIR': str(self.tmp), 'SPIKE_MEDIA': str(self.media)}


def call(base, path, body=None, headers=None, timeout=30):
    req = urllib.request.Request(base + path, headers=headers or {},
                                 data=None if body is None else json.dumps(body).encode(),
                                 method='GET' if body is None else 'POST')
    if body is not None:
        req.add_header('Content-Type', 'application/json')
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, dict(r.headers), r.read()
    except urllib.error.HTTPError as e:
        return e.code, dict(e.headers), e.read()


def jcall(base, path, body=None):
    status, _, raw = call(base, path, body)
    return status, json.loads(raw)


def sse(base, path):
    with urllib.request.urlopen(base + path, timeout=90) as stream:
        for raw in stream:
            line = raw.decode().rstrip('\n')
            if line.startswith('data: '):
                yield json.loads(line[6:])


def tagged(tag):
    """pids of every process of one run (a one-file bundle is two)."""
    out = subprocess.run(['ps', '-axww', '-o', 'pid=,command='], capture_output=True, text=True).stdout
    return [int(l.split(None, 1)[0]) for l in out.splitlines()
            if tag in l and 'parent.py' not in l and 'check.py' not in l]


def gone_within(tag, seconds=10):
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        if not tagged(tag):
            return True, f'gone after {time.monotonic() - start:.1f} s'
        time.sleep(0.1)
    left = tagged(tag)
    return False, f'{len(left)} process(es) left after {seconds} s'


def kill_leftovers(tag):
    for pid in tagged(tag):
        try:
            os.kill(pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def converting(world):
    out = subprocess.run(['ps', '-axww', '-o', 'pid=,command='], capture_output=True).stdout.decode(errors='replace')
    return [int(l.split(None, 1)[0]) for l in out.splitlines() if 'ffmpeg' in l and world.tmp.name in l and '-re' in l]


def die_while_converting(base, world, die):
    """The helper programs count too: ffmpeg must not outlive the app."""
    status, body = jcall(base, '/convert/start', {'scope': {'query': ''}, 'format': 'slow', 'pretend': False})
    if status != 200:
        return False, str(body)
    start = time.monotonic()
    while not converting(world) and time.monotonic() - start < 10:
        time.sleep(0.05)
    running = len(converting(world))
    die()
    start = time.monotonic()
    while converting(world) and time.monotonic() - start < 10:
        time.sleep(0.1)
    left = converting(world)
    for pid in left:
        os.kill(pid, signal.SIGKILL)
    return running > 0 and not left, f'{running} ffmpeg running, {len(left)} left after {time.monotonic() - start:.1f} s'


# ── Checks that only need a base URL ─────────────────────────────────────────

def behaviour(base, world):
    def right_library():
        s = jcall(base, '/status')[1]
        ok = same(s['library_db'], world.beetsdir / 'library.db') and same(s['directory'], world.music)
        return ok, s['library_db']
    check('opens the configured library', right_library)

    state = {}

    def import_asks():
        status, body = jcall(base, '/import/start', {'path': str(world.src), 'mode': 'timid'})
        if status != 200:
            return False, str(body)
        state['job'] = body['id']
        state['events'] = sse(base, f'/jobs/{body["id"]}/events')
        for event in state['events']:
            if event['type'] == 'decision':
                state['decision'] = event
                return bool(event.get('candidates')), f'decision with {len(event.get("candidates") or [])} candidate(s)'
            if event['type'] in ('done', 'error'):
                return False, str(event)
        return False, 'stream ended'
    if not check('import starts and live events arrive', import_asks):
        # Without a match to choose there is nothing to test below, and the
        # import would sit there holding the job slot.
        if 'job' in state:
            jcall(base, f'/jobs/{state["job"]}/abort', {})
        return
    def no_overlap():
        a = jcall(base, '/import/start', {'path': str(world.src)})[0]
        b = jcall(base, '/library/modify', {'field': 'genre', 'value': 'x', 'scope': {'query': ''}})[0]
        c = jcall(base, '/convert/start', {'scope': {'query': ''}, 'pretend': False})[0]
        return (a, b, c) == (409, 409, 409), f'second import {a}, edit {b}, convert {c}'
    check('a second change is refused while one runs', no_overlap)

    def reads_work():
        t = time.monotonic()
        a, b = jcall(base, '/library')[0], jcall(base, '/jobs/current')
        return a == 200 and state['job'] in json.dumps(b[1]), f'/library {a} in {(time.monotonic() - t) * 1000:.0f} ms'
    check('reads and /jobs/current work while one runs', reads_work)

    def finishes():
        status, body = jcall(base, f'/import/{state["job"]}/decide',
                             {'decision_id': state['decision']['decision_id'], 'choice': 'apply', 'candidate': 0})
        if status != 200:
            return False, str(body)
        last = None
        for last in state['events']:
            if last['type'] == 'decision':
                return False, 'asked again'
        con = sqlite3.connect(world.beetsdir / 'library.db')
        rows = con.execute('SELECT id, title, artist, path FROM items ORDER BY track').fetchall()
        con.close()
        state['rows'] = rows
        return len(rows) == 2 and rows[0][1] == 'Café 1 曲', f'{len(rows)} tracks, first "{rows[0][1] if rows else ""}"'
    check('import finishes with the chosen match', finishes)

    def files():
        return sorted(p for p in world.music.rglob('*.flac'))

    def tags_written():
        from mediafile import MediaFile
        f = files()
        m = MediaFile(f[0])
        return (m.title, m.artist) == ('Café 1 曲', 'Bjørk Музыка'), f'{f[0].relative_to(world.music)}'
    check('tags in the file, non-Latin names on disk', tags_written)

    def edit():
        s1, b1 = jcall(base, '/library/modify', {'field': 'comments', 'value': 'Ærø 音楽', 'scope': {'query': ''}})
        s2, b2 = jcall(base, '/library/write', {'pretend': False, 'scope': {'query': ''}})
        from mediafile import MediaFile
        got = MediaFile(files()[0]).comments
        return got == 'Ærø 音楽', f'{s1} {s2} "{got}"'
    check('edit a tag through the app', edit)

    def ranges():
        item, f = state['rows'][0][0], files()[0]
        data = f.read_bytes()
        s, h, body = call(base, f'/stream/{item}', headers={'Range': 'bytes=1000-1999'})
        s2, _, tail = call(base, f'/stream/{item}', headers={'Range': 'bytes=-500'})
        s3, _, _ = call(base, f'/stream/{item}', headers={'Range': f'bytes={len(data) + 5}-'})
        ok = (s, body, s2, tail, s3) == (206, data[1000:2000], 206, data[-500:], 416)
        return ok, f'{s} {h.get("Content-Range")}, suffix {s2}, past the end {s3}'
    check('audio ranges (206)', ranges)

    def convert():
        s, body = jcall(base, '/convert/start', {'scope': {'query': ''}, 'format': 'alac', 'pretend': False})
        if s != 200:
            return False, str(body)
        events = list(sse(base, f'/jobs/{body["id"]}/events'))
        made = sorted((world.tmp / 'Konverteret Ærø').rglob('*.m4a'))
        return len(made) == 2 and made[0].stat().st_size > 1000, f'{len(made)} ALAC file(s); {events[-1]}'
    check('convert with the bundled ffmpeg', convert)

    def page():
        s, h, body = call(base, '/')
        return s == 200 and len(body) > 100_000, f'{s}, {len(body)} bytes'
    check('serves the interface', page)


# ── Headless engine ───────────────────────────────────────────────────────────

class Engine:
    def __init__(self, cmd, world, watch=True, extra=None):
        self.tag = 'spike-' + uuid.uuid4().hex[:12]
        self.world = world
        self.env = {**world.env(), **(extra or {})}
        self.cmd = [*cmd, *(['--watch-parent'] if watch else []), '--tag', self.tag]
        self.t0 = time.monotonic()
        self.proc = None

    def start(self):
        self.proc = subprocess.Popen(self.cmd, env=self.env, cwd='/', stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=open(self.world.tmp / 'stderr.txt', 'ab'))
        line = self.proc.stdout.readline().decode()
        if not line:
            err = (self.world.tmp / 'stderr.txt').read_text(errors='replace')[-600:]
            raise RuntimeError(f'engine died: {err}')
        self.hello = json.loads(line)
        if 'port' in self.hello:
            self.base = f'http://127.0.0.1:{self.hello["port"]}'
        return self

    def until_status(self):
        while True:
            try:
                call(self.base, '/status', timeout=15)
                return time.monotonic() - self.t0
            except OSError:
                time.sleep(0.02)

    def close(self):
        self.proc.stdin.close()
        try:
            self.proc.wait(10)
        except subprocess.TimeoutExpired:
            pass
        kill_leftovers(self.tag)


def drop_disk_cache():
    if MAC:
        return subprocess.run(['sudo', '-n', 'purge'], capture_output=True).returncode == 0
    return False


def probe_checks(cmd, world, baseline):
    """Ask the bundle to try things from the inside."""
    probe_file = world.tmp / 'probe.json'
    r = subprocess.run([*cmd, 'probe', str(probe_file)], env=world.env(), cwd='/', capture_output=True, text=True)
    if not probe_file.exists():
        record('probe', 'fail', r.stderr[-600:])
    else:
        probe = json.loads(probe_file.read_text(encoding='utf-8'))
        results.append({'check': 'probe', 'status': 'measured', 'detail': probe})
        base = json.loads(Path(baseline).read_text(encoding='utf-8')) if baseline else None

        def plugins():
            loads = {k for k, v in probe['plugin_import'].items() if v['ok']}
            want = {k for k, v in (base or probe)['plugin_import'].items() if v['ok']}
            missing = {k: probe['plugin_import'][k]['value'] for k in sorted(want - loads)}
            for k in set((base or probe)['plugins_loaded']['value']) - set(probe['plugins_loaded']['value'] or []):
                missing.setdefault(k, 'imports, but beets did not load it')
            return not missing, f'{len(want) - len(missing)} of {len(want)} load' + (f'; lost: {missing}' if missing else '')
        check('preset plugins load', plugins)
        check('plugin from a user folder loads', lambda: (
            'spikesource' in (probe['plugins_loaded']['value'] or []), 'imports mailbox, colorsys, xmlrpc, wave'))
        for key in ('ffmpeg', 'fpcalc', 'mediafile', 'fingerprint', 'catalogue', 'https_requests', 'https_stdlib'):
            label = {'catalogue': 'reads the text catalogue', 'fingerprint': 'acoustic fingerprint of a file',
                     'mediafile': 'mediafile reads a tag', 'https_requests': 'HTTPS (requests)',
                     'https_stdlib': 'HTTPS (standard library)'}.get(key, f'{key} runs, empty PATH')
            check(label, lambda: (probe[key]['ok'], str(probe[key]['value'])[:120]))
        if MAC:
            want = os.environ.get('SPIKE_EXPECT_LANGUAGE')
            langs = probe['languages']['value'] or []
            check('system language', lambda: (bool(langs) and (not want or langs[0] == want), str(langs)))
        else:
            record('system language', 'not tested', 'macOS only')


def engine_checks(cmd, world, baseline, probe_only=False):
    cold = drop_disk_cache()

    def start(label, limit):
        def run():
            e = Engine([*cmd, 'serve'], world).start()
            seconds = e.until_status()
            e.close()
            results.append({'check': f'{label} (seconds)', 'status': 'measured', 'detail': round(seconds, 2)})
            return seconds <= limit, f'{seconds:.2f} s (limit {limit} s)' + (', disk cache emptied' if cold and 'first' in label else '')
        return run
    if not check('first start', start('first start', 10)):
        if results[-1]['detail'].startswith('RuntimeError'):
            return      # nothing below can work
    check('second start', start('second start', 3))

    probe_checks(cmd, world, baseline)
    if probe_only:
        return
    engine = Engine([*cmd, 'serve'], world).start()
    try:
        behaviour(engine.base, world)

        def second_instance():
            other = Engine([*cmd, 'serve'], world)
            try:
                other.start()
                return other.hello['code'] == 'sidecar.already_running', other.hello['code']
            finally:
                other.close()
        check('a second engine on the same library is refused', second_instance)
    finally:
        engine.close()

    def crash_mid_conversion():
        e = Engine([*cmd, 'serve'], world).start()
        e.until_status()
        try:
            # Closing the pipe is all the kernel does when the window crashes.
            return die_while_converting(e.base, world, e.proc.stdin.close)
        finally:
            kill_leftovers(e.tag)
    check('window dies during a conversion: ffmpeg stops too', crash_mid_conversion)

    def unpatched():
        e = Engine([*cmd, 'serve'], world, extra={'SPIKE_UNPATCHED': '1'}).start()
        try:
            opened = jcall(e.base, '/status')[1]['library_db']
            return same(opened, world.beetsdir / 'library.db'), f'opened {opened.replace(str(world.home), "~")}'
        finally:
            e.close()
    check('control: server.py as it is today finds the library', unpatched)

    # FastAPI
    api = Engine([*cmd, 'fastapi'], world)
    try:
        api.start()
        for _ in range(200):
            try:
                health = call(api.base, '/health')[0]
                break
            except OSError:
                time.sleep(0.05)
        data = world.media.read_bytes()

        def fast_ranges():
            s, h, body = call(api.base, '/stream/1', headers={'Range': 'bytes=1000-1999'})
            return (health, s, body) == (200, 206, data[1000:2000]), f'/health {health}, {s} {h.get("content-range")}'

        def fast_events():
            times = [(e, time.monotonic()) for e in sse(api.base, '/events')]
            spread = times[-1][1] - times[0][1]
            return len(times) == 3 and spread > 0.5, f'3 events over {spread:.1f} s'
        check('FastAPI: /health and ranges', fast_ranges)
        check('FastAPI: live events are not buffered', fast_events)
    except Exception as e:
        record('FastAPI', 'fail', str(e)[-300:])
    finally:
        if api.proc:
            api.close()

    life_checks(cmd, world)


def life_checks(cmd, world):
    """Seven ways to end, side by side: most of the time is waiting to see
    whether something is left. Each gets its own library folder, because one
    library only allows one engine."""
    def ending(watch, sig):
        own = world.tmp / uuid.uuid4().hex
        own.mkdir()
        shutil.copy(world.beetsdir / 'config.yaml', own)
        e = Engine([*cmd, 'serve'], world, watch=watch, extra={'BEETSDIR': str(own)})
        if sig is None:         # the window stays, only its engine is killed
            e.start()
            running = len(tagged(e.tag))
            e.proc.kill()
        else:
            state = own / 'state.json'
            parent = subprocess.Popen([sys.executable, str(HERE / 'parent.py'),
                                       '--watch' if watch else '--no-watch', str(state), *e.cmd],
                                      env=e.env, cwd='/', stderr=subprocess.DEVNULL)
            for _ in range(1200):
                if state.exists() and state.stat().st_size:
                    break
                time.sleep(0.05)
            running = len(tagged(e.tag))
            parent.send_signal(sig)
            parent.wait()
        ok, detail = gone_within(e.tag)
        kill_leftovers(e.tag)
        return ok and running > 0, f'{running} process(es) running, {detail}'

    cases = {}
    for how, sig in (('normal close', signal.SIGTERM), ('force quit', signal.SIGKILL), ('crash', signal.SIGABRT)):
        cases[f'{how} leaves nothing behind'] = (True, sig)
        cases[f'control, no watchdog: {how}'] = (False, sig)
    cases['window kills the engine it started, and stays open'] = (True, None)
    with ThreadPoolExecutor(3) as pool:
        futures = {name: pool.submit(ending, *case) for name, case in cases.items()}
        for name, future in futures.items():
            check(name, future.result)


# ── A real .app, opened the way Finder opens it ──────────────────────────────

def app_checks(app, world, bundle_id, engine, baseline):
    marker = str(app)
    ready = world.tmp / 'ready.json'
    launch_env = {k: v for k, v in world.env().items() if k != 'PATH'}
    launch_env['SPIKE_READY_FILE'] = str(ready)

    def launch():
        ready.unlink(missing_ok=True)
        argv = ['open', '-n', str(app)]
        for k, v in launch_env.items():
            argv += ['--env', f'{k}={v}']
        t = time.monotonic()
        subprocess.run(argv, check=True, capture_output=True)
        while time.monotonic() - t < 60:
            if ready.exists() and ready.stat().st_size:
                hello = json.loads(ready.read_text())
                base = f'http://127.0.0.1:{hello["port"]}'
                call(base, '/status')
                return base, time.monotonic() - t
            time.sleep(0.05)
        raise RuntimeError('the app never became ready')

    cold = drop_disk_cache()
    out = {}

    def start(label, limit):
        def run():
            out['base'], seconds = launch()
            results.append({'check': f'{label} (seconds)', 'status': 'measured', 'detail': round(seconds, 2)})
            return seconds <= limit, f'{seconds:.2f} s (limit {limit} s)' + (', disk cache emptied' if cold and 'first' in label else '')
        return run
    if not check('first start', start('first start', 10)) and 'base' not in out:
        kill_leftovers(marker)
        return

    def window_loaded():
        # The window list proves a window; the screenshot shows what is in it.
        time.sleep(4)
        shot = os.environ.get('SPIKE_SCREENSHOT')
        if shot:
            subprocess.run(['screencapture', '-x', shot], timeout=20)
        script = ('tell application "System Events" to get name of windows of '
                  f'(first process whose bundle identifier is "{bundle_id}")')
        r = subprocess.run(['osascript', '-e', script], capture_output=True, text=True, timeout=30)
        return r.returncode == 0 and bool(r.stdout.strip()), (r.stdout or r.stderr).strip()[:200]
    check('a window opens', window_loaded)
    probe_checks([str(engine)], world, baseline)
    behaviour(out['base'], world)

    def quit_app():
        subprocess.run(['osascript', '-e', f'tell application id "{bundle_id}" to quit'],
                       capture_output=True, timeout=30)

    def main_pid():
        r = subprocess.run(['ps', '-axww', '-o', 'pid=,command='], capture_output=True, text=True).stdout
        pids = [int(l.split(None, 1)[0]) for l in r.splitlines() if f'{marker}/Contents/MacOS/' in l]
        return pids[0]

    def closing(how):
        def run():
            running = len(tagged(marker))
            if how == 'normal close':
                quit_app()
            else:
                os.kill(main_pid(), signal.SIGKILL if how == 'force quit' else signal.SIGABRT)
            ok, detail = gone_within(marker)
            return ok and running > 0, f'{running} process(es) running, {detail}'
        return run
    check('normal close leaves nothing behind', closing('normal close'))
    kill_leftovers(marker)
    check('second start', start('second start', 3))
    check('force quit leaves nothing behind', closing('force quit'))
    kill_leftovers(marker)
    launch()
    check('crash leaves nothing behind', closing('crash'))
    kill_leftovers(marker)
    base, _ = launch()
    check('window dies during a conversion: ffmpeg stops too', lambda: die_while_converting(
        base, world, lambda: os.kill(main_pid(), signal.SIGKILL)))
    kill_leftovers(marker)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('route')
    ap.add_argument('out')
    ap.add_argument('--engine', nargs='+')
    ap.add_argument('--app', type=Path)
    ap.add_argument('--bundle-id')
    ap.add_argument('--inner', help='the engine inside the .app, which answers `probe`')
    ap.add_argument('--sandbox')
    ap.add_argument('--baseline', help="probe.json from the source environment")
    ap.add_argument('--probe-only', action='store_true', help='stop after what runs inside the bundle')
    ap.add_argument('--ffmpeg', default='ffmpeg')
    args = ap.parse_args()
    world = World(args.ffmpeg)
    decoy = world.home / '.config/beets'
    before = hashlib.sha256((decoy / 'config.yaml').read_bytes()).hexdigest()
    try:
        if args.app:
            app_checks(args.app.resolve(), world, args.bundle_id, args.app.resolve() / args.inner, args.baseline)
        else:
            cmd = args.engine
            if args.sandbox:
                cmd = ['/usr/bin/sandbox-exec', '-f', args.sandbox, *cmd]
            engine_checks(cmd, world, args.baseline, args.probe_only)
        # The unpatched control may create the decoy database; nothing may edit its config.
        check('the decoy home library was left alone', lambda: (
            hashlib.sha256((decoy / 'config.yaml').read_bytes()).hexdigest() == before, ''))
    finally:
        Path(args.out).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out).write_text(json.dumps({'route': args.route, 'results': results}, indent=1, ensure_ascii=False))
        err = world.tmp / 'stderr.txt'
        if err.exists():
            shutil.copy(err, str(args.out) + '.stderr.txt')
        shutil.rmtree(world.tmp, ignore_errors=True)
    failed = [r for r in results if r['status'] == 'fail' and not r['check'].startswith('control')]
    print(f'\n{args.route}: {sum(r["status"] == "pass" for r in results)} passed, {len(failed)} failed')


if __name__ == '__main__':
    main()
