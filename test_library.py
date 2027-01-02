#!/usr/bin/env python3
"""
The new app's Library (#144): the track list, its focus and keys, the same
count as the old page for the same query, and speed with 10,000 tracks.

Run: ~/.local/pipx/venvs/beets/bin/python test_library.py
Needs ui/dist (npm --prefix ui run build) and Playwright's Chromium. The tracks
are rows in a throwaway library; no audio is needed.
"""
import json
import shutil
import sys
import threading
import time
import urllib.parse
import urllib.request
import wave
from pathlib import Path

from beets.library import Item, Library
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from keynames import camelot
from test_importsession import BASE, start_server, stop_server
from test_parts import PROBLEMS
from test_smoke import _setup

TOTAL = 10000
TAGS = ['Am', 'C', '1m', '8B', 'F#m', '']  # -> 8A, 8B, 8A, 8B, 11A, none


def keys_are_read():
    for tag, code in [('Am', '8A'), ('A minor', '8A'), ('C', '8B'), ('CM', '8B'),
                      ('Cmaj', '8B'), ('8a', '8A'), ('1m', '8A'), ('1d', '8B'),
                      ('F#m', '11A'), ('Gbm', '11A'), ('Db', '3B'), ('12d', '7B'),
                      ('', None), (None, None), ('13A', None), ('H', None)]:
        assert camelot(tag) == code, (tag, camelot(tag))


def fill(tmp, beetsdir):
    lib = Library(str(beetsdir / 'library.db'), str(tmp / 'library'))
    with lib.transaction():
        for i in range(TOTAL):
            lib.add(Item(
                path=str(tmp / 'library' / f'{i}.flac').encode(),
                title=f'Track {i:05d}', artist=f'Artist {i % 500:03d}',
                album=f'Record {i % 900:03d}', length=200 + i % 200,
                bpm=(0 if i % 100 == 0 else 118 + i % 12),
                initial_key=TAGS[i % len(TAGS)],
                format='AIFF' if i % 4 == 0 else 'FLAC'))


