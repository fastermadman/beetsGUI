#!/usr/bin/env python3
"""
segue.db (#159): the schema can move forward without losing anything, also
when the process is killed halfway, and every logged change can be undone.

No beets needed, no server started. Everything happens in a temp app data
folder.

Run: ~/.local/pipx/venvs/beets/bin/python test_seguedb.py
"""
import json
import os
import re
import shutil
import signal
import sqlite3
import string
import subprocess
import sys
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).parent.resolve()
_TMP = tempfile.mkdtemp(prefix='segue-db-')
os.environ['BEETSGUI_SUPPORT_DIR'] = _TMP

import appdata                                   # noqa: E402
import seguedb                                   # noqa: E402
from seguedb import Change, SegueError, record, transaction, undo   # noqa: E402

LATEST = max(seguedb.MIGRATIONS)


@contextmanager
def fresh():
    """An empty app data folder; restores the migrations afterwards."""
    migrations = dict(seguedb.MIGRATIONS)
    with tempfile.TemporaryDirectory(dir=_TMP) as d:
        os.environ['BEETSGUI_SUPPORT_DIR'] = d
        try:
            yield Path(d)
        finally:
            seguedb.MIGRATIONS.clear()
            seguedb.MIGRATIONS.update(migrations)
            os.environ['BEETSGUI_SUPPORT_DIR'] = _TMP


def add_tracks(con, *uids):
    con.executemany('INSERT INTO tracks (track_uid, artist, title, created_at)'
                    " VALUES (?, 'a', 't', 0)", [(u,) for u in uids])


def count(con, table='tracks'):
    return con.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]


def raises(code, fn, *args):
    try:
        fn(*args)
    except SegueError as e:
        assert e.code == code, e.code
        assert e.code in seguedb.MESSAGES
        seguedb.MESSAGES[e.code].format(**e.params)
        return
    raise AssertionError(f'{code} was not raised')


# ── The folder ───────────────────────────────────────────────────────────

def test_support_dir_follows_the_environment():
    with fresh() as d:
        os.environ['BEETSGUI_SUPPORT_DIR'] = str(d / 'new' / 'deep')
        assert appdata.path('x').parent == d / 'new' / 'deep'
        assert (d / 'new' / 'deep').is_dir()
    assert appdata.DEFAULT == '~/Library/Application Support/beetsGUI'   # as #136


# ── Migrations ───────────────────────────────────────────────────────────

def test_new_database_needs_no_backup():
    with fresh() as d, seguedb.session() as con:
        assert con.execute('PRAGMA user_version').fetchone()[0] == LATEST
        assert [p.name for p in d.iterdir()] == ['segue.db']


def test_migration_keeps_rows_and_leaves_a_backup():
    with fresh() as d:
        with seguedb.session() as con:
            add_tracks(con, 'one', 'two')
        seguedb.MIGRATIONS[LATEST + 1] = (
            "ALTER TABLE tracks ADD COLUMN extra TEXT NOT NULL DEFAULT 'x'",)
        with seguedb.session() as con:
            assert con.execute('SELECT track_uid, extra FROM tracks ORDER BY 1'
                               ).fetchall()[0]['extra'] == 'x'
            assert count(con) == 2
        backup, = d.glob('*.backup.db')
        assert backup.name.startswith(f'segue-v{LATEST}-')
        old = sqlite3.connect(backup)
        assert old.execute('PRAGMA user_version').fetchone()[0] == LATEST
        assert count(old) == 2
        old.close()


def test_backup_while_someone_is_writing():
    """A file copy could catch half of it; SQLite's backup can't."""
    with fresh() as d:
        with seguedb.session() as con, seguedb.session() as writer:
            add_tracks(con, 'committed')
            writer.execute('BEGIN IMMEDIATE')
            add_tracks(writer, 'not committed')
            path = seguedb._backup(con, LATEST)
            writer.execute('ROLLBACK')
        copy = sqlite3.connect(path)
        assert count(copy) == 1
        copy.close()


