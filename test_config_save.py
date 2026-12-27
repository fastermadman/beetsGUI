#!/usr/bin/env python3
"""
Tests for reading and changing config.yaml (#128).

Two properties carry the weight:

- **A save changes only what was changed.** Asserted on the bytes, against
  configs written the awkward ways people write them: comments, their own
  plugins and keys, unquoted `%` templates, CRLF, flow lists, a symlinked
  file. What can't be edited that way must be refused with nothing written.
- **test_no_request_field_becomes_a_key**: EMITTABLE below is a hand-reviewed
  list of every key the app may write, and a hostile request must not produce
  anything outside it.

Safety: every test writes to a throwaway tmp dir. Nothing here reads or
writes ~/.config/beets.

Run: ~/.local/pipx/venvs/beets/bin/python test_config_save.py
"""
import difflib
import os
import re
import subprocess
import sys
import tempfile
from importlib import metadata
from pathlib import Path
from unittest import mock

import yaml

import beets

import configwriter
import server
import yamlpatch

# Every key path this app may write. Derived by reading configwriter, not
# generated from it — a generated expectation would pass no matter what the
# code emitted.
EMITTABLE = {
    'directory', 'library', 'plugins',
    'import', 'import.move', 'import.copy', 'import.write',
    'ignore',
    'paths', 'paths.default', 'paths.singleton', 'paths.comp',
    'musicbrainz', 'musicbrainz.data_source_mismatch_penalty',
    'musicbrainz.user', 'musicbrainz.pass',
    'chroma', 'chroma.auto',
    'beatport4', 'beatport4.art', 'beatport4.data_source_mismatch_penalty',
    'beatport4.username', 'beatport4.password',
    'discogs', 'discogs.data_source_mismatch_penalty', 'discogs.user_token',
    'fetchart', 'fetchart.auto', 'fetchart.sources',
    'embedart', 'embedart.auto', 'embedart.ifempty',
    'lastgenre', 'lastgenre.auto', 'lastgenre.source', 'lastgenre.count',
    'lastgenre.min_weight', 'lastgenre.fallback',
    'convert', 'convert.format', 'convert.never_convert_lossy_files',
    'convert.formats',
    'convert.formats.alac', 'convert.formats.alac.command',
    'convert.formats.alac.extension',
    'convert.formats.mp3_320', 'convert.formats.mp3_320.command',
    'convert.formats.mp3_320.extension',
    'importfeeds', 'importfeeds.formats', 'importfeeds.dir',
    'importfeeds.relative_to',
}


# Offered in Preferences but not part of beets itself. Each needs a reason.
EXTRA_PACKAGE_PLUGINS = {
    'beatport4': 'PyPI beets-beatport4; README has the install step',
}


def _fields(tmp, **over):
    """A valid request against throwaway paths."""
    body = {
        'directory': str(tmp),
        'library': str(tmp / 'library.db'),
        'import_strategy': 'copy',
        'paths': {'artist': '$albumartist', 'album': '$year - $album',
                  'track': '$track - $title'},
        'plugins': ['musicbrainz', 'chroma', 'convert', 'importfeeds'],
        'exclusions': ['Samples', 'Stems'],
        'credentials': {},
    }
    body.update(over)
    return body


def _keys(d, prefix=''):
    for k, v in d.items():
        yield f'{prefix}{k}'
        if isinstance(v, dict):
            yield from _keys(v, f'{prefix}{k}.')


def test_dangerous_plugins_have_no_preset():
    """inline evaluates Python from the config, hook runs a shell command
    per event, loadext loads a .so; the rest take an executable path. None
    may become a checkbox without someone thinking about this first."""
    overlap = set(configwriter.PLUGIN_PRESETS) & configwriter.NEVER_PRESET
    assert not overlap, f'PLUGIN_PRESETS must not contain {sorted(overlap)}'


def test_unknown_plugin_is_refused(tmp):
    for name in ['hook', 'inline', 'loadext', 'not-a-plugin', '../evil']:
        try:
            configwriter.render(_fields(tmp, plugins=['chroma', name]))
        except configwriter.ConfigError as e:
            assert name in str(e)
        else:
            raise AssertionError(f'{name!r} was accepted into plugins:')


def test_unknown_credential_field_is_refused(tmp):
    try:
        configwriter.render(_fields(
            tmp, credentials={'pluginpath': '/tmp/evil', 'mb_user': 'x'}))
    except configwriter.ConfigError as e:
        assert 'pluginpath' in str(e)
    else:
        raise AssertionError('an unmapped credential field was accepted')


