#!/usr/bin/env python3
"""
Adding music and the Inbox in the new app (#142, #140), in a real browser: a folder is
read, the sure record lands by itself, the unsure one is answered with one key,
a second copy is asked about, and the sheet and the Inbox hold 40 % longer words in both
themes.

Run: ~/.local/pipx/venvs/beets/bin/python test_add.py
Needs ui/dist (npm --prefix ui run build), ffmpeg and Playwright's Chromium.
"""
import os
import shutil
import sys
import threading
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_importsession import BASE, albums_in, make_album, start_server, stop_server
from test_parts import PROBLEMS
from test_smoke import _setup


def main():
    if not shutil.which('ffmpeg'):
        raise SystemExit('ffmpeg needed to generate test audio')
    if not (HERE / 'ui' / 'dist' / 'index.html').is_file():
        raise SystemExit('build the page first: npm --prefix ui run build')
    shots = os.environ.get('SHOTS')

    tmp, beetsdir = _setup()
    proc = start_server(beetsdir)
    threading.Thread(target=proc.stderr.read, daemon=True).start()
    errors = []
    try:
        src = tmp / 'incoming'
        make_album(src / 'first' / 'sure', 'Canonical Artist', 'Canonical Album',
                   ['Canonical 1', 'Canonical 2'])
        make_album(src / 'first' / 'unsure', '', 'Pending Album', ['One'])
        make_album(src / 'again', 'Canonical Artist', 'Canonical Album',
                   ['Canonical 1', 'Canonical 2'], ext='flac')

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            page.on('pageerror', lambda e: errors.append(str(e)))
            def says(text):
                try:
                    page.wait_for_selector(f'main >> text={text}', timeout=15000)
                except Exception:
                    print('WAITED FOR', text, '\nPAGE:', page.inner_text('main'), errors)
                    print(urllib.request.urlopen(f'{BASE}/parked').read()[:3000])
                    print(urllib.request.urlopen(f'{BASE}/import/latest').read())
                    raise SystemExit(1)
            shot = lambda name: shots and page.screenshot(path=f'{shots}/{name}.png')

            def fits(name):
                for theme in ('dark', 'light'):
                    page.evaluate('t => document.documentElement.dataset.theme = t', theme)
                    found = page.evaluate(PROBLEMS)
                    assert not found, (name, theme, found)

            def read(folder):
                page.click('.bar >> button:has-text("Add music")')
                page.fill('.sheet label:has-text("Or type a path") input', str(folder))
                page.press('.sheet label:has-text("Or type a path") input', 'Enter')
                page.wait_for_selector('.sheet', state='detached')
                assert page.url.endswith('#/inbox'), page.url

            page.goto(f'{BASE}/#/library')
            page.wait_for_selector('.bar')
            read(src / 'first')
            says('1 record needs you')
            says('3 files read: 2 in your library, 1 waiting for you, 0 skipped, 0 could not be added')
            says('Imported as Canonical Artist – Canonical Album.')
            assert page.text_content('.sidebar .badge') == '1'
            assert [a for _, a in albums_in(beetsdir)] == ['Canonical Album']
            shot('done')
            page.click('main >> text=Everything it read')
            page.wait_for_selector('.sheet li')
            page.wait_for_timeout(200)   # Escape is listened for after the first paint
            page.keyboard.press('Escape')
            page.wait_for_selector('.sheet', state='detached')

            # One key: Enter takes the suggestion.
            page.click('main >> text=Answer')
            says('Which is Pending Album?')
            says('Becomes')
            shot('needs')
            page.evaluate('document.activeElement.blur()')
            page.keyboard.press('Enter')
            says('Nothing needs you')
            page.wait_for_selector('.sidebar .badge', state='detached')
            assert len(albums_in(beetsdir)) == 2, albums_in(beetsdir)

            # Find finds music too, and choosing it opens the Library.
            page.keyboard.press('Control+k')
            page.fill('.find input', 'canonical 2')
            page.wait_for_selector('.find li button:has-text("Canonical Artist – Canonical 2")')
            page.press('.find input', 'Enter')
            page.wait_for_selector('.player')
            assert page.url.endswith('#/library'), page.url

            # A better copy of the sure record: asked, and replacing is confirmed.
            page.click('.sidebar >> text=Library')
            read(src / 'again')
            says('1 record needs you')
            page.click('main >> text=Answer')
            says('You already have Canonical Album')
            shot('duplicate')
            page.click('.question >> text=Replace the old one')
            says('This cannot be undone.')
            page.click('.sheet >> text=Cancel')
            page.evaluate('document.activeElement.blur()')
            page.keyboard.press('s')
            says('Nothing needs you')
            assert len(albums_in(beetsdir)) == 2, albums_in(beetsdir)

            # Longer words, with a question open and then the Add music screen.
            make_album(src / 'long', '', 'Another Album', ['Two'])
            page.click('.sidebar >> text=Library')
            read(src / 'long')
            says('1 record needs you')
            page.goto(f'{BASE}/?longer#/inbox')
            page.wait_for_selector('.question')
            fits('questions')
            page.click('.bar >> button:has-text("Done")')
            page.wait_for_selector('.box')
            fits('done')
            page.goto(f'{BASE}/?longer#/library')
            page.click('.bar >> button:has-text("Add music")')
            page.click('.sheet >> button:has-text("How to add")')
            fits('add')
            browser.close()
        assert not errors, errors
    finally:
        stop_server(proc)
        shutil.rmtree(tmp, ignore_errors=True)
    print('OK: Add music and Needs you')


if __name__ == '__main__':
    main()
