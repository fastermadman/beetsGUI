"""
`segue.db`: the source of truth for what Segue knows about a track (#159).
Design: docs/design/track-facts-data-model.md.

This module owns the file, its schema and the change log. Which track an item
*is* gets decided in identity.py.

**Migrations** are numbered, and run in one transaction together with the new
version number, so a killed process leaves either the old schema or the new
one. Before a database with content is migrated, a copy is made with SQLite's
own backup (a plain file copy can catch a half-written page).

**The change log is a ledger.** Undo adds an entry and never edits or erases
one; triggers in the schema refuse both. Whether a change is undone is worked
out from the entries that undo it, so an undo can itself be undone.

**No finished sentences are stored.** A change set holds a message code with
values, so old history follows the interface language. The English text is in
MESSAGES here, or in the module that owns the code.
"""
import json
import os
import re
import sqlite3
import threading
import time
from collections import namedtuple
from contextlib import contextmanager

import appdata

FILENAME = 'segue.db'

MESSAGES = {
    'change.undone': 'Undid: {change}',
    'error.db_too_new': 'This library was last opened by a newer version of '
                        'the app (data version {found}, this app knows {known}).',
    'error.change_not_found': 'That change is not in the history.',
    'error.already_undone': 'That change has already been undone.',
}

# Add the next number; never edit one that has shipped. A schema change also
# updates the design document (scripts/check_repo.py checks the number).
MIGRATIONS = {
    1: (
        # One row per known sound. A row is never deleted, also when beets no
        # longer has the file. `merged_into`: "same recording as that one",
        # a pointer that can be taken away again.
        '''CREATE TABLE tracks (
            track_uid   TEXT PRIMARY KEY,
            artist      TEXT NOT NULL,
            title       TEXT NOT NULL,
            track_key   TEXT,
            length_ms   INTEGER,
            merged_into TEXT REFERENCES tracks(track_uid)
                        CHECK (merged_into <> track_uid),
            created_at  INTEGER NOT NULL
        )''',
        'CREATE INDEX tracks_merged ON tracks(merged_into)',
        # The primary key is the rule: one signature, one track.
        '''CREATE TABLE audio_sigs (
            audio_sig   TEXT PRIMARY KEY,
            track_uid   TEXT NOT NULL REFERENCES tracks(track_uid)
        )''',
        'CREATE INDEX audio_sigs_track ON audio_sigs(track_uid)',
        # Every file a track has been seen in. `item_id` is set while beets
        # has it, so a track can have many files, or none.
        '''CREATE TABLE track_files (
            id          INTEGER PRIMARY KEY,
            track_uid   TEXT NOT NULL REFERENCES tracks(track_uid),
            item_id     INTEGER UNIQUE,
            path        BLOB NOT NULL,
            audio_sig   TEXT REFERENCES audio_sigs(audio_sig),
            size        INTEGER,
            mtime_ns    INTEGER,
            tag_key     TEXT,             -- the name in the file
            beets_key   TEXT,             -- the name and length in beets
            beets_ms    INTEGER,
            seen_at     INTEGER NOT NULL
        )''',
        'CREATE INDEX track_files_track ON track_files(track_uid)',
        'CREATE INDEX track_files_path ON track_files(path)',
        'CREATE INDEX track_files_tag_key ON track_files(tag_key)',
        'CREATE INDEX track_files_beets_key ON track_files(beets_key)',
        # Links made on evidence short of proof, and questions for the user.
        # The pair is unique, so an answered question is not asked again.
        '''CREATE TABLE track_links (
            id          INTEGER PRIMARY KEY,
            track_uid   TEXT NOT NULL REFERENCES tracks(track_uid),
            other_uid   TEXT NOT NULL REFERENCES tracks(track_uid),
            state       TEXT NOT NULL
                        CHECK (state IN ('auto', 'open', 'accepted', 'rejected')),
            merged_uid  TEXT REFERENCES tracks(track_uid),
            code        TEXT NOT NULL,
            params      TEXT NOT NULL,
            created_at  INTEGER NOT NULL,
            answered_at INTEGER,
            UNIQUE (track_uid, other_uid)
        )''',
        '''CREATE TABLE change_sets (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at  INTEGER NOT NULL,
            actor       TEXT NOT NULL CHECK (actor IN ('you', 'job', 'import')),
            actor_ref   TEXT,
            code        TEXT NOT NULL,
            params      TEXT NOT NULL,
            undoes      INTEGER REFERENCES change_sets(id)
        )''',
        'CREATE INDEX change_sets_undoes ON change_sets(undoes)',
        '''CREATE TABLE change_rows (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            set_id      INTEGER NOT NULL REFERENCES change_sets(id),
            track_uid   TEXT NOT NULL REFERENCES tracks(track_uid),
            target      TEXT NOT NULL,
            field       TEXT NOT NULL,
            before      TEXT,
            after       TEXT
        )''',
        'CREATE INDEX change_rows_set ON change_rows(set_id)',
        *(f'''CREATE TRIGGER {table}_no_{verb} BEFORE {verb} ON {table}
              BEGIN SELECT RAISE(ABORT, 'the change log is append-only'); END'''
          for table in ('change_sets', 'change_rows')
          for verb in ('update', 'delete')),
    ),
    2: (
        # Where the music is in the sound (#211): one answer per track and
        # source, as for facts. `markers` is [{"sound_ns", "at"}] and `metres`
        # [{"from", "groups"}]. `at` and `from` are ticks, 960 to an eighth
        # note. The same shape as Grid in engine/setmodel/src/grid.rs.
        #
        # `audio_sig` is the file it was measured in: an MP3 and a FLAC of the
        # same track can start some milliseconds apart.
        '''CREATE TABLE grids (
            track_uid   TEXT NOT NULL REFERENCES tracks(track_uid),
            source      TEXT NOT NULL,
            tier        TEXT NOT NULL
                        CHECK (tier IN ('you', 'history', 'analysis')),
            audio_sig   TEXT REFERENCES audio_sigs(audio_sig),
            markers     TEXT NOT NULL CHECK (json_array_length(markers) > 0),
            metres      TEXT NOT NULL DEFAULT '[]'
                        CHECK (json_type(metres) = 'array'),
            bpm_before  REAL NOT NULL CHECK (bpm_before > 0),
            bpm_after   REAL NOT NULL CHECK (bpm_after > 0),
            updated_at  INTEGER NOT NULL,
            PRIMARY KEY (track_uid, source)
        )''',
    ),
}