def test_offered_plugins_exist():
    """A checkbox for a plugin that doesn't exist makes beets log an error
    and carry on, so the user believes it is on (#197, `dirfields`)."""
    html = (Path(__file__).parent / 'beetsgui.html').read_text(encoding='utf-8')
    boxes = set(re.findall(r'class="plugin" value="([^"]+)"', html))
    assert boxes == set(configwriter.PLUGIN_PRESETS), \
        sorted(boxes ^ set(configwriter.PLUGIN_PRESETS))
    shipped = {Path(f.parts[1]).stem for f in metadata.files('beets')
               if f.parts[0] == 'beetsplug' and len(f.parts) > 1}
    missing = boxes - shipped - set(EXTRA_PACKAGE_PLUGINS)
    assert not missing, f'offered but not shipped with beets: {sorted(missing)}'


def test_written_settings_are_ones_beets_reads():
    """A key beets never reads is a setting the user believes in and does not
    have (`if_empty` for `ifempty` replaced embedded cover art)."""
    core = beets.IncludeLazyConfig('beets', 'beets')
    core.read(user=False)
    cfg = configwriter.render(_fields(
        Path(tempfile.gettempdir()), plugins=[], exclusions=['x']))
    for key, value in cfg.items():
        if key == 'paths':                     # its keys are queries
            continue
        assert key in core.keys(), key
        if isinstance(value, dict):
            assert not set(value) - set(core[key].keys()), (key, value)

    for name, preset in configwriter.PLUGIN_PRESETS.items():
        if not preset or name in EXTRA_PACKAGE_PLUGINS:
            continue
        source = ''.join(
            f.locate().read_text(encoding='utf-8')
            for f in metadata.files('beets')
            if f.suffix == '.py' and f.parts[0] == 'beetsplug'
            and Path(f.parts[1]).stem in (name, '_utils'))
        source += (Path(beets.__file__).parent / 'metadata_plugins.py').read_text(
            encoding='utf-8')
        for key in preset:
            assert re.search(rf'\b{key}\b["\']?\s*[:\]]|\[["\']{key}["\']\]|'
                             rf'\.{key}\b', source), (name, key)


def test_cleanup_removes_only_what_beets_never_reads(tmp):
    old = ('import:\n  copy: yes\n  valid_extensions: [.mp3]\n'
           'plugins: [embedart, bpsync, dirfields]\n'
           'embedart:\n  auto: yes   # mine\n  if_empty: true\n'
           'autotagger:\n  strong_rec_thresh: 0.04\nother: 1\n')
    form = configwriter.form(old.encode(), str(tmp / 'config.yaml'))
    assert len(form['dead_settings']) == 5, form['dead_settings']
    new, _ = _save(tmp, old, {'cleanup': True})
    assert yamlpatch.load(new) == {
        'import': {'copy': True}, 'plugins': ['embedart'],
        'embedart': {'auto': True, 'ifempty': True}, 'other': 1}, new
    assert 'auto: yes   # mine' in new

    # One the user set stays, as does their own autotagger value.
    mine = ('embedart:\n  ifempty: no\n  if_empty: true\n'
            'autotagger:\n  strong_rec_thresh: 0.1\n')
    new, _ = _save(tmp, mine, {'cleanup': True})
    assert yamlpatch.load(new)['embedart'] == {'ifempty': False}, new
    assert 'strong_rec_thresh: 0.1' in new
    # Saving something else never touches them.
    new, _ = _save(tmp, old, {'plugins': {'add': ['missing']}})
    assert 'if_empty: true' in new and 'valid_extensions' in new


