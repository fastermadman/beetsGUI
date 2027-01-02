"""
Drive the beets importer in-process.

`ImportSession.choose_match` is beets' extension point for "ask the user".
`TerminalImportSession` prompts on the terminal; `WebImportSession` instead
pushes the task onto an SSE queue and blocks until an answer arrives over
HTTP.

The importer runs its stages in threads, so `choose_match` is never called
from the Flask request thread. The handshake is a `queue.Queue` per decision:
the importer thread waits on it, the request thread puts the answer in it.

Only one import runs at a time — the beets `config` object and the resume
state in `~/.config/beets/state.pickle` are process-global. That limit is
enforced in `jobs.py`, and it is shared with the other background jobs
(cover art, convert), which mutate those same globals.

In `auto` mode nobody is asked while the import runs (#141). What is certain
goes through, the rest is parked in the ledger (parked.py) and answered later,
one album at a time, by `ResolveSession`. Every mode keeps the ledger, so
every import ends with the same summary: what was found and what became of it.
"""
import contextlib
import fnmatch
import os
import queue
import re
import shutil
import threading
import uuid

import confuse
import mutagen
from beets import config, context, plugins, ui
from beets import logging as beets_logging
try:
    from beets.autotag.match import AlbumMatch   # beets >= 2.13
except ImportError:
    from beets.autotag.hooks import AlbumMatch    # beets < 2.13
try:
    from beets.importer import DuplicateAction    # beets >= 2.13
except ImportError:
    DuplicateAction = None                        # beets < 2.13
from beets.importer import (Action, ImportAbortError, ImportSession, ImportTask,
                            SingletonImportTask)
from beets.dbcore.query import PathQuery
from beets.library import Item, ReadError
from beets.util import MoveOperation, displayable_path, get_most_common_tags

import beetspaths

# Local-only fingerprint comparison (#90) — acoustid.compare_fingerprints()
# never touches the network, unlike the AcoustID *lookup* the chroma
# plugin's `auto: yes` also does. Both come from pyacoustid
# (`pipx inject beets pyacoustid`); if it isn't installed, dedup falls back
# to the title-overlap heuristic below unconditionally.
try:
    import acoustid
    from beetsplug import chroma
except ImportError:
    acoustid = None
    chroma = None

import jobs
import parked
import settings

_dedup_log = beets_logging.getLogger('beetsgui.dedup')

# A blocked decision gives up after this long, so a closed browser tab
# cannot pin an importer thread forever.
DECISION_TIMEOUT = int(os.environ.get('BEETSGUI_DECISION_TIMEOUT', 900))

# Import modes, mirroring the radio buttons in the Import tab. `auto` is the
# one that never blocks: strong matches go through, the rest is parked.
MODES = ('interactive', 'fast', 'quiet', 'timid', 'auto')

# File-handling choices, mirroring the Import tab's radio group.
HANDLING = ('copy', 'move', 'keep')

# Answers accepted per decision kind.
ALLOWED = {
    'album':     {'apply', 'skip', 'asis', 'tracks', 'albums'},
    'item':      {'apply', 'skip', 'asis'},
    'duplicate': {'skip', 'keep', 'remove', 'merge'},
    'resume':    {'resume', 'restart'},
}

_ABORT = object()   # sentinel put on a pending answer queue to unblock it


# ── Serialisation ─────────────────────────────────────────────────────────────
# Match objects are not JSON-serialisable and dumping __dict__ pulls in the
# whole library. These build exactly the fields the UI needs.

def _track_row(item, info):
    return {
        'index':       info.index,
        'current':     item.title,
        'new':         info.title,
        'current_artist': item.artist,
        'new_artist':  info.artist,
        'current_length': item.length,
        'new_length':  info.length,
    }


def _candidate(match, index):
    info = match.info
    out = {
        'index':          index,
        'similarity':     round((1 - match.distance.distance) * 100, 1),
        'penalties':      match.distance.generic_penalty_keys,
        'disambiguation': match.disambig_string,
        'id':             info.id,
        'artist':         info.artist,
        'title':          info.name,
        'year':           info.get('year'),
        'country':        info.get('country'),
        'media':          info.get('media'),
        'albumtype':      info.get('albumtype'),
        'label':          info.get('label'),
        'data_source':    info.data_source,
        'data_url':       info.data_url,
    }
    if isinstance(match, AlbumMatch):
        pairs = sorted(match.item_info_pairs, key=lambda p: p[1].index or 0)
        out['tracks']       = [_track_row(i, t) for i, t in pairs]
        out['extra_items']  = [i.title for i in match.extra_items]
        out['extra_tracks'] = [t.title for t in match.extra_tracks]
    else:
        out['tracks'] = [_track_row(match.item, info)]
    return out


def serialize_task(task):
    """Build the decision payload for an album or singleton task."""
    is_album = task.is_album
    if is_album:
        # beets 2.14 dropped ImportTask.cur_artist/cur_album (#130) —
        # beets.util.get_most_common_tags is what beets' own TerminalImportSession
        # now derives them from internally.
        likelies = get_most_common_tags(task.items)
        current = {'artist': likelies['artist'], 'album': likelies['album']}
    else:
        current = {'artist': task.item.artist, 'title': task.item.title}
    return {
        'kind':           'album' if is_album else 'item',
        'paths':          [displayable_path(p) for p in task.paths],
        'item_count':     len(task.items),
        'current':        current,
        'recommendation': task.rec.name if task.rec is not None else 'none',
        'candidates':     [_candidate(m, i)
                           for i, m in enumerate(task.candidates or [])],
    }


# ── Quality ranking ─────────────────────────────────────────────────────────
# This is a DJ/audiophile library: a lossy file silently overwriting a
# lossless one is data loss that only shows up in a club. The invariant is
# not a preference — lossless may replace lossy, lossy must never replace
# lossless.

LOSSLESS_FORMATS = {'AIFF', 'ALAC', 'FLAC', 'WAVE', 'APE', 'WAVPACK', 'DSD STREAM FILE'}

# The app's own convert step never lands above 24-bit ALAC (32-bit float
# sources are downsampled there too), so ranking a 32-bit float AIFF at its
# raw bitdepth would make it look better than what it will actually become.
_MAX_RANKED_BITDEPTH = 24


def _quality_fields(item):
    """format/bitdepth/samplerate or format/bitrate for one track, for the UI."""
    if item is None:
        return {}
    fmt = (item.format or '').upper()
    if fmt in LOSSLESS_FORMATS:
        return {'bitdepth': item.bitdepth, 'samplerate': item.samplerate}
    return {'bitrate': item.bitrate}


def _track_quality(item):
    fmt = (item.format or '').upper()
    if fmt in LOSSLESS_FORMATS:
        return (1, min(item.bitdepth or 0, _MAX_RANKED_BITDEPTH), item.samplerate or 0, 0)
    return (0, 0, 0, item.bitrate or 0)


def quality_rank(items):
    """Comparable quality tuple for one or more tracks.

    Lossless always outranks lossy, regardless of bitdepth/bitrate — that
    is the invariant, not a tiebreaker. An album's rank is its *worst*
    track's, so one lossy track in an otherwise-lossless release can't
    make the release count as equal to a fully lossless one.
    """
    items = list(items)
    if not items:
        return (0, 0, 0, 0)
    return min(_track_quality(i) for i in items)


def _incoming_fingerprints(items):
    """Local chromaprint fingerprints for the items being imported.

    Computed live, here — that's cheap and expected: the file is already
    being read for import. `fingerprint_item` caches on the Item object
    (in-memory), so calling this once per _decide_duplicate() call and
    reusing the result across every duplicate candidate costs one fpcalc
    run per item, not one per candidate.
    """
    if acoustid is None:
        return []
    return [fp for fp in
            (chroma.fingerprint_item(_dedup_log, i, write=False, quiet=True)
             for i in items)
            if fp]


