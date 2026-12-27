#!/usr/bin/env python3
"""Join src/ into one HTML file that opens by double-click: python3 build.py"""
import base64
from pathlib import Path
R = Path(__file__).resolve().parent
S = R / 'src'
font = base64.b64encode((S / 'instrument-sans-latin-standard-normal.woff2').read_bytes()).decode()
face = "@font-face{font-family:'Instrument Sans Variable';src:url(data:font/woff2;base64,%s) format('woff2');font-weight:400 700;font-stretch:75%% 100%%;font-display:block}" % font
js = '\n'.join((S / f'{n}.js').read_text() for n in 'icons music core app library set add rest boot'.split())
html = (S / 'shell.html').read_text().replace('/*FONTS*/', face).replace('/*CSS*/', (S / 'style.css').read_text()).replace('/*JS*/', js)
(R / 'segue.html').write_text(html)
print(len(html) // 1024, 'KB')