def make_audible(path):
    """Three seconds of silence. The browser goes by the content, not the name."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), 'wb') as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(8000)
        out.writeframes(bytes(2 * 8000 * 30))


def get(path):
    with urllib.request.urlopen(f'{BASE}{path}') as reply:
        return json.load(reply)


def main():
    keys_are_read()
    if not (HERE / 'ui' / 'dist' / 'index.html').is_file():
        raise SystemExit('build the page first: npm --prefix ui run build')
    tmp, beetsdir = _setup()
    fill(tmp, beetsdir)
    make_audible(tmp / 'library' / '1.flac')   # Track 00001; no other file exists
    proc = start_server(beetsdir)
    threading.Thread(target=proc.stderr.read, daemon=True).start()
    errors = []
    try:
        # The same query gives the same count as the old page's list.
        for query in ['format:AIFF', 'artist:"Artist 007"', 'bpm:120..121', 'Track 0001',
                      'format:AIFF , bpm:118', "O'Brien"]:
            q = urllib.parse.quote(query)
            old = get(f'/library/tracks?q={q}&limit=1')['total']
            new = len(get(f'/library/focus?q={q}')['ids'])
            assert old == new, (query, old, new)
        assert get('/library/focus')['ids'] is None

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            page.on('pageerror', lambda e: errors.append(str(e)))
            count = lambda text: page.wait_for_function(
                't => document.querySelector(".library .count")?.textContent === t',
                arg=text, timeout=10000)
            rows = lambda: page.locator('.library .table-row').count()
            current = lambda: page.locator('.table-row.current .col-title .name').inner_text()

            page.goto(f'{BASE}/#/inbox')
            page.wait_for_selector('.sidebar')
            start = time.monotonic()
            page.click('.sidebar >> text=Library')
            page.wait_for_selector('.table-row')
            opened = (time.monotonic() - start) * 1000
            count('10,000 tracks')
            assert rows() < 60, rows()

            # Keys, sorting, and only the rows on screen.
            page.keyboard.press('ArrowDown')
            page.keyboard.press('ArrowDown')
            second = current()
            page.keyboard.press('ArrowUp')
            assert current() != second
            page.click('.table-head >> text=Title')
            page.keyboard.press('Home')
            assert current() == 'Track 00000', current()
            page.keyboard.press('End')
            assert current() == 'Track 09999', current()
            assert page.locator('.table-row >> text=Track 09999').is_visible()
            assert rows() < 60, rows()
            # Sorting moves the current row; the list follows it (top, then back).
            for _ in range(2):
                page.click('.table-head >> text=Title')
                page.wait_for_selector('.table-row.current >> text=Track 09999')

            # Enter plays the row, Space pauses, and the music follows you around.
            paused = lambda is_: page.wait_for_function(
                'p => document.querySelector(".player audio")?.paused === p', arg=is_, timeout=5000)
            page.evaluate('document.activeElement.blur()')   # or Enter presses the header again
            page.keyboard.press('Home')
            page.keyboard.press('ArrowDown')
            page.keyboard.press('Enter')
            paused(False)
            page.keyboard.press(' ')
            paused(True)
            page.keyboard.press(' ')
            paused(False)
            page.click('.sidebar >> text=Inbox')
            paused(False)
            page.click('.sidebar >> text=Library')
            page.wait_for_selector('.player [role="img"][aria-label="Waveform"], .player [role="img"]')
            line = page.locator('.player-line')
            # The drawing fills the line, so the playhead starts where the sound does.
            drawn = line.locator('canvas').evaluate(
                'c => { const s = getComputedStyle(c); return parseFloat(s.paddingLeft) + parseFloat(s.paddingRight) }')
            assert drawn == 0 and line.locator('canvas').bounding_box()['width'] == line.bounding_box()['width']
            line.focus()
            page.keyboard.press('ArrowRight')
            assert line.get_attribute('aria-valuenow') >= '5'
            line.click(position={'x': 1, 'y': 5})
            assert line.get_attribute('aria-valuenow') == '0'
            page.click('.player-button')
            paused(True)
            page.click('.player-button')
            paused(False)
            page.evaluate('document.activeElement.blur()')
            page.locator('.table-row >> text=Track 00000').dblclick()
            page.wait_for_selector('.player [role="alert"]:has-text("missing")')
            page.keyboard.press('End')

            # A list you leave comes back where it was.
            page.click('.sidebar >> text=Inbox')
            page.click('.sidebar >> text=Library')
            page.wait_for_selector('.table-row >> text=Track 09999')

            # Search is a beets query; / goes there.
            page.keyboard.press('/')
            page.keyboard.type('format:AIFF')
            count('2,500 of 10,000 tracks')
            page.fill('.bar input', '')
            count('10,000 tracks')
            page.locator('.bar input').blur()

            # The wheel counts per key, filters, and follows the rest of the focus.
            page.keyboard.press('f')
            page.wait_for_selector('.wheel')
            of = lambda key: int(page.locator(f'.wheel [data-key="{key}"] text').nth(
                0 if key == 'none' else 1).text_content().replace(',', ''))
            assert (of('8A'), of('8B'), of('11A'), of('none')) == (3334, 3334, 1666, 1666), \
                (of('8A'), of('8B'), of('11A'), of('none'))
            page.click('.wheel [data-key="8A"] path')
            count('3,334 of 10,000 tracks')
            page.click('.wheel [data-key="none"] circle')
            count('5,000 of 10,000 tracks')
            assert of('8B') == 3334
            page.fill('.field:has-text("From") input', '129')
            page.keyboard.press('Tab')
            assert of('8B') < 3334

            page.fill('.field:has-text("From") input', '')
            page.keyboard.press('Tab')
            count('5,000 of 10,000 tracks')

            # A query beets cannot read says why, and the panel does not cover it.
            page.fill('.field:has-text("beets query") input', 'bpm:abc')
            page.keyboard.press('Enter')
            page.wait_for_selector('.strip >> text=not an int')
            strip = page.locator('.strip').bounding_box()
            assert page.locator('.popover').bounding_box()['y'] >= strip['y'] + strip['height']
            page.fill('.field:has-text("beets query") input', '')
            page.keyboard.press('Enter')
            page.wait_for_selector('.strip', state='detached')

            # Albums: the focus narrows the records; a record opens, plays and closes.
            page.keyboard.press('Escape')
            page.wait_for_selector('.wheel', state='detached')
            page.click('.bar >> text=Albums')
            page.wait_for_selector('.covers li')
            narrowed = page.locator('.covers li').count()
            assert narrowed == 5000, narrowed   # no albums here, so a record per track
            title = page.locator('.covers .cover-title').first.inner_text()
            page.locator('.covers button').first.click()
            page.wait_for_selector(f'.record-head h2:has-text("{title}")')
            assert rows() > 0
            page.click('.record-head >> text=Play album')
            page.wait_for_selector('.player')
            page.evaluate('document.activeElement.blur()')
            page.keyboard.press('Escape')
            page.wait_for_selector('.covers li')
            # The player: its own button pauses, and the arrows move in the waveform.
            page.wait_for_selector('.player canvas')
            page.click('.bar >> text=Artists')
            page.wait_for_selector('.artists li')
            page.locator('.artists button').first.click()
            page.wait_for_selector('.covers li')
            page.keyboard.press('Escape')
            page.wait_for_selector('.artists li')
            page.click('.bar >> text=Tracks')
            page.keyboard.press('f')
            page.wait_for_selector('.wheel')

            # Key colours: one setting, off at first, kept after a reload.
            assert page.locator('.key.coloured').count() == 0
            page.click('.focus >> text=Key colours')
            page.wait_for_selector('.key.coloured')
            problems = []
            for theme in ('dark', 'light'):
                page.goto(f'{BASE}/?theme={theme}&longer#/library')
                page.wait_for_selector('.table-row')
                page.wait_for_selector('.key.coloured')
                page.keyboard.press('f')
                page.wait_for_selector('.wheel.coloured')
                page.evaluate('document.fonts.ready')
                # Long names end in "…" in the list, which is allowed.
                problems += [f'{theme}: {x}' for x in page.evaluate(PROBLEMS)
                             if 'span.cell' not in x
]
                page.screenshot(path=str(tmp.parent / f'library-{theme}.png'))
                page.keyboard.press('Escape')
                page.wait_for_selector('.wheel', state='detached')
            assert not problems, '\n'.join(problems)
            browser.close()
        assert not errors, errors
    finally:
        stop_server(proc)
        shutil.rmtree(tmp, ignore_errors=True)
    print(f'ok: the Library with {TOTAL} tracks, opened in {opened:.0f} ms')
    # Generous on a shared CI box; the goal (#144) is 300 ms on the Mac.
    assert opened < 1500, opened


if __name__ == '__main__':
    main()