def _fingerprint_match(incoming_fps, dup_items, threshold):
    """True/False if fingerprint comparison against `dup_items` is decisive,
    None if neither side has a fingerprint to compare (caller falls back to
    title overlap).

    The *existing* side's fingerprint is read as stored — never computed
    live here. That's fingerprint.py's backfill job, meant to run ahead of
    time (#90): this decision has to stay fast regardless of library size,
    and an existing item's audio file may not even be on a currently
    mounted volume.
    """
    if not incoming_fps:
        return None
    existing_fps = [i.acoustid_fingerprint for i in dup_items if i.acoustid_fingerprint]
    if not existing_fps:
        return None
    compared = False
    for fp in incoming_fps:
        for efp in existing_fps:
            try:
                score = acoustid.compare_fingerprints((0, fp.encode()), (0, efp.encode()))
            except ZeroDivisionError:
                # pyacoustid divides by the fingerprint's length, which is 0
                # for a track of a second or two (an intro, a DJ tool). That
                # is "cannot tell", not a reason to end the whole import.
                continue
            compared = True
            if score >= threshold:
                return True
    return False if compared else None


def _summarize(obj, is_album):
    """Describe an existing library album/item for the duplicate prompt."""
    if is_album:
        items = list(obj.items())
        first = items[0] if items else None
        out = {
            'artist': obj.albumartist,
            'name':   obj.album,
            'tracks': len(items),
            'format': first.format if first else None,
            # Duplicate *candidates* only match on (albumartist, album) —
            # beets' own find_duplicates() ignores track title entirely —
            # so a 1-track "album" here may share its name with a
            # completely different song. Show what it actually contains.
            'track_titles': [i.title for i in items] if len(items) <= 20 else None,
        }
    else:
        first = obj
        out = {'artist': obj.artist, 'name': obj.title, 'tracks': 1,
               'format': obj.format}
    out.update(_quality_fields(first))
    return out


# ── The job: thread, event stream and decision handshake ──────────────────────

class ImportJob(jobs.Job):
    """One import run. Adds the decision handshake to the base job: the
    importer thread blocks in `ask()` until a request thread `answer()`s."""

    def __init__(self, paths, mode, handling='copy', incremental=False,
                 singleton=False, log_path=None):
        super().__init__('import')
        self.paths = paths
        self.mode = mode
        self.handling = handling
        self.incremental = incremental
        self.singleton = singleton
        self.log_path = log_path
        self.run_id = None        # this import's page in the ledger
        self.result['decided'] = 0
        self._lock = threading.Lock()
        self._pending = None

    def summary(self):
        return {'id': self.id, 'kind': self.kind, 'aborting': self.aborted.is_set(),
                'paths': self.paths, 'mode': self.mode, 'handling': self.handling,
                'incremental': self.incremental, 'singleton': self.singleton}

    # -- called from importer threads --

    def ask(self, payload):
        """Publish a decision and block until it is answered.

        Raises ImportAbortError on abort or timeout.
        """
        answer = queue.Queue(1)
        did = uuid.uuid4().hex
        # ponytail: one pending decision at a time — beets' user_query is a
        # single pipeline stage, so only one task is ever waiting.
        with self._lock:
            if self.aborted.is_set():
                raise ImportAbortError()
            self._pending = {
                'decision_id':  did,
                'answer':       answer,
                'n_candidates': len(payload.get('candidates', [])),
                **payload,
            }
            event = {k: v for k, v in self._pending.items() if k != 'answer'}
        self.emit('decision', **event)
        try:
            reply = answer.get(timeout=DECISION_TIMEOUT)
        except queue.Empty:
            self.emit('error', message=f'No decision within {DECISION_TIMEOUT}s — aborting')
            self.aborted.set()
            raise ImportAbortError()
        finally:
            with self._lock:
                self._pending = None
        if reply is _ABORT:
            raise ImportAbortError()
        self.result['decided'] += 1
        return reply

    # -- called from Flask request threads --

    def pending(self):
        """The waiting decision as an SSE event, or None."""
        with self._lock:
            if not self._pending:
                return None
            p = {k: v for k, v in self._pending.items() if k != 'answer'}
        return {'type': 'decision', **p}

    def replay(self):
        p = self.pending()
        return [p] if p else []

    def answer(self, decision_id, reply):
        """Release a blocked decision. Returns an error string, or None on success."""
        with self._lock:
            p = self._pending
            if not p:
                return 'no decision is waiting'
            if p['decision_id'] != decision_id:
                return 'stale decision id'
            choice = reply.get('choice')
            if choice not in ALLOWED[p['kind']]:
                return f"choice must be one of {sorted(ALLOWED[p['kind']])}"
            if choice == 'apply':
                try:
                    index = int(reply.get('candidate', 0))
                except (TypeError, ValueError):
                    return 'candidate must be an integer'
                if not 0 <= index < p['n_candidates']:
                    return f"candidate must be 0..{p['n_candidates'] - 1}"
                reply = {'choice': 'apply', 'candidate': index}
            # A decision is single-use, and clearing it here rather than in
            # ask()'s finally is what makes that true: a duplicate answer (a
            # double-clicked button, a retried request) used to be accepted
            # and then block in put() on the maxsize=1 queue *while holding
            # this lock*, which wedges ask()'s own cleanup, pending() and
            # abort() — permanently, since nothing else drains that queue.
            # Rejected answers above must leave the decision open, so this
            # only happens once the reply is known to be valid.
            self._pending = None
            try:
                p['answer'].put_nowait(reply)
            except queue.Full:
                return 'decision already answered'
            return None

    def abort(self):
        self.aborted.set()
        with self._lock:
            if self._pending:
                self._pending['answer'].put(_ABORT)


# ── The session ───────────────────────────────────────────────────────────────

# What counts as an audio file when a folder is written into the ledger. Wider
# than what beets can read on purpose: a file beets gives up on is exactly the
# one that must not disappear quietly.
AUDIO_SUFFIXES = {'.mp3', '.aiff', '.aif', '.aifc', '.wav', '.flac', '.m4a', '.m4b',
                  '.aac', '.ogg', '.oga', '.opus', '.wma', '.ape', '.wv', '.mpc', '.dsf'}


def _audio_files(paths, recursive=False):
    """Audio files directly in the given folders (or the files themselves)."""
    ignore = config['ignore'].as_str_seq()
    out = []
    for path in map(os.fsdecode, paths):
        if not os.path.isdir(path):
            found = [path]
        elif recursive:
            found = [os.path.join(d, f) for d, _, files in os.walk(path) for f in files]
        else:
            found = [e.path for e in os.scandir(path) if not e.is_dir()]
        out += [f for f in found
                if os.path.splitext(f)[1].lower() in AUDIO_SUFFIXES
                and not any(fnmatch.fnmatch(os.path.basename(f), i) for i in ignore)]
    return sorted(out)


def _named(items):
    """True if the files say who and what they are: artist and title on every
    one. Then they can go in as they are."""
    return bool(items) and all(i.artist and i.title for i in items)


# "03 Artist - Title", with or without the number.
_FILENAME = re.compile(r'^(?:(\d+)[\s._-]+)?(.+?)\s+-\s+(.+)$')
# The number alone counts only when something sets it off: "7 Rings" is a title.
_NUMBERED = re.compile(r'^(\d{1,3})(?:\.\s*|\s+-\s+|_)')
# What a mastering house tacks on: " _SomeEngineer_Mastering24bit/44100".
_MASTERING = re.compile(r'\s+_[^()]*(?:\d\d[\s-]?bit|44100|48000|master)[^()]*$', re.I)


def _names_from_filename(items):
    """Fill what the tags lack from the file's name: the track number, and for
    a file with neither artist nor title (many WAVs) those two."""
    for item in items:
        stem = os.path.splitext(os.path.basename(os.fsdecode(item.path)))[0]
        stem = _MASTERING.sub('', stem)
        names = _FILENAME.match(stem)
        number = names if names and names[1] else _NUMBERED.match(stem)
        # Four digits are a disc and a track run together, not a number.
        if number and len(number[1]) <= 3 and not item.track:
            item.track = int(number[1])
        if names and not (item.artist or item.title or names[2].isdigit()):
            item.artist, item.title = names[2].strip(), names[3].strip()


# A remixer in the artist field: "Name (Someone Remix)".
_REMIXER = re.compile(
    r'\s*[(\[]([^()\[\]]*\b(?:remix|mix|edit|rework|dub|version))[)\]]\s*$', re.I)
# The same written after a dash: "Title - Someone Remix".
_DASHED = re.compile(
    r'\s+[-–—]\s+([^-–—()\[\]]*\b(?:remix|mix|edit|rework|dub|version))\s*$', re.I)


