"""
The import ledger: what happened to every audio file an import found, and the
albums still waiting for an answer ("Needs you").

The promise is that nothing is lost without a trace (#141). Three rules carry
it:

* A file is written down when it is *found on disk*, before beets reads it.
  The count is therefore independent of what beets says it did, and comparing
  the two at the end of a run is a real check (`summary()['balanced']`).
* A file belongs to exactly one entry, and an entry has exactly one state.
  The primary key on `files` enforces the first half.
* An album is stored here *before* beets is told to skip it. Killed in
  between, beets has no memory of the album and finds it again; the other way
  round it would be gone.

Texts are stored as a code plus values, never as a sentence, so an album
parked today still reads correctly after a language change. `MESSAGES` holds
the English.

This module knows nothing about beets. importsession.py translates.
"""
import errno
import fcntl
import hashlib
import json
import os
import sqlite3
import threading
import time
import uuid

# ── Texts ─────────────────────────────────────────────────────────────────────

MESSAGES = {
    # imported
    'import.imported.matched':   'Imported as {artist} – {album}.',
    'import.imported.as_is':     'Imported {album} with the tags it already had.',
    # parked: waiting for the user
    'import.parked.no_match':       'No match found for {album}.',
    'import.parked.weak_match':     'The best match for {album} is only {similarity}% alike.',
    'import.parked.several_matches':
        'Several releases could be {album}. The closest is {similarity}% alike.',
    'import.parked.id_not_found':   'Nothing was found for the ID {id}.',
    'import.parked.duplicate':      '{album} looks like something you already have.',
    'import.parked.files_missing':
        'Files for {album} are no longer where they were: {folder}',
    'import.parked.drive_missing':  'Connect the drive {drive} to import {album}.',
    'import.parked.files_changed':
        'The files for {album} changed after the question was asked. Please check again.',
    'import.parked.error':          '{album} could not be imported: {error}',
    # skipped, each with its reason
    'import.skipped.by_you':           'You skipped {album}.',
    'import.skipped.no_confident_match':
        'Skipped {album}: no confident match, and this import does not ask.',
    'import.skipped.by_config':
        'Skipped {album}: your beets settings skip albums without a match.',
    'import.skipped.lower_quality':
        'Skipped {album}: you already have it in better quality.',
    'import.skipped.identical_copy':
        'Skipped {album}: you already have the same recording in the same quality.',
    'import.skipped.not_in_release':
        'Tracks left behind because they are not part of the chosen release of {album}.',
    'import.skipped.empty':
        '{album} is empty (0 bytes), so the download has not finished. '
        'Add it again when it has.',
    'import.skipped.already_done':     'An earlier import already handled {album}.',
    'import.skipped.already_waiting':  '{album} is already waiting for your answer.',
    'import.skipped.skipped_before':   '{album} was skipped before and has not changed.',
    'import.skipped.superseded':       'A later import took over {album}.',
    'import.skipped.stopped':          'You stopped the import before {album} was handled.',
    # failed, each with its reason
    'import.failed.unreadable':     'Damaged or unreadable audio files in {folder}',
    'import.failed.files_gone':     'Files for {album} are gone from {folder}',
    'import.failed.error':          '{album} could not be imported: {error}',
    'import.failed.incomplete':
        '{album} is in your library, but not every file could be put in place: {error}',
    'import.failed.interrupted':    'The app closed before {album} was handled.',
    'import.failed.unaccounted':
        'beets set {album} aside without saying why. A plugin may have skipped it.',
    # answers that cannot be accepted
    'import.answer.unknown':        'This album is not in the list.',
    'import.answer.not_allowed':    'That answer does not fit this question.',
    'import.answer.bad_candidate':  'That suggestion does not exist.',
    'import.answer.id_required':    'Enter the ID to look up.',
    'import.answer.in_progress':    'Your earlier answer is being carried out right now.',
}


def message(code, values=None):
    """The English text for a code. Never raises: a missing value is shown
    as a question mark rather than hiding the whole message."""
    class _Values(dict):
        def __missing__(self, key):
            return '?'
    return MESSAGES[code].format_map(_Values(values or {}))


# ── Where it lives ────────────────────────────────────────────────────────────

def support_dir():
    """The app data folder. #159 owns this decision (appdata.py); same default
    and override until that is merged, then this function goes away."""
    return os.environ.get('BEETSGUI_SUPPORT_DIR') or os.path.expanduser(
        '~/Library/Application Support/beetsGUI')