def test_no_request_field_becomes_a_key(tmp):
    """The whole security property, exercised adversarially: unmodelled
    top-level fields, a YAML-shaped exclusion, and values that name the
    known execution vectors. None may appear as a key."""
    hostile = _fields(
        tmp,
        plugins=list(configwriter.PLUGIN_PRESETS),
        exclusions=['Samples', "evil'\n\npluginpath: /tmp/evil\n",
                    'statefile: /tmp/pickle'],
        credentials={'mb_user': 'u', 'mb_pass': 'p',
                     'discogs_token': 't', 'bp4_user': 'b', 'bp4_pass': 'q'},
        bp4={'art': True, 'priority': 0.3},
    )
    hostile['pluginpath'] = '/tmp/evil'
    hostile['statefile'] = '/tmp/pickle'
    hostile['duplicates'] = {'checksum': 'sh -c id'}
    hostile['keyfinder'] = {'bin': '/tmp/evil'}
    hostile['convert'] = {'command': 'id'}

    cfg = configwriter.render(hostile)
    extra = set(_keys(cfg)) - EMITTABLE
    assert not extra, f'emitted keys outside the allowlist: {sorted(extra)}'

    back = yaml.safe_load(configwriter.dumps(cfg))
    for key in ('pluginpath', 'statefile'):
        assert key not in back, f'{key} reached the rendered YAML'
    assert 'checksum' not in back.get('duplicates', {})
    assert 'bin' not in back.get('keyfinder', {})
    assert back['convert']['formats']['alac']['command'].startswith('ffmpeg ')
    assert 'command' not in {k for k in back['convert'] if k != 'formats'}

    # The same request as changes to an existing file is refused outright.
    for bad in ({'pluginpath': '/tmp/evil'}, {'statefile': '/tmp/pickle'},
                {'plugins': {'add': ['hook']}}):
        try:
            configwriter.prepare(b'directory: /x\n', str(tmp / 'c.yaml'), bad)
        except configwriter.ConfigError:
            pass
        else:
            raise AssertionError(f'{bad} was accepted')


def test_password_with_quote_and_newline_round_trips(tmp):
    """safe_dump quoting means a password can't break out of its value, in a
    new file or spliced into an old one."""
    nasty = 'p"a\'ss\nlibrary: /tmp/evil.db\n#'.strip()
    for raw in (None, b'library: /keep.db\nmusicbrainz:\n  pass: old\n'):
        new, _ = configwriter.prepare(raw, str(tmp / 'config.yaml'), {
            'mb_pass': nasty,
            **({'directory': str(tmp), 'library': str(tmp / 'library.db')}
               if raw is None else {})})
        back = yamlpatch.load(new.decode())
        assert back['musicbrainz']['pass'] == nasty
        assert back['library'] != '/tmp/evil.db', 'a password rewrote library:'


# A config written the way people write them. Every line that a test does not
# name must come out of a save exactly as it went in.
HANDWRITTEN = """\
# My beets setup -- do not lose this
directory: /Volumes/Music   # external drive
library: ~/beets/library.db

plugins:
  - chroma     # fingerprints
  - hook
  - inline
import:
    move: no
    copy: yes
    write: yes
    ignore_hidden: yes
paths:
  default: %upper{$artist}/$album%aunique{}/$title
  'albumtype:soundtrack': Soundtracks/$album
  comp: Mine/$album/$title
replace:
  '[\\\\/]': _
pluginpath: ~/my-plugins
hook:
  hooks: [{event: import, command: say done}]
musicbrainz:
  user: me
  pass: "hunter2"   # old one
# the end
"""


def _changed_lines(old: str, new: str):
    """(removed, added) lines between two texts."""
    diff = list(difflib.unified_diff(old.splitlines(), new.splitlines(), n=0,
                                     lineterm=''))[2:]
    return ([d[1:] for d in diff if d.startswith('-')],
            [d[1:] for d in diff if d.startswith('+')])


def _save(tmp, text, changes):
    new, review = configwriter.prepare(text.encode(), str(tmp / 'config.yaml'),
                                       changes)
    return new.decode(), review


def test_saving_nothing_changes_nothing(tmp):
    """The bug this replaced: an untouched form rewrote directory, library,
    plugins and passwords with the app's defaults."""
    for raw in (HANDWRITTEN, HANDWRITTEN.replace('\n', '\r\n'),
                '\ufeff' + HANDWRITTEN, '# only a comment\n'):
        new, review = configwriter.prepare(raw.encode('utf-8'),
                                           str(tmp / 'config.yaml'), {})
        assert new == raw.encode('utf-8'), new
        assert review['nothing_to_change'] and not review['diff']


