"""One server per library (#194).

jobs.py's "one beets job at a time" only holds inside one process, so two
servers on the same library.db could change it at once. A server holds a file
lock in the app data folder for every library it opens. The kernel drops the
lock however the holder dies, so a crash leaves nothing to clean up.

Only a server enforces this (enable()): tests and scripts may open a library
that a server holds.
"""
import fcntl
import hashlib
import os

import beetspaths
import appdata

ALREADY_OPEN = 'beetsGUI is already open with this library.'
EXIT_ALREADY_OPEN = 75

_held = {}          # lock file path -> open file, for the life of the process
_enabled = False


class AlreadyOpen(Exception):
    def __init__(self):
        super().__init__(ALREADY_OPEN)


def hold(library: str) -> None:
    """Take the lock for this library.db, or raise AlreadyOpen."""
    if not _enabled:
        return
    name = hashlib.sha256(os.fsencode(os.path.realpath(library))).hexdigest()
    path = os.path.join(str(appdata.support_dir()), 'locks', name[:32] + '.lock')
    if path in _held:
        return
    os.makedirs(os.path.dirname(path), exist_ok=True)
    handle = open(path, 'a')
    try:
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        handle.close()
        raise AlreadyOpen() from None
    _held[path] = handle


def enable() -> None:
    """Start enforcing, and lock the configured library right away. A config
    that cannot be read is reported by the server itself; the lock is then
    taken when the library is first opened."""
    global _enabled
    _enabled = True
    try:
        library = beetspaths.read_key('library')
    except beetspaths.ConfigError:
        return
    hold(library)
