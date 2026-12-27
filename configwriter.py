#!/usr/bin/env python3
"""
Reads and changes beets config.yaml for Preferences (#128).

Two rules, in order of importance:

1. **Saving changes only what the user changed.** Preferences is filled from
   the file (form()), sends back just the controls the user touched, and each
   one is spliced into the original text (yamlpatch). Comments, hand-written
   settings, plugins without a checkbox and settings the app has no control
   for stay byte for byte. prepare() returns the exact line diff, and the
   server only writes the bytes whose hash the user reviewed.

2. **The server never accepts YAML.** It accepts field values and writes the
   YAML itself, so no request field can reach the file as a *key*. That is
   structural rather than a mitigation: a key absent from the literals below
   cannot be introduced no matter what the request says.

Stated as an allowlist of emittable keys, deliberately, not a denylist of
dangerous ones. #128's own first pass named `convert.command` as "the"
code-execution vector and missed three more: `duplicates.checksum`
(shlex.split -> command_output), `keyfinder.bin` (argv[0]) and `statefile`
— which is a *core* key, always active, reaching `pickle.load` in
beets/importer/state.py, so no plugin allowlist sees it at all. Enumeration
already failed once here, and beets' config surface drifts every release, so
any denylist is wrong again at the next upgrade.

What this module can and cannot do, precisely:

  - It cannot *introduce or modify* `pluginpath`, `statefile`,
    `duplicates.checksum`, `keyfinder.bin` or `convert.*.command` from a
    request. The convert commands come from PLUGIN_PRESETS below, and only
    when the user enables convert and has no `convert:` block of their own.
  - It leaves one already present in the user's file exactly where it is.

Not checked here, having been checked against beets 2.13.1 sources rather
than assumed: `paths:` templates cannot execute Python (functemplate builds
its AST structurally and resolves function names from a dict parameter, so
`%__import__{os}` is a missing key, not a builtin), and neither
fetchart/embedart nor musicbrainz expose an executable or a redirectable
host as a config key in this version.
"""
import difflib
import hashlib
import os
import re
import stat
import tempfile
import time
from pathlib import Path

import yaml

import yamlpatch

# Every plugin Preferences can enable, mapped to the config block it emits
# ({} = enabled, no block of its own). This dict is the allowlist twice over:
# a name that isn't a key here is refused rather than passed through into
# `plugins:`, and a key that isn't written literally in a value here is not
# emittable. Blocks are the ones beetsgui.html's buildConfig() hardcoded
# client-side (#128 moves them here, where a request cannot reach them).
#
# `keyfinder`, `duplicates` and `lyrics` are enableable but get no block —
# that is what keeps `keyfinder.bin`, `duplicates.checksum` and
# `lyrics.rest_directory` unemittable while the plugins themselves stay
# available.
PLUGIN_PRESETS: dict[str, dict] = {
    'musicbrainz': {'data_source_mismatch_penalty': 0.4},
    'chroma':      {'auto': True},
    'beatport4':   {},          # art/priority filled in by render()
    'discogs':     {'data_source_mismatch_penalty': 0.5},
    'deezer':      {},
    'spotify':     {},
    'tidal':       {},
    'fetchart':    {'auto': True,
                    'sources': ['filesystem', 'coverart', 'itunes', 'amazon']},
    'embedart':    {'auto': True, 'ifempty': True},
    'lastgenre':   {'auto': True, 'source': 'album', 'count': 1,
                    'min_weight': 10, 'fallback': 'Electronic'},
    'fromfilename': {},
    'convert':     {'format': 'alac',
                    'never_convert_lossy_files': True,
                    'formats': {
                        'alac': {'command': 'ffmpeg -i $source -c:a alac '
                                            '-map_metadata 0 $dest',
                                 'extension': 'm4a'},
                        'mp3_320': {'command': 'ffmpeg -i $source -y -vn '
                                               '-c:a libmp3lame -b:a 320k $dest',
                                    'extension': 'mp3'}}},
    'autobpm':     {},
    'keyfinder':   {},
    'lyrics':      {},
    'duplicates':  {},
    'missing':     {},
    'mbsync':      {},
    'importfeeds': {'formats': 'm3u_multi', 'dir': '~/Playlister/'},
}

