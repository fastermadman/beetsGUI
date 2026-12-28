#!/usr/bin/env python3
"""
The Parts page (#237): every part in ui/src/parts is on it, and in both themes,
with words 40 % longer, all text reads at 4.5 to 1 or better and nothing runs
outside its box. That covers text on each of the 24 key colours.

Run: ~/.local/pipx/venvs/beets/bin/python test_parts.py
Needs ui/dist (npm --prefix ui run build) and Playwright's Chromium.
"""
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

from playwright.sync_api import TimeoutError, sync_playwright

HERE = Path(__file__).resolve().parent
PORT = 8347
BASE = f'http://localhost:{PORT}'

# Colours are read back through a canvas, so oklch() and friends become sRGB.
PROBLEMS = '''() => {
  const ctx = document.createElement('canvas').getContext('2d', {willReadFrequently: true})
  const rgba = (colour) => {
    ctx.clearRect(0, 0, 1, 1); ctx.fillStyle = colour; ctx.fillRect(0, 0, 1, 1)
    return [...ctx.getImageData(0, 0, 1, 1).data]
  }
  const light = (c) => {
    const [r, g, b] = c.slice(0, 3).map((v) => v / 255).map(
      (v) => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b
  }
  const behind = (el) => {
    for (; el; el = el.parentElement) {
      const c = rgba(getComputedStyle(el).backgroundColor)
      if (c[3] === 255) return c
    }
  }
  const out = []
  const page = document.documentElement
  if (page.scrollWidth > page.clientWidth) out.push('the page scrolls sideways')
  for (const el of document.querySelectorAll('#app, #app *')) {
    const name = el.tagName.toLowerCase() + '.' + el.className + ' "' + el.textContent.slice(0, 40) + '"'
    if (el.clientWidth && el.scrollWidth > el.clientWidth + 1) out.push('overflow: ' + name)
    const box = el.getBoundingClientRect(), outer = el.parentElement.getBoundingClientRect()
    if (box.right > outer.right + 1) out.push('outside its box: ' + name)
    // SVG text sits on a drawn shape, whose fill this cannot read.
    if (el.ownerSVGElement) continue
    if (![...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) continue
    const [a, b] = [light(rgba(getComputedStyle(el).color)), light(behind(el))]
    const ratio = (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05)
    if (ratio < 4.5) out.push('contrast ' + ratio.toFixed(2) + ': ' + name)
  }
  return out
}'''


PAINTED = '''() => [...document.querySelectorAll('main canvas')].every(
  (c) => c.getContext('2d').getImageData(0, 0, c.width, c.height).data.some((v) => v))'''


def start_server(tmp):
    env = {**os.environ, 'BEETSDIR': str(tmp),
           'BEETSGUI_SUPPORT_DIR': str(tmp / 'support'),
           'BEETSGUI_PORT': str(PORT), 'BEETSGUI_NO_OPEN': '1'}
    proc = subprocess.Popen([sys.executable, str(HERE / 'server.py')], env=env,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(100):
        try:
            urllib.request.urlopen(f'{BASE}/status', timeout=1).read()
            return proc
        except OSError:
            if proc.poll() is not None:
                break
            time.sleep(0.2)
    proc.kill()
    raise SystemExit('server did not come up')


def main():
    if not (HERE / 'ui' / 'dist' / 'index.html').is_file():
        raise SystemExit('build the page first: npm --prefix ui run build')
    parts = sorted(p.stem for p in (HERE / 'ui/src/parts').glob('*.tsx')
                   if p.stem != 'PartsPage')
    tmp = Path(tempfile.mkdtemp(prefix='beetsgui-parts-'))
    (tmp / 'config.yaml').write_text(
        f'directory: {tmp / "music"}\nlibrary: {tmp / "library.db"}\n')
    proc = start_server(tmp)
    problems = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            page = browser.new_page(viewport={'width': 1280, 'height': 800})
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            for theme in ('dark', 'light'):
                page.goto(f'{BASE}/?theme={theme}&longer#/parts')
                page.wait_for_selector('[data-part]')
                shown = page.eval_on_selector_all(
                    '[data-part]', 'els => els.map(e => e.dataset.part)')
                missing = sorted(set(parts) - set(shown))
                if missing:
                    problems.append(f'not on the Parts page: {", ".join(missing)}')
                problems += [f'{theme}: {x}' for x in page.evaluate(PROBLEMS)]
                try:  # a canvas is drawn after layout, not with the page
                    page.wait_for_function(PAINTED, timeout=5000)
                except TimeoutError:
                    problems.append(f'{theme}: a canvas is empty')
            problems += errors
            browser.close()
    finally:
        proc.terminate()
        proc.wait(timeout=10)
        shutil.rmtree(tmp, ignore_errors=True)
    if problems:
        print('\n'.join(problems))
        sys.exit(1)
    print(f'ok: {len(parts)} parts, both themes, longer words')


if __name__ == '__main__':
    main()