def test_failed_migration_changes_nothing():
    with fresh() as d:
        with seguedb.session() as con:
            add_tracks(con, 'one')
        seguedb.MIGRATIONS[LATEST + 1] = ('DROP TABLE track_files', 'NOT SQL')
        try:
            seguedb.connect()
            raise AssertionError('a broken migration was accepted')
        except sqlite3.OperationalError:
            pass
        del seguedb.MIGRATIONS[LATEST + 1]
        with seguedb.session() as con:
            assert count(con) == 1 and count(con, 'track_files') == 0


def _killed(folder, script):
    done = subprocess.run(
        [sys.executable, '-c', f'import os, signal, sys; sys.path.insert(0, {str(HERE)!r})\n'
                               'import seguedb\n'
                               'die = lambda *a: os.kill(os.getpid(), signal.SIGKILL)\n'
                               + script],
        env={**os.environ, 'BEETSGUI_SUPPORT_DIR': str(folder)}, capture_output=True, text=True)
    assert done.returncode == -signal.SIGKILL, done.stderr


def test_killed_during_a_migration():
    with fresh() as d:
        with seguedb.session() as con, transaction(con):
            # More than SQLite keeps in memory, so the half-done migration
            # has really reached the file when the process dies.
            add_tracks(con, *(f'{i:032}' for i in range(60_000)))
        before = (d / 'segue.db').read_bytes()
        _killed(d, f'''
def migration():
    yield "UPDATE tracks SET artist = 'half done, ' || artist"
    yield "DROP TABLE track_files"
    die()
seguedb.MIGRATIONS[{LATEST + 1}] = migration()
seguedb.connect()
''')
        assert (d / 'segue.db').read_bytes() != before, 'the kill came too early to test'
        assert (d / 'segue.db-journal').exists()
        with seguedb.session() as con:           # rolls back on opening
            assert con.execute('PRAGMA user_version').fetchone()[0] == LATEST
            assert con.execute('PRAGMA integrity_check').fetchone()[0] == 'ok'
            assert con.execute("SELECT COUNT(*) FROM tracks WHERE artist = 'a'"
                               ).fetchone()[0] == 60_000
            assert count(con, 'track_files') == 0
        backup, = d.glob('*.backup.db')
        copy = sqlite3.connect(backup)
        assert count(copy) == 60_000
        copy.close()


def test_killed_during_the_backup():
    with fresh() as d:
        with seguedb.session() as con:
            add_tracks(con, 'one')
        _killed(d, f'''
seguedb.MIGRATIONS[{LATEST + 1}] = ("DROP TABLE tracks",)
seguedb.os.replace = die
seguedb.connect()
''')
        assert not list(d.glob('*.backup.db')), 'an unfinished backup looks finished'
        with seguedb.session() as con:
            assert count(con) == 1


def test_newer_database_is_refused_untouched():
    with fresh() as d:
        with seguedb.session() as con:
            con.execute(f'PRAGMA user_version = {LATEST + 1}')
        before = (d / 'segue.db').read_bytes()
        raises('error.db_too_new', seguedb.connect)
        assert (d / 'segue.db').read_bytes() == before


def test_many_threads_open_a_new_database():
    with fresh():
        errors = []

        def work(i):
            try:
                with seguedb.session() as con:
                    add_tracks(con, str(i))
            except Exception as e:
                errors.append(e)
        threads = [threading.Thread(target=work, args=(i,)) for i in range(16)]
        [t.start() for t in threads], [t.join() for t in threads]
        assert not errors, errors
        with seguedb.session() as con:
            assert count(con) == 16


# ── Change log ───────────────────────────────────────────────────────────