# Once offered by Preferences, but of no use: why. Preferences offers to take
# them out of a file that still lists one.
RETIRED_PLUGINS = {
    'dirfields': 'there is no such plugin',            # #197
    'bpsync': 'Beatport has retired the service it asks',
}

# Plugins that are one config line away from arbitrary code execution:
# `inline` evaluates Python from the config, `hook` runs a shell command per
# event, `loadext` loads a SQLite extension .so, and the rest take an
# executable path. None is in PLUGIN_PRESETS, so none is reachable — but
# that is a property of a hand-written list, so test_config_save.py asserts
# the intersection stays empty.
NEVER_PRESET = frozenset({'inline', 'hook', 'loadext', 'play', 'replaygain',
                          'absubmit', 'badfiles', 'edit'})

# The only request fields that become YAML *values*, each at a key path
# written literally right here. A credential field not in this map is a 400.
CREDENTIAL_KEYS = {
    'mb_user':       ('musicbrainz', 'user'),
    'mb_pass':       ('musicbrainz', 'pass'),
    'discogs_token': ('discogs', 'user_token'),
    'bp4_user':      ('beatport4', 'username'),
    'bp4_pass':      ('beatport4', 'password'),
}

# Radio-button values in Preferences, not free text (#128: an enum).
IMPORT_STRATEGIES = {
    'move': {'move': True,  'write': True},
    'copy': {'copy': True,  'write': True},
    'none': {'copy': False, 'write': False},
}

# beets' own `ignore:` list. Writing that key replaces it, so the app's
# exclusions are added after these. test_config_save.py checks it matches beets.
DEFAULT_IGNORE = ['.*', '*~', 'System Volume Information', 'lost+found']

# The controls Preferences offers for the folder structure.
PATH_PARTS = {
    'artist': ('$albumartist', '$artist'),
    'album':  ('$year - $album', '$album', '$album ($year)'),
    'track':  ('$track - $title', '$track. $title', '$title'),
}

# What Preferences shows, and writes, when there is no config file yet.
NEW_DEFAULTS = {
    'directory': '~/Music/Library',
    'library': '~/Music/library.db',
    'import_strategy': 'copy',
    'paths': {'artist': '$albumartist', 'album': '$year - $album',
              'track': '$track - $title'},
    'plugins': ['musicbrainz', 'chroma', 'beatport4', 'discogs', 'fetchart',
                'embedart', 'lastgenre', 'fromfilename',
                'duplicates', 'mbsync', 'importfeeds'],
    'exclusions': ['Samples', 'Sample', 'Stems', 'Splice', 'Ableton',
                   'One Shots', 'One-Shots', 'One_Shots', 'stem-*', 'Coverart',
                   'Music Lib + Traktor', 'TRAKTOR*', '*.als', '*.nml'],
    'mb_user': '', 'mb_pass': '', 'discogs_token': '',
    'bp4_user': '', 'bp4_pass': '',
    'bp4_art': True,
    'bp4_priority': 0.3,
}

# Never sent to the browser, and hidden in the review.
SECRET_FIELDS = ('mb_pass', 'discogs_token', 'bp4_pass')
SECRET_KEYS = ('pass', 'password', 'user_token', 'token', 'apikey', 'api_key',
               'client_secret', 'secret')
HIDDEN = '••••••'


class ConfigError(ValueError):
    """A request this module refuses to render. Becomes a 400."""


def _text(fields, name, default=None):
    v = fields.get(name, default)
    if not isinstance(v, str) or not v.strip():
        raise ConfigError(f'{name} must be a non-empty string')
    return v.strip()