def _without_remixer(name):
    """A release or folder name without a remixer on the end."""
    return _DASHED.sub('', _REMIXER.sub('', name)) or name


def _without_repeat(name, artist):
    """`name` without "Artist - " in front of it."""
    repeated = artist and re.match(re.escape(artist) + r'\s+[-–—]\s+(?=\S)', name, re.I)
    return name[repeated.end():] if repeated else name


def _tidy_names(items):
    """The names as they should read, whatever the tags say: a remixer goes in
    brackets after the title, not in the artist or the album, and neither title
    nor album repeats the artist. Returns the items it changed."""
    changed = []
    for item in items:
        artist, albumartist, title = item.artist, item.albumartist, item.title
        album = item.album
        while (m := _REMIXER.search(artist)) and m.start():
            artist = artist[:m.start()]
            if m[1].casefold() not in title.casefold():
                title = f'{title} ({m[1]})'
        while (m := _REMIXER.search(albumartist)) and m.start():
            albumartist = albumartist[:m.start()]
        title = _DASHED.sub(r' (\1)', _without_repeat(title, artist))
        album = _without_remixer(_without_repeat(album, albumartist or artist))
        if (artist, albumartist, title, album) == (
                item.artist, item.albumartist, item.title, item.album):
            continue
        if artist != item.artist:
            item.artist, item.artists = artist, [artist]
        if albumartist != item.albumartist:
            item.albumartist, item.albumartists = albumartist, [albumartist]
        item.title, item.album = title, album
        changed.append(item)
    return changed


def _extra_copies(items):
    """Files in one drop holding the same recording (an .aif and an .m4a of one
    track): every one but the best, as (item, why it is left out)."""
    groups = []
    for item in sorted(items, key=_track_quality, reverse=True):
        if not (item.artist and item.title):
            continue
        name = (item.artist.casefold(), item.title.casefold())
        for best, key in groups:
            if key == name and abs(best.length - item.length) < 2:
                same = _track_quality(best) == _track_quality(item)
                yield item, ('import.skipped.identical_copy' if same
                             else 'import.skipped.lower_quality')
                break
        else:
            groups.append((item, name))


# Fields that describe another one and must not be taken from elsewhere once
# that one is kept.
_COMPANIONS = {
    'artist': ('artists', 'artist_sort', 'artists_sort', 'artist_credit', 'artists_credit'),
    'albumartist': ('albumartists', 'albumartist_sort', 'albumartists_sort',
                    'albumartist_credit', 'albumartists_credit'),
    'year': ('month', 'day'),
}


def _keep_own_tags(task, match):
    """A sure match ratifies the files' tags, it does not overrule them.
    Remember what they say, so that only empty fields are filled (see
    `_restore_own_tags`)."""
    items = task.items if task.is_album else [task.item]
    task.own_tags = []
    for item in items:
        own = {k: v for k, v in dict(item).items() if v}
        for field, others in _COMPANIONS.items():
            if field in own:
                own.update({k: item.get(k) for k in others})
        task.own_tags.append((item, own))
    # The duplicate search and the summary read these names off the match.
    likely = get_most_common_tags(items) if task.is_album else dict(items[0])
    match.info.artist = likely.get('artist') or match.info.artist
    name = 'album' if task.is_album else 'title'
    setattr(match.info, name, likely.get(name) or getattr(match.info, name))
    return match


def _restore_own_tags(task):
    for item, own in getattr(task, 'own_tags', ()):
        for key, value in own.items():
            if item.get(key) != value:
                item[key] = value


def _empty(path):
    """A download that has not started to arrive: a file of 0 bytes."""
    try:
        return os.path.getsize(path) == 0
    except OSError:
        return False


def _fill_release_date(items):
    """Labels' promos write the date as ID3 TDRL ("release time"), which
    beets does not read. Fill the empty year from it."""
    for item in items:
        if item.year:
            continue
        try:
            tags = mutagen.File(os.fsdecode(item.path)).tags
            date = str(tags['TDRL'].text[0])
        except Exception:        # no such tag, or not an ID3 file
            continue
        parts = re.match(r'(\d{4})(?:-(\d\d))?(?:-(\d\d))?', date)
        if parts:
            item.year, item.month, item.day = (int(p or 0) for p in parts.groups())


def _snapshot(match):
    """A candidate as plain data, complete enough to apply later without
    looking it up again. beets' Info classes are dicts that take their own
    contents as constructor arguments, so this survives the round trip."""
    info = {k: v for k, v in match.info.items() if k != 'tracks'}
    out = {'info': info}
    if isinstance(match, AlbumMatch):
        out['tracks'] = [dict(t) for t in match.info.tracks]
    return out


def _restore(snapshot, task):
    """The candidate the user chose, matched against the files as they are."""
    from beets.autotag.distance import distance, track_distance
    from beets.autotag.hooks import AlbumInfo, TrackInfo
    from beets.autotag.match import TrackMatch, assign_items
    if not task.is_album:
        info = TrackInfo(**snapshot['info'])
        return TrackMatch(track_distance(task.item, info, incl_artist=True), info, task.item)
    info = AlbumInfo(tracks=[TrackInfo(**t) for t in snapshot['tracks']], **snapshot['info'])
    pairs, extra_items, extra_tracks = assign_items(task.items, info.tracks)
    return AlbumMatch(distance(task.source.data, info, pairs, len(extra_items)),
                      info, dict(pairs), extra_items, extra_tracks)


def _folder(paths):
    first = os.fsdecode(paths[0])
    return first if len(paths) == 1 else os.path.commonpath(list(map(os.fsdecode, paths)))


class _Hooks(plugins.BeetsPlugin):
    """Tells a session what beets does with its tasks. These moments have
    no method on ImportSession to override; plugin events are the official way
    to see them."""

    def __init__(self):
        super().__init__('beetsgui')
        self.register_listener('import_task_created', self.created)
        self.register_listener('import_task_apply', self.applied)
        self.register_listener('import_task_files', self.files)
        self.register_listener('before_item_moved', self.moving)
        self.register_listener('item_copied', self.moving)

    def created(self, session, task):
        if isinstance(session, WebImportSession):
            items = list(getattr(task, 'items', None)
                         or filter(None, [getattr(task, 'item', None)]))
            _fill_release_date(items)
            if session.job.mode == 'auto':
                _names_from_filename(items)
                session.tidied.update(map(id, _tidy_names(items)))
            if session.lone_file(task):
                # beets would file it outside Artist/Album as a "single". One
                # file is still a record with one track.
                album = ImportTask(task.toppath, [task.item.path], [task.item])
                return album.handle_created(session)
            session.remember(task)
            if session.job.mode == 'auto' and task.is_album:
                session.leave_out_copies(task)

    def applied(self, session, task):
        if isinstance(session, WebImportSession):
            _restore_own_tags(task)

    def files(self, session, task):
        if isinstance(session, WebImportSession):
            session.imported(task)

    def moving(self, item, source, destination):
        run_id = getattr(jobs.current(), 'run_id', None)
        if run_id:
            parked.store().moving(run_id, source, destination)


