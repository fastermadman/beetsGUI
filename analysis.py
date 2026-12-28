"""
Waveforms (#239), key and tempo (#137) for the library's tracks, made in the
background.

One thread walks beets' items, one file at a time, and has `engine/peaks` and
`engine/keytempo` read each at low priority. The results live in `analysis.db`, keyed on the
sound signature (audiosig.py), so rewritten tags or a moved file don't cost
a second read of the music. Everything in it can be made again.

Key and tempo are kept with the confidence the analyser gave them, beside the
analyser's name. They are never written to beets or to tags, so a tag stays
what it was; which answer wins is the track facts' business (#186).

Nothing here writes to a music file or to beets' library, and it isn't a job
in jobs.py: it must not occupy the one slot an import needs. It waits while a
job runs instead.

Stopping is `pause()`; it is remembered over a restart. What is done stays
done, so starting again continues where it left off.
"""
import json
import os
import sqlite3
import subprocess
import tempfile
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote

from flask import Blueprint, Response, jsonify, request

import appdata
import audiosig
import jobs

FILENAME = 'analysis.db'
FORMAT = 1                  # contracts/waveform.md; older rows are made again
KINDS = ('overview', 'detail')
PRODUCER = 'stratum-dsp-2.2.0'   # a new one analyses every track again
TIMEOUT = 600               # seconds for one file
LOOK = 30                   # seconds between looks for new tracks
RETRY = 300                 # seconds before unreadable files are tried again
BEETS_PAUSE = 2             # seconds between looks while a beets job runs

_wake = threading.Event()
_lock = threading.Lock()    # one file is analysed at a time, also on demand
_thread = None
_library = _resolve = None
_progress = {'running': False, 'total': 0, 'done': 0, 'failed': 0, 'unreadable': 0}


def _program(name):
    """The built program in engine/, or None if it has not been built."""
    path = Path(os.environ.get(f'BEETSGUI_{name.upper()}') or
                Path(__file__).parent / 'engine/target/release' / name)
    return str(path) if os.access(path, os.X_OK) else None


def peaks_program():
    return _program('peaks')


@contextmanager
def _db():
    con = sqlite3.connect(appdata.path(FILENAME), timeout=30)
    try:
        con.execute('PRAGMA journal_mode=WAL')
        if con.execute('PRAGMA user_version').fetchone()[0] != FORMAT:
            con.execute('DROP TABLE IF EXISTS files')
            con.execute('DROP TABLE IF EXISTS waveforms')
            con.execute(f'PRAGMA user_version={FORMAT}')
        # `files` saves reading a file again only to learn its signature.
        con.execute('CREATE TABLE IF NOT EXISTS files (path BLOB PRIMARY KEY, '
                    'size INTEGER, mtime_ns INTEGER, sig TEXT, failed TEXT) '
                    'WITHOUT ROWID')
        con.execute('CREATE TABLE IF NOT EXISTS waveforms (sig TEXT, kind TEXT, '
                    'data BLOB, PRIMARY KEY (sig, kind))')
        con.execute('CREATE TABLE IF NOT EXISTS keytempo (sig TEXT, producer TEXT, '
                    'key TEXT, key_confidence REAL, bpm REAL, bpm_confidence REAL, '
                    'failed TEXT, PRIMARY KEY (sig, producer)) WITHOUT ROWID')
        con.execute('CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value)')
        with con:
            yield con
    finally:
        con.close()


def paused():
    with _db() as con:
        row = con.execute("SELECT value FROM settings WHERE name='paused'").fetchone()
    return bool(row and row[0])


def set_paused(value):
    with _db() as con:
        con.execute("INSERT OR REPLACE INTO settings VALUES ('paused', ?)", (int(value),))
    _wake.set()


def _stored(sig, kind):
    with _db() as con:
        row = con.execute('SELECT data FROM waveforms WHERE sig=? AND kind=?',
                          (sig, kind)).fetchone()
    return row and row[0]