STATES = ('imported', 'parked', 'skipped', 'failed')
OPEN = ('parked', 'failed')          # can still be answered

# An answer that killed the process this many times is not tried again on its
# own (a "poison message": one bad file must not take the app down each start).
MAX_TRIES = 3

# A later run that merely passes over an album says nothing new about it, so
# it must not close the question an earlier run left open.
_PASSED_OVER = {'import.skipped.already_waiting', 'import.skipped.already_done',
                'import.skipped.skipped_before', 'import.skipped.stopped'}

_SCHEMA = '''
CREATE TABLE runs (
    id TEXT PRIMARY KEY, started REAL NOT NULL, ended REAL,
    status TEXT NOT NULL,          -- running finished stopped failed interrupted
    options TEXT NOT NULL);
CREATE TABLE entries (
    id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id),
    key TEXT NOT NULL,             -- same album in another run: same key
    kind TEXT NOT NULL,            -- album | item
    state TEXT NOT NULL,           -- seen found split + STATES
    paths TEXT NOT NULL, toppath TEXT,
    code TEXT, vals TEXT NOT NULL DEFAULT '{}',
    question TEXT,                 -- what the interface shows
    private TEXT,                  -- what carrying out the answer needs
    answer TEXT, tries INTEGER NOT NULL DEFAULT 0,
    attempts INTEGER NOT NULL DEFAULT 0,
    created REAL NOT NULL, updated REAL NOT NULL);
CREATE INDEX entries_state ON entries(state);
CREATE INDEX entries_key ON entries(key);
CREATE INDEX entries_run ON entries(run_id);
CREATE TABLE files (
    run_id TEXT NOT NULL, path BLOB NOT NULL,
    entry_id TEXT NOT NULL REFERENCES entries(id),
    held BLOB,                     -- our own copy, for files from an archive
    size INTEGER, mtime_ns INTEGER,
    dest BLOB,                     -- its place in the library, once chosen
    PRIMARY KEY (run_id, path));
CREATE INDEX files_entry ON files(entry_id);
PRAGMA user_version = 1;
'''


def key_for(paths):
    """Identity of an album across runs: the folders (or files) it is made of."""
    joined = b'\0'.join(sorted(os.fsencode(p) for p in paths))
    return hashlib.sha1(joined).hexdigest()


def signature(path):
    """(size, mtime_ns), or (None, None) if the file cannot be seen."""
    try:
        st = os.stat(path)
        return st.st_size, st.st_mtime_ns
    except OSError:
        return None, None


