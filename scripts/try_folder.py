#!/usr/bin/env python3
"""
What Segue would make of your own files, without clicking through them: copies a
folder's audio to a throwaway place, imports it the way Add music does, with a
real MusicBrainz lookup, and lists what came out. The folder is only read.

Run: bash scripts/check.sh try <folder>
"""
import json
import shutil
import sys
import tempfile
import threading
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE))
import parked
from importsession import AUDIO_SUFFIXES
from test_importsession import BASE, run, start_server, stop_server


def get(path):
    with urllib.request.urlopen(f'{BASE}{path}') as reply:
        return json.load(reply)


def main(folder):
    source = Path(folder).expanduser().resolve()
    if not source.is_dir():
        raise SystemExit(f'STOP: no folder {source}')
    files = [p for p in source.rglob('*')
             if p.suffix.lower() in AUDIO_SUFFIXES and not p.name.startswith('.')]
    if not files:
        raise SystemExit(f'STOP: no audio files in {source}')
    tmp = Path(tempfile.mkdtemp(prefix='segue-try-'))
    proc = None
    try:
        for file in files:
            to = tmp / 'download' / file.relative_to(source)
            to.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(file, to)
        (tmp / 'beets').mkdir()
        (tmp / 'beets' / 'config.yaml').write_text(
            f'directory: {tmp / "library"}\nlibrary: {tmp / "beets" / "library.db"}\n'
            'plugins: [musicbrainz]\nimport:\n  write: no\n')
        proc = start_server(tmp / 'beets')
        threading.Thread(target=proc.stderr.read, daemon=True).start()
        print(f'Reading {len(files)} files (copies; your folder is not changed)…', flush=True)
        events = list(run(tmp / 'download', mode='auto'))
        summary = events[-1]['summary']
        n = summary['files']
        print(f"{n['found']} found: {n['imported']} in, {n['parked']} asked about, "
              f"{n['skipped']} skipped, {n['failed']} failed\n")
        for t in sorted(get('/library/tracks')['tracks'], key=lambda t: (t['artist'], t['album'], t['title'])):
            print(f"  {t['artist']} – {t['title']}  [{t['album']}]")
        notes = [e for e in get(f"/import/runs/{summary['run']}")['entries']
                 if e['code'] and not e['code'].startswith('import.imported')]
        if notes:
            print('\nNot added:')
            for e in notes:
                print('  ' + parked.MESSAGES[e['code']].format(**e['values']))
    finally:
        if proc:
            stop_server(proc)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main(sys.argv[1])
