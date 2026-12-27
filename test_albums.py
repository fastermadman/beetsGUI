#!/usr/bin/env python3
"""
Album grid data (#143): paged /library/albums and /art thumbnails, against a
throwaway BEETSDIR and cache folder, never the real library.

Run: ~/.local/pipx/venvs/beets/bin/python test_albums.py
Needs ffmpeg to make the test images.
"""
import json
import os
import subprocess
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix='beetsgui-albums-'))
BEETSDIR, MUSIC, CACHE = TMP / 'beets', TMP / 'music', TMP / 'cache'
BEETSDIR.mkdir()
MUSIC.mkdir()
(BEETSDIR / 'config.yaml').write_text(
    f'directory: {MUSIC}\nlibrary: {BEETSDIR / "library.db"}\nplugins: []\n')
os.environ['BEETSDIR'] = str(BEETSDIR)
os.environ['BEETSGUI_CACHE_DIR'] = str(CACHE)

import server  # noqa: E402  (after BEETSDIR is set)
from beets.library import Item, Library  # noqa: E402

HOST = {'base_url': f'http://127.0.0.1:{server.PORT}'}
client = server.app.test_client()


def get(url, status=200, **params):
    r = client.get(url, query_string=params, **HOST)
    assert r.status_code == status, (url, params, r.status_code, r.data[:300])
    return r


def albums(scope=None, **params):
    if scope is not None:
        params['scope'] = json.dumps(scope)
    return get('/library/albums', **params).get_json()


def image(path, width, height, color='red'):
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        ['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi',
         '-i', f'color=c={color}:s={width}x{height}', '-frames:v', '1', str(path)],
        check=True)


def width_of(data):
    probe = TMP / 'probe.jpg'
    probe.write_bytes(data)
    return int(subprocess.run(
        ['ffprobe', '-v', 'error', '-show_entries', 'stream=width',
         '-of', 'csv=p=0', str(probe)],
        check=True, capture_output=True, text=True).stdout)


def build():
    """Seven albums with equal years and added times, so only the id
    tie-breaker keeps pages apart. Album 1 has art, album 2's art is gone."""
    lib = Library(str(BEETSDIR / 'library.db'), str(MUSIC))
    ids = []
    for n in range(1, 8):
        items = [Item(path=str(MUSIC / f'a{n}' / f'{t}.{fmt.lower()}').encode(),
                      title=f't{t}', album=f'Album {n}', albumartist='Same',
                      artist='Same', year=2000, label='Lbl', format=fmt)
                 for t, fmt in enumerate(['FLAC', 'MP3', 'FLAC'] if n == 1
                                         else ['AIFF'], 1)]
        album = lib.add_album(items)
        album.added = 100.0
        album.store(inherit=False)
        ids.append((album.id, [i.id for i in items]))
    art = MUSIC / 'a1' / 'cover.png'
    image(art, 900, 900)
    for n, path in ((1, art), (2, MUSIC / 'a2' / 'gone.jpg')):
        album = lib.get_album(ids[n - 1][0])
        album.artpath = str(path).encode()
        album.store(inherit=False)
    lib._close()
    return ids, art


def snapshot():
    return sorted((str(p), p.stat().st_mtime_ns) for p in MUSIC.rglob('*'))


def main():
    ids, art = build()
    # If `beet` can't be run, the server falls back to ~/.config/beets. Stop
    # here rather than read the real library.
    assert server.get_library_db_path() == str(BEETSDIR / 'library.db'), \
        server.get_library_db_path()
    before = snapshot()
    album_ids = [a for a, _ in ids]

    # Fields.
    first = albums(sort='added')['albums'][0]
    assert first == {'id': album_ids[0], 'title': 'Album 1', 'albumartist': 'Same',
                     'year': 2000, 'label': 'Lbl', 'added': 100.0,
                     'format': 'FLAC + MP3', 'track_count': 3,
                     'has_art': True}, first

    # Paging is stable and complete for every sort, both ways.
    for sort in ('added', 'artist', 'year'):
        for direction in ('asc', 'desc'):
            seen = []
            for offset in (0, 3, 6):
                page = albums(sort=sort, dir=direction, limit=3, offset=offset)
                assert page['total'] == 7, page
                seen += [a['id'] for a in page['albums']]
            assert sorted(seen) == album_ids, (sort, direction, seen)
            again = albums(sort=sort, dir=direction, limit=7)['albums']
            assert [a['id'] for a in again] == seen, (sort, direction)
    assert [a['has_art'] for a in albums(sort='added')['albums']] == \
        [True] + [False] * 6, 'no art, and art missing from disk, are both False'

    # Both scope forms; a partial match still counts the whole album.
    by_query = albums({'query': 'format:MP3'})
    assert [a['id'] for a in by_query['albums']] == [album_ids[0]], by_query
    assert by_query['albums'][0]['track_count'] == 3
    by_ids = albums({'ids': [ids[2][1][0], ids[4][1][0]]})
    assert [a['id'] for a in by_ids['albums']] == [album_ids[2], album_ids[4]]
    assert by_ids['total'] == 2
    assert albums({'query': 'album:nothing'}) == {'ok': True, 'albums': [], 'total': 0}
    assert albums(offset=99)['albums'] == []
    for params in ({'scope': 'not json'}, {'scope': '[1]'},
                   {'scope': '{"ids": []}'}, {'limit': 'x'}):
        get('/library/albums', 400, **params)

    # Thumbnails: made once, then served from the cache.
    url = f'/art/{album_ids[0]}'
    runs = []
    real_run = server.thumbs.subprocess.run
    server.thumbs.subprocess.run = lambda *a, **k: runs.append(1) or real_run(*a, **k)
    try:
        small = get(url, size=200)
        assert small.mimetype == 'image/jpeg' and width_of(small.data) == 200
        runs.clear()  # width_of() goes through the same patched run()
        assert get(url, size=200).data == small.data
        assert not runs, 'the second request ran ffmpeg again'
        assert width_of(get(url, size=600).data) == 600
    finally:
        server.thumbs.subprocess.run = real_run
    assert len(list((CACHE / 'thumbs').iterdir())) == 2
    assert get(url).data == art.read_bytes(), 'no size still gives the original'
    assert snapshot() == before, 'a request wrote inside the library directory'

    # Changed art gets a new thumbnail and the old one goes. Small art is
    # not scaled up.
    image(art, 120, 120, 'blue')
    assert width_of(get(url, size=200).data) == 120
    assert len(list((CACHE / 'thumbs').glob(f'{album_ids[0]}-200-*'))) == 1

    art.write_bytes(b'not an image')
    get(url, 404, size=200)
    assert not list((CACHE / 'thumbs').glob('*.tmp'))
    for size in ('201', 'big', ''):
        get(url, 400, size=size)
    get(f'/art/{album_ids[2]}', 404, size=200)
    print('ok')


if __name__ == '__main__':
    main()
