"""
Cached JPEG thumbnails of album art (#143).

Made with ffmpeg, which the app already needs, and kept in the app's cache
folder. Nothing here writes next to the art file. Everything in the folder can
be deleted at any time and is made again on the next request.
"""
import hashlib
import os
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

SIZES = (200, 600)

ENV = 'BEETSGUI_CACHE_DIR'
DEFAULT = '~/Library/Caches/beetsGUI'

# Two requests for the same thumbnail must not both run ffmpeg. A fixed set of
# locks, picked by file name, keeps unrelated thumbnails mostly independent.
_LOCKS = [threading.Lock() for _ in range(16)]


def cache_dir():
    """Read on every call, so a test that sets the variable late still wins."""
    return Path(os.environ.get(ENV) or DEFAULT).expanduser() / 'thumbs'


def _ffmpeg():
    # An app started from Finder has no Homebrew directory on PATH.
    return (shutil.which('ffmpeg')
            or shutil.which('ffmpeg', path='/opt/homebrew/bin:/usr/local/bin'))


def thumbnail(album_id, source, size):
    """Path of a JPEG of `source` that fits in size x size, or None if one
    can't be made. Images smaller than that are not scaled up."""
    try:
        stat = os.stat(source)
        key = f'{source}\0{stat.st_mtime_ns}\0{stat.st_size}'
        digest = hashlib.sha1(key.encode('utf-8', 'surrogateescape')).hexdigest()[:16]
        folder = cache_dir()
        prefix = f'{album_id}-{size}-'
        target = folder / f'{prefix}{digest}.jpg'
        if target.is_file():
            return target
        with _LOCKS[int(digest, 16) % len(_LOCKS)]:
            if target.is_file():
                return target
            ffmpeg = _ffmpeg()
            if not ffmpeg:
                return None
            folder.mkdir(parents=True, exist_ok=True)
            # Made under another name and renamed, so a half-written file is
            # never served.
            fd, tmp = tempfile.mkstemp(dir=folder, suffix='.tmp')
            os.close(fd)
            try:
                subprocess.run(
                    [ffmpeg, '-v', 'error', '-y', '-i', f'file:{source}',
                     '-vf', f"scale='min({size},iw)':'min({size},ih)'"
                            ':force_original_aspect_ratio=decrease',
                     '-frames:v', '1', '-q:v', '3', '-f', 'mjpeg', tmp],
                    check=True, capture_output=True, timeout=30)
                if not os.path.getsize(tmp):
                    return None
                os.replace(tmp, target)
            finally:
                if os.path.exists(tmp):
                    os.unlink(tmp)
            for old in folder.glob(f'{prefix}*.jpg'):
                if old != target:
                    old.unlink(missing_ok=True)
        return target
    except (OSError, subprocess.SubprocessError):
        return None