class Store:
    """One SQLite file. Every method is one transaction, safe from any thread."""

    def __init__(self, directory):
        self.directory = directory
        os.makedirs(directory, exist_ok=True)
        self._lock = threading.RLock()
        self._db = sqlite3.connect(os.path.join(directory, 'imports.db'),
                                   check_same_thread=False, timeout=30)
        self._db.row_factory = sqlite3.Row
        self._db.execute('PRAGMA journal_mode = WAL')
        with self._lock, self._db:
            if self._db.execute('PRAGMA user_version').fetchone()[0] == 0:
                self._db.executescript('BEGIN EXCLUSIVE;' + _SCHEMA + 'COMMIT;')
        self._closed = []        # settled entries whose held copies can go
        self._owner = None
        self._claim()

    def _claim(self):
        """Become the process that runs imports, if no living one is.

        The lock dies with its process, so holding it proves that any run
        still marked as running was cut short (kill -9, power loss, crash). A
        stored process id could not prove that: ids are reused.
        """
        if self._owner is not None:
            return
        f = open(os.path.join(self.directory, 'imports.lock'), 'w')
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            f.close()
            if e.errno in (errno.EAGAIN, errno.EACCES):
                return
            raise
        self._owner = f
        with self._lock, self._db:
            for row in self._db.execute(
                    "SELECT DISTINCT run_id FROM entries WHERE state IN ('seen','found') "
                    "UNION SELECT id FROM runs WHERE status = 'running'").fetchall():
                self._sweep(row[0], 'interrupted')
            self._db.execute("UPDATE runs SET status = 'interrupted', ended = ? "
                             "WHERE status = 'running'", (time.time(),))

    # -- runs --

    def begin_run(self, options):
        self._claim()
        run_id = uuid.uuid4().hex
        with self._lock, self._db:
            self._db.execute('INSERT INTO runs VALUES (?,?,NULL,?,?)',
                             (run_id, time.time(), 'running', json.dumps(options)))
        return run_id

    def end_run(self, run_id, status, error=None):
        """Close the books: anything without an outcome gets one, by name."""
        with self._lock, self._db:
            self._sweep(run_id, status, error)
            self._db.execute('UPDATE runs SET status = ?, ended = ? WHERE id = ?',
                             (status, time.time(), run_id))
        return self.summary(run_id)

    def sweep(self, run_id, status='finished'):
        with self._lock, self._db:
            self._sweep(run_id, status)

    def _sweep(self, run_id, status, error=None):
        for e in self._db.execute("SELECT * FROM entries WHERE run_id = ? AND "
                                  "state IN ('seen','found')", (run_id,)).fetchall():
            values = json.loads(e['vals'])
            if status == 'finished':
                # beets returns nothing for a file it cannot read, so an album
                # that was seen but never became a task had no readable file.
                code = ('import.failed.unreadable' if e['state'] == 'seen'
                        else 'import.failed.unaccounted')
            elif status == 'stopped':
                code = 'import.skipped.stopped'
            elif status == 'interrupted':
                code = 'import.failed.interrupted'
            else:
                code, values = 'import.failed.error', {**values, 'error': error or '?'}
            self._settle(e['id'], code, values)

    def run(self, run_id):
        with self._lock:
            row = self._db.execute('SELECT * FROM runs WHERE id = ?', (run_id,)).fetchone()
        return {**dict(row), 'options': json.loads(row['options'])} if row else None

    def summary(self, run_id):
        """What the user reads when the import ends, per album and per file."""
        with self._lock:
            run = self._db.execute('SELECT * FROM runs WHERE id = ?', (run_id,)).fetchone()
            if not run:
                return None
            albums = dict(self._db.execute(
                "SELECT state, COUNT(*) FROM entries WHERE run_id = ? AND state != 'split' "
                'GROUP BY state', (run_id,)).fetchall())
            files = dict(self._db.execute(
                'SELECT e.state, COUNT(*) FROM files f JOIN entries e ON e.id = f.entry_id '
                'WHERE f.run_id = ? GROUP BY e.state', (run_id,)).fetchall())
            found = self._db.execute('SELECT COUNT(*) FROM files WHERE run_id = ?',
                                     (run_id,)).fetchone()[0]
            reasons = dict(self._db.execute(
                "SELECT code, COUNT(*) FROM entries WHERE run_id = ? AND code IS NOT NULL "
                "AND state != 'split' GROUP BY code", (run_id,)).fetchall())
        return {
            'run': run_id, 'status': run['status'],
            'started': run['started'], 'ended': run['ended'],
            'albums': {'found': sum(albums.values()),
                       **{s: albums.get(s, 0) for s in STATES}},
            'files': {'found': found, **{s: files.get(s, 0) for s in STATES}},
            'reasons': reasons,
            'balanced': (found == sum(files.get(s, 0) for s in STATES)
                         and 'import.failed.unaccounted' not in reasons),
        }

    def latest(self, recent=30):
        """The newest run and what it settled last, for the Add music screen.
        None before the first import."""
        with self._lock:
            row = self._db.execute('SELECT id, options FROM runs ORDER BY started DESC, '
                                   'rowid DESC LIMIT 1').fetchone()
            if not row:
                return None
            rows = self._db.execute(
                "SELECT id, code, vals FROM entries WHERE run_id = ? AND code IS NOT NULL "
                "AND state != 'split' ORDER BY updated DESC LIMIT ?",
                (row['id'], recent)).fetchall()
        return {'summary': self.summary(row['id']),
                'paths': json.loads(row['options']).get('paths', []),
                'recent': [{'id': r['id'], 'code': r['code'], 'values': json.loads(r['vals'])}
                           for r in rows]}

    # -- entries, while a run is going --

    def see(self, run_id, kind, paths, toppath, files, values):
        """Write down an album found on disk. `files` is {path: path to stat}.
        Seeing it twice in one run (a second pass) changes nothing."""
        key = key_for(paths)
        with self._lock, self._db:
            row = self._db.execute('SELECT id FROM entries WHERE run_id = ? AND key = ?',
                                   (run_id, key)).fetchone()
            entry_id = row[0] if row else self._insert(run_id, key, kind, 'seen',
                                                       paths, toppath, values)
            self._add_files(run_id, entry_id, files)
        return entry_id

    def _insert(self, run_id, key, kind, state, paths, toppath, values):
        entry_id, now = uuid.uuid4().hex, time.time()
        self._db.execute(
            'INSERT INTO entries (id, run_id, key, kind, state, paths, toppath, vals, '
            'created, updated) VALUES (?,?,?,?,?,?,?,?,?,?)',
            (entry_id, run_id, key, kind, state, json.dumps(list(paths)), toppath,
             json.dumps(values), now, now))
        return entry_id

    def _add_files(self, run_id, entry_id, files):
        self._db.executemany(
            'INSERT OR IGNORE INTO files (run_id, path, entry_id, size, mtime_ns) '
            'VALUES (?,?,?,?,?)',
            [(run_id, os.fsencode(p), entry_id, *signature(real))
             for p, real in files.items()])

    def add_files(self, entry_id, files):
        with self._lock, self._db:
            run_id = self._db.execute('SELECT run_id FROM entries WHERE id = ?',
                                      (entry_id,)).fetchone()[0]
            self._add_files(run_id, entry_id, files)

    def known(self, run_id):
        """Every path this run has written down."""
        with self._lock:
            return {os.fsdecode(r[0]) for r in self._db.execute(
                'SELECT path FROM files WHERE run_id = ?', (run_id,))}

    def refresh_signatures(self, entry_id):
        with self._lock, self._db:
            for path, held in self._db.execute(
                    'SELECT path, held FROM files WHERE entry_id = ?', (entry_id,)).fetchall():
                self._db.execute('UPDATE files SET size = ?, mtime_ns = ? WHERE entry_id = ? '
                                 'AND path = ?', (*signature(held or path), entry_id, path))

    def rename_file(self, entry_id, old, new):
        """beets gave the file another name while reading it (a missing
        extension, an MP3 inside a WAV). Still the same file found."""
        with self._lock, self._db:
            self._db.execute('UPDATE OR IGNORE files SET path = ? WHERE entry_id = ? '
                             'AND path = ?', (os.fsencode(new), entry_id, os.fsencode(old)))

    def update(self, entry_id, state=None, values=None):
        """The album became a beets task: from 'seen' to 'found', with a name."""
        with self._lock, self._db:
            if state:
                self._db.execute("UPDATE entries SET state = ? WHERE id = ? AND "
                                 "state = 'seen'", (state, entry_id))
            if values:
                self._db.execute('UPDATE entries SET vals = ? WHERE id = ?',
                                 (json.dumps(values), entry_id))

    def split(self, entry_id, kind, paths, files, values):
        """Move some of an entry's files to an entry of their own (tracks
        imported one by one, unreadable files, tracks not in the release)."""
        with self._lock, self._db:
            old = self._db.execute('SELECT * FROM entries WHERE id = ?',
                                   (entry_id,)).fetchone()
            new = self._insert(old['run_id'], key_for(paths), kind, 'found', paths,
                               old['toppath'], values)
            self._db.executemany('UPDATE files SET entry_id = ? WHERE run_id = ? AND path = ?',
                                 [(new, old['run_id'], os.fsencode(p)) for p in files])
            if not self._db.execute('SELECT 1 FROM files WHERE entry_id = ? LIMIT 1',
                                    (entry_id,)).fetchone():
                self._db.execute("UPDATE entries SET state = 'split', answer = NULL "
                                 'WHERE id = ?', (entry_id,))
        return new

    def settle(self, entry_id, code, values, question=None, private=None):
        """Give an entry its outcome. The state is part of the code
        (`import.<state>.<reason>`), so the two cannot disagree."""
        with self._lock:
            with self._db:
                self._settle(entry_id, code, values, question, private)
            # Only once the outcome is safely on disk.
            for closed in self._closed:
                self._release_held(closed)
            self._closed.clear()
        return self.get(entry_id)

    def _settle(self, entry_id, code, values, question=None, private=None):
        state = code.split('.')[1]
        assert code in MESSAGES and state in STATES, code
        self._db.execute(
            'UPDATE entries SET state = ?, code = ?, vals = ?, answer = NULL, tries = 0, '
            'question = COALESCE(?, question), private = COALESCE(?, private), updated = ? '
            'WHERE id = ?',
            (state, code, json.dumps(values),
             json.dumps(question, default=str) if question is not None else None,
             json.dumps(private, default=str) if private is not None else None,
             time.time(), entry_id))
        if state in ('imported', 'skipped'):
            self._closed.append(entry_id)
        if code in _PASSED_OVER and code != 'import.skipped.already_done':
            return
        # The same album in an earlier run: one open question is enough.
        close = OPEN
        if state == 'failed' or code == 'import.skipped.already_done':
            close = ('failed',)
        for row in self._db.execute(
                'SELECT id, vals FROM entries WHERE id != ? AND run_id != (SELECT run_id FROM '
                'entries WHERE id = ?) AND key = (SELECT key FROM entries WHERE id = ?) AND '
                f'state IN ({",".join("?" * len(close))})',
                (entry_id, entry_id, entry_id, *close)).fetchall():
            self._db.execute(
                "UPDATE entries SET state = 'skipped', code = 'import.skipped.superseded', "
                'answer = NULL, updated = ? WHERE id = ?', (time.time(), row['id']))
            self._closed.append(row['id'])

    # -- our own copies of files that came out of an archive --

    def hold(self, entry_id, copies):
        """`copies` is {path in the ledger: path of the copy we keep}."""
        with self._lock, self._db:
            for path, held in copies.items():
                self._db.execute(
                    'UPDATE files SET held = ?, size = ?, mtime_ns = ? '
                    'WHERE entry_id = ? AND path = ?',
                    (os.fsencode(held), *signature(held), entry_id, os.fsencode(path)))

    def held_dir(self, entry_id):
        return os.path.join(self.directory, 'held', entry_id)

    def _release_held(self, entry_id):
        """Delete our copies. Only ever touches files under held/, which this
        app made itself; the archive they came from is left alone."""
        root = os.fsencode(os.path.join(self.directory, 'held')) + b'/'
        for (held,) in self._db.execute('SELECT held FROM files WHERE entry_id = ? AND '
                                        'held IS NOT NULL', (entry_id,)).fetchall():
            if not held.startswith(root):
                continue
            try:
                os.remove(held)
            except FileNotFoundError:
                pass
            parent = os.path.dirname(held)
            while parent.startswith(root):
                try:
                    os.rmdir(parent)
                except OSError:
                    break
                parent = os.path.dirname(parent)

    # -- reading --

    def _entry(self, row):
        e = dict(row)
        for field in ('paths', 'vals', 'question', 'private', 'answer'):
            e[field] = json.loads(e[field]) if e[field] else None
        e['files'] = [
            {'path': os.fsdecode(f['path']), 'held': os.fsdecode(f['held']) if f['held'] else None,
             'size': f['size'], 'mtime_ns': f['mtime_ns'],
             'dest': os.fsdecode(f['dest']) if f['dest'] else None}
            for f in self._db.execute('SELECT * FROM files WHERE entry_id = ? ORDER BY path',
                                      (e['id'],))]
        return e

    def get(self, entry_id):
        with self._lock:
            row = self._db.execute('SELECT * FROM entries WHERE id = ?', (entry_id,)).fetchone()
            return self._entry(row) if row else None

    def find(self, run_id, paths):
        with self._lock:
            row = self._db.execute('SELECT * FROM entries WHERE run_id = ? AND key = ?',
                                   (run_id, key_for(paths))).fetchone()
            return self._entry(row) if row else None

    def owners(self, run_id, paths):
        """{entry id: its share of `paths`} within one run."""
        out = {}
        with self._lock:
            for path in paths:
                row = self._db.execute('SELECT entry_id FROM files WHERE run_id = ? AND path = ?',
                                       (run_id, os.fsencode(path))).fetchone()
                if row:
                    out.setdefault(row[0], set()).add(path)
        return out

    def history(self, run_id, paths):
        """What other runs say about this album, newest first."""
        with self._lock:
            return [self._entry(r) for r in self._db.execute(
                'SELECT * FROM entries WHERE run_id != ? AND key = ? ORDER BY created DESC',
                (run_id, key_for(paths))).fetchall()]

    def earlier(self, run_id, paths):
        """The newest entry from another run that says something about this
        album, or None."""
        skip = {*_PASSED_OVER, 'import.skipped.superseded'}
        return next((e for e in self.history(run_id, paths) if e['code'] not in skip), None)

    def entries(self, run_id=None, states=STATES):
        sql = f'SELECT * FROM entries WHERE state IN ({",".join("?" * len(states))})'
        args = list(states)
        if run_id:
            sql, args = sql + ' AND run_id = ?', args + [run_id]
        with self._lock:
            return [self._entry(r) for r in
                    self._db.execute(sql + ' ORDER BY created', args).fetchall()]

    def moving(self, run_id, source, dest):
        """Write down a file's place in the library, before the library does."""
        with self._lock, self._db:
            self._db.execute('UPDATE files SET dest = ? WHERE run_id = ? AND '
                             '(path = ? OR held = ?)', (dest, run_id, source, source))

    def half_placed(self):
        """Albums cut short while their files were being moved or copied into
        the library: no outcome yet, but at least one file got there."""
        self._claim()
        if self._owner is None:
            return []
        with self._lock:
            entries = [self._entry(r) for r in self._db.execute(
                "SELECT * FROM entries WHERE (code = 'import.failed.interrupted' "
                "OR (state IN ('parked','failed') AND answer IS NOT NULL)) AND id IN "
                '(SELECT entry_id FROM files WHERE dest IS NOT NULL)').fetchall()]
        return [e for e in entries if any(
            f['dest'] and os.path.exists(f['dest']) for f in e['files'])]

    def settled_in(self, run_id):
        """How many albums of a run have their outcome."""
        with self._lock:
            return self._db.execute("SELECT COUNT(*) FROM entries WHERE run_id = ? AND "
                                    "state NOT IN ('seen','found','split')",
                                    (run_id,)).fetchone()[0]

    def count(self, state='parked'):
        with self._lock:
            return self._db.execute('SELECT COUNT(*) FROM entries WHERE state = ?',
                                    (state,)).fetchone()[0]

    # -- answers --

    def put_answer(self, entry_id, answer):
        with self._lock, self._db:
            self._db.execute(
                "UPDATE entries SET answer = ?, tries = 0 WHERE id = ? AND "
                "state IN ('parked','failed')", (json.dumps(answer), entry_id))

    def next_answered(self):
        """The oldest stored answer not carried out yet, or None. Always None
        while another living process owns the imports: it will do them."""
        self._claim()
        if self._owner is None:
            return None
        with self._lock:
            row = self._db.execute(
                "SELECT * FROM entries WHERE answer IS NOT NULL AND state IN "
                "('parked','failed') ORDER BY updated, created LIMIT 1").fetchone()
            return self._entry(row) if row else None

    def start_attempt(self, entry_id):
        """Count the attempt before making it, so one that kills the process
        is counted too. False once it has done so MAX_TRIES times."""
        with self._lock, self._db:
            self._db.execute('UPDATE entries SET tries = tries + 1, attempts = attempts + 1 '
                             'WHERE id = ?', (entry_id,))
            return self._db.execute('SELECT tries FROM entries WHERE id = ?',
                                    (entry_id,)).fetchone()[0] <= MAX_TRIES

    def close(self):
        with self._lock:
            self._db.close()
            if self._owner:
                self._owner.close()


