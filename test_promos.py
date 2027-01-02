#!/usr/bin/env python3
"""
What used to be checked by hand, with made-up audio: a messy download goes in
without a question and under the right names, files can be dropped anywhere,
⌘K finds a track, and clicking a row does not highlight text.

A mistake found by hand gets a case here (docs/building.md).

Run: bash scripts/check.sh test_promos
SEGUE_BROWSER=webkit uses the Mac window's browser engine.
"""
import json
import os
import shutil
import sys
import threading
import urllib.request
from pathlib import Path

from mutagen.aiff import AIFF
from mutagen.id3 import ID3, TALB, TIT2, TPE1
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_importsession import (BASE, make_track, make_track_encoded, start_server,
                                stop_server)
from test_smoke import _setup

ID3_AIFF = ['-write_id3v2', '1']
MASTERED = '2. Ada - Filename Only _Someone_Mastering24bit 44100.wav'


def messy_download(folder):
    """The kinds of file that have gone wrong before."""
    # Only the file name says what it is (many WAVs), with a mastering suffix.
    make_track(folder / MASTERED, '', '', '', '')
    # Two unrelated loose tracks in one folder.
    make_track(folder / 'one.mp3', 'Bo', 'Bo Record', 'Loose One', 1)
    make_track(folder / 'two.flac', 'Cy', 'Cy Record', 'Loose Two', 1)
    # A FLAC with an ID3 block in front. beets reads the FLAC's own tags.
    make_track(folder / 'id3.flac', 'Di', 'Di Record', 'Tagged Twice', 1)
    block = folder / 'block.id3'
    tags = ID3()
    for frame, text in ((TPE1, 'Wrong'), (TIT2, 'Wrong'), (TALB, 'Wrong')):
        tags.add(frame(encoding=3, text=text))
    tags.save(block)
    flac = folder / 'id3.flac'
    flac.write_bytes(block.read_bytes() + flac.read_bytes())
    block.unlink()
    # A remixer in the artist field, and a title that repeats the artist.
    make_track_encoded(folder / 'remix.aif', 'Fa (Gu Remix)', 'Fa Record', 'Night (Gu Remix)', 1, ID3_AIFF)
    make_track_encoded(folder / 'repeat.aif', 'Hu', 'Hu Record', 'Hu - Again', 1, ID3_AIFF)
    # A remixer after a dash, and an album that repeats the artist.
    make_track(folder / 'dash.flac', 'Jo', 'Jo – Jo Record', 'Dawn - Ko Remix', 1)
    # One track in two formats.
    make_track_encoded(folder / 'twice.aif', 'Ix', 'Ix Record', 'Twice', 1, ID3_AIFF)
    make_track(folder / 'twice.m4a', 'Ix', 'Ix Record', 'Twice', 1)
    # A download that has not arrived.
    (folder / 'Eve - Still Downloading.flac').touch()


def native_drop_reaches_the_page():
    """Finder drops arrive in app.py, which hands the paths to the page."""
    import app

    class Events:
        def __init__(self):
            self.handlers = []

        def __iadd__(self, handler):
            self.handlers.append(handler)
            return self

    class Window:
        def __init__(self):
            self.drop, self.js = Events(), []
            self.dom = self

        def get_element(self, selector):
            if selector != '#app':
                return None
            return type('E', (), {'events': type('V', (), {'drop': self.drop})()})()

        def evaluate_js(self, code):
            self.js.append(code)

    window = Window()
    app.register_drop_targets(window)
    (handler,) = window.drop.handlers
    handler.callback({'dataTransfer': {'files': [{'pywebviewFullPath': '/x/a b.flac'}]}})
    assert window.js == ['window.segueDrop && window.segueDrop(["/x/a b.flac"])'], window.js


def get(path):
    with urllib.request.urlopen(f'{BASE}{path}') as reply:
        return json.load(reply)