class WebImportSession(ImportSession):
    """An import session that asks the browser instead of the terminal, and
    writes down what becomes of every file it finds."""

    def __init__(self, job, lib, loghandler, paths, query):
        super().__init__(lib, loghandler, paths, query)
        self.job = job
        self.ledger = parked.store()
        self.current = None       # the task last touched, to name a culprit
        self._reading = None      # the path the user gave that is being read
        self._aliases = {}        # where an archive was unpacked: the archive
        self.tidied = set()       # id() of items whose names were put right

    # -- the ledger --

    def ask_resume(self, toppath):
        self._reading = toppath
        super().ask_resume(toppath)

    def _name(self, path):
        """A path as the user knows it: inside the archive they gave, not in
        the temporary folder beets unpacked it to (new on every run, and
        deleted when the import ends)."""
        path = os.fsdecode(path)
        for unpacked, archive in self._aliases.items():
            if path == unpacked or path.startswith(unpacked + os.sep):
                return archive + path[len(unpacked):]
        return path

    def _values(self, task):
        if task.is_album:
            likely = get_most_common_tags(task.items)
            artist, album = likely['artist'], likely['album']
        else:
            artist, album = task.item.artist, task.item.title
        folder = self._name(_folder(task.paths))
        return {'artist': artist or '', 'album': album or os.path.basename(folder),
                'folder': folder}

    def already_imported(self, toppath, paths):
        """beets asks this once for everything it finds, before reading any
        tags, which makes it the moment to write down what is there."""
        if self.job.aborted.is_set():
            raise ImportAbortError()
        if toppath != self._reading:
            self._aliases[os.fsdecode(toppath)] = os.fsdecode(self._reading)
        self.current = None
        names = [self._name(p) for p in paths]
        known = self.ledger.find(self.job.run_id, names)
        if known and known['state'] not in ('seen', 'found'):
            return True           # settled in an earlier pass of this run
        done = super().already_imported(toppath, paths)
        files = {self._name(f): f
                 for f in _audio_files(paths, config['import']['flat'].get(bool))}
        if not files:
            return done
        folder = _folder(names)
        values = {'artist': '', 'album': os.path.basename(folder), 'folder': folder}
        entry_id = self.ledger.see(
            self.job.run_id, 'item' if self.job.singleton else 'album', names,
            self._name(toppath), files, values)
        self.current = entry_id
        code = self._passed_over(names, files, done)
        if code:
            earlier = self.ledger.earlier(self.job.run_id, names)
            self.ledger.settle(entry_id, code, earlier['vals'] if earlier else values)
        return bool(code)

    def _passed_over(self, names, files, done):
        """Why an album found again needs no new look, or None if it does."""
        if all(map(_empty, files.values())):
            return 'import.skipped.empty'
        auto = self.job.mode == 'auto'
        earlier = self.ledger.earlier(self.job.run_id, names) if done or auto else None
        same = earlier and (
            {f['path']: (f['size'], f['mtime_ns']) for f in earlier['files']}
            == {name: parked.signature(real) for name, real in files.items()})
        if auto and earlier and earlier['answer']:
            return 'import.skipped.already_waiting'
        # Without "incremental", dropping a folder again means "look again".
        if done or (auto and self.job.incremental):
            if same and earlier['state'] == 'parked':
                return 'import.skipped.already_waiting'
            if same and earlier['state'] == 'skipped':
                return 'import.skipped.skipped_before'
        return 'import.skipped.already_done' if done else None

    def lone_file(self, task):
        """A file dropped by itself, in the new app."""
        return (self.job.mode == 'auto' and not self.job.singleton
                and isinstance(self, WebImportSession)
                and not isinstance(self, ResolveSession)
                and isinstance(task, SingletonImportTask) and task.toppath == task.item.path)

    def remember(self, task):
        """Tie a beets task to its ledger entry, once per task."""
        if getattr(task, 'ledger_id', None):
            self.current = task
            return task.ledger_id
        # Item.path changes when the file is copied; the ledger needs the
        # path it was found under.
        task.found_as = {id(i): self._name(i.path) for i in task.items}
        paths = [self._name(p) for p in task.paths]
        files, values = set(task.found_as.values()), self._values(task)
        entry = self.ledger.find(self.job.run_id, paths)
        if entry:
            task.ledger_id = entry['id']
            self.ledger.update(entry['id'], 'found', values)
            self._unread(task, entry, files)
        else:
            task.ledger_id = self._branch(task, paths, files, values)
        self.current = task
        return task.ledger_id

    def leave_out_copies(self, task):
        """Take the weaker of two copies of a track out of a task, and say so."""
        for item, code in list(_extra_copies(task.items)):
            path = task.found_as[id(item)]
            values = {**self._values(task), 'album': os.path.basename(path)}
            self.settle(self.ledger.split(task.ledger_id, 'item', [path], [path], values),
                        code, values)
            task.items.remove(item)

    def _unread(self, task, entry, files):
        """beets drops a file it cannot read without a word and imports the
        rest of the album. Give those files an entry of their own."""
        expected = {f['path'] for f in entry['files']}
        new, lost = files - expected, expected - files
        for path in sorted(new):
            stem = os.path.splitext(path)[0]
            old = next((o for o in lost if os.path.splitext(o)[0] == stem), None)
            if old:
                self.ledger.rename_file(entry['id'], old, path)
                lost.discard(old)
            else:
                self.ledger.add_files(entry['id'], {path: path})
        empty = {p for p in lost if _empty(p)}
        for paths, code in ((empty, 'import.skipped.empty'),
                            (lost - empty, 'import.failed.unreadable')):
            if paths:
                values = self._values(task)
                if code == 'import.skipped.empty':
                    values['album'] = ', '.join(sorted(map(os.path.basename, paths)))
                split = self.ledger.split(entry['id'], 'item', sorted(paths), paths, values)
                self.settle(split, code, values)

    def _branch(self, task, paths, files, values):
        """A task beets made out of another one: a single track, an album
        grouped by its tags, or a merge with an album from the library."""
        mine = self.ledger.owners(self.job.run_id, files)
        kind = 'album' if task.is_album else 'item'
        if not mine:
            return self.ledger.see(self.job.run_id, kind, paths, None,
                                   {f: f for f in files}, values)
        entry_id, shared = max(mine.items(), key=lambda m: len(m[1]))
        return self.ledger.split(entry_id, kind, paths, shared, values)

    def settle(self, entry_id, code, values, **extra):
        """Write an outcome down and tell whoever is watching."""
        entry = self.ledger.settle(entry_id, code, values, **extra)
        event = {'code': code, 'values': values, 'message': parked.message(code, values)}
        if entry['state'] == 'parked':
            self.job.emit('parked', **event, entry=parked.public(entry))
        if self.job.mode == 'auto' or entry['state'] == 'failed':
            self.job.emit('status', **event)
        return entry

    def imported(self, task):
        """The files are in place and stored in the library."""
        entry_id = self.remember(task)
        # beets writes tags only for a matched release. Names put right must
        # reach the library's own copy too, never the file that was dropped.
        options = config['import']
        if options['write'] and (options['copy'] or options['move']):
            for item in task.imported_items():
                if id(item) in self.tidied:
                    item.try_write()
        entry = self.ledger.get(entry_id)
        done = {task.found_as[id(i)] for i in task.imported_items() if id(i) in task.found_as}
        left = {f['path'] for f in entry['files']} - done
        values = dict(entry['vals'])
        if left:
            # A release with fewer tracks than the folder: beets imports the
            # ones it could place and never mentions the others.
            split = self.ledger.split(entry_id, 'item', sorted(left), left, values)
            self.settle(split, 'import.skipped.not_in_release', values)
        if task.apply and task.match:
            values.update(artist=task.match.info.artist or '', album=task.match.info.name)
            self.settle(entry_id, 'import.imported.matched', values)
        else:
            self.settle(entry_id, 'import.imported.as_is', values)

    # -- decisions --

    def park(self, task, code, values=None, question=None, private=None):
        """Leave the question for later. The order matters: the ledger first,
        beets' "skip" after (see parked.py)."""
        entry_id = self.remember(task)
        self._hold(task, entry_id)
        self.settle(entry_id, code, {**self._values(task), **(values or {})},
                    question=question, private=private)

    def _hold(self, task, entry_id):
        """Files out of an archive live in a temporary folder that beets
        deletes when the import ends, so keep a copy. A copy, not a move:
        beets deletes the *archive* when it finds the folder empty."""
        copies = {}
        for item in task.items:
            real, name = os.fsdecode(item.path), task.found_as[id(item)]
            if real == name or real.startswith(self.ledger.held_dir('')):
                continue
            target = os.path.join(self.ledger.held_dir(entry_id),
                                  str(len(copies)), os.path.basename(real))
            os.makedirs(os.path.dirname(target), exist_ok=True)
            shutil.copy2(real, target)
            copies[name] = target
        if copies:
            self.ledger.hold(entry_id, copies)

    def should_resume(self, path):
        if self.job.mode == 'auto':
            # Asking would hold back the whole folder. Yes is safe: the albums
            # it passes over are listed as skipped, and the parked ones among
            # them are still in the ledger.
            return True
        reply = self.job.ask({
            'kind': 'resume',
            'path': displayable_path(path),
        })
        return reply['choice'] == 'resume'

    def _auto(self, task):
        """Decide without asking, where beets' config says to.

        Same rules as `TerminalImportSession`: quiet mode never prompts, timid
        mode always does, and `none_rec_action` covers hopeless matches.
        Returns a match, an Action, or None to ask the browser.
        """
        rec = task.rec
        if config['import']['quiet']:
            if rec is not None and rec.name == 'strong' and task.candidates:
                return task.candidates[0]
            action = config['import']['quiet_fallback'].as_choice(
                {'skip': Action.SKIP, 'asis': Action.ASIS})
        elif config['import']['timid']:
            return None
        elif rec is not None and rec.name == 'none':
            action = config['import']['none_rec_action'].as_choice(
                {'skip': Action.SKIP, 'asis': Action.ASIS, 'ask': None})
        else:
            return None
        if action is not None:
            self.job.emit('status', message=f'Auto: {action.value.lower()}')
        return action

    def choose_match(self, task):
        if self.job.aborted.is_set():
            raise ImportAbortError()
        self.remember(task)
        if self.job.mode == 'auto':
            return self._choose_or_park(task)
        choice = self._ask_match(task)
        if choice is Action.SKIP:
            code = ('import.skipped.by_you' if self._asked else
                    'import.skipped.no_confident_match' if config['import']['quiet'] else
                    'import.skipped.by_config')
            self.settle(task.ledger_id, code, self._values(task))
        return choice

    # Singletons take the same payload shape; serialize_task handles both.
    choose_item = choose_match

    def _choose_or_park(self, task):
        """Accept what beets is sure of, park everything else."""
        candidates = task.candidates or []
        rec = task.rec.name if task.rec is not None else 'none'
        if candidates and rec == 'strong':
            return _keep_own_tags(task, candidates[0])
        if rec == 'none':
            # The user's own beets setting for hopeless matches. Default: ask.
            action = config['import']['none_rec_action'].as_choice(
                {'skip': Action.SKIP, 'asis': Action.ASIS, 'ask': None})
            if action is Action.SKIP:
                self.settle(task.ledger_id, 'import.skipped.by_config', self._values(task))
            if action is not None:
                return action
        # No sure match, released or not: nothing waits for it.
        items = task.items if task.is_album else [task.item]
        if _named(items):
            for item in items:
                # A track on its own is a record named after itself.
                item.album = item.album or _without_remixer(item.title)
            if task.is_album and len({i.album.casefold() for i in items}) > 1:
                return Action.ALBUMS      # loose files sharing a folder
            return Action.ASIS
        self._park_match(task)
        return Action.SKIP

    def _park_match(self, task, code=None, values=None):
        candidates = task.candidates or []
        similarity = round((1 - candidates[0].distance.distance) * 100, 1) if candidates else 0
        if code is None:
            # beets says "none" when it has candidates but no front-runner.
            code = ('import.parked.no_match' if not candidates else
                    'import.parked.several_matches'
                    if len(candidates) > 1 and task.rec.name == 'none' else
                    'import.parked.weak_match')
        self.park(task, code, {'similarity': similarity, **(values or {})},
                  question=serialize_task(task),
                  private={'candidates': [_snapshot(c) for c in candidates]})

    def _ask_match(self, task):
        auto = self._auto(task)
        self._asked = auto is None
        if auto is not None:
            return auto
        reply = self.job.ask(serialize_task(task))
        choice = reply['choice']
        if choice == 'apply':
            match = task.candidates[reply['candidate']]
            self.job.emit('status', message=(
                f'Applying {match.info.artist} — {match.info.name}'))
            return match
        self.job.emit('status', message=f'Choice: {choice}')
        return {
            'skip':   Action.SKIP,
            'asis':   Action.ASIS,
            'tracks': Action.TRACKS,
            'albums': Action.ALBUMS,
        }[choice]

    def _real_duplicates(self, task, found_duplicates):
        """The found duplicates that hold the same recording as the incoming
        files. Returns (duplicates, why each one counts, message if none)."""
        items = task.imported_items()

        # beets' own find_duplicates() matches candidates on (albumartist,
        # album) alone — never track title (see ImportTask.find_duplicates
        # in beets/importer.py). Two different songs that happen to share
        # an album name (common here: many source releases import as one
        # 1-track "album" per file) are "duplicate candidates" purely by
        # coincidence. Trusting quality_rank on those isn't dedup, it's a
        # coin flip that can silently auto-skip a real, different song
        # just because its bitdepth/bitrate is lower than the unrelated
        # track it collided with. Only compare quality against duplicates
        # that actually share at least one track title with the incoming
        # item(s) — anything else isn't a duplicate at all.
        incoming_titles = {i.title.strip().lower() for i in items if i.title}
        def _titles_overlap(dup):
            dup_items = dup.items() if task.is_album else [dup]
            dup_titles = {i.title.strip().lower() for i in dup_items if i.title}
            return not incoming_titles or not dup_titles or bool(incoming_titles & dup_titles)

        # Fingerprint identity is the actual audio, not the tag, so it
        # overrides the title-overlap guess above whenever both sides have
        # one to compare (#90) — this both rescues a false positive (same
        # album name, different song, coincidentally same title too) and
        # catches a false negative title-overlap alone would miss (same
        # recording, retagged differently). Falls back to title overlap
        # per-candidate when a fingerprint isn't available on either side.
        threshold = settings.load()['dedup_fingerprint_threshold']
        incoming_fps = _incoming_fingerprints(items)
        match_reason = {}
        fingerprint_excluded = False
        def _is_duplicate(dup):
            nonlocal fingerprint_excluded
            dup_items = dup.items() if task.is_album else [dup]
            fp_match = _fingerprint_match(incoming_fps, dup_items, threshold)
            if fp_match is True:
                match_reason[id(dup)] = 'fingerprint'
                return True
            if fp_match is False:
                fingerprint_excluded = True
                return False
            match_reason[id(dup)] = 'title'
            return _titles_overlap(dup)
        real = [d for d in found_duplicates if _is_duplicate(d)]
        # From here on beets may only see these. For "remove" and "merge" it
        # does not use the list it asked about: it searches again, by artist
        # and album name alone, and deletes or merges every hit, including
        # the ones just ruled out above and never shown to anyone.
        task.find_duplicates = lambda lib: list(real)
        message = None if real else (
            'Auto-keep: title matches but audio fingerprint differs — not a duplicate'
            if fingerprint_excluded else
            'Auto-keep: same album name, different track — not a duplicate')
        return real, match_reason, message

    def _decide_duplicate(self, task, found_duplicates):
        """Shared logic behind both beets duplicate-resolution APIs below.

        Returns 'skip', 'keep', 'remove' or 'merge'.
        """
        found_duplicates, match_reason, message = self._real_duplicates(
            task, found_duplicates)
        if not found_duplicates:
            self.job.emit('status', message=message)
            return 'keep'

        items = task.imported_items()
        chosen = task.chosen_info()
        new_rank = quality_rank(items)
        existing_ranks = [
            quality_rank(d.items() if task.is_album else [d])
            for d in found_duplicates
        ]
        # The best copy already in the library — 'remove' deletes every
        # found duplicate at once, so it's only recommended when the
        # incoming files beat all of them, and auto-skip only fires when
        # they're worse than all of them.
        existing_rank = max(existing_ranks) if existing_ranks else new_rank

        if new_rank < existing_rank:
            self.job.emit('status', message=(
                'Auto-skip: an existing copy is higher quality'))
            self.settle(task.ledger_id, 'import.skipped.lower_quality', self._values(task))
            return 'skip'

        # Quiet mode must never block. Title overlap is already confirmed
        # at this point, so a tie here means the same recording at the
        # same quality — re-importing it would just duplicate the file on
        # disk for no reason, so skip it. A strictly-better new copy still
        # can't be auto-*removed* unattended, so it's kept alongside the
        # existing one instead; the 'remove' recommendation can be acted
        # on by hand later. Interactive/fast/timid modes are unaffected —
        # they still ask below, same as before.
        if config['import']['quiet']:
            if new_rank == existing_rank:
                self.job.emit('status', message=(
                    'Auto-skip: identical duplicate already in library'))
                self.settle(task.ledger_id, 'import.skipped.identical_copy',
                            self._values(task))
                return 'skip'
            self.job.emit('status', message=(
                'Auto-keep: new copy is better quality, quiet mode'))
            return 'keep'

        payload = {
            'kind':      'duplicate',
            'is_album':  task.is_album,
            'existing':  [{**_summarize(d, task.is_album),
                          'matched_by': match_reason.get(id(d), 'title')}
                         for d in found_duplicates],
            'new': {
                'artist': chosen.get('artist'),
                'name':   chosen.get('album') if task.is_album else chosen.get('title'),
                'tracks': len(items),
                'format': items[0].format if items else None,
                'track_titles': [i.title for i in items] if len(items) <= 20 else None,
                **_quality_fields(items[0] if items else None),
            },
        }
        if new_rank > existing_rank:
            payload['recommendation'] = 'remove'
        if self.job.mode == 'auto':
            if self._came_in_before(task):
                self.settle(task.ledger_id, 'import.skipped.already_done', self._values(task))
                return 'skip'
            # An equal copy could be a wanted second version, and a better one
            # should replace the old, but deleting is not ours to decide.
            self.park(task, 'import.parked.duplicate', question=payload, private={
                'match': _snapshot(task.match) if task.match else None,
                'existing': [d.id for d in found_duplicates]})
            return 'skip'
        reply = self.job.ask(payload)
        if reply['choice'] == 'skip':
            self.settle(task.ledger_id, 'import.skipped.by_you', self._values(task))
        return reply['choice']

    def _came_in_before(self, task):
        """True if the library's copy is there because these very files were
        imported earlier. Dropping a finished folder again is not a question,
        and would otherwise be one per album."""
        def files(e):
            return {(f['path'], f['size'], f['mtime_ns']) for f in e['files']}
        entry = self.ledger.get(task.ledger_id)
        return any(e['state'] == 'imported' and files(entry) <= files(e)
                   for e in self.ledger.history(self.job.run_id, entry['paths']))

    if DuplicateAction is not None:
        # beets >= 2.13: ImportSession.resolve_duplicate was replaced by
        # get_duplicate_action, which returns the decision instead of
        # mutating the task — beets' own pipeline now does the
        # skip/remove/merge dispatch (see importer/stages.py).
        def get_duplicate_action(self, task, found_duplicates):
            choice = self._decide_duplicate(task, found_duplicates)
            return {
                'skip':   DuplicateAction.SKIP,
                'keep':   DuplicateAction.KEEP,
                'remove': DuplicateAction.REMOVE,
                'merge':  DuplicateAction.MERGE,
            }[choice]
    else:
        # beets < 2.13: resolve_duplicate mutates the task directly.
        def resolve_duplicate(self, task, found_duplicates):
            choice = self._decide_duplicate(task, found_duplicates)
            if choice == 'skip':
                task.set_choice(Action.SKIP)
            elif choice == 'remove':
                task.should_remove_duplicates = True
            elif choice == 'merge':
                task.should_merge_duplicates = True
            # 'keep': leave the choice intact.


