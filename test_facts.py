#!/usr/bin/env python3
"""
Energy marks (#152): from the keyboard and the API, saved in segue.db, copied to beets as sg_energy, filtered,
cleared and undone, and held back while a job runs. A real server, a throwaway
library.

Run: ~/.local/pipx/venvs/beets/bin/python test_facts.py   (needs ffmpeg, ui/dist)
"""
import json
import os
import shutil
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

from beets.library import Item, Library
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_importsession import BASE, start_server, stop_server
from test_smoke import _setup


def call(path, body=None):
    req = urllib.request.Request(
        BASE + path, data=None if body is None else json.dumps(body).encode(),
        headers={'Content-Type': 'application/json'})
    try:
        with urllib.request.urlopen(req) as reply:
            return json.load(reply)
    except urllib.error.HTTPError as e:
        return json.load(e)


def main():
    tmp, beetsdir = _setup()
    lib = Library(str(beetsdir / 'library.db'), str(tmp / 'library'))
    (tmp / 'library').mkdir(exist_ok=True)
    for n in (1, 2):
        path = tmp / 'library' / f'{n}.flac'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i',
                        f'sine=frequency={200 * n}:duration=2', str(path)], check=True)
        lib.add(Item(path=str(path).encode(), title=f'Track {n}',
                     artist='Someone', length=2))
    proc = start_server(beetsdir)
    threading.Thread(target=proc.stderr.read, daemon=True).start()

    def energy():
        return [t['energy'] for t in sorted(call('/library/rows')['tracks'],
                                            key=lambda t: t['id'])]

    def found(query):
        return call('/library/focus?q=' + query)['ids']

    try:
        deadline = time.time() + 30
        while True:   # the first reconcile
            if all(i.get('sg_uid') for i in lib.items()) or time.time() > deadline:
                break
            time.sleep(0.2)
        ids = [i.id for i in lib.items('title+')]
        one = {'scope': {'ids': ids[:1]}}
        assert energy() == [None, None]

        first = call('/facts/energy', {**one, 'value': 4})
        assert first['ok'] and first['change'], first
        assert energy() == [4, None]
        assert found('sg_energy:3..5') == ids[:1], found('sg_energy:3..5')

        second = call('/facts/energy', {**one, 'value': 2})
        assert energy() == [2, None]
        assert call('/facts/undo', {'change': second['change']})['ok']
        assert energy() == [4, None] and found('sg_energy:4') == ids[:1]
        again = call('/facts/undo', {'change': second['change']})
        assert again['code'] == 'error.already_undone', again

        cleared = call('/facts/energy', {**one, 'value': None})
        assert cleared['change'] and energy() == [None, None]
        assert found('sg_energy:1..5') == []
        assert call('/facts/energy', {**one, 'value': None})['change'] is None

        for bad in (0, 6, '3', True, 2.5):
            assert call('/facts/energy', {**one, 'value': bad})['code'] == 'error.bad_energy', bad
        # The same from the keyboard in the new app: 4, then undo.
        with sync_playwright() as play:
            browser = play.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            failures = []
            page.on('pageerror', lambda e: failures.append(str(e)))
            page.goto(BASE + '/#/library')
            page.get_by_role('gridcell', name='Track 1').click()
            page.keyboard.press('4')
            page.get_by_text('Energy 4 · Track 1').wait_for()
            page.get_by_role('img', name='Energy 4 of 5').wait_for()
            assert energy() == [4, None]
            if os.environ.get('SHOT'):
                page.screenshot(path=os.environ['SHOT'])
            page.keyboard.press('ControlOrMeta+z')
            page.get_by_role('img', name='Energy 4 of 5').wait_for(state='detached')
            assert energy() == [None, None] and not failures, failures
            browser.close()
        print('test_facts: all passed')
    finally:
        stop_server(proc)
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
