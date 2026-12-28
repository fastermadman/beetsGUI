#!/usr/bin/env python3
"""
Engine test 5's page (#/drawing) in a real browser: a short run draws both
waveforms, counts frames and reaches a verdict, and the long table is not
redrawn while the sound plays. Speed is judged on the Mac, never here.

Run: ~/.local/pipx/venvs/beets/bin/python test_drawing.py
Needs ui/dist (npm --prefix ui run build), ffmpeg and Playwright's Chromium.
"""
import re
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_importsession import BASE, start_server, stop_server
from test_smoke import _setup

INKED = """c => c.getContext('2d').getImageData(0, 0, c.width, c.height).data
            .filter((v, i) => i % 4 === 3 && v > 0).length"""


def main():
    if not (HERE / 'ui' / 'dist' / 'index.html').is_file():
        raise SystemExit('build the page first: npm --prefix ui run build')
    tmp, beetsdir = _setup()
    proc = start_server(beetsdir)
    # Read the server's log, or the full pipe stops it.
    threading.Thread(target=proc.stderr.read, daemon=True).start()
    errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=['--autoplay-policy=no-user-gesture-required'])
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(f'{BASE}/#/drawing?seconds=3')
            page.click('main >> text=Start')
            page.wait_for_function('document.querySelector("[data-verdict]").textContent', timeout=20000)

            figures = page.text_content('[data-figures]')
            frames = int(re.search(r'([\d,]+) frames', figures)[1].replace(',', ''))
            assert frames > 30, figures
            assert 'table redrawn 0 times' in figures, figures
            assert page.text_content('[data-verdict]') in ('Passed', 'Failed'), figures
            for canvas in page.locator('.drawing-wave').all():
                assert canvas.evaluate(INKED) > 1000, 'a waveform was not drawn'
            assert page.locator('.table-row').count() < 60, 'the long table draws every row'

            # Stopping early gives no verdict on the machine.
            page.click('main >> text=Start')
            page.click('main >> text=Stop')
            assert page.text_content('[data-verdict]').startswith('Stopped'), page.text_content('[data-verdict]')
            browser.close()
        assert not errors, errors
    finally:
        stop_server(proc)
    print('OK  drawing test page')


if __name__ == '__main__':
    main()