class SegueError(Exception):
    """An error the user may see: a message code and values, no sentence."""

    def __init__(self, code, **params):
        super().__init__(code, params)
        self.code = code
        self.params = params


def now_ms():
    return time.time_ns() // 1_000_000


# ── Opening and migrating ────────────────────────────────────────────────

_migrate_lock = threading.Lock()


def connect():
    """A new connection to an up-to-date segue.db. One per thread or task."""
    con = sqlite3.connect(appdata.path(FILENAME), timeout=30,
                          isolation_level=None)
    con.row_factory = sqlite3.Row
    try:
        con.execute('PRAGMA foreign_keys = ON')
        if _version(con) != max(MIGRATIONS):
            with _migrate_lock:
                _migrate(con)
    except BaseException:
        con.close()
        raise
    return con


@contextmanager
def session():
    """`with session() as con:` a connection that is closed afterwards."""
    con = connect()
    try:
        yield con
    finally:
        con.close()


@contextmanager
def transaction(con):
    """All or nothing. Nested calls join the outer transaction."""
    if con.in_transaction:
        yield con
        return
    con.execute('BEGIN IMMEDIATE')
    try:
        yield con
    except BaseException:
        con.execute('ROLLBACK')
        raise
    con.execute('COMMIT')


def _version(con):
    return con.execute('PRAGMA user_version').fetchone()[0]


def _migrate(con):
    known = max(MIGRATIONS)
    found = _version(con)
    if found > known:
        raise SegueError('error.db_too_new', found=found, known=known)
    if 0 < found < known:
        _backup(con, found)
    for number in sorted(MIGRATIONS):
        with transaction(con):
            # Read again under the write lock: another process may have won.
            if number <= _version(con):
                continue
            for statement in MIGRATIONS[number]:
                con.execute(statement)
            con.execute(f'PRAGMA user_version = {number}')


