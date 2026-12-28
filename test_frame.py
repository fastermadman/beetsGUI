#!/usr/bin/env python3
"""
The new app's frame (#140), in a real browser: places and their addresses, find
and keys, views that stay alive, the theme, Old tools and back, the job line in
both apps, and contrast and overflow with 40 % longer words in both themes.

Run: ~/.local/pipx/venvs/beets/bin/python test_frame.py
Needs ui/dist (npm --prefix ui run build), ffmpeg and Playwright's Chromium.
"""
import shutil
import sys
import threading
from pathlib import Path

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_importsession import BASE, make_album, post, start_server, stop_server
from test_parts import PROBLEMS
from test_smoke import _setup

PLACES = ['/add', '/needs', '/new', '/library', '/listen', '/health', '/history',
          '/export', '/prefs', '/set/1/shape', '/set/1/explore', '/no/such/place']


def without_a_build_the_old_page_answers():
    import server
    server.NEXT_DIR = HERE / 'no-such-folder'
    reply = server.app.test_client().get('/', base_url=f'http://localhost:{server.PORT}')
    assert (reply.status_code, reply.headers['Location']) == (302, '/old'), reply


def main():
    if not shutil.which('ffmpeg'):
        raise SystemExit('ffmpeg needed to generate test audio')
    if not (HERE / 'ui' / 'dist' / 'index.html').is_file():
        raise SystemExit('build the page first: npm --prefix ui run build')

    tmp, beetsdir = _setup()
    proc = start_server(beetsdir)
    # The harness pipes the server's log. The page asks every few seconds, so
    # read it, or the full pipe stops the server.
    threading.Thread(target=proc.stderr.read, daemon=True).start()
    errors = []
    try:
        src = tmp / 'incoming' / 'pending'
        make_album(src, 'Pending Artist', 'Pending Album', ['One'])

        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            page.on('pageerror', lambda e: errors.append(str(e)))
            # Waits, because the screen is drawn a moment after the address changes.
            shows = lambda title: page.wait_for_function(
                't => [...document.querySelectorAll("main h1")].some(h => h.offsetParent && h.textContent === t)',
                arg=title, timeout=5000)
            at = lambda: page.evaluate('location.hash')
            side = lambda: page.locator('.sidebar').bounding_box()['width']

            page.goto(f'{BASE}/')
            page.wait_for_selector('.sidebar')
            shows('Add music')
            assert at() == '#/add', at()
            assert page.title() == 'Segue'
            assert side() == 212, side()

            # The missing-drive warning (#181), on whichever screen you are.
            gone = {'library_unavailable': {'values': {'path': '/Volumes/Gone/Music'}}}
            page.route('**/status', lambda route: route.fulfill(json=gone))
            page.click('.sidebar >> text=Health')
            page.wait_for_selector('.banner:has-text("/Volumes/Gone/Music")', timeout=15000)
            page.unroute('**/status')
            page.click('.banner >> text=Retry')
            page.wait_for_selector('.banner', state='detached')
            page.click('.sidebar >> text=Add music')

            # Sidebar, back, forward, and the last place after a fresh start.
            page.click('.sidebar >> text=Library')
            shows('Library')
            page.click('.sidebar >> text=Health')
            page.go_back()
            shows('Library')
            page.go_forward()
            shows('Health')
            page.goto(f'{BASE}/')
            page.wait_for_selector('.sidebar')
            assert at() == '#/health', at()

            # Find: ⌘K (Ctrl here), type, Enter. Escape closes without going.
            page.keyboard.press('Control+k')
            page.wait_for_selector('.find input:focus')
            page.keyboard.type('expo')
            page.keyboard.press('Enter')
            shows('Export')
            page.wait_for_selector('.find', state='detached')
            page.keyboard.press('Control+k')
            page.wait_for_selector('.find input:focus')
            page.keyboard.press('Escape')
            shows('Export')
            page.wait_for_selector('.find', state='detached')
            page.keyboard.press('Control+k')
            page.wait_for_selector('.find input:focus')
            page.keyboard.press('Control+,')
            shows('Preferences')
            page.wait_for_selector('.find', state='detached')

            # A view that stays alive is the same element when you come back.
            page.click('.sidebar >> text=Library')
            shows('Library')
            page.eval_on_selector('[data-kept="/library"]', 'e => e.dataset.mark = "1"')
            page.click('.sidebar >> text=History')
            shows('History')
            assert page.locator('[data-kept="/library"]').is_hidden()
            page.click('.sidebar >> text=Library')
            shows('Library')
            assert page.locator('[data-kept="/library"][data-mark="1"]').is_visible()

            # Inside a set the sidebar narrows, and ⌘1 to ⌘4 change view.
            page.evaluate('location.hash = "#/set/1/shape"')
            page.wait_for_selector('.sidebar.narrow')
            assert side() == 58, side()
            page.keyboard.press('Control+4')
            assert at() == '#/set/1/play', at()

            # The theme follows the Mac until you choose, and the choice stays.
            theme = lambda: page.evaluate('document.documentElement.dataset.theme')
            page.emulate_media(color_scheme='light')
            page.evaluate('location.hash = "#/prefs"')
            page.wait_for_function('document.documentElement.dataset.theme === "light"')
            page.click('main >> text=Dark')
            page.reload()
            page.wait_for_selector('.sidebar')
            assert theme() == 'dark', theme()
            page.click('main >> text=Follow the Mac')
            assert theme() == 'light', theme()

            for look in ('dark', 'light'):
                page.goto(f'{BASE}/?theme={look}&longer')
                page.wait_for_selector('.sidebar')
                for place in PLACES:
                    page.evaluate(f'location.hash = "#{place}"')
                    page.wait_for_timeout(50)
                    bad = page.evaluate(PROBLEMS)
                    assert not bad, (look, place, bad)

            # A running import shows in both apps.
            page.goto(f'{BASE}/#/library')
            page.wait_for_selector('.sidebar')
            job_id = post('/import/start', {'path': str(src), 'mode': 'interactive'})[1]['id']
            page.wait_for_selector('.sidebar .job >> text=Waiting for your answer', timeout=20000)
            page.click('.sidebar >> text=Old tools')
            page.wait_for_url(f'{BASE}/old')
            page.wait_for_selector('.candidate-list, .rec-badge, #job-queue-badge', timeout=20000)
            page.click('text=← Segue')
            page.wait_for_selector('.sidebar .job', timeout=20000)
            post(f'/jobs/{job_id}/abort', {})
            page.wait_for_selector('.message >> text=Import was stopped', timeout=20000)
            assert not page.locator('.sidebar .job').count()

            browser.close()
        assert not errors, errors
        without_a_build_the_old_page_answers()
    finally:
        stop_server(proc)
        shutil.rmtree(tmp, ignore_errors=True)
    print('frame: places, find, keys, kept views, theme, Old tools, job line, both themes - ok')


if __name__ == '__main__':
    main()