_store = None
_store_lock = threading.Lock()


def store():
    """The process's one Store, opened on first use."""
    global _store
    with _store_lock:
        if _store is None:
            _store = Store(support_dir())
        return _store


def public(entry):
    """An entry as the interface sees it."""
    question = entry['question'] or {}
    return {
        'id': entry['id'], 'run': entry['run_id'], 'kind': entry['kind'],
        'state': entry['state'],
        'code': entry['code'], 'values': entry['vals'],
        'message': message(entry['code'], entry['vals']) if entry['code'] else None,
        'paths': entry['paths'], 'files': len(entry['files']),
        'question': question or None,
        'choices': choices(entry),
        'answered': entry['answer'] is not None,
        'attempts': entry['attempts'],
        'created': entry['created'], 'updated': entry['updated'],
    }


def choices(entry):
    """The answers that make sense for an entry, given what was asked."""
    if entry['state'] not in OPEN:
        return []
    question = entry['question'] or {}
    if entry['state'] == 'failed' or not question:
        return ['retry', 'skip']
    if question.get('kind') == 'duplicate':
        both = ['merge'] if entry['kind'] == 'album' else []
        return ['keep', 'remove', *both, 'retry', 'skip']
    split = ['tracks', 'albums'] if entry['kind'] == 'album' else []
    apply = ['apply'] if question.get('candidates') else []
    return [*apply, 'id', 'asis', *split, 'retry', 'skip']