def _remember(path, stat, sig, failed=None, waveforms=()):
    with _db() as con:
        con.executemany('INSERT OR REPLACE INTO waveforms VALUES (?, ?, ?)',
                        [(sig, kind, data) for kind, data in waveforms])
        con.execute('INSERT OR REPLACE INTO files VALUES (?, ?, ?, ?, ?)',
                    (os.fsencode(path), *stat, sig, failed))


def process(path, kind='overview'):
    """Make sure the file's waveform is stored.

    Returns (data, None), or (None, 'failed') if the decoder can't take the
    file (not tried again until the file changes), or (None, 'unreadable') if
    it can't be read right now (missing, drive away, still in iCloud).
    """
    try:
        stat = audiosig.stat_key(os.stat(path))
    except OSError:
        return None, 'unreadable'
    with _lock:
        with _db() as con:
            row = con.execute('SELECT size, mtime_ns, sig, failed FROM files '
                              'WHERE path=?', (os.fsencode(path),)).fetchone()
        sig = None
        if row and (row[0], row[1]) == stat:
            sig = row[2]
            if row[3]:
                return None, 'failed'
        if sig is None:
            audio = audiosig.read(path)
            if audio is None:
                return None, 'unreadable'
            sig = audio.sig
        data = _stored(sig, kind)
        if data:
            _remember(path, stat, sig)
            return data, None

        program = peaks_program()
        if not program:
            return None, 'unreadable'
        with tempfile.TemporaryDirectory(prefix='segue-peaks-') as tmp:
            # The overview is always written; the detail only when asked for.
            out = {k: Path(tmp, k) for k in KINDS[:KINDS.index(kind) + 1]}
            try:
                run = subprocess.run(
                    ['nice', '-n', '19', program, path, *map(str, out.values())],
                    capture_output=True, timeout=TIMEOUT)
                error = run.returncode and run.stderr.decode('utf-8', 'replace').strip()
            except subprocess.TimeoutExpired:
                error = 'timeout'
            try:
                if audiosig.stat_key(os.stat(path)) != stat:
                    return None, 'unreadable'      # changed while being read
            except OSError:
                return None, 'unreadable'
            if error:
                _remember(path, stat, sig, failed=error)
                return None, 'failed'
            made = {k: p.read_bytes() for k, p in out.items()}
        _remember(path, stat, sig, waveforms=made.items())
        return made[kind], None


def _signature(path):
    """The stored signature, if the file is unchanged since it was read."""
    try:
        stat = audiosig.stat_key(os.stat(path))
    except OSError:
        return None
    with _db() as con:
        row = con.execute('SELECT size, mtime_ns, sig FROM files WHERE path=?',
                          (os.fsencode(path),)).fetchone()
    return row[2] if row and (row[0], row[1]) == stat else None


def key_tempo(sig):
    """The stored answer for a sound as a dict, or None."""
    with _db() as con:
        row = con.execute('SELECT key, key_confidence, bpm, bpm_confidence, failed '
                          'FROM keytempo WHERE sig=? AND producer=?',
                          (sig, PRODUCER)).fetchone()
    if not row:
        return None
    names = ('key', 'key_confidence', 'bpm', 'bpm_confidence', 'failed')
    return dict(zip(names, row), producer=PRODUCER)


def analyse_key_tempo(path):
    """Make sure key and tempo are stored. Call after `process()`, which
    stores the signature."""
    program = _program('keytempo')
    with _lock:
        sig = _signature(path)
        if not program or not sig or key_tempo(sig):
            return
        try:
            run = subprocess.run(['nice', '-n', '19', program, path],
                                 capture_output=True, timeout=TIMEOUT)
            error = run.returncode and run.stderr.decode('utf-8', 'replace').strip()
        except subprocess.TimeoutExpired:
            error = 'timeout'
        if _signature(path) != sig:
            return                                  # changed while being read
        found = {} if error else json.loads(run.stdout)
        with _db() as con:
            con.execute('INSERT OR REPLACE INTO keytempo VALUES (?, ?, ?, ?, ?, ?, ?)',
                        (sig, PRODUCER, found.get('key'), found.get('key_confidence'),
                         found.get('bpm'), found.get('bpm_confidence'), error or None))


