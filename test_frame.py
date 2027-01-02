#!/usr/bin/env python3
"""
The new app's frame (#140), in a real browser: places and their addresses, find
and keys, views that stay alive, the theme,
every old job by its name, Old tools and back, the job line in
both apps, and contrast and overflow with 40 % longer words in both themes.

Run: ~/.local/pipx/venvs/beets/bin/python test_frame.py
Needs ui/dist (npm --prefix ui run build), ffmpeg and Playwright's Chromium.
"""
import json
import re
import shutil
import sys
import threading
from pathlib import Path
from urllib.parse import quote

from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_importsession import BASE, make_album, post, start_server, stop_server
from test_parts import PROBLEMS
from test_smoke import _setup

PLACES = ['/library', '/inbox', '/settings', '/no/such/place']

# Names the old page words differently from Find, which adds where they are.
NAMED = {'export_list': 'Export', 'config': 'Review & Save', 'usb': 'Find playlists',
         'usb_sync': 'Check what would sync', 'traktor_scan': 'Scan', 'dedup': 'Save'}


def every_old_job_is_there(page):
    """Each of Find's old jobs names a button on the old page, and opening its
    address shows that button without pressing it."""
    jobs = re.findall(r"\['(\w+)', (\".*\")\],", (HERE / 'ui/src/oldjobs.ts').read_text())
    names = json.loads((HERE / 'ui/src/texts/en.json').read_text())
    assert len(jobs) == sum(k.startswith('oldjob.') for k in names) > 30, len(jobs)
    sent = []
    page.on('request', lambda r: r.method == 'POST' and sent.append(r.url))
    page.goto(f'{BASE}/old', wait_until='networkidle')
    for job, quoted in jobs:
        target = json.loads(quoted)
        found = page.evaluate(
            '''t => { const e = [...document.querySelectorAll('[onclick]')].find(e => e.getAttribute('onclick') === t)
                     if (!e) return null
                     const c = e.cloneNode(true); c.querySelectorAll('.tip-wrap, .tip-box').forEach(x => x.remove())
                     return c.textContent + ' ' + (e.title || '') }''', target)
        assert found is not None, (job, target)
        wanted = NAMED.get(job, names[f'oldjob.{job}'])
        assert wanted.lower() in ' '.join(found.split()).lower(), (job, wanted, found)
    for job in ('duplicates', 'fetch_art', 'recover_tab', 'traktor_scan', 'discogs', 'preferences'):
        target = json.loads(dict(jobs)[job])
        page.goto('about:blank')
        page.goto(f'{BASE}/old#do={quote(target)}', wait_until='networkidle')
        page.wait_for_function(
            '''t => t === 'openPrefs()' ? document.getElementById('prefs-dialog').open
                 : [...document.querySelectorAll('[onclick]')].some(e => e.getAttribute('onclick') === t && e.checkVisibility())''',
            arg=target, timeout=5000)
    assert not [u for u in sent if 'scan' in u or 'duplicates' in u or 'artwork' in u], sent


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

            page.goto(f'{BASE}/')
            page.wait_for_selector('.sidebar')
            shows('Library')
            assert at() == '#/library', at()
            assert page.title() == 'Segue'
            assert page.locator('.sidebar .places a .label').all_text_contents() == ['Library', 'Inbox']

            # The missing-drive warning (#181), on whichever screen you are.
            gone = {'library_unavailable': {'values': {'path': '/Volumes/Gone/Music'}}}
            page.route('**/status', lambda route: route.fulfill(json=gone))
            page.click('.sidebar >> text=Inbox')
            page.wait_for_selector('.banner:has-text("/Volumes/Gone/Music")', timeout=15000)
            page.unroute('**/status')
            page.click('.banner >> text=Retry')
            page.wait_for_selector('.banner', state='detached')

            # Sidebar, back, forward, and the last place after a fresh start.
            page.click('.sidebar >> text=Library')
            shows('Library')
            page.click('.sidebar >> text=Inbox')
            page.go_back()
            shows('Library')
            page.go_forward()
            shows('Inbox')
            page.goto(f'{BASE}/')
            page.wait_for_selector('.sidebar')
            assert at() == '#/inbox', at()

            # Find: ⌘K (Ctrl here), type, Enter. Escape closes without going.
            def find():
                page.keyboard.press('Control+k')
                page.wait_for_selector('.find input:focus')
            find()
            page.keyboard.type('setti')
            page.keyboard.press('Enter')
            shows('Settings')
            page.wait_for_selector('.find', state='detached')
            find()
            page.keyboard.press('Escape')
            shows('Settings')
            page.wait_for_selector('.find', state='detached')
            page.click('.sidebar >> text=Library')
            shows('Library')
            find()
            page.keyboard.press('Control+,')
            shows('Settings')
            page.wait_for_selector('.find', state='detached')

            # Adding music, from Find; Escape closes the sheet.
            find()
            page.keyboard.type('add music')
            page.keyboard.press('Enter')
            page.wait_for_selector('.sheet >> text=Choose a folder')
            page.wait_for_timeout(200)
            page.keyboard.press('Escape')
            page.wait_for_selector('.sheet', state='detached')

            # An old job, by its old name, opens the old page at its button.
            find()
            page.keyboard.type('scan for dupl')
            page.keyboard.press('Enter')
            page.wait_for_url('**/old#do=*')
            page.wait_for_selector('button:has-text("Scan for duplicates"):visible')

            page.goto(f'{BASE}/#/library')
            shows('Library')
            # A view that stays alive is the same element when you come back.
            page.eval_on_selector('[data-kept="/library"]', 'e => e.dataset.mark = "1"')
            page.click('.sidebar >> text=Inbox')
            shows('Inbox')
            assert page.locator('[data-kept="/library"]').is_hidden()
            page.click('.sidebar >> text=Library')
            shows('Library')
            assert page.locator('[data-kept="/library"][data-mark="1"]').is_visible()

            # The theme follows the Mac until you choose, and the choice stays.
            theme = lambda: page.evaluate('document.documentElement.dataset.theme')
            page.emulate_media(color_scheme='light')
            page.evaluate('location.hash = "#/settings"')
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
            find()
            page.keyboard.type('old tools')
            page.keyboard.press('Enter')
            page.wait_for_url(f'{BASE}/old')
            page.wait_for_selector('.candidate-list, .rec-badge, #job-queue-badge', timeout=20000)
            page.click('text=← Segue')
            page.wait_for_selector('.sidebar .job', timeout=20000)
            post(f'/jobs/{job_id}/abort', {})
            page.wait_for_selector('.message >> text=Import was stopped', timeout=20000)
            assert not page.locator('.sidebar .job').count()
            every_old_job_is_there(page)

            browser.close()
        assert not errors, errors
        without_a_build_the_old_page_answers()
    finally:
        stop_server(proc)
        shutil.rmtree(tmp, ignore_errors=True)
    print('frame: places, find, keys, kept views, theme, old jobs, job line, both themes - ok')


if __name__ == '__main__':
    main()