def render(fields: dict) -> dict:
    """Field values -> the config structure this app owns.

    Every key in the result is a literal in this function or in
    PLUGIN_PRESETS. Raises ConfigError on anything it won't render.
    """
    directory = _text(fields, 'directory')
    library = _text(fields, 'library')
    if not os.path.isdir(os.path.expanduser(directory)):
        raise ConfigError(f'directory does not exist: {directory}')
    lib_parent = os.path.dirname(os.path.expanduser(library)) or '.'
    if not os.path.isdir(lib_parent):
        raise ConfigError(f"library's folder does not exist: {lib_parent}")

    strategy = fields.get('import_strategy')
    if strategy not in IMPORT_STRATEGIES:
        raise ConfigError('import_strategy must be one of '
                          + ', '.join(sorted(IMPORT_STRATEGIES)))

    plugins = fields.get('plugins') or []
    if not isinstance(plugins, list):
        raise ConfigError('plugins must be a list')
    unknown = [str(p) for p in plugins if p not in PLUGIN_PRESETS]
    if unknown:
        raise ConfigError('unknown plugin(s): ' + ', '.join(unknown))

    exclusions = fields.get('exclusions') or []
    if not isinstance(exclusions, list) or any(not isinstance(e, str)
                                               for e in exclusions):
        raise ConfigError('exclusions must be a list of strings')

    paths = fields.get('paths') or {}
    artist = _text(paths, 'artist', '$albumartist')
    album = _text(paths, 'album', '$year - $album')
    track = _text(paths, 'track', '$track - $title')

    imp = dict(IMPORT_STRATEGIES[strategy])

    cfg = {
        'directory': directory,
        'library': library,
        'import': imp,
        'paths': {
            'default': f'{artist}/{album}/{track}',
            'singleton': 'Various/$artist - $title',
            'comp': f'Compilations/$album/{track}',
        },
        'plugins': list(plugins),
    }
    # Top level: beets never reads an `import: ignore:`.
    if exclusions:
        cfg['ignore'] = DEFAULT_IGNORE + [e for e in exclusions
                                          if e not in DEFAULT_IGNORE]

    # A block is emitted only for an enabled plugin. Disabling one drops it
    # from `plugins:` — which is what actually turns it off — and leaves any
    # block alone rather than deleting settings the user may come back to.
    for name in plugins:
        preset = PLUGIN_PRESETS[name]
        if preset:
            cfg[name] = _deepcopy(preset)
    if 'importfeeds' in plugins:
        cfg['importfeeds']['relative_to'] = directory
    if 'beatport4' in plugins:
        bp4 = fields.get('bp4') or {}
        cfg['beatport4'] = {'art': bool(bp4.get('art', True)),
                            'data_source_mismatch_penalty':
                                _penalty(bp4.get('priority', 0.3))}

    creds = fields.get('credentials') or {}
    if not isinstance(creds, dict):
        raise ConfigError('credentials must be an object')
    unknown = sorted(set(creds) - set(CREDENTIAL_KEYS))
    if unknown:
        raise ConfigError('unknown credential field(s): ' + ', '.join(unknown))
    for field, (plugin, key) in CREDENTIAL_KEYS.items():
        if plugin not in plugins:
            continue
        value = creds.get(field)
        value = value.strip() if isinstance(value, str) else ''
        if value:
            cfg.setdefault(plugin, {})[key] = value

    return cfg


def _penalty(v):
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ConfigError(f'priority must be a number, got {v!r}')
    if not 0 <= f <= 1:
        raise ConfigError(f'priority must be between 0 and 1, got {f}')
    return f


def _deepcopy(d):
    return {k: _deepcopy(v) if isinstance(v, dict) else
            (list(v) if isinstance(v, list) else v) for k, v in d.items()}


# ── Reading the existing file ─────────────────────────────────────────────────

def revision(raw) -> str:
    """Identifies the exact bytes on disk. `None` is a file that isn't there."""
    return 'absent' if raw is None else hashlib.sha256(raw).hexdigest()


def _decode(raw) -> tuple:
    """(text, bom). Refuses anything that isn't UTF-8: replacing bad bytes
    would rewrite them on save."""
    if raw is None:
        return '', b''
    bom = b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b''
    try:
        return raw[len(bom):].decode('utf-8'), bom
    except UnicodeDecodeError:
        raise ConfigError('your config file is not UTF-8 text, so beetsGUI '
                          'will not rewrite it')


def _is_new(text) -> bool:
    return not text.strip()


def _names(value) -> list:
    """`plugins:` as a list. beets also accepts one space-separated string."""
    if isinstance(value, str):
        return value.split()
    return [str(v) for v in value] if isinstance(value, list) else []


def _ignored(data) -> list:
    """The names and patterns beets skips on import."""
    if 'ignore' not in data:
        return list(DEFAULT_IGNORE)
    return _names(data['ignore'])


def _group(data, key) -> dict:
    v = data.get(key)
    return v if isinstance(v, dict) else {}


