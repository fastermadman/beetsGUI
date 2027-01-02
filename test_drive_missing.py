#!/usr/bin/env python3
"""
A missing music drive is said so, at once, and never prompts (#181).

Runs the app in-process against a throwaway BEETSDIR whose library and music
folders point into a "drive" that is not there yet.

Run: ~/.local/pipx/venvs/beets/bin/python test_drive_missing.py
"""
import builtins
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

tmp = Path(tempfile.mkdtemp(prefix='beetsgui-drive-'))
drive = tmp / 'drive'
os.environ['BEETSDIR'] = str(tmp / 'beets')
os.environ['BEETSGUI_SUPPORT_DIR'] = str(tmp / 'support')
(tmp / 'beets').mkdir()
(tmp / 'beets' / 'config.yaml').write_text(
    f'directory: {drive / "music"}\nlibrary: {drive / "db" / "library.db"}\n')

sys.path.insert(0, str(Path(__file__).parent))
import beetspaths
import server


def refused(client, method, url, path):
    start = time.monotonic()
    r = client.open(url, method=method, json={} if method == 'POST' else None,
                    base_url=f'http://localhost:{server.PORT}')
    assert time.monotonic() - start < 2, url
    data = r.get_json()
    assert r.status_code == 503, (url, r.status_code, data)
    assert data['code'] == 'library.unavailable' and not data['ok'], (url, data)
    assert data['values'] == {'path': str(path)}, (url, data)


def get(client, url):
    return client.get(url, base_url=f'http://localhost:{server.PORT}')


def main():
    def no_prompt(*a):
        raise AssertionError('something waited for input')
    builtins.input = no_prompt
    client = server.app.test_client()

    for url in ('/library', '/library/albums', '/library/tracks',
                '/library/artists', '/duplicates', '/info/stats', '/waveform/1'):
        refused(client, 'GET', url, drive / 'db')
    for url in ('/library/count', '/import/start', '/artwork/start',
                '/convert/start', '/sync/start', '/fingerprint/start',
                '/retag/start', '/traktor/scan/start'):
        refused(client, 'POST', url, drive / 'db')
    status = get(client, '/status').get_json()
    assert status['library_unavailable']['values']['path'] == str(drive / 'db')
    assert not drive.exists(), 'nothing may be created on a missing drive'

    # Plugged in, still the same process. A new library has no music folder
    # yet, and that is not a missing drive.
    (drive / 'db').mkdir(parents=True)
    assert get(client, '/library').status_code == 200
    assert get(client, '/status').get_json()['library_unavailable'] is None
    assert get(client, '/info/stats').status_code == 200

    # The music on its own drive, which goes away after beets has opened the
    # library. A stand-in for /Volumes: tests never touch the real one.
    volumes = tmp / 'Volumes'
    (volumes / 'Music').mkdir(parents=True)
    beetspaths.VOLUMES = str(volumes)
    (tmp / 'beets' / 'config.yaml').write_text(
        f'directory: {volumes / "Music" / "beets"}\n'
        f'library: {drive / "db" / "library.db"}\n')
    server._resolve_config_key.cache_clear()
    assert get(client, '/info/stats').status_code == 200
    (volumes / 'Music').rmdir()
    refused(client, 'GET', '/library', volumes / 'Music' / 'beets')

    print('missing drive: refused at once, no prompt, back without restart - ok')


if __name__ == '__main__':
    try:
        main()
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
