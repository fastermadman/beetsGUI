#!/usr/bin/env python3
"""
Where the app looks for the config, library and music (#12, #193).

The server asks beets in-process (beetspaths.py). It must never need a `beet`
command, and must never answer with a library other than the configured one:
if beets cannot say, that is an error.

#12, the noisy first start: beets >= 2.13 prints "Created database backup at:
..." on the first run against a library, and the old `beet config --path`
parse read that as a path, cached the fallback and showed the user's real
~/.config/beets library forever. Asking in-process prints nothing and opens
nothing; the rule that survives is that a failure is never cached.

Run: ~/.local/pipx/venvs/beets/bin/python test_config_path.py
"""
import contextlib
import io
import os
import subprocess
import tempfile
from pathlib import Path
from unittest import mock

# Before importing server: never the real config.
_SANDBOX = tempfile.TemporaryDirectory()
os.environ['BEETSDIR'] = _SANDBOX.name

import beetspaths  # noqa: E402
import server      # noqa: E402

BASE = f'http://localhost:{server.PORT}'


@contextlib.contextmanager
def beetsdir(files):
    """A throwaway BEETSDIR holding `files` ({name: text}), caches cleared."""
    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve()
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text)
        server._resolve_config_path.cache_clear()
        server._resolve_config_key.cache_clear()
        with mock.patch.dict(os.environ, {'BEETSDIR': str(root)}):
            yield root


def paths():
    return server.get_library_db_path(), server.get_library_directory()


def test_paths_resolve_as_beets_resolves_them():
    home = os.path.expanduser('~')
    with beetsdir({'config.yaml': 'library: /t/lib.db\ndirectory: /t/music\n'}) as d:
        assert server.get_config_path() == str(d / 'config.yaml')
        assert paths() == ('/t/lib.db', '/t/music')
    # Relative to BEETSDIR, `~`, quotes and a trailing comment.
    with beetsdir({'config.yaml': 'library: data/lib.db  # here\n'
                                  'directory: "~/Music/x"\n'}) as d:
        assert paths() == (str(d / 'data' / 'lib.db'), f'{home}/Music/x')
    # An include wins over config.yaml; the config file is still config.yaml.
    with beetsdir({'config.yaml': 'library: /t/old.db\ninclude: [more.yaml]\n',
                   'more.yaml': 'library: inc.db\n'}) as d:
        assert server.get_library_db_path() == str(d / 'inc.db')
        assert server.get_config_path() == str(d / 'config.yaml')
    # Not in the config: beets' own defaults, inside BEETSDIR.
    for files in ({}, {'config.yaml': ''}, {'config.yaml': 'plugins: []\n'}):
        with beetsdir(files) as d:
            assert paths() == (str(d / 'library.db'), f'{home}/Music'), files


BROKEN = {
    'bad YAML': {'config.yaml': 'library: [unclosed\n'},
    'not a mapping': {'config.yaml': '- a\n- b\n'},
    'library is a list': {'config.yaml': 'library: [a, b]\n'},
    'missing include': {'config.yaml': 'include: [gone.yaml]\n'},
    'broken include': {'config.yaml': 'include: [bad.yaml]\n',
                       'bad.yaml': 'library: [unclosed\n'},
}


def test_a_broken_config_is_an_error_never_another_library():
    client = server.app.test_client()
    for name, files in BROKEN.items():
        with beetsdir(files):
            try:
                got = server.get_library_db_path()
            except beetspaths.ConfigError:
                pass
            else:
                raise AssertionError(f'{name}: answered {got!r}')
            for url in ('/library', '/library/tracks', '/info/stats'):
                r = client.get(url, base_url=BASE)
                body = r.get_json()
                assert (r.status_code, body['ok'], body.get('code')) == (
                    500, False, 'config.unreadable'), (name, url, body)
            status = client.get('/status', base_url=BASE).get_json()
            assert status['library_db'] is None, (name, status)
            assert status['config_error']['code'] == 'config.unreadable'


def test_a_config_linking_nowhere_is_an_error():
    with beetsdir({}) as d:
        os.symlink(d / 'unplugged' / 'config.yaml', d / 'config.yaml')
        try:
            server.get_library_db_path()
        except beetspaths.ConfigError:
            return
        raise AssertionError('a dangling config.yaml gave the default library')


def test_the_importer_refuses_a_broken_config_too():
    import importsession
    with beetsdir(BROKEN['missing include']) as d:
        with mock.patch.object(importsession, '_lib', None):
            try:
                importsession.get_library()
            except beetspaths.ConfigError:
                pass
            else:
                raise AssertionError('opened a library from a broken config')
        assert not list(d.glob('*.db')), 'created a library anyway'


def test_no_beet_command_is_needed():
    boom = AssertionError('ran a command to find the library')
    with beetsdir({'config.yaml': 'library: lib.db\n'}) as d, \
            mock.patch.object(subprocess, 'run', side_effect=boom), \
            mock.patch.object(server, 'find_beet', side_effect=boom):
        assert server.get_library_db_path() == str(d / 'lib.db')


def test_first_start_is_silent_and_opens_nothing():
    """#12: a brand-new library, where the `beet` command printed backup
    notices around its answer."""
    out = io.StringIO()
    with beetsdir({'config.yaml': 'library: lib.db\n'}) as d, \
            contextlib.redirect_stdout(out):
        assert server.get_library_db_path() == str(d / 'lib.db')
        assert not (d / 'lib.db').exists(), 'resolving opened the library'
    assert out.getvalue() == ''


def test_only_success_is_cached():
    with beetsdir(BROKEN['bad YAML']) as d:
        for _ in range(2):
            try:
                server.get_library_db_path()
            except beetspaths.ConfigError:
                continue
            raise AssertionError('broken config answered')
        (d / 'config.yaml').write_text('library: one.db\n')
        assert server.get_library_db_path() == str(d / 'one.db')  # retried
        (d / 'config.yaml').write_text('library: two.db\n')
        assert server.get_library_db_path() == str(d / 'one.db')  # cached


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for test in tests:
        test()
    print(f'ok ({len(tests)} tests)')


if __name__ == '__main__':
    main()
