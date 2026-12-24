#!/usr/bin/env python3
"""Put ffmpeg and fpcalc in tools/ for this machine.

ffmpeg comes from the imageio-ffmpeg wheel: one static file, no Homebrew
libraries. Homebrew's own ffmpeg cannot be copied into a bundle; it links to
a dozen libraries under /opt/homebrew. It is a GPL build, which matters for
the licence decision (#174).
"""
import io
import platform
import shutil
import sys
import tarfile
import urllib.request
from pathlib import Path

import imageio_ffmpeg

BASE = 'https://github.com/acoustid/chromaprint/releases/download/v1.5.1/chromaprint-fpcalc-1.5.1-'
name = {('Darwin', 'arm64'): 'macos-arm64', ('Darwin', 'x86_64'): 'macos-x86_64',
        ('Linux', 'x86_64'): 'linux-x86_64'}[platform.system(), platform.machine()]

out = Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
shutil.copy2(imageio_ffmpeg.get_ffmpeg_exe(), out / 'ffmpeg')
data = urllib.request.urlopen(f'{BASE}{name}.tar.gz', timeout=60).read()
with tarfile.open(fileobj=io.BytesIO(data)) as tar:
    member = next(m for m in tar.getmembers() if m.name.endswith('/fpcalc'))
    (out / 'fpcalc').write_bytes(tar.extractfile(member).read())
for tool in out.iterdir():
    tool.chmod(0o755)
    print(tool, tool.stat().st_size)