class ResolveJob(jobs.Job):
    """Carries out one stored answer. Never asks and never waits."""

    short = True
    mode = 'auto'            # whatever the answer leaves open is parked again

    def __init__(self, entry=None, options=None):
        super().__init__('resolve', entry_id=entry and entry['id'])
        self.entry_id = entry and entry['id']
        self.run_id = entry and entry['run_id']
        self.incremental = (options or {}).get('incremental', False)
        self.singleton = False


class ResolveSession(WebImportSession):
    """Imports the files of one ledger entry the way the user answered.

    beets is handed exactly the files that were asked about. Pointing it at
    the folder again would also import whatever sits in its sub-folders, and
    could group the files differently than the question did.
    """

    def __init__(self, job, lib, entry, answer, recheck=False):
        super().__init__(job, lib, None, [], None)
        self.entry = entry
        self.answer = answer
        self.recheck = recheck    # the files changed: ask again, import nothing
        self.main = None

    def run(self):
        """ImportSession.run() with one ready-made task in place of the folder
        walk. beets offers no way to swap that first stage."""
        from beets.importer import stages
        from beets.util import pipeline
        self.set_config(config['import'])
        line = [self._tasks(), stages.lookup_candidates(self), stages.user_query(self)]
        line += [stages.plugin_stage(self, f) for f in plugins.early_import_stages()]
        line += [stages.plugin_stage(self, f) for f in plugins.import_stages()]
        line += [stages.manipulate_files(self)]
        plugins.send('import_begin', session=self)
        try:
            pipeline.Pipeline(line).run_sequential()
        except ImportAbortError:
            pass

    def _tasks(self):
        entry, items, found_as = self.entry, [], {}
        for f in entry['files']:
            try:
                item = Item.from_path(os.fsencode(f['held'] or f['path']))
            except ReadError:
                continue
            items.append(item)
            found_as[id(item)] = f['path']
        if not items:
            raise ValueError('no readable audio files')
        toppath = os.fsencode(entry['toppath'] or entry['paths'][0])
        if entry['kind'] == 'item' and len(items) == 1:
            task = SingletonImportTask(toppath, items[0])
        else:
            task = ImportTask(toppath, [os.fsencode(p) for p in entry['paths']], items)
        task.ledger_id, task.found_as = entry['id'], found_as
        self.main = self.current = task
        if len(items) < len(entry['files']):
            self._unread(task, entry, set(found_as.values()))
        if self._answered() and not self.recheck:
            # Nothing to look up: the user chose from what was found then.
            task.lookup_candidates = lambda search_ids: None
        yield from task.handle_created(self)

    def _answered(self):
        return self.answer['choice'] not in ('retry', 'id')

    def _is_main(self, task):
        # A merge replaces the task with one that also holds the library's
        # copy. The answer covers that one too.
        return task is self.main or (self.answer['choice'] == 'merge' and task.is_album)

    def choose_match(self, task):
        self.remember(task)
        if not self._is_main(task):
            return self._choose_or_park(task)     # a track or album split off
        if self.recheck:
            self._park_match(task, 'import.parked.files_changed')
            return Action.SKIP
        choice, private = self.answer['choice'], self.entry['private'] or {}
        if choice == 'id':
            if task.candidates:
                return task.candidates[0]
            self.park(task, 'import.parked.id_not_found', {'id': self.answer['id']})
            return Action.SKIP
        if choice == 'retry':
            return self._choose_or_park(task)
        if choice == 'apply':
            return _restore(private['candidates'][self.answer['candidate']], task)
        if choice in ('keep', 'remove', 'merge') and private.get('match'):
            return _restore(private['match'], task)
        return {'tracks': Action.TRACKS, 'albums': Action.ALBUMS}.get(choice, Action.ASIS)

    choose_item = choose_match

    def _decide_duplicate(self, task, found_duplicates):
        choice = self.answer['choice']
        if not self._is_main(task) or choice not in ('keep', 'remove', 'merge'):
            return super()._decide_duplicate(task, found_duplicates)
        real, _, _ = self._real_duplicates(task, found_duplicates)
        if not real or choice == 'keep' or task is not self.main:
            return 'keep'
        shown = set((self.entry['private'] or {}).get('existing') or [])
        worse = quality_rank(task.imported_items()) < max(
            quality_rank(d.items() if task.is_album else [d]) for d in real)
        if worse or not {d.id for d in real} <= shown:
            # The library changed since the question. The answer was not about
            # these copies, so nothing is deleted on the strength of it.
            return super()._decide_duplicate(task, real)
        return choice