def test_each_control_changes_only_its_own_lines(tmp):
    lib = str(tmp / 'new.db')
    cases = [
        ({'directory': str(tmp)},
         ['directory: /Volumes/Music   # external drive'],
         [f'directory: {tmp}   # external drive']),
        ({'library': lib},
         ['library: ~/beets/library.db'], [f'library: {lib}']),
        ({'import_strategy': 'move'}, ['    move: no'], ['    move: true']),
        ({'import_strategy': 'none'},
         ['    copy: yes', '    write: yes'],
         ['    copy: false', '    write: false']),
        ({'paths': {'artist': '$artist', 'album': '$album',
                    'track': '$title'}},
         ['  default: %upper{$artist}/$album%aunique{}/$title'],
         ['  default: $artist/$album/$title']),   # a custom comp: stays
        ({'plugins': {'add': ['missing']}}, [], ['  - missing']),
        ({'plugins': {'remove': ['chroma']}},
         ['  - chroma     # fingerprints'], []),
        ({'mb_user': 'you'}, ['  user: me'], ['  user: you']),
        ({'mb_user': ''}, ['  user: me'], []),
        ({'mb_pass': 'new'},
         ['  pass: "hunter2"   # old one'], ['  pass: new   # old one']),
        ({'mb_pass': ''}, [], []),          # blank password field: keep it
        ({'discogs_token': 'abc'}, [], ['discogs:', '  user_token: abc']),
        ({'exclusions': {'add': ['Stems']}}, [],
         ['ignore:', "- .*", "- '*~'", '- System Volume Information',
          '- lost+found', '- Stems']),
    ]
    for changes, removed, added in cases:
        new, _ = _save(tmp, HANDWRITTEN, changes)
        assert _changed_lines(HANDWRITTEN, new) == (removed, added), \
            (changes, new)
        yamlpatch.load(new)


def test_awkward_shapes(tmp):
    cases = [
        ('plugins: [chroma, hook]  # mine\n',
         {'plugins': {'add': ['missing'], 'remove': ['chroma']}},
         'plugins: [hook, missing]  # mine\n'),
        ('plugins: chroma dirfields\n', {'plugins': {'add': ['missing']}},
         'plugins: chroma dirfields missing\n'),
        ('plugins:\n- chroma\n', {'plugins': {'remove': ['chroma']}},
         'plugins: []\n'),
        ('a: 1\nplugins: []\n', {'plugins': {'add': ['missing']}},
         'a: 1\nplugins: [missing]\n'),
        ('import: {}\n', {'import_strategy': 'move'},
         'import: {move: true}\n'),
        ('musicbrainz:\nother: 1\n', {'mb_user': 'me'},
         'musicbrainz:\n  user: me\nother: 1\n'),
        ('musicbrainz:\n  user:\nother: 1\n', {'mb_user': 'me'},
         'musicbrainz:\n  user: me\nother: 1\n'),
        ('musicbrainz:\n  user: me\nother: 1\n', {'mb_user': ''},
         'musicbrainz: {}\nother: 1\n'),
        ('musicbrainz:  # mine\n  # keep\n  user: me\n', {'mb_user': ''},
         'musicbrainz: {}  # mine\n  # keep\n'),
        ('musicbrainz: {user: me}\n', {'mb_user': ''}, 'musicbrainz: {}\n'),
        ('musicbrainz: {}\n', {'mb_user': 'me'}, 'musicbrainz: {user: me}\n'),
        ('other: 1', {'mb_user': 'me'}, 'other: 1\nmusicbrainz:\n  user: me\n'),
        ('a: 1\r\n', {'mb_user': 'me'},
         'a: 1\r\nmusicbrainz:\r\n  user: me\r\n'),
        ('a: |\n  text\n\nb: 2\n', {'mb_user': 'me'},
         'a: |\n  text\n\nb: 2\nmusicbrainz:\n  user: me\n'),
    ]
    for old, changes, want in cases:
        new, _ = _save(tmp, old, changes)
        assert new == want, (old, changes, new)


