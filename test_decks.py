#!/usr/bin/env python3
"""
The Two decks page (#/decks, engine tests 4 and 6) in a real browser with the real
sound engine, but a clock instead of a sound card: load, play, loop, jump, key lock.
How it sounds is judged on the Mac, never here.

Run: ~/.local/pipx/venvs/beets/bin/python test_decks.py
Needs ui/dist (npm --prefix ui run build), the engine (cargo build --release
--manifest-path engine/Cargo.toml -p decks) and Playwright's Chromium.
"""
import math
import os
import struct
import sys
import threading
import wave
from pathlib import Path

from beets.library import Item, Library
from playwright.sync_api import sync_playwright

os.environ['DECKS_NO_CARD'] = '1'

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import decks
from test_drawing import INKED
from test_importsession import BASE, start_server, stop_server
from test_smoke import _setup

STATE = 'document.querySelector("[data-figures]").textContent'


def fill(tmp, beetsdir):
    """Two tracks with a kick on every beat, 40 seconds of 120 beats a minute."""
    lib = Library(str(beetsdir / 'library.db'), str(tmp / 'library'))
    rate, beat = 44100, 22050
    kick = [math.sin(math.tau * 55 * i / rate) * math.exp(-i / 2500) for i in range(beat)]
    bar = b''.join(struct.pack('<h', int(20000 * s)) for s in kick)
    for name in ('one', 'two'):
        path = tmp / 'library' / f'{name}.wav'
        path.parent.mkdir(parents=True, exist_ok=True)
        with wave.open(str(path), 'wb') as out:
            out.setnchannels(1)
            out.setsampwidth(2)
            out.setframerate(rate)
            out.writeframes(bar * 80)
        lib.add(Item(path=str(path).encode(), title=name, artist='Kick', length=40, bpm=120, format='WAV'))


def main():
    if not (HERE / 'ui' / 'dist' / 'index.html').is_file():
        raise SystemExit('build the page first: npm --prefix ui run build')
    if not decks.program():
        raise SystemExit('build the engine first: cargo build --release '
                         '--manifest-path engine/Cargo.toml -p decks')
    tmp, beetsdir = _setup()
    fill(tmp, beetsdir)
    proc = start_server(beetsdir)
    # Read the server's log, or the full pipe stops it.
    threading.Thread(target=proc.stderr.read, daemon=True).start()
    errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 900})
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(f'{BASE}/#/decks')
            page.wait_for_selector('[data-figures]')
            deck = page.locator('.deck').first

            page.locator('.table-row').first.click()
            page.click('main >> text=Load on A')
            play = deck.get_by_role('button', name='Play')
            page.wait_for_function('!document.querySelector(".deck .button.primary").disabled', timeout=20000)
            page.wait_for_function(f'({INKED})(document.querySelector(".deck canvas")) > 500')

            # Keys and buttons do the same.
            page.keyboard.press('[')
            loop = deck.get_by_role('button', name='Loop')
            page.wait_for_function('document.querySelector(".deck").querySelectorAll(".button.on").length === 1')
            assert loop.get_attribute('aria-pressed') == 'true'
            deck.get_by_label('Tempo %').fill('4')
            deck.get_by_label('Tempo %').press('Enter')
            page.keyboard.press('Escape')
            page.locator('h1').click()
            play.click()
            page.wait_for_function('document.querySelector(".deck").querySelectorAll(".button.on").length === 2')
            deck.get_by_role('button', name='Half').click()
            deck.get_by_role('button', name='Half').click()
            page.wait_for_function(f'!{STATE}.includes("· 0 loops and jumps")', timeout=10000)
            assert 'dropouts' in page.evaluate(STATE)

            # Traktor's keys: the arrows move in the list, Shift+Right loads deck B, S plays it.
            page.keyboard.press('ArrowDown')
            page.keyboard.press('Shift+ArrowRight')
            other = page.locator('.deck').nth(1)
            page.wait_for_function('!document.querySelectorAll(".deck")[1].querySelector(".button.primary").disabled', timeout=20000)
            page.keyboard.press('s')
            page.wait_for_function('document.querySelectorAll(".deck")[1].querySelector(".button.primary.on")')
            page.keyboard.press('Shift+;')
            assert '8 beats' in other.get_by_role('button', name='Loop').inner_text()

            # Leaving the page closes the door, and coming back opens it again.
            page.goto(f'{BASE}/#/library')
            page.wait_for_selector('.deck', state='detached')
            page.goto(f'{BASE}/#/decks')
            page.wait_for_selector('[data-figures]')
            browser.close()
        assert not errors, errors
    finally:
        stop_server(proc)
    print('OK  two decks page')


if __name__ == '__main__':
    main()
