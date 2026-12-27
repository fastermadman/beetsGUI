#!/usr/bin/env python3
"""
Unit test for #63: actions take a scope, not a hand-typed beets query.

Three things here are load-bearing enough to break silently:

1. The comma in `id:12 , id:88` needs the spaces around it — `id:12,id:88`
   is a single keyword and beets parses it as one invalid numeric term.
   Asserted against beets' own parser, not against the string, so a beets
   change to the OR syntax fails here instead of in production.
2. An empty or oversized `ids` list must not become a query. Empty would
   shlex to `[]`, which is "the whole library" — the exact unbounded-delete
   shape this issue exists to close.
3. Preview and apply must resolve the *same* scope to the same query.
   Checked through the real endpoints, because that pairing is a property of
   the two handlers, not of scope_query().

4. Remove, update and write really call beets (#189). The library is a
   throwaway BEETSDIR with real audio files, and an update must never empty it
   because the music drive is unplugged.

Run: ~/.local/pipx/venvs/beets/bin/python test_scope.py
Needs ffmpeg to make the test audio.
"""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

# Before anything imports beets: the real config and library are never touched.
TMP = Path(tempfile.mkdtemp(prefix='beetsgui-scope-'))
MUSIC = TMP / 'music'
(TMP / 'beets').mkdir()
(TMP / 'beets' / 'config.yaml').write_text(
    f'directory: {MUSIC}\nlibrary: {TMP / "beets" / "library.db"}\n')
os.environ['BEETSDIR'] = str(TMP / 'beets')

from mediafile import MediaFile

from beets.dbcore.queryparse import parse_sorted_query
from beets.library import Item
from beets.ui import UserError

import importsession
import jobs
import libops
import server
import sync


def test_scope_query():
    # Legacy string still works — this adds a shape, it doesn't remove one.
    assert libops.scope_query({'query': 'albumartist:Burial'}) == 'albumartist:Burial'
    assert libops.scope_query({}) == ''
    assert libops.scope_query({'scope': {'query': 'album:Untrue'}}) == 'album:Untrue'
    # A scope wins over a stale top-level query rather than merging with it.
    assert libops.scope_query({'scope': {'query': 'a'}, 'query': 'b'}) == 'a'

    for bad, why in (
        ({'scope': 'albumartist:Burial'}, 'a bare string scope'),
        ({'scope': {'ids': 12}}, 'a non-list ids'),
        ({'scope': {'ids': ['12']}}, 'string ids'),
        ({'scope': {'ids': [True]}}, 'a bool id (bool is an int)'),
        ({'scope': {'ids': []}}, 'an empty ids list'),
        ({'scope': {'ids': list(range(libops.MAX_SCOPE_IDS + 1))}}, 'oversized ids'),
    ):
        try:
            libops.scope_query(bad)
            assert False, f'{why} should have been rejected'
        except UserError:
            pass

    # Exactly at the cap is fine — the boundary is inclusive.
    assert libops.scope_query(
        {'scope': {'ids': list(range(1, libops.MAX_SCOPE_IDS + 1))}})


def test_ids_become_an_or_query():
    """The ids scope selects those ids and nothing else — per beets."""
    parts = libops.split_query(libops.scope_query({'scope': {'ids': [12, 88, 341]}}))
    assert parts == ['id:12', ',', 'id:88', ',', 'id:341'], parts
    query, _ = parse_sorted_query(Item, parts)
    sql, subvals = query.clause()
    assert sql.count('items.id=?') == 3, sql
    assert ' or ' in sql, sql
    assert subvals == [12, 88, 341], subvals


def _client():
    server.app.testing = True
    # _reject_foreign_host() checks Host against the loopback origin, so the
    # test client has to speak as that origin or every request is a 403.
    server.app.config['SERVER_NAME'] = f'localhost:{server.PORT}'
    return server.app.test_client()