# ── Library and config ────────────────────────────────────────────────────────

_lib = None
_lib_lock = threading.Lock()


def get_library():
    """Open the beets library once, from the config beets itself would use.

    beets binds its "music directory" (used to resolve an item's path,
    which is stored relative to it) via a contextvars.ContextVar, set once
    in Library.__init__ — on whichever thread happens to trigger that first
    call. Flask's threaded dev server hands each request a new thread, so
    every request on a *different* thread than the one that opened the
    library would see item.path resolve to the bare relative bytes instead
    of an absolute path. Re-binding it here, on every call, fixes that for
    the calling thread regardless of which thread did the actual open.
    """
    global _lib
    with _lib_lock:
        if _lib is None:
            # The paths come from a strict, fresh read: beets' global config
            # tolerates a broken include and would open another library
            # (#193). This raises instead, and matches what the list shows.
            paths = {key: beetspaths.read_key(key)
                     for key in ('library', 'directory')}
            beetspaths.check_available(**paths)
            plugins.load_plugins()
            _lib = ui._open_library(confuse.RootView(
                [confuse.ConfigSource.of(paths)]))
            _Hooks()
            plugins.send('library_opened', lib=_lib)
    # Every time: the drive can be unplugged after the library was opened.
    beetspaths.check_available(os.fsdecode(_lib.path),
                               os.fsdecode(_lib.directory))
    context.set_music_dir(_lib.directory)
    return _lib