def _dead_settings(data) -> list:
    """What earlier versions of this app wrote into the file and beets never
    reads, as (what to tell the user, yamlpatch operations)."""
    found = []
    embedart = _group(data, 'embedart')
    if 'if_empty' in embedart:
        ops = []
        if 'ifempty' not in embedart:
            ops.append(('set', ('embedart', 'ifempty'),
                        bool(embedart['if_empty'])))
        ops.append(('delete', ('embedart', 'if_empty')))
        found.append(('embedart: if_empty (beets calls it ifempty, so cover '
                      'art already in your files can be replaced)', ops))
    if 'valid_extensions' in _group(data, 'import'):
        found.append(('import: valid_extensions',
                      [('delete', ('import', 'valid_extensions'))]))
    # Only the value this app wrote. Anything else was typed by the user.
    if _group(data, 'autotagger') == {'strong_rec_thresh': 0.04}:
        found.append(('autotagger', [('delete', ('autotagger',))]))
    listed = _names(data.get('plugins'))
    for name, why in RETIRED_PLUGINS.items():
        if name in listed:
            found.append((f'the {name} plugin ({why})',
                          [('remove_items', ('plugins',), [name])]))
    return found


def _enabled_plugins(data) -> list:
    # beets' own default when the file has no `plugins:` line.
    return _names(data['plugins']) if 'plugins' in data else ['musicbrainz']


def _overlay(base, top) -> dict:
    out = dict(base)
    for k, v in top.items():
        out[k] = (_overlay(out[k], v)
                  if isinstance(v, dict) and isinstance(out.get(k), dict) else v)
    return out


def _read_includes(data, config_dir) -> tuple:
    """(settings from `include:` files, warnings). beets gives these
    precedence over the main file, so editing a setting they define would
    change nothing."""
    listed = data.get('include') or []
    if isinstance(listed, str):
        listed = [listed]
    merged, warnings = {}, []
    for name in listed:
        path = Path(os.path.expanduser(str(name)))
        if not path.is_absolute():
            path = Path(config_dir) / path
        try:
            merged = _overlay(merged, yamlpatch.load(
                path.read_text(encoding='utf-8')))
        except (OSError, UnicodeDecodeError, yamlpatch.PatchError):
            warnings.append(f'Your config includes {path}, which could not be '
                            'read. Settings in it are not shown here.')
    return merged, warnings


def _strategy(imp):
    move, copy, write = (imp.get('move', False), imp.get('copy', True),
                         imp.get('write', True))
    if move:
        return 'move' if write else None
    if copy and write:
        return 'copy'
    return 'none' if not copy and not write else None


def _split_pattern(pattern):
    for a in PATH_PARTS['artist']:
        for b in PATH_PARTS['album']:
            for c in PATH_PARTS['track']:
                if pattern == f'{a}/{b}/{c}':
                    return {'artist': a, 'album': b, 'track': c}
    return None


def _values(data) -> dict:
    """What each control should show for this (effective) config."""
    imp, paths = _group(data, 'import'), _group(data, 'paths')
    pattern = paths.get('default')
    bp4 = _group(data, 'beatport4')
    return {
        'directory': str(data.get('directory') or ''),
        'library': str(data.get('library') or ''),
        'import_strategy': _strategy(imp),
        'paths': _split_pattern(pattern),
        'custom_pattern': (str(pattern) if pattern
                           and not _split_pattern(pattern) else ''),
        'plugins': [p for p in _enabled_plugins(data) if p in PLUGIN_PRESETS],
        'exclusions': [e for e in _ignored(data) if e not in DEFAULT_IGNORE],
        'mb_user': str(_group(data, 'musicbrainz').get('user') or ''),
        'bp4_user': str(bp4.get('username') or ''),
        'bp4_art': bool(bp4.get('art', False)),
        'bp4_priority': bp4.get('data_source_mismatch_penalty'),
        'mb_pass': '', 'discogs_token': '', 'bp4_pass': '',
    }


# Control -> the settings it writes.
FIELD_KEYS = {
    'directory': ('directory',),
    'library': ('library',),
    'import_strategy': ('import.copy', 'import.move', 'import.write'),
    'paths': ('paths.default',),
    'plugins': ('plugins',),
    'exclusions': ('ignore',),
    'cleanup': (),          # remove what beets never reads
    'bp4_art': ('beatport4.art',),
    'bp4_priority': ('beatport4.data_source_mismatch_penalty',),
    **{field: (f'{plugin}.{key}',)
       for field, (plugin, key) in CREDENTIAL_KEYS.items()},
}