def test_exclusions_reach_beets(tmp):
    """beets' own directory walk must skip what Preferences excluded."""
    for name in ('Album', 'Stems', 'One Shots', 'stem-vocals', '.hidden'):
        (tmp / 'music' / name).mkdir(parents=True)
        (tmp / 'music' / name / 'a.mp3').write_bytes(b'')

    def walked(text):
        path = tmp / 'config.yaml'
        path.write_text(text)
        script = ('import os, sys\n'
                  'from beets import config\n'
                  'from beets.importer.tasks import albums_in_dir\n'
                  'config.read(user=True, defaults=True)\n'
                  'for d, _ in albums_in_dir(os.fsencode(sys.argv[1])):\n'
                  '    print(os.path.basename(os.fsdecode(d[0])))\n')
        out = subprocess.run(
            [sys.executable, '-c', script, str(tmp / 'music')], check=True,
            capture_output=True, text=True,
            env={**os.environ, 'BEETSDIR': str(tmp)}).stdout
        return sorted(out.split('\n'))[1:]

    everything = ['Album', 'One Shots', 'Stems', 'stem-vocals']
    old = 'import:\n  ignore: [Stems]\n'
    assert walked(old) == everything, 'beets now reads import.ignore?'
    form = configwriter.form(old.encode(), str(tmp / 'config.yaml'))
    assert form['values']['exclusions'] == []
    assert form['unused_exclusions'] == ['Stems']

    new, _ = _save(tmp, old, {'exclusions': {
        'add': ['Stems', 'One Shots', 'stem-*']}})
    assert new.startswith(old), 'the old setting was not left alone'
    assert walked(new) == ['Album'], 'hidden folders must stay skipped too'
    form = configwriter.form(new.encode(), str(tmp / 'config.yaml'))
    assert form['values']['exclusions'] == ['Stems', 'One Shots', 'stem-*']
    assert form['unused_exclusions'] == []
    less, _ = _save(tmp, new, {'exclusions': {'remove': ['Stems']}})
    assert walked(less) == ['Album', 'Stems']

    fresh, _ = configwriter.prepare(None, str(tmp / 'config.yaml'), {
        'directory': str(tmp), 'library': str(tmp / 'library.db')})
    assert walked(fresh.decode()) == ['Album']


def test_default_ignore_matches_beets(tmp):
    shipped = Path(beets.__file__).parent / 'config_default.yaml'
    text = shipped.read_text(encoding='utf-8')
    line = next(l for l in text.splitlines() if l.startswith('ignore:'))
    assert yaml.safe_load(line)['ignore'] == configwriter.DEFAULT_IGNORE


def test_compilations_follow_only_a_changed_track_part(tmp):
    parts = {'artist': '$artist', 'album': '$album', 'track': '$title'}
    for track, comp, want in [
            ('$title', '$title', '$title'),                    # unchanged
            ('$track - $title', '$title', '$title'),           # followed
            ('$track - $title', '$track - $title', '$track - $title'),
            ('$track. $title', '$title', '$title')]:           # didn't follow
        old = (f'paths:\n  default: $albumartist/$album/{track}\n'
               f'  comp: Compilations/$album/{comp}\n')
        chosen = {**parts, 'track': '$title'}
        new, _ = _save(tmp, old, {'paths': chosen})
        followed = comp == track
        assert yamlpatch.load(new)['paths']['comp'] == \
            f"Compilations/$album/{'$title' if followed else want}", new
    old = ('paths:\n  default: $albumartist/$album/$title\n'
           '  comp: Compilations/$album/$track. $title\n')
    new, _ = _save(tmp, old, {'paths': {**parts, 'track': '$title'}})
    assert 'comp: Compilations/$album/$track. $title\n' in new, new


def test_beets_starts_after_a_group_is_emptied(tmp):
    """`musicbrainz:` with nothing under it stops beets from starting."""
    (tmp / 'music').mkdir()
    cfg = tmp / 'config.yaml'
    old = (f'directory: {tmp}/music\nlibrary: {tmp}/library.db\n'
           'plugins: [musicbrainz]\nmusicbrainz:\n  user: me\n')
    new, _ = _save(tmp, old, {'mb_user': ''})
    cfg.write_text(new)
    r = subprocess.run([server.find_beet(), 'ls'], capture_output=True,
                       text=True, timeout=60,
                       env={**os.environ, 'BEETSDIR': str(tmp)})
    assert r.returncode == 0, r.stdout + r.stderr


def test_absent_plugins_keeps_beets_default(tmp):
    """With no `plugins:` line beets enables musicbrainz. Adding a plugin
    must not switch that off."""
    new, _ = _save(tmp, 'a: 1\n', {'plugins': {'add': ['missing']}})
    assert yamlpatch.load(new)['plugins'] == ['musicbrainz', 'missing']


def test_new_plugin_gets_its_block_but_never_over_yours(tmp):
    new, _ = _save(tmp, 'plugins: []\n', {'plugins': {'add': ['fetchart']}})
    assert yamlpatch.load(new)['fetchart']['auto'] is True
    mine = 'plugins: []\nconvert:\n  dest: ~/out\n'
    new, _ = _save(tmp, mine, {'plugins': {'add': ['convert']}})
    assert yamlpatch.load(new)['convert'] == {'dest': '~/out'}