try:
    from beets.util.pathformats import get_path_formats
except ImportError:           # beets before 2.14
    get_path_formats = ui.get_path_formats

# One folder per release. Only where the user's beets config leaves beets' own
# layout in place; their own `paths:` wins.
_BEETS_PATHS = {'default': '$albumartist/$album%aunique{}/$track $title',
                'singleton': 'Non-Album/$artist/$title',
                'comp': 'Compilations/$album%aunique{}/$track $title'}
_RELEASE_FOLDER = ('%if{$albumartist,$albumartist,%if{$comp,Various Artists,$artist}}'
                   ' - $album%aunique{}/$track $title')


@contextlib.contextmanager
def _release_folders(lib):
    """File what is being added as "Artist - Album". For the length of one
    job only, so that nothing already in the library is ever moved to match."""
    before = lib.path_formats
    if dict(config['paths'].get(dict)) == _BEETS_PATHS:
        wanted = {**_BEETS_PATHS, 'default': _RELEASE_FOLDER, 'comp': _RELEASE_FOLDER}
        lib.path_formats = get_path_formats(confuse.RootView(
            [confuse.ConfigSource.of({'paths': wanted})])['paths'])
    try:
        yield
    finally:
        lib.path_formats = before


@contextlib.contextmanager
def _import_options():
    """Let an import change beets' config, and take every change back after.

    beets' config is a stack of sources, and each assignment puts a new one on
    top, where it stays for the life of the process. Both this module and
    beets' own ImportSession.set_config() assign, so one import's choices used
    to decide the next one's: "keep" turned tag writing off for good, and
    "incremental" turned off the question about resuming (#141). Dropping
    whatever was added covers options nobody has thought of yet.
    """
    before = list(config.sources)
    try:
        yield
    finally:
        config.sources = [s for s in config.sources if any(s is b for b in before)]


def _set_file_handling(handling):
    config['import']['move'] = handling == 'move'
    config['import']['copy'] = handling == 'copy'
    if handling == 'keep':
        config['import']['write'] = False


def _apply_options(job):
    """Map the Import tab's choices onto beets' import config.

    Same config keys the `beet import` CLI sets from its own flags
    (`config['import'].set_args(opts)` in beets' own command handler) —
    matched here since the web session drives the same pipeline stages.
    """
    config['import']['autotag'] = job.mode != 'fast'
    config['import']['quiet']   = job.mode == 'quiet'
    config['import']['timid']   = job.mode == 'timid'
    _set_file_handling(job.handling)
    config['import']['incremental'] = bool(job.incremental)
    config['import']['singletons']  = bool(job.singleton)
    if job.mode == 'auto':
        # beets notes a skipped album as done unless told otherwise, which
        # would hide a parked one from every later incremental import.
        config['import']['incremental_skip_later'] = True
    if job.log_path:
        config['import']['log'] = job.log_path


def _run(job):
    """The import itself. jobs.start() owns the thread, the error handling
    and the final 'done' event."""
    lib = get_library()
    _finish_half_placed(job)
    paths = [os.fsencode(p) for p in job.paths]
    label = job.paths[0] if len(job.paths) == 1 else f'{len(job.paths)} folders'
    job.emit('status', message=f'Importing {label} ({job.mode})')
    ledger = parked.store()
    job.run_id = ledger.begin_run({
        'mode': job.mode, 'paths': job.paths, 'handling': job.handling,
        'incremental': job.incremental, 'singleton': job.singleton})
    status, error = 'failed', None
    try:
        with _import_options():
            _apply_options(job)
            if job.mode == 'auto':
                with _release_folders(lib):
                    _run_past_errors(job, lib, paths)
            else:
                WebImportSession(job, lib, None, paths, None).run()
        status = 'stopped' if job.aborted.is_set() else 'finished'
    except Exception as e:
        error = _error_text(e)
        raise
    finally:
        job.result['summary'] = ledger.end_run(job.run_id, status, error)
        _request_identity()
    plugins.send('import', lib=lib, paths=paths)


def _request_identity():
    """Give what was just imported its identity (#159), also after an import
    that stopped halfway."""
    import identity   # here, because identity imports this module
    identity.request()


def _error_text(e):
    return str(e) or type(e).__name__


def _run_past_errors(job, lib, paths):
    """Import everything that can be imported, even if one album cannot.

    An exception anywhere in beets' pipeline ends the whole import. The ledger
    knows which albums have their outcome, so another pass over the same
    folders picks up where it broke. Albums are normally handled in parallel,
    and then it is unclear whose error it was, so after the first one the rest
    goes one at a time and the culprit is the album in hand.
    """
    one_at_a_time = False
    while True:
        settled = parked.store().settled_in(job.run_id)
        session = WebImportSession(job, lib, None, paths, None)
        try:
            return session.run()
        except Exception as e:
            if one_at_a_time:
                _blame(session, e)
                if parked.store().settled_in(job.run_id) == settled:
                    raise         # nothing got further: another pass would not either
            one_at_a_time = True
            config['threaded'] = False


def _blame(session, error):
    """Settle the album that broke the import. False if there is none, or it
    already had its outcome (it broke while beets was cleaning up)."""
    task = session.current
    entry_id = task if isinstance(task, str) else getattr(task, 'ledger_id', None)
    entry = session.ledger.get(entry_id) if entry_id else None
    if not entry or entry['state'] not in ('seen', 'found', *parked.OPEN):
        return False
    code = 'import.failed.error'
    if not isinstance(task, str):
        stored = [i for i in task.imported_items() if i.id] if task.choice_flag else []
        for item in stored:
            # Some files may have been moved before it broke. Save where each
            # one is now, so the library does not point at an empty place.
            item.store()
            code = 'import.failed.incomplete'
    if code == 'import.failed.error' and isinstance(session, ResolveSession):
        code = 'import.parked.error'      # the question still stands
    session.settle(entry_id, code, {**entry['vals'], 'error': _error_text(error)})
    return True


def _resolve_path(path):
    path = os.path.abspath(os.path.expanduser((path or '').strip()))
    if not os.path.exists(path):
        raise ValueError(f'no such file or directory: {path}')
    return path


def start(path=None, mode='interactive', paths=None, handling='copy',
          incremental=False, singleton=False, log_path=None):
    """Start an import on a background thread. Returns the ImportJob.

    Accepts either a single `path` or a `paths` list — a curated selection
    (e.g. from the Unimported tab or an `fd` search) is passed straight
    through; beets does its own directory/album grouping on whatever paths
    it receives, same as `beet import path1 path2 ...`.

    Raises ValueError on bad input, RuntimeError if a job is running.
    """
    if mode not in MODES:
        raise ValueError(f'mode must be one of {list(MODES)}')
    if handling not in HANDLING:
        raise ValueError(f'handling must be one of {list(HANDLING)}')
    if paths is None:
        paths = [path]
    # A missing path is missing, not the empty string: `[None]` is a
    # non-empty list, and _resolve_path('') is os.path.abspath('') — the
    # server's own working directory, which exists, so the import would
    # quietly run against it instead of failing here (#12).
    paths = [p for p in paths if p and str(p).strip()]
    if not paths:
        raise ValueError('no path specified')
    resolved = [_resolve_path(p) for p in paths]
    if log_path:
        log_path = os.path.abspath(os.path.expanduser(log_path))

    job = ImportJob(resolved, mode, handling, incremental, singleton, log_path)
    return jobs.start(job, _run)


# ── Answering parked albums ───────────────────────────────────────────────────

class AnswerError(ValueError):
    """An answer that cannot be accepted. `code` is a key in parked.MESSAGES."""

    def __init__(self, code, status=400):
        super().__init__(parked.message(code))
        self.code, self.status = code, status