def _defines(data, dotted) -> bool:
    for key in dotted.split('.'):
        if not isinstance(data, dict) or key not in data:
            return False
        data = data[key]
    return True


def _locked(included) -> list:
    return sorted(f for f, keys in FIELD_KEYS.items()
                  if any(_defines(included, k) for k in keys))


def form(raw, path) -> dict:
    """Everything Preferences needs to show the file as it is."""
    text, _ = _decode(raw)
    result = {'revision': revision(raw), 'exists': not _is_new(text),
              'locked': [], 'warnings': [], 'saved_secrets': [],
              'unused_exclusions': [], 'dead_settings': []}
    if _is_new(text):
        return {**result, 'values': {**NEW_DEFAULTS, 'custom_pattern': ''}}
    data = yamlpatch.load(text)
    included, warnings = _read_includes(data, os.path.dirname(path))
    effective = _overlay(data, included)
    saved = [f for f in SECRET_FIELDS
             if _group(effective, CREDENTIAL_KEYS[f][0]).get(
                 CREDENTIAL_KEYS[f][1])]
    # Earlier versions of this app wrote exclusions where beets never looks.
    old = _group(effective, 'import').get('ignore')
    unused = [str(e) for e in old if str(e) not in _ignored(effective)] \
        if isinstance(old, list) else []
    return {**result, 'unused_exclusions': unused,
            'dead_settings': [text for text, _ in _dead_settings(data)],
            'values': _values(effective), 'locked': _locked(included),
            'warnings': warnings, 'saved_secrets': saved}


# ── Changing it ───────────────────────────────────────────────────────────────

def _new_path(name, value) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f'{name} cannot be empty')
    value = value.strip()
    if not os.path.isabs(os.path.expanduser(value)):
        raise ConfigError(f'{name} must be a full path, starting with / or ~')
    if name == 'directory' and not os.path.isdir(os.path.expanduser(value)):
        raise ConfigError(f'directory does not exist: {value}')
    if name == 'library':
        real = os.path.expanduser(value)
        if not os.path.isdir(os.path.dirname(real)) or os.path.isdir(real):
            raise ConfigError(f'library must be a file in an existing folder: '
                              f'{value}')
    return value


def _toggles(name, value) -> tuple:
    if (not isinstance(value, dict) or set(value) - {'add', 'remove'}
            or any(not isinstance(v, list)
                   or any(not isinstance(i, str) or not i for i in v)
                   for v in value.values())):
        raise ConfigError(f'{name} must be lists to add and remove')
    return value.get('add', []), value.get('remove', [])