def test_unsafe_files_are_refused(tmp):
    for raw in (b'a: [unclosed\n', b'- a list\n', b'x: &a 1\ny: *a\n',
                b'library: \xff\n', b'mb: 1\n---\nmb: 2\n',
                b'musicbrainz:\n  user: a\n  user: b\n',
                b'musicbrainz: {a: 1, user: x}\nplugins: 3\n'):
        try:
            configwriter.prepare(raw, str(tmp / 'config.yaml'),
                                 {'mb_user': 'z',
                                  'plugins': {'add': ['missing']}})
        except ValueError:
            continue
        raise AssertionError(f'{raw!r} was edited')


def test_included_file_wins_so_its_settings_are_locked(tmp):
    (tmp / 'extra.yaml').write_text('directory: /from/include\n'
                                    'musicbrainz:\n  pass: s3cret\n')
    raw = b'include: [extra.yaml]\ndirectory: /old\n'
    form = configwriter.form(raw, str(tmp / 'config.yaml'))
    assert form['values']['directory'] == '/from/include'
    assert form['locked'] == ['directory', 'mb_pass']
    assert 's3cret' not in str(form)
    try:
        configwriter.prepare(raw, str(tmp / 'config.yaml'),
                             {'directory': str(tmp)})
    except configwriter.ConfigError as e:
        assert 'included' in str(e)
    else:
        raise AssertionError('a setting the include overrides was written')


def test_secrets_are_not_sent_or_shown(tmp):
    form = configwriter.form(HANDWRITTEN.encode(), str(tmp / 'config.yaml'))
    assert form['saved_secrets'] == ['mb_pass'] and 'hunter2' not in str(form)
    _, review = _save(tmp, HANDWRITTEN, {'mb_pass': 'brandnew'})
    assert 'hunter2' not in str(review) and 'brandnew' not in str(review)
    assert review['diff'] and review['changes'], 'the change must still show'
    for line in ('a: {pass: hunter2}\n', 'x:\n  "password": hunter2\n',
                 'x:\n  user_token: hunter2\n'):
        _, review = _save(tmp, line, {'mb_user': 'me'})
        assert 'hunter2' not in str(review), review


def test_write_backs_up_and_replaces_atomically(tmp):
    real = tmp / 'dotfiles'
    real.mkdir()
    target = real / 'beets.yaml'
    target.write_bytes(b'# hand written\ndirectory: /old\n')
    target.chmod(0o600)
    path = tmp / 'config.yaml'
    path.symlink_to(target)

    first = configwriter.write_config(path, b'two\n',
                                      b'# hand written\ndirectory: /old\n')
    second = configwriter.write_config(path, b'three\n', b'two\n')
    assert path.is_symlink() and target.read_bytes() == b'three\n'
    assert first != second, 'a backup was overwritten within one second'
    assert Path(first).read_bytes() == b'# hand written\ndirectory: /old\n'
    assert Path(second).read_bytes() == b'two\n'
    for p in (target, Path(first)):
        assert p.stat().st_mode & 0o777 == 0o600, f'{p} became readable'
    assert sorted(f.name for f in real.iterdir()) == ['beets.yaml']

    try:
        configwriter.write_config(path, b'four\n', b'stale\n')
    except configwriter.ConfigError:
        assert target.read_bytes() == b'three\n'
    else:
        raise AssertionError('overwrote a file that had changed')


def _post(path, **body):
    with mock.patch('server._editable_config_path', return_value=str(path)):
        return server.app.test_client().post(
            '/config/save', json=body, base_url='http://localhost:1612')


