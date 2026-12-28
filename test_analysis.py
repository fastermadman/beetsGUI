#!/usr/bin/env python3
"""
Waveforms in the background (#239): every track gets one, the same sound is
read once, a stopped run continues, and no music file is written to.

Needs ffmpeg and a built engine/peaks:
  cargo build --release --manifest-path engine/Cargo.toml -p peaks -p keytempo

Run: ~/.local/pipx/venvs/beets/bin/python test_analysis.py
"""
import hashlib
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

tmp = Path(tempfile.mkdtemp(prefix='beetsgui-analysis-'))
music = tmp / 'music'
os.environ.update(BEETSDIR=str(tmp / 'beets'), BEETSGUI_NO_OPEN='1',
                  BEETSGUI_SUPPORT_DIR=str(tmp / 'support'))
(tmp / 'beets').mkdir()
(tmp / 'beets' / 'config.yaml').write_text(
    f'directory: {music}\nlibrary: {tmp / "beets" / "library.db"}\n')

import analysis          # noqa: E402  (after the environment is set)
import server            # noqa: E402
from beets.library import Item, Library   # noqa: E402
from mediafile import MediaFile           # noqa: E402


def make(name, *codec, freq=440):
    path = music / name
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
                    f'sine=frequency={freq}:duration=3', '-ac', '2', *codec,
                    str(path)], check=True)
    return path


def digest():
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(music.iterdir())}


def main():
    assert analysis.peaks_program() and analysis._program('keytempo'), \
        'build the engine first, see the docstring'
    music.mkdir()
    good = [make('a.wav'), make('a.aiff'), make('b.flac', freq=500),
            make('c.mp3', freq=600), make('d.m4a', freq=700),
            make('e.m4a', '-c:a', 'alac', freq=800)]
    # A kind of WAV the decoder does not take.
    broken = make('broken.wav', '-c:a', 'adpcm_ms', freq=950)
    gone = make('gone.flac', freq=900)

    lib = Library(str(tmp / 'beets' / 'library.db'), directory=str(music))
    ids = {}
    for path in [*good, broken, gone]:
        item = Item(path=os.fsencode(path), title=path.stem, format=path.suffix)
        lib.add(item)
        ids[path.name] = item.id
    lib._close()
    gone.unlink()
    before = digest()

    analysis._library = server.get_library_db_path
    analysis._resolve = server.resolve_item_path
    real_read, reads = analysis.audiosig.read, []
    analysis.audiosig.read = lambda p: reads.append(Path(p).name) or real_read(p)

    # Stopped after two tracks, then started again.
    real_process, seen = analysis.process, []

    def two_then_stop(path, kind='overview'):
        seen.append(path)
        if len(seen) == 2:
            analysis.set_paused(True)
        return real_process(path, kind)
    analysis.process = two_then_stop
    analysis.run_pass()
    analysis.process = real_process
    assert len(seen) == 2 and analysis.status()['state'] == 'paused'
    first = list(reads)
    analysis.set_paused(False)
    analysis.run_pass()
    status = analysis.status()
    assert (status['total'], status['done'], status['failed'], status['unreadable']) \
        == (8, 6, 1, 1), status
    assert all(reads.count(name) == 1 for name in first), reads
    print('stops, continues, and counts every track - ok')

    reads.clear()
    analysis.run_pass()
    assert reads == [], reads
    with analysis._db() as con:
        rows = con.execute("SELECT sig, data FROM waveforms").fetchall()
    # a.wav and a.aiff are one sound.
    assert len(rows) == 5, len(rows)
    assert all(data[:6] == b'SGWV\x01\x00' for _, data in rows)
    print('nothing is read twice, the same sound is stored once - ok')

    assert digest() == before, 'a music file was written to'

    # New tags: read for the signature again, but not analysed again.
    media = MediaFile(str(music / 'b.flac'))
    media.title = 'Another title'
    media.save()
    real_run = analysis.subprocess.run
    analysis.subprocess.run = lambda *a, **k: (_ for _ in ()).throw(AssertionError(a))
    try:
        analysis.run_pass()
    finally:
        analysis.subprocess.run = real_run
    assert reads == ['b.flac'], reads
    print('rewritten tags keep the waveform - ok')

    client = server.app.test_client()
    base = f'http://localhost:{server.PORT}'

    def get(url):
        return client.get(url, base_url=base)

    heard = get(f'/keytempo/{ids["c.mp3"]}').get_json()
    assert heard['ok'] and heard['producer'] == analysis.PRODUCER, heard
    assert 0 <= heard['key_confidence'] <= 1 and 0 <= heard['bpm_confidence'] <= 1
    with analysis._db() as con:
        kept = con.execute('SELECT COUNT(*) FROM keytempo WHERE failed IS NULL').fetchone()[0]
    assert kept == 5, kept
    real_run = analysis.subprocess.run
    analysis.subprocess.run = lambda *a, **k: (_ for _ in ()).throw(AssertionError(a))
    try:
        analysis.run_pass()
    finally:
        analysis.subprocess.run = real_run
    assert digest()['a.wav'] == before['a.wav']
    print('key and tempo once per sound, kept with confidence - ok')

    over = get(f'/waveform/{ids["c.mp3"]}')
    full = get(f'/waveform/{ids["c.mp3"]}?detail=1')
    assert over.status_code == full.status_code == 200
    frames, columns = struct.unpack_from('<QI', full.data, 12)
    assert columns == -(-frames * 150 // 44100) and len(full.data) == 24 + 4 * columns
    assert get(f'/waveform/{ids["broken.wav"]}').get_json()['reason'] == 'failed'
    assert get(f'/waveform/{ids["gone.flac"]}').get_json()['reason'] == 'unreadable'
    assert get('/waveform/9999').status_code == 404
    assert client.post('/analysis/pause', json={}, base_url=base).get_json()['state'] == 'paused'
    assert client.post('/analysis/resume', json={}, base_url=base).get_json()['state'] == 'idle'
    assert client.post('/analysis/pause', base_url=base, headers={
        'Origin': 'http://example.com'}).status_code == 403
    print('served, detail on demand, pause over HTTP - ok')

    # 10,000 overviews of the largest size there is.
    (tmp / 'size').mkdir()
    os.environ['BEETSGUI_SUPPORT_DIR'] = str(tmp / 'size')
    blob = os.urandom(24 + 4 * 1000)
    with analysis._db() as con:
        for i in range(10000):
            sig = f'flac:{i:064x}'
            con.execute('INSERT INTO waveforms VALUES (?, ?, ?)', (sig, 'overview', blob))
            path = f'/Volumes/Music/Artist {i}/Album/{i:05} A track title.flac'.encode()
            con.execute('INSERT INTO files VALUES (?, ?, ?, ?, NULL)', (path, 1, 1, sig))
    size = sum(p.stat().st_size for p in (tmp / 'size').iterdir())
    assert size < 50_000_000, size
    print(f'10,000 tracks take {size / 1e6:.0f} MB - ok')
    with analysis._db() as con:
        con.executemany('INSERT INTO keytempo VALUES (?, ?, ?, ?, ?, ?, NULL)',
                        [(f'flac:{i:064x}', analysis.PRODUCER, '8A', 0.5, 124.0, 0.5)
                         for i in range(10000)])
    size = sum(p.stat().st_size for p in (tmp / 'size').iterdir())
    assert size < 52_000_000, size
    print(f'with key and tempo, {size / 1e6:.0f} MB - ok')


if __name__ == '__main__':
    try:
        main()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