def _plan(data, effective, changes) -> tuple:
    """(yamlpatch operations, warnings) for the controls the user changed."""
    ops, warnings = [], []
    imp, paths = _group(effective, 'import'), _group(effective, 'paths')

    for name in ('directory', 'library'):
        if name not in changes:
            continue
        value = _new_path(name, changes[name])
        if value == data.get(name):
            continue
        ops.append(('set', (name,), value))
        if name == 'directory':
            warnings.append('Tracks already in your library are stored '
                            'relative to the music folder. beets will look '
                            'for them in the new one; no files are moved.')
        elif not os.path.exists(os.path.expanduser(value)):
            warnings.append('There is no library file there yet. beets will '
                            'start a new, empty library.')

    if 'import_strategy' in changes:
        strategy = changes['import_strategy']
        if strategy not in IMPORT_STRATEGIES:
            raise ConfigError('import_strategy must be one of '
                              + ', '.join(sorted(IMPORT_STRATEGIES)))
        wanted = {'move': False, **IMPORT_STRATEGIES[strategy]}
        if strategy == 'move':
            warnings.append('Move takes files out of the folder you import '
                            'them from.')
        default = {'copy': True, 'move': False, 'write': True}
        for key, value in wanted.items():
            if bool(imp.get(key, default[key])) != value:
                ops.append(('set', ('import', key), value))

    if 'paths' in changes:
        parts = changes['paths']
        if (not isinstance(parts, dict) or set(parts) != set(PATH_PARTS)
                or any(parts[k] not in PATH_PARTS[k] for k in PATH_PARTS)):
            raise ConfigError('pick all three parts of the folder structure')
        pattern = f"{parts['artist']}/{parts['album']}/{parts['track']}"
        if pattern != paths.get('default'):
            ops.append(('set', ('paths', 'default'), pattern))
        # Compilations follow a changed track part, but only if they already
        # used the old one.
        old = _split_pattern(paths.get('default'))
        if (old and old['track'] != parts['track']
                and paths.get('comp') == f"Compilations/$album/{old['track']}"):
            ops.append(('set', ('paths', 'comp'),
                        f"Compilations/$album/{parts['track']}"))

    if 'exclusions' in changes:
        add, remove = _toggles('exclusions', changes['exclusions'])
        current = _ignored(effective)
        add = [i for i in add if i not in current]
        remove = [i for i in remove if i in current]
        if add and 'ignore' not in data:
            ops.append(('set', ('ignore',), current + add))
        else:
            if add:
                ops.append(('add_items', ('ignore',), add))
            if remove:
                ops.append(('remove_items', ('ignore',), remove))

    enabled = _enabled_plugins(effective)
    add, remove = _toggles('plugins', changes.get('plugins', {}))
    unknown = [p for p in add + remove if p not in PLUGIN_PRESETS]
    if unknown:
        raise ConfigError('unknown plugin(s): ' + ', '.join(unknown))
    add = [p for p in add if p not in enabled]
    remove = [p for p in remove if p in enabled]
    if (add or remove) and 'plugins' not in data:
        ops.append(('set', ('plugins',),
                    [p for p in enabled if p not in remove] + add))
    else:
        if add:
            ops.append(('add_items', ('plugins',), add))
        if remove:
            ops.append(('remove_items', ('plugins',), remove))
    if changes.get('cleanup'):
        for _, more in _dead_settings(data):
            ops += more

    # A newly enabled plugin gets its recommended block, never over one of
    # the user's. Disabling leaves the block: they may come back to it.
    blocks = {}
    for name in add:
        if name in effective:
            continue
        block = _deepcopy(PLUGIN_PRESETS[name])
        if name == 'importfeeds':
            block['relative_to'] = (changes.get('directory')
                                    or effective.get('directory') or '~/Music')
        if name == 'beatport4':
            block = {'art': True, 'data_source_mismatch_penalty': 0.3}
        if block:
            blocks[name] = block

    def set_in(plugin, key, value):
        if plugin in blocks:
            blocks[plugin][key] = value
        elif _group(effective, plugin).get(key) != value:
            ops.append(('set', (plugin, key), value))

    for field, (plugin, key) in CREDENTIAL_KEYS.items():
        if field not in changes:
            continue
        value = changes[field]
        if not isinstance(value, str):
            raise ConfigError(f'{field} must be text')
        value = value.strip()
        if value:
            set_in(plugin, key, value)
        elif field not in SECRET_FIELDS and key in _group(data, plugin):
            ops.append(('delete', (plugin, key)))

    if 'bp4_art' in changes:
        art = bool(changes['bp4_art'])
        if ('beatport4' in blocks
                or art != bool(_group(effective, 'beatport4').get('art', False))):
            set_in('beatport4', 'art', art)
    if 'bp4_priority' in changes:
        set_in('beatport4', 'data_source_mismatch_penalty',
               _penalty(changes['bp4_priority']))

    return [('set', (name,), b) for name, b in blocks.items()] + ops, warnings


# Settings lines whose value must not be shown: `pass: x`, `{token: x}`.
_SECRET_LINE = re.compile(
    r'((?:^|[\s{,])["\']?(?:%s)["\']?\s*:[ \t]+)\S.*' % '|'.join(SECRET_KEYS))


def _mask(line) -> str:
    return _SECRET_LINE.sub(lambda m: m.group(1) + HIDDEN, line)


def _flat(data, prefix='') -> dict:
    out = {}
    for k, v in data.items():
        key = f'{prefix}{k}'
        if isinstance(v, dict):
            out.update(_flat(v, key + '.'))
        else:
            out[key] = v
    return out