@contextmanager
def facts():
    """A stand-in for the `facts` table #152 brings, with a way to set one."""
    with fresh(), seguedb.session() as con:
        add_tracks(con, 'x', 'y', 'z')
        con.execute('CREATE TABLE demo (uid, field, value, PRIMARY KEY (uid, field))')

        def read(con, uid, field):
            row = con.execute('SELECT value FROM demo WHERE uid = ? AND field = ?',
                              (uid, field)).fetchone()
            return row and row[0]

        def write(con, uid, field, value):
            if value is None:
                con.execute('DELETE FROM demo WHERE uid = ? AND field = ?', (uid, field))
            else:
                con.execute('REPLACE INTO demo VALUES (?, ?, ?)', (uid, field, value))

        def put(field, value, *uids):
            with transaction(con):
                changes = [Change(u, 'demo', field, read(con, u, field), value) for u in uids]
                for uid in uids:
                    write(con, uid, field, value)
                return record(con, 'demo.set', {'field': field, 'count': len(uids)}, changes)
        seguedb.register_target('demo', read, write)
        yield con, put, lambda uid, field='energy': read(con, uid, field)
        del seguedb._targets['demo']


def test_undo_restores_the_values_before():
    with facts() as (con, put, get):
        put('energy', 3, 'x')
        change = put('energy', 5, 'x', 'y')
        assert undo(con, change) == {'set_id': change + 1, 'undone': 2, 'skipped': 0}
        assert (get('x'), get('y')) == (3, None)
        raises('error.already_undone', undo, con, change)
        raises('error.change_not_found', undo, con, 999)


def test_undo_skips_and_counts_what_changed_since():
    with facts() as (con, put, get):
        change = put('energy', 5, 'x', 'y', 'z')
        put('energy', 1, 'y')
        result = undo(con, change)
        assert (result['undone'], result['skipped']) == (2, 1)
        assert (get('x'), get('y'), get('z')) == (None, 1, None)
        # Undoing the undo touches only what the undo did.
        assert undo(con, result['set_id'])['undone'] == 2
        assert (get('x'), get('y'), get('z')) == (5, 1, 5)


def test_undo_when_everything_changed_since():
    with facts() as (con, put, get):
        change = put('energy', 5, 'x')
        put('energy', 1, 'x')
        assert undo(con, change) == {'set_id': None, 'undone': 0, 'skipped': 1}
        assert not seguedb.is_undone(con, change)
        put('energy', 5, 'x')                    # and now it can be undone
        assert undo(con, change)['undone'] == 1


def test_undo_and_redo_as_often_as_you_like():
    with facts() as (con, put, get):
        change = put('energy', 5, 'x')
        entry = change
        for expected in (None, 5, None, 5):
            entry = undo(con, entry)['set_id']
            assert get('x') == expected
            assert seguedb.is_undone(con, change) == (expected is None)
        assert undo(con, change)['undone'] == 1  # redone, so undo works again
        assert get('x') is None


def test_same_value_changed_twice_in_one_set():
    with facts() as (con, put, get):
        put('energy', 3, 'x')
        change = record(con, 'demo.set', {}, [
            Change('x', 'demo', 'energy', 1, 2), Change('x', 'demo', 'energy', 2, 3)])
        assert undo(con, change)['undone'] == 2
        assert get('x') == 1


def test_undo_is_all_or_nothing():
    with facts() as (con, put, get):
        change = put('energy', 5, 'x', 'y')
        read, write = seguedb._targets['demo']
        calls = []

        def failing(*args):
            calls.append(args)
            if len(calls) == 2:
                raise OSError('disk full')
            write(*args)
        seguedb.register_target('demo', read, failing)
        try:
            undo(con, change)
            raise AssertionError('the error was swallowed')
        except OSError:
            pass
        assert (get('x'), get('y')) == (5, 5) and count(con, 'change_sets') == 1