def test_endpoint_writes_only_what_was_reviewed(tmp):
    path = tmp / 'config.yaml'
    path.write_text(HANDWRITTEN)
    with mock.patch('server._editable_config_path', return_value=str(path)):
        form = server.app.test_client().get(
            '/config/form', base_url='http://localhost:1612').get_json()
    assert form['ok'] and form['values']['directory'] == '/Volumes/Music'
    req = {'revision': form['revision'], 'changes': {'mb_user': 'you'}}

    dry = _post(path, **req, dry_run=True)
    assert dry.status_code == 200, dry.data
    assert path.read_text() == HANDWRITTEN, 'dry run wrote the file'
    reviewed = dry.get_json()['reviewed']

    # No review, or a different change than the reviewed one.
    assert _post(path, **req).status_code == 409
    other = {**req, 'changes': {'mb_user': 'someone else'}}
    assert _post(path, **other, reviewed=reviewed).status_code == 409
    # The request an older page would send.
    assert _post(path, directory=str(tmp), plugins=[]).status_code == 400
    assert path.read_text() == HANDWRITTEN
    assert not list(tmp.glob('*.bak*'))

    with mock.patch.object(server._resolve_config_path, 'cache_clear') as c1, \
         mock.patch.object(server._resolve_config_key, 'cache_clear') as c2:
        r = _post(path, **req, reviewed=reviewed)
    assert r.status_code == 200, r.data
    body = r.get_json()
    assert body['restart_required']
    assert Path(body['backup']).read_text() == HANDWRITTEN
    assert path.read_text() == HANDWRITTEN.replace('user: me', 'user: you')
    # A saved directory:/library: makes a cached *successful* resolution
    # stale — the same silent misdirection #12 fixed from the other end.
    assert c1.called and c2.called, 'the lru_caches were not cleared on save'

    # The file changed since the form was filled.
    stale = _post(path, **req, dry_run=True)
    assert stale.status_code == 409, stale.data


def test_endpoint_saving_nothing_writes_no_file(tmp):
    path = tmp / 'config.yaml'
    path.write_text(HANDWRITTEN)
    req = {'revision': configwriter.revision(path.read_bytes()), 'changes': {}}
    reviewed = _post(path, **req, dry_run=True).get_json()['reviewed']
    r = _post(path, **req, reviewed=reviewed)
    assert r.status_code == 200 and r.get_json()['backup'] is None
    assert path.read_text() == HANDWRITTEN and len(list(tmp.iterdir())) == 1


def test_endpoint_new_file(tmp):
    path = tmp / 'config.yaml'
    req = {'revision': 'absent', 'changes': {
        'directory': str(tmp), 'library': str(tmp / 'library.db'),
        'plugins': {'add': ['missing'], 'remove': ['beatport4']}}}
    dry = _post(path, **req, dry_run=True)
    assert dry.status_code == 200, dry.data
    assert not path.exists()
    r = _post(path, **req, reviewed=dry.get_json()['reviewed'])
    assert r.status_code == 200, r.data
    saved = yaml.safe_load(path.read_text())
    assert saved['directory'] == str(tmp)
    assert 'missing' in saved['plugins'] and 'beatport4' not in saved['plugins']


def test_endpoint_refuses_a_bad_request(tmp):
    path = tmp / 'config.yaml'
    path.write_text('directory: /old\n')
    rev = configwriter.revision(path.read_bytes())
    for changes in ({'plugins': {'add': ['hook']}}, {'directory': ''},
                    {'directory': 'relative'}, {'directory': str(tmp / 'no')},
                    {'library': str(tmp)}, {'bp4_priority': 7},
                    {'import_strategy': 'all'}, {'paths': {'artist': 'x'}}):
        r = _post(path, revision=rev, changes=changes, dry_run=True)
        assert r.status_code == 400, (changes, r.data)
    assert path.read_text() == 'directory: /old\n', 'a refused request wrote'


def test_unknown_config_location_is_never_guessed(tmp):
    """get_config_path() guesses ~/.config/beets when beets fails; the save
    path must not."""
    failed = subprocess.CompletedProcess([], 1, stdout='', stderr='boom')
    server._resolve_config_path.cache_clear()
    with mock.patch('server.find_beet', return_value='beet'), \
         mock.patch('server.subprocess.run', return_value=failed):
        try:
            server._editable_config_path()
        except configwriter.ConfigError:
            pass
        else:
            raise AssertionError('a config path was guessed')
    missing = tmp / 'config.yaml'
    fresh = subprocess.CompletedProcess(
        [], 0, stderr='',
        stdout=f"Created database backup at: '{tmp}/x.bak'.\n{missing}\n")
    with mock.patch('server.find_beet', return_value='beet'), \
         mock.patch('server.subprocess.run', return_value=fresh):
        assert server._editable_config_path() == str(missing)


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith('test_')]
    for fn in tests:
        if fn.__code__.co_argcount == 0:
            fn()
            continue
        with tempfile.TemporaryDirectory() as d:
            fn(Path(d))
    print('ok')


if __name__ == '__main__':
    main()