def test_preview_and_apply_share_a_scope():
    """Same scope in, same query out of both halves of each pair."""
    client = _client()
    scope = {'scope': {'ids': [12, 88]}}
    seen = []

    libops.preview_remove = lambda q: seen.append(q) or [{'id': 12}, {'id': 88}]
    libops.remove = lambda q, delete_files: seen.append(q)
    libops.preview_modify = lambda f, v, q: seen.append(q) or []
    libops.apply_modify = lambda f, v, q: seen.append(q) or 0

    for url, body in (
        ('/library/remove/preview', scope),
        # remove previews again internally to check `expect`, so it appends
        # the query twice — both are the query it is about to act on.
        ('/library/remove', {**scope, 'expect': 2}),
        ('/library/modify/preview', {**scope, 'field': 'artist', 'value': 'x'}),
        ('/library/modify', {**scope, 'field': 'artist', 'value': 'x'}),
    ):
        r = client.post(url, json=body)
        assert r.status_code == 200, (url, r.status_code, r.get_json())

    assert seen and len(set(seen)) == 1, seen
    assert seen[0] == 'id:12 , id:88', seen[0]


def test_bad_scope_is_a_400():
    """Not a 500, and not a silently-widened query."""
    client = _client()
    for url, body in (
        ('/library/remove/preview', {'scope': {'ids': []}}),
        ('/library/remove', {'scope': {'ids': list(range(999))}, 'expect': 1}),
        ('/library/modify', {'scope': {'ids': []}, 'field': 'artist', 'value': 'x'}),
        ('/library/update', {'scope': {'ids': []}}),
        ('/library/write', {'scope': {'ids': []}}),
        ('/artwork/start', {'action': 'fetch', 'scope': {'ids': []}}),
        ('/convert/start', {'scope': {'ids': []}}),
        ('/sync/start', {'kind': 'mbsync', 'scope': {'ids': []}}),
    ):
        r = client.post(url, json=body)
        assert r.status_code == 400, (url, r.status_code, r.get_json())
        assert r.get_json()['ok'] is False, url

    # An empty body is still "no scope" (the legacy default), not an error —
    # /library/remove is the one that refuses it, and it already did.
    assert client.post('/library/remove', json={'expect': 0}).status_code == 400


def _library(count):
    """A fresh library of `count` real files under the music folder."""
    lib = importsession.get_library()
    for item in lib.items():
        item.remove()
    shutil.rmtree(MUSIC, ignore_errors=True)
    MUSIC.mkdir()
    source = TMP / 'tone.mp3'
    if not source.exists():
        subprocess.run(
            ['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'sine=duration=1',
             str(source)], check=True)
    ids, paths = [], []
    for n in range(count):
        path = MUSIC / f'track{n}.mp3'
        shutil.copy(source, path)
        tags = MediaFile(path)
        tags.title = f'Track {n}'
        tags.save()
        ids.append(lib.add(Item.from_path(os.fsencode(path))))
        paths.append(path)
    return ids, paths


def _titles():
    return sorted(i.title for i in importsession.get_library().items())


def _retag(path, title):
    tags = MediaFile(path)
    tags.title = title
    tags.save()
    # beets skips files whose mtime is not newer than the one it stored.
    later = path.stat().st_mtime + 10
    os.utime(path, (later, later))


def test_remove_for_real():
    client = _client()
    for delete_files in (False, True):
        for by in ('ids', 'query'):
            ids, paths = _library(3)
            scope = ({'ids': ids[:2]} if by == 'ids'
                     else {'query': 'title::"Track [01]"'})
            r = client.post('/library/remove', json={
                'scope': scope, 'expect': 2, 'delete_files': delete_files})
            assert r.status_code == 200, (r.status_code, r.get_data())
            assert r.get_json()['removed'] == 2
            assert _titles() == ['Track 2'], _titles()
            assert [p.exists() for p in paths] == [
                not delete_files, not delete_files, True]

    ids, _ = _library(3)
    r = client.post('/library/remove', json={'scope': {'ids': ids}, 'expect': 2})
    assert r.status_code == 409 and len(_titles()) == 3


def test_update_and_write_for_real():
    client = _client()
    ids, paths = _library(3)
    _retag(paths[0], 'Edited outside')
    _retag(paths[1], 'Out of scope')
    scope = {'ids': [ids[0]]}

    r = client.post('/library/update', json={'scope': scope})
    assert r.status_code == 200, (r.status_code, r.get_data())
    assert any('Edited outside' in line for line in r.get_json()['output'])
    assert 'Track 0' in _titles(), 'a preview must not store'

    r = client.post('/library/update', json={'scope': scope, 'pretend': False})
    assert r.status_code == 200, (r.status_code, r.get_data())
    assert _titles() == ['Edited outside', 'Track 1', 'Track 2'], _titles()

    item = importsession.get_library().get_item(ids[2])
    item.title = 'From the library'
    item.store()
    r = client.post('/library/write',
                    json={'scope': {'ids': [ids[2]]}, 'pretend': False})
    assert r.status_code == 200, (r.status_code, r.get_data())
    assert MediaFile(paths[2]).title == 'From the library'