def answer_parked(entry_id, reply):
    """Store an answer and carry it out as soon as the job slot is free.

    Storing comes first: starting a job is refused while another one runs, and
    an answer must not depend on when it is given. Giving the same answer
    again, or answering something already settled, changes nothing.

    Returns (entry, id of the job carrying it out now or None).
    """
    store = parked.store()
    entry = store.get(entry_id)
    if not entry:
        raise AnswerError('import.answer.unknown', 404)
    if entry['state'] not in parked.OPEN:
        return entry, None
    answer = _checked_answer(entry, reply)
    running = jobs.current()
    if isinstance(running, ResolveJob) and running.entry_id == entry_id:
        if entry['answer'] == answer:
            return entry, running.id
        raise AnswerError('import.answer.in_progress', 409)
    if answer['choice'] == 'skip':
        # Needs nothing from beets, so it need not wait for the slot either.
        return store.settle(entry_id, 'import.skipped.by_you', entry['vals']), None
    store.put_answer(entry_id, answer)
    job = carry_out_answers()
    return store.get(entry_id), job.id if job and job.entry_id == entry_id else None


def _checked_answer(entry, reply):
    choice = reply.get('choice')
    if choice not in parked.choices(entry):
        raise AnswerError('import.answer.not_allowed')
    if choice == 'apply':
        index = reply.get('candidate', 0)
        if type(index) is not int or not 0 <= index < len(entry['private']['candidates']):
            raise AnswerError('import.answer.bad_candidate')
        return {'choice': choice, 'candidate': index}
    if choice == 'id':
        wanted = str(reply.get('id') or '').strip()
        if not wanted:
            raise AnswerError('import.answer.id_required')
        return {'choice': choice, 'id': wanted}
    return {'choice': choice}


def carry_out_answers():
    """Start a job for the oldest stored answer, if there is one and the slot
    is free. If it is not, the end of the running job calls this again."""
    store = parked.store()
    entry = store.next_answered()
    if not entry:
        return None
    options = store.run(entry['run_id'])['options']
    try:
        return jobs.start(ResolveJob(entry, options), _run_resolve)
    except RuntimeError:
        return None


jobs.when_idle(carry_out_answers)
_woken = threading.Event()


def wake():
    """Once per process: finish what a previous one did not get to."""
    if _woken.is_set():
        return
    _woken.set()
    if parked.store().half_placed():
        try:
            jobs.start(ResolveJob(), _roll_forward)      # answers follow when it ends
            return
        except RuntimeError:
            pass
    carry_out_answers()


def _roll_forward(job):
    """Complete albums whose files were on their way into the library when the
    app was closed.

    Such an album is split between two places, and for the file in hand the
    library may still point at the old one. Left like that, importing the
    folder again meets its own half-finished copy and asks about a duplicate.
    The ledger knows where each file was going, so do what databases do after
    a crash and roll forward: the album ends up as it was going to.
    """
    lib, store = get_library(), parked.store()

    def in_library(path):
        return path and lib.items(PathQuery('path', os.fsencode(path))).get()

    for entry in store.half_placed():
        found = []
        for f in entry['files']:
            source = f['held'] or f['path']
            item = in_library(f['dest']) or in_library(source)
            if not item:
                break
            if f['dest'] and os.path.exists(f['dest']):
                item.path = os.fsencode(f['dest'])
            elif not os.path.exists(source):
                break
            found.append(item)
        if len(found) < len(entry['files']):
            continue              # not that story; it stays listed as failed
        held = any(f['held'] for f in entry['files'])
        handling = store.run(entry['run_id'])['options'].get('handling')
        auto = store.run(entry['run_id'])['options'].get('mode') == 'auto'
        with (_release_folders(lib) if auto else contextlib.nullcontext()), \
                _import_options():
            _set_file_handling('move' if held else handling)
            for item in found:
                item.store()
            for item in found:    # a file already in place stays there
                item.move(MoveOperation.MOVE if held or handling == 'move'
                          else MoveOperation.COPY)
                if config['import']['write'].get(bool):
                    item.try_write()
                item.store()
        store.settle(entry['id'], 'import.imported.matched', {
            **entry['vals'], 'artist': found[0].albumartist or found[0].artist,
            'album': found[0].album or entry['vals']['album']})


def _finish_half_placed(job):
    """Every job that imports does this first. The one wake() starts is not
    enough: an import or an answer can take the job slot before it does, and
    would then meet the half-placed album and ask about it as a duplicate."""
    try:
        _roll_forward(job)
    except Exception as e:      # that album stays listed as failed
        job.emit('error', message=_error_text(e))


def _run_resolve(job):
    _finish_half_placed(job)
    store = parked.store()
    entry = store.get(job.entry_id)
    if not entry or entry['state'] not in parked.OPEN or not entry['answer']:
        return
    answer, options = entry['answer'], store.run(entry['run_id'])['options']
    error = None
    try:
        if not store.start_attempt(entry['id']):
            raise RuntimeError('the app closed each time this was tried')
        problem = _check_files(store, entry, answer)
        if problem in ('import.parked.files_missing', 'import.parked.drive_missing'):
            return store.settle(entry['id'], problem, entry['vals'])
        entry = store.get(entry['id'])
        lib = get_library()
        auto = options.get('mode') == 'auto'
        with (_release_folders(lib) if auto else contextlib.nullcontext()), \
                _import_options():
            _apply_resolve_options(entry, answer, options)
            session = ResolveSession(job, lib, entry, answer, recheck=bool(problem))
            try:
                session.run()
            except Exception as e:
                if not _blame(session, e):
                    raise
        plugins.send('import', lib=lib, paths=[os.fsencode(p) for p in entry['paths']])
    except Exception as e:
        error = e
        job.emit('error', message=_error_text(e))
    finally:
        # An answer is used up by the attempt, whatever came of it. One left
        # behind would start the next job, and the next, without end.
        store.sweep(entry['run_id'])
        after = store.get(entry['id'])
        if after['answer']:
            after = store.settle(entry['id'], 'import.parked.error', {
                **after['vals'], 'error': _error_text(error) if error else '?'})
        job.result.update(entry=parked.public(after),
                          summary=store.summary(entry['run_id']))
        _request_identity()


def _apply_resolve_options(entry, answer, options):
    held = any(f['held'] for f in entry['files'])
    # Our own copy from an archive is moved into the library, not copied again.
    _set_file_handling('move' if held else options.get('handling', 'copy'))
    config['import']['autotag'] = True
    config['import']['quiet'] = False
    config['import']['timid'] = False
    config['import']['singletons'] = False
    config['import']['incremental'] = bool(options.get('incremental'))
    config['import']['incremental_skip_later'] = True
    # beets would note progress for the folder and offer to resume it later.
    config['import']['resume'] = False
    if answer['choice'] == 'id':
        config['import']['search_ids'] = [answer['id']]


def _check_files(store, entry, answer):
    """Compare the files with how they were when the question was asked.
    Returns the code of the problem, or None."""
    values = entry['vals']
    seen = {f['path']: parked.signature(f['held'] or f['path']) for f in entry['files']}
    gone = {p for p, sig in seen.items() if sig == (None, None)}
    if gone:
        parts = min(gone).split(os.sep)
        if parts[:2] == ['', 'Volumes'] and not os.path.exists(os.sep.join(parts[:3])):
            values['drive'] = parts[2]
            return 'import.parked.drive_missing'
        if gone == set(seen) or answer['choice'] != 'retry':
            return 'import.parked.files_missing'
        # "Try again" after being told: go on with the files that are left.
        split = store.split(entry['id'], 'item', sorted(gone), gone, values)
        store.settle(split, 'import.failed.files_gone', values)
    changed = any(seen[f['path']] != (f['size'], f['mtime_ns'])
                  for f in entry['files'] if f['path'] not in gone)
    if not any(f['held'] for f in entry['files']) and entry['kind'] == 'album':
        folders = [p for p in entry['paths'] if os.path.isdir(p)]
        new = set(_audio_files(folders)) - set(seen) - store.known(entry['run_id'])
        if new:
            store.add_files(entry['id'], {p: p for p in new})
            changed = True
    if not changed:
        return None
    store.refresh_signatures(entry['id'])
    # The user judged a suggestion against other files than these. The other
    # answers hold for whatever is in the folder.
    if answer['choice'] in ('apply', 'keep', 'remove', 'merge'):
        return 'import.parked.files_changed'
    return None
