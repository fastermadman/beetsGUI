#!/usr/bin/env python3
"""
The shapes in contracts/ are what Python really sends (#237): the same example
files the TypeScript types come from, a real /library/tracks row from a
throwaway library, and a real job summary.

Run: ~/.local/pipx/venvs/beets/bin/python test_contracts.py
Needs ffmpeg, and jsonschema (pip install jsonschema).
"""
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

# Before anything imports beets: the real config and library are never touched.
TMP = Path(tempfile.mkdtemp(prefix='beetsgui-contracts-'))
(TMP / 'config.yaml').write_text(
    f'directory: {TMP / "music"}\nlibrary: {TMP / "library.db"}\n')
os.environ['BEETSDIR'] = str(TMP)
os.environ['BEETSGUI_SUPPORT_DIR'] = str(TMP / 'support')

from jsonschema import Draft202012Validator

from beets.library import Item, Library

import jobs
import server

CONTRACTS = Path(__file__).parent / 'contracts'


def check(name, value):
    schema = json.loads((CONTRACTS / f'{name}.schema.json').read_text())
    Draft202012Validator.check_schema(schema)
    Draft202012Validator(schema).validate(value)


def test_examples():
    shapes = sorted(p.name.split('.')[0] for p in CONTRACTS.glob('*.schema.json'))
    examples = sorted(p.stem for p in (CONTRACTS / 'examples').glob('*.json'))
    assert shapes == examples, f'one example per shape: {shapes} != {examples}'
    for name in shapes:
        check(name, json.loads((CONTRACTS / 'examples' / f'{name}.json').read_text()))


def test_real_track():
    audio = TMP / 'music' / 'one.flac'
    audio.parent.mkdir()
    subprocess.run(['ffmpeg', '-v', 'error', '-f', 'lavfi', '-i', 'anullsrc',
                    '-t', '1', str(audio)], check=True)
    lib = Library(str(TMP / 'library.db'), str(TMP / 'music'))
    item = Item.from_path(os.fsencode(audio))
    lib.add(item)   # a single: album_id is null, and no key is tagged

    reply = server.app.test_client().get(
        '/library/tracks', base_url=f'http://localhost:{server.PORT}').get_json()
    assert reply['total'] == 1, reply
    check('track', reply['tracks'][0])


def test_real_job():
    check('job', jobs.Job('import').summary())


if __name__ == '__main__':
    try:
        for name, test in list(globals().items()):
            if name.startswith('test_'):
                test()
                print(f'ok {name}')
    finally:
        shutil.rmtree(TMP, ignore_errors=True)