def test_the_log_is_append_only():
    with facts() as (con, put, get):
        undo(con, put('energy', 5, 'x'))
        for table in ('change_sets', 'change_rows'):
            for sql in (f'DELETE FROM {table}', f'UPDATE {table} SET id = id + 100'):
                try:
                    con.execute(sql)
                    raise AssertionError(f'allowed: {sql}')
                except sqlite3.IntegrityError:
                    pass
        assert count(con, 'change_sets') == 2


def test_log_holds_codes_and_values_not_sentences():
    with facts() as (con, put, get):
        assert put('energy', 5) is None          # nothing changed, nothing logged
        change = put('energy', 5, 'x')
        assert put('energy', 5, 'x') is None
        try:
            record(con, 'Set energy to 5 on 1 track', {}, [Change('x', 'demo', 'f', 1, 2)])
            raise AssertionError('a sentence was accepted as a code')
        except ValueError:
            pass
        undo(con, change)
        row = con.execute('SELECT * FROM change_sets WHERE undoes = ?', (change,)).fetchone()
        assert row['code'] == 'change.undone'
        params = seguedb._load(row['params'])
        assert params == {'change': {'code': 'demo.set',
                                     'params': {'field': 'energy', 'count': 1}}}
        put('note', 'Søren – 千のナイフ', 'x')
        assert undo(con, change + 2)['undone'] == 1


def test_messages_cover_every_code():
    source = (HERE / 'seguedb.py').read_text()
    used = set(re.findall(r"SegueError\('([^']+)'", source)) | {'change.undone'}
    assert used == set(seguedb.MESSAGES)
    fields = [f for _, f, _, _ in string.Formatter().parse(
        seguedb.MESSAGES['change.undone']) if f]
    assert fields == ['change']


# ── Grids ────────────────────────────────────────────────────────────────

def test_version_1_gains_grids_and_keeps_its_tracks():
    with fresh() as d:
        later = {n: seguedb.MIGRATIONS.pop(n) for n in list(seguedb.MIGRATIONS) if n > 1}
        with seguedb.session() as con:
            add_tracks(con, 'x')
        seguedb.MIGRATIONS.update(later)
        with seguedb.session() as con:
            assert count(con) == 1 and count(con, 'grids') == 0
        assert len(list(d.glob('segue-v1-*.backup.db'))) == 1


def test_a_grid_comes_back_as_the_engine_reads_it():
    """The same file is read by engine/setmodel/tests/store.rs."""
    grid = json.loads((HERE / 'engine/setmodel/tests/grid.json').read_text())
    insert = ('INSERT INTO grids (track_uid, source, tier, markers, metres,'
              ' bpm_before, bpm_after, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?, 0)')
    with fresh(), seguedb.session() as con:
        add_tracks(con, 'x')
        values = (json.dumps(grid['markers']), json.dumps(grid['metres']),
                  grid['bpm_before'], grid['bpm_after'])
        con.execute(insert, ('x', 'traktor', 'history', *values))
        con.execute(insert, ('x', 'segue', 'you', *values))
        row = con.execute("SELECT * FROM grids WHERE source = 'traktor'").fetchone()
        assert {'markers': json.loads(row['markers']), 'metres': json.loads(row['metres']),
                'bpm_before': row['bpm_before'], 'bpm_after': row['bpm_after']} == grid
        for bad in (('x', 'segue', 'you', *values),              # one per source
                    ('nobody', 'segue', 'you', *values),
                    ('x', 'other', 'best', *values),
                    ('x', 'other', 'you', '[]', *values[1:]),    # no marker, no grid
                    ('x', 'other', 'you', *values[:2], 0, 120)):
            try:
                con.execute(insert, bad)
                raise AssertionError(f'allowed: {bad[:3]}')
            except sqlite3.IntegrityError:
                pass


def main():
    try:
        for name, test in list(globals().items()):
            if name.startswith('test_'):
                test()
                print(f'ok {name}', flush=True)
    finally:
        shutil.rmtree(_TMP, ignore_errors=True)


if __name__ == '__main__':
    main()