def _items(item_id=None):
    """(id, absolute path) from beets' library, opened read-only."""
    con = sqlite3.connect(f'file:{quote(_library())}?mode=ro', uri=True, timeout=30)
    try:
        where, args = ('', ()) if item_id is None else (' WHERE id=?', (item_id,))
        rows = con.execute(f'SELECT id, path FROM items{where} ORDER BY id DESC',
                           args).fetchall()
    finally:
        con.close()
    return [(i, _resolve(p)) for i, p in rows]


def run_pass():
    """Go through the library once, newest first. Stops early when paused."""
    items = _items()
    _progress.update(running=True, total=len(items), done=0, failed=0, unreadable=0)
    try:
        for _, path in items:
            while jobs.current():
                time.sleep(BEETS_PAUSE)
            if paused():
                return
            _, problem = process(path)
            if not problem:
                analyse_key_tempo(path)
            _progress[problem or 'done'] += 1
    finally:
        _progress['running'] = False


def _changed():
    """A value that changes when beets' library does."""
    try:
        db = _library()
        return tuple(os.path.getmtime(p) for p in (db, db + '-wal') if os.path.exists(p))
    except Exception:       # no config, or the drive is away
        return None


def _work():
    while True:
        _wake.clear()
        before = _changed()
        retry = None
        try:
            if peaks_program() and not paused():
                run_pass()
                if _progress['unreadable']:
                    retry = time.monotonic() + RETRY
        except Exception as e:      # the library can't be read now: try later
            print(f'analysis: {type(e).__name__}: {e}', flush=True)
            retry = time.monotonic() + RETRY
        while not _wake.wait(LOOK):
            if _changed() != before or (retry and time.monotonic() > retry):
                break


def start(library_path, resolve_path):
    """Start the background thread. Takes the server's two functions, so the
    library is found in the one way the rest of the app finds it."""
    global _thread, _library, _resolve
    _library, _resolve = library_path, resolve_path
    if _thread is None:
        _thread = threading.Thread(target=_work, daemon=True, name='analysis')
        _thread.start()


def status():
    if not peaks_program():
        state = 'unavailable'      # engine/peaks is not built
    elif paused():
        state = 'paused'
    else:
        state = 'running' if _progress['running'] else 'idle'
    return {'state': state, **{k: v for k, v in _progress.items() if k != 'running'}}


routes = Blueprint('analysis', __name__)


@routes.route('/analysis')
def get_status():
    return jsonify(status())


@routes.route('/analysis/<any(pause, resume):action>', methods=['POST'])
def change(action):
    set_paused(action == 'pause')
    return jsonify(status())


@routes.route('/keytempo/<int:item_id>')
def keytempo(item_id):
    """What the analyser heard: `key` (Camelot) and `bpm`, each with a
    confidence from 0 to 1. Made now if the background has not reached it."""
    found = _items(item_id) if _library else []
    if not found:
        return jsonify(ok=False, reason='no_item'), 404
    path = found[0][1]
    _, problem = process(path)
    if problem:
        return jsonify(ok=False, reason=problem), 404
    analyse_key_tempo(path)
    sig = _signature(path)
    answer = sig and key_tempo(sig)
    if not answer:
        return jsonify(ok=False, reason='unavailable'), 404
    if answer.pop('failed'):
        return jsonify(ok=False, reason='failed'), 404
    return jsonify(ok=True, **answer)


@routes.route('/waveform/<int:item_id>')
def waveform(item_id):
    """The bytes described in contracts/waveform.md; `?detail=1` for full
    detail. Made now if the background has not reached the track yet."""
    found = _items(item_id) if _library else []
    if not found:
        return jsonify(ok=False, reason='no_item'), 404
    data, problem = process(found[0][1],
                            'detail' if request.args.get('detail') else 'overview')
    if not data:
        return jsonify(ok=False, reason=problem), 404
    return Response(data, mimetype='application/octet-stream',
                    headers={'Cache-Control': 'no-cache'})