def _backup(con, version):
    """Copy the open database. The final name only appears once the copy is
    complete and checked, so a file with that name can always be trusted."""
    stamp = time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())
    final = appdata.path(f'segue-v{version}-{stamp}.backup.db')
    partial = final.with_suffix('.partial')
    partial.unlink(missing_ok=True)
    copy = sqlite3.connect(partial)
    try:
        con.backup(copy)
        if copy.execute('PRAGMA quick_check').fetchone()[0] != 'ok':
            raise sqlite3.DatabaseError('backup of segue.db failed its check')
    finally:
        copy.close()
    os.replace(partial, final)
    return final


# ── Change log ───────────────────────────────────────────────────────────

# One changed value. `target` says what kind of thing (`fact`, `cue`, ...),
# `field` which one. None means "there was no value".
Change = namedtuple('Change', 'track_uid target field before after')

_CODE = re.compile(r'[a-z0-9_]+(\.[a-z0-9_]+)+')
_targets = {}


def register_target(name, read, write):
    """Teach undo about one kind of value.

    `read(con, track_uid, field)` returns the current value or None, and
    `write(con, track_uid, field, value)` sets it, None meaning "remove".
    Both run inside undo's transaction on segue.db. A target that writes
    somewhere else (beets) can't be rolled back with it, so its `write` must
    be safe to repeat.
    """
    _targets[name] = read, write


def _dump(value):
    return None if value is None else json.dumps(
        value, ensure_ascii=False, sort_keys=True)


def _load(text):
    return None if text is None else json.loads(text)


def record(con, code, params, changes, actor='you', actor_ref=None,
           undoes=None):
    """Append one change set. Returns its id, or None if nothing changed.

    Call it in the same `transaction()` as the change itself. Imports are not
    logged (see the design). `code` is a key in a MESSAGES list, `params` its
    raw values: numbers and dates are formatted by the interface.
    """
    if not _CODE.fullmatch(code):
        raise ValueError(f'not a message code: {code!r}')
    rows = [(c.track_uid, c.target, c.field, _dump(c.before), _dump(c.after))
            for c in changes]
    rows = [r for r in rows if r[3] != r[4]]
    if not rows:
        return None
    with transaction(con):
        set_id = con.execute(
            'INSERT INTO change_sets (created_at, actor, actor_ref, code, params,'
            ' undoes) VALUES (?, ?, ?, ?, ?, ?)',
            (now_ms(), actor, actor_ref, code, _dump(params), undoes)).lastrowid
        con.executemany(
            'INSERT INTO change_rows (set_id, track_uid, target, field, before,'
            ' after) VALUES (?, ?, ?, ?, ?, ?)', [(set_id, *r) for r in rows])
    return set_id


def is_undone(con, set_id):
    """True if an entry undoes this one and is not itself undone."""
    return any(not is_undone(con, row['id']) for row in con.execute(
        'SELECT id FROM change_sets WHERE undoes = ?', (set_id,)).fetchall())


def undo(con, set_id, actor='you'):
    """Undo a whole change set, by appending the reverse.

    A value that is no longer what the change set it to is left alone and
    counted. Returns {'set_id', 'undone', 'skipped'}; `set_id` is None if
    every row was skipped, and then nothing is logged.
    """
    with transaction(con):
        entry = con.execute('SELECT * FROM change_sets WHERE id = ?',
                            (set_id,)).fetchone()
        if entry is None:
            raise SegueError('error.change_not_found')
        if is_undone(con, set_id):
            raise SegueError('error.already_undone')
        done, skipped = [], 0
        # Newest first: a set may have changed the same value twice.
        for row in con.execute('SELECT * FROM change_rows WHERE set_id = ?'
                               ' ORDER BY id DESC', (set_id,)).fetchall():
            read, write = _targets[row['target']]
            where = row['track_uid'], row['field']
            if _dump(read(con, *where)) != row['after']:
                skipped += 1
                continue
            before = _load(row['before'])
            write(con, *where, before)
            done.append(Change(row['track_uid'], row['target'], row['field'],
                               _load(row['after']), before))
        params = {'change': {'code': entry['code'],
                             'params': _load(entry['params'])}}
        new_id = record(con, 'change.undone', params, done, actor,
                        undoes=set_id)
    return {'set_id': new_id, 'undone': len(done), 'skipped': skipped}