def test_update_refuses_a_missing_music_folder():
    """The unplugged drive: beets itself would drop every track."""
    client = _client()
    _library(3)
    away = TMP / 'unplugged'
    MUSIC.rename(away)
    try:
        for leftover in (None, [], ['.DS_Store']):
            if leftover is not None:
                MUSIC.mkdir(exist_ok=True)
                for name in leftover:
                    (MUSIC / name).touch()
            for pretend in (True, False):
                r = client.post('/library/update', json={'pretend': pretend})
                assert r.status_code == 400, (r.status_code, r.get_data())
                assert r.get_json()['code'] == 'update.folder_unavailable'
                assert len(_titles()) == 3
    finally:
        shutil.rmtree(MUSIC, ignore_errors=True)
        away.rename(MUSIC)


def test_update_confirms_many_missing_files():
    client = _client()
    few = libops.MAX_UNCONFIRMED_MISSING
    ids, paths = _library(few + 3)
    for path in paths[:few + 1]:
        path.unlink()

    r = client.post('/library/update', json={})
    assert r.get_json()['missing'] == few + 1
    assert r.get_json()['needs_confirm'] is True
    for body in ({}, {'expect_missing': few}, {'expect_missing': True}):
        r = client.post('/library/update', json={'pretend': False, **body})
        assert r.status_code == 409, (body, r.status_code, r.get_data())
        assert r.get_json()['values'] == {'count': few + 1}
        assert len(_titles()) == few + 3

    r = client.post('/library/update',
                    json={'pretend': False, 'expect_missing': few + 1})
    assert r.status_code == 200, (r.status_code, r.get_data())
    assert len(_titles()) == 2

    # A few deleted files are ordinary housekeeping and need no number...
    _, paths = _library(3)
    paths[0].unlink()
    r = client.post('/library/update', json={'pretend': False})
    assert r.status_code == 200 and len(_titles()) == 2

    # ...but a number that was sent has to still be true.
    _, paths = _library(3)
    paths[0].unlink()
    r = client.post('/library/update',
                    json={'pretend': False, 'expect_missing': 0})
    assert r.status_code == 409 and len(_titles()) == 3


def test_files_vanishing_mid_update_are_kept():
    """A drive pulled between the count and beets' own walk."""
    client = _client()
    _, paths = _library(3)
    real = libops._update_items

    def unplug_then_update(*args):
        for path in paths:
            path.rename(path.with_suffix('.gone'))
        real(*args)

    libops._update_items = unplug_then_update
    try:
        r = client.post('/library/update', json={'pretend': False})
    finally:
        libops._update_items = real
    assert r.status_code == 409, (r.status_code, r.get_data())
    assert r.get_json()['code'] == 'update.files_vanished'
    assert len(_titles()) == 3


def test_sync_calls_match_beets():
    """sync.py calls mbsync's methods directly, so their signature has to be
    the installed beets'. A query matching nothing keeps this off the network."""
    from beetsplug.mbsync import MBSyncPlugin
    importsession.get_library()
    real = sync._plugin
    sync._plugin = lambda name: MBSyncPlugin()
    try:
        sync._run(jobs.Job('mbsync', query='title:no-such-track'))
    finally:
        sync._plugin = real


def main():
    # These first: the scope test below replaces libops.remove with a stub.
    test_remove_for_real()
    test_update_and_write_for_real()
    test_update_refuses_a_missing_music_folder()
    test_update_confirms_many_missing_files()
    test_files_vanishing_mid_update_are_kept()
    test_scope_query()
    test_ids_become_an_or_query()
    test_preview_and_apply_share_a_scope()
    test_bad_scope_is_a_400()
    test_sync_calls_match_beets()
    shutil.rmtree(TMP)
    print('ok')


if __name__ == '__main__':
    main()
