"""
The one place that decides where Segue keeps its own data (#159).

`segue.db`, and later `playhistory.db` and `analysis.db`, live here, never
next to beets' files. Imports neither `server` nor beets, so the desktop
launcher (#136) can use it before either is loaded.

The path is read on every call, not once at import: a test that sets
BEETSGUI_SUPPORT_DIR after importing a module must not end up in the user's
real folder.
"""
import os
from pathlib import Path

ENV = 'BEETSGUI_SUPPORT_DIR'
DEFAULT = '~/Library/Application Support/beetsGUI'


def location():
    """Where the app data folder is. Creates nothing."""
    return Path(os.environ.get(ENV) or DEFAULT).expanduser()


def support_dir():
    """The app data folder, created if missing."""
    path = location()
    path.mkdir(parents=True, exist_ok=True)
    return path


def path(name):
    """A file in the app data folder."""
    return support_dir() / name
