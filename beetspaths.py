"""Where beets keeps its config, library and music, asked of beets in-process
(#193).

A packaged app has no `beet` command to ask, and a guessed path shows the
wrong library without saying so. So this reads the configuration with beets'
own loader (BEETSDIR, `~`, relative paths, `include:`), and raises when it
cannot. There is no fallback.

Errors carry a message code plus values, so a UI can translate them.
"""
import os

import confuse
from beets import IncludeLazyConfig

VOLUMES = '/Volumes'   # where macOS mounts external drives

MESSAGES = {
    'config.unreadable': 'Could not read the beets configuration, so no '
                         'library was opened. Check {path}. Details: {detail}',
    'library.unavailable': "Your music drive isn't connected. Could not find "
                           '{path}',
}


class ConfigError(Exception):
    def __init__(self, path, detail, code='config.unreadable'):
        self.code = code
        self.values = {'path': path, 'detail': str(detail)}
        super().__init__(MESSAGES[code].format(**self.values))


class LibraryUnavailable(Exception):
    """The library is configured, but not there right now (#181)."""
    code = 'library.unavailable'

    def __init__(self, path):
        self.values = {'path': path}
        super().__init__(MESSAGES[self.code].format(**self.values))


def check_available(library: str, directory: str) -> None:
    """Raise LibraryUnavailable if the drive holding the library is missing.

    Checked on every use, never cached. Call it before beets opens the
    library: with the database's folder missing, beets asks "Create it
    (Y/n)?" on stdin and waits.

    Of the music folder only its drive is checked. The folder itself may
    well not exist: a new library has none yet, and one whose files were
    imported in place never gets one.
    """
    parent = os.path.dirname(library)
    if parent and not os.path.isdir(parent):
        raise LibraryUnavailable(parent)
    parts = os.path.relpath(directory, VOLUMES).split(os.sep)
    if parts[0] not in ('.', '..') and \
            not os.path.isdir(os.path.join(VOLUMES, parts[0])):
        raise LibraryUnavailable(directory)


class _StrictConfig(IncludeLazyConfig):
    def read(self, user=True, defaults=True):
        # beets only warns about an include it cannot read, and carries on
        # without it. That file may be the one naming the library, so here
        # it is an error.
        confuse.LazyConfig.read(self, user, defaults)
        for view in self['include'].sequence():
            self.set_file(view.as_filename())


def config_file() -> str:
    """The user's config.yaml as beets locates it. It need not exist yet."""
    try:
        return _StrictConfig('beets', 'beets').user_config_path()
    except Exception as e:
        raise ConfigError(os.environ.get('BEETSDIR', ''), e) from e


def read_key(key: str) -> str:
    """`library` or `directory` as an absolute path, read fresh from disk.

    A fresh object, not beets' global `config`: that one is shared with
    running jobs and keeps what it read when the server started.
    """
    path = config_file()
    try:
        # A link to a missing file (say, on an unplugged drive) would
        # otherwise read as "no config", which means beets' default library.
        if os.path.islink(path) and not os.path.exists(path):
            raise FileNotFoundError(f'{path} links to a missing file')
        config = _StrictConfig('beets', 'beets')
        config.read()
        return config[key].as_filename()
    except Exception as e:
        raise ConfigError(path, e) from e