def main():
    if not (HERE / 'ui' / 'dist' / 'index.html').is_file():
        raise SystemExit('build the page first: npm --prefix ui run build')
    native_drop_reaches_the_page()
    tmp, beetsdir = _setup()
    # No lookup source: as when a release is not in any database.
    config = beetsdir / 'config.yaml'
    config.write_text(config.read_text().replace('plugins: [stubsource]', 'plugins: []')
                      .replace('write: no', 'write: yes'))
    download = tmp / 'download'
    messy_download(download)
    proc = start_server(beetsdir)
    threading.Thread(target=proc.stderr.read, daemon=True).start()
    errors = []
    try:
        with sync_playwright() as pw:
            browser = getattr(pw, os.environ.get('SEGUE_BROWSER', 'chromium')).launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(f'{BASE}/#/library')
            page.wait_for_selector('.sidebar')

            # A drop in a plain browser does not say where the file is: say so,
            # and do not open the file in place of the app.
            page.evaluate("""() => {
                const data = new DataTransfer()
                data.items.add(new File(['x'], 'a.mp3'))
                document.querySelector('.sidebar').dispatchEvent(
                    new DragEvent('drop', {dataTransfer: data, bubbles: true, cancelable: true}))
            }""")
            page.wait_for_selector('.sheet [role=alert]')
            page.click('.sheet >> button:has-text("Close")')

            # A drop in the Mac window, while on another screen.
            page.click('.sidebar >> text=Library')
            page.evaluate('paths => window.segueDrop(paths)', [str(download)])
            page.wait_for_selector(
                'main >> text=10 files read: 8 in your library, 0 waiting for you, '
                '2 skipped, 0 could not be added', timeout=20000)
            page.wait_for_selector('main >> text=Eve - Still Downloading.flac is empty')
            assert get('/parked/count')['count'] == 0, get('/parked')

            got = sorted((t['artist'], t['title'], t['album'])
                         for t in get('/library/tracks')['tracks'])
            want = [('Ada', 'Filename Only', 'Filename Only'),
                    ('Bo', 'Loose One', 'Bo Record'),
                    ('Cy', 'Loose Two', 'Cy Record'),
                    ('Di', 'Tagged Twice', 'Di Record'),
                    ('Fa', 'Night (Gu Remix)', 'Fa Record'),
                    ('Hu', 'Again', 'Hu Record'),
                    ('Ix', 'Twice', 'Ix Record'),
                    ('Jo', 'Dawn (Ko Remix)', 'Jo Record')]
            assert got == want, got
            # One folder per release, named for artist and album.
            folders = sorted(str(p.relative_to(tmp / 'library'))
                             for p in (tmp / 'library').iterdir())
            assert 'Jo - Jo Record' in folders and len(folders) == 8, folders
            # The better copy stayed, and the library's files say the same.
            library = list((tmp / 'library').rglob('*'))
            assert not [p for p in library if p.suffix == '.m4a'], library
            for suffix, field, text in (('Night (Gu Remix).aif', 'TPE1', 'Fa'),
                                        ('Again.aif', 'TIT2', 'Again')):
                (file,) = [p for p in library if p.name.endswith(suffix)]
                assert str(AIFF(file)[field]) == text, AIFF(file)

            page.keyboard.press('Control+k')
            page.fill('.find input', 'loose two')
            page.wait_for_selector('.find li button:has-text("Cy – Loose Two")')
            page.press('.find input', 'Enter')
            page.wait_for_selector('.player')
            assert page.url.endswith('#/library'), page.url

            # Clicking, double-clicking and shift-clicking rows marks no text.
            row = page.locator('[data-kept="/library"] >> text=Loose One').first
            other = page.locator('[data-kept="/library"] >> text=Tagged Twice').first
            row.dblclick()
            other.click(modifiers=['Shift'])
            marked = page.evaluate('String(getSelection())')
            assert marked == '', repr(marked)
            browser.close()
        assert not errors, errors
    finally:
        stop_server(proc)
        shutil.rmtree(tmp, ignore_errors=True)
    print('OK: messy download, drops, Find, clicks')


if __name__ == '__main__':
    main()