def _summary(old, new) -> list:
    """[{key, before, after}] for every setting that differs."""
    a, b = _flat(old), _flat(new)
    missing = object()

    def show(key, v):
        if v is missing or v is None:
            return None
        if key.rsplit('.', 1)[-1] in SECRET_KEYS:
            return HIDDEN
        if isinstance(v, bool):
            return 'yes' if v else 'no'
        return ', '.join(map(str, v)) if isinstance(v, list) else str(v)

    return [{'key': k, 'before': show(k, a.get(k, missing)),
             'after': show(k, b.get(k, missing))}
            for k in dict.fromkeys([*a, *b])
            if repr(a.get(k, missing)) != repr(b.get(k, missing))]


def prepare(raw, path, changes) -> tuple:
    """(new bytes, review) for applying `changes` to the file's `raw` bytes.
    Writes nothing. Raises ConfigError or yamlpatch.PatchError."""
    unknown = sorted(set(changes) - set(FIELD_KEYS))
    if unknown:
        raise ConfigError('unknown setting(s): ' + ', '.join(unknown))
    text, bom = _decode(raw)

    if _is_new(text):
        values = {**NEW_DEFAULTS, **changes}
        for name in ('plugins', 'exclusions'):
            if name in changes:
                add, remove = _toggles(name, changes[name])
                values[name] = [i for i in NEW_DEFAULTS[name]
                                if i not in remove] + add
        values['credentials'] = {f: values[f] for f in CREDENTIAL_KEYS
                                 if values[f]}
        values['bp4'] = {'art': values['bp4_art'],
                         'priority': values['bp4_priority']}
        new_text = dumps(render(values))
        old, warnings = {}, []
    else:
        old = yamlpatch.load(text)
        included, warnings = _read_includes(old, os.path.dirname(path))
        clash = sorted(set(changes) & set(_locked(included)))
        if clash:
            raise ConfigError(f'{", ".join(clash)} is set in an included file; '
                              'change it there')
        ops, more = _plan(old, _overlay(old, included), changes)
        new_text = yamlpatch.apply(text, ops)
        warnings += more

    new = bom + new_text.encode('utf-8')
    lines = difflib.unified_diff(
        [_mask(line) for line in text.splitlines()],
        [_mask(line) for line in new_text.splitlines()], n=2, lineterm='')
    diff = [line for line in lines if not line.startswith(('---', '+++'))]
    # Masked lines can hide a secret changing from the line diff.
    if new_text != text and not diff:
        diff = [f'+{HIDDEN} (a saved password or token changed)']
    return new, {
        'changes': _summary(old, yamlpatch.load(new_text)),
        'diff': diff,
        'warnings': warnings,
        'nothing_to_change': new_text == text,
    }


def dumps(cfg: dict) -> str:
    """Serialize a new file, and prove it parses back to what went in."""
    text = yaml.safe_dump(cfg, sort_keys=False, default_flow_style=False,
                          allow_unicode=True)
    if yaml.safe_load(text) != cfg:
        raise ConfigError('rendered config did not survive a YAML round-trip')
    return text


# ── Writing it ────────────────────────────────────────────────────────────────

def _read(path):
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def _write_new(path, data: bytes, mode: int):
    """Create `path`, which must not exist, and force it to disk."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.chmod(path, mode)


def write_config(path, data: bytes, expected):
    """Back up, then replace atomically. Returns the backup path, or None.

    `expected` is the content the change was computed from (None: no file).
    Nothing is written if the file holds anything else by now. A symlinked
    config stays a symlink, permissions are kept (the file can hold
    passwords), and no earlier backup is ever overwritten.
    """
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    target = Path(os.path.realpath(p))
    old = _read(target)
    if old != expected:
        raise ConfigError('your config file changed while saving. Nothing was '
                          'written; review again')
    backup, mode = None, 0o600
    if old is not None:
        mode = stat.S_IMODE(target.stat().st_mode)
        # config.yaml.bak-<timestamp> is the shape beets itself uses.
        stamp = f"{p.name}.bak-{time.strftime('%Y%m%d-%H%M%S')}"
        backup, n = p.with_name(stamp), 1
        while backup.exists():
            n += 1
            backup = p.with_name(f'{stamp}-{n}')
        _write_new(backup, old, mode)
        if backup.read_bytes() != old:
            raise OSError(f'the backup {backup} did not save correctly')
    with tempfile.TemporaryDirectory(dir=target.parent,
                                     prefix='.beetsgui-') as tmp:
        staged = Path(tmp) / target.name
        _write_new(staged, data, mode)
        os.replace(staged, target)
    return str(backup) if backup else None
