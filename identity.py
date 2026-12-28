"""
Which track is this? Links beets items to tracks in `segue.db` (#159).
Design and every rule: docs/design/track-facts-data-model.md, "Track identity".

The promise: what the user taught the app about a track is never lost, and
never lands on the wrong track. A wrong link is worse than a lost one, because
nobody notices it. So there are three claims and three outcomes:

* **Same audio** (equal `audio_sig`): proof. The file joins the track. A track
  can have many files, so deleting one of two copies loses nothing.
* **Same recording** (other audio, but the files' own artist, title and length
  agree, and there is only one candidate): the new sound gets its own track that points
  at the old one. `answer(link, same=False)` takes the pointer away again.
* **Anything weaker:** its own track, and an open question for the user.

What looks like proof and isn't:

* A beets item id. beets reuses the highest one after a removal.
* `sg_uid` on an item. A re-import copies it to whatever file now has that
  path, so it is checked against the audio.
* Artist, title and length in `library.db`, once the audio has changed: beets
  doesn't notice a replaced file, so they may describe the old one.

`segue.db` is always written first, then beets. A crash in between leaves an
item without `sg_uid`, which the next run gives back.
"""
import json
import logging
import os
import re
import sqlite3
import threading
import time
import unicodedata
import uuid
from collections import Counter, namedtuple

from beets import library
from beets.dbcore import types

import audiosig
import beetspaths
import jobs
import seguedb
from importsession import get_library
from seguedb import now_ms, transaction

log = logging.getLogger('segue.identity')

UID_FIELD = 'sg_uid'

# Encoders pad the ends: up to about 50 ms for MP3 and 70 ms for AAC. An edit
# or another master of the same title differs by far more than this.
LENGTH_TOLERANCE_MS = 200

# A name shared by many versions would otherwise ask once per version.
MAX_QUESTIONS = 5

MESSAGES = {
    'identity.link.same_audio':
        'Linked, because the sound is identical: {artist} – {title} / '
        '{other_artist} – {other_title}',
    'identity.link.same_recording':
        'Linked, because artist, title and length agree: {artist} – {title}'
        ' / {other_artist} – {other_title}',
    'identity.ask.same_name_and_length':
        'Same artist, title and length, but not the same file. Same '
        'recording? {artist} – {title} / {other_artist} – {other_title}',
    'identity.ask.same_name':
        'Same artist and title, but another length. Same recording? '
        '{artist} – {title} / {other_artist} – {other_title}',
    'identity.ask.same_length':
        'Same place and length, but another name. Same recording? {artist} '
        '– {title} / {other_artist} – {other_title}',
    'identity.ask.same_title':
        'Same title and length, but no artist to compare. Same recording? '
        '{artist} – {title} / {other_artist} – {other_title}',
    'error.link_not_found':
        'That question no longer exists.',
    'error.already_linked':
        'This track is already linked to another one.',
}

Item = namedtuple('Item', 'id raw_path path artist title length_ms claimed')


def register_field():
    """Declare `sg_uid` to beets in this process only; config.yaml is never
    touched."""
    library.Item._types[UID_FIELD] = types.STRING


# ── Names ────────────────────────────────────────────────────────────────

_SAME_CHAR = str.maketrans({
    '‘': "'", '’': "'", 'ʼ': "'", '`': "'", '´': "'", '“': '"', '”': '"',
    '‐': '-', '‑': '-', '–': '-', '—': '-', '\u200b': None, '\ufeff': None})
# Names no remixer, so stores and taggers add and drop it freely.
_ORIGINAL = re.compile(r'\s*[(\[]original(?: mix)?[)\]]$')


def _norm(text):
    """Equal for the same name typed or encoded differently, in any script.

    Composed and decomposed accents are equal; é and e are not. Punctuation
    stays, or `!!!` and `???` would both be empty and therefore "equal".
    """
    text = unicodedata.normalize('NFKC', text or '').translate(_SAME_CHAR)
    text = unicodedata.normalize('NFKC', text.casefold())
    return ' '.join(text.split())


def match_key(artist, title):
    """The name of a track as a lookup key, or None without a title.

    Not `traktor.track_key`: that one keeps only a-z and 0-9, which gives
    every Cyrillic or Japanese title the same key.
    """
    artist = _norm(artist)
    title = _norm(title)
    title = _ORIGINAL.sub('', title) or title
    if not title:
        return None
    return f'A\x1f{artist}\x1f{title}' if artist else f'T\x1f{title}'


def _path_key(raw):
    """Paths are only compared, never opened, from here. NFC, because macOS
    hands out the same name in both forms."""
    return os.fsencode(unicodedata.normalize('NFC', os.fsdecode(raw)))


def _same_length(a, b):
    return bool(a and b) and abs(a - b) <= LENGTH_TOLERANCE_MS


# ── Tracks ───────────────────────────────────────────────────────────────

def _track(con, uid):
    return con.execute('SELECT * FROM tracks WHERE track_uid = ?',
                       (uid,)).fetchone()


def root(con, uid):
    """The track that `uid` counts as, after links."""
    while True:
        parent = _track(con, uid)['merged_into']
        if parent is None:
            return uid
        uid = parent


def members(con, uid):
    """Every track that counts as the same one, `uid`'s root first.

    Facts must be read for all of them, not just the root: an answer given
    before two tracks were linked stays on the track it was given to.
    """
    return [r[0] for r in con.execute(
        '''WITH RECURSIVE m(uid) AS (
               VALUES (?) UNION ALL
               SELECT track_uid FROM tracks JOIN m ON merged_into = m.uid)
           SELECT uid FROM m''', (root(con, uid),))]


def _marks(values):
    return ','.join('?' * len(values))


def items_for_track(con, uid):
    """The beets item ids that hold this track now. Empty if none do."""
    uids = members(con, uid)
    return [r[0] for r in con.execute(
        f'''SELECT item_id FROM track_files WHERE item_id IS NOT NULL
            AND track_uid IN ({_marks(uids)}) ORDER BY item_id''', uids)]


def _names(con, uid):
    """The names this track has been seen with: (in its files, in beets)."""
    uids = members(con, uid)
    marks = _marks(uids)
    return ({r[0] for r in con.execute(
                f'SELECT tag_key FROM track_files WHERE track_uid IN ({marks})',
                uids)} - {None},
            {r[0] for r in con.execute(
                f'SELECT beets_key FROM track_files WHERE track_uid IN ({marks})',
                uids)} - {None})


def _owner(con, sig):
    row = con.execute('SELECT track_uid FROM audio_sigs WHERE audio_sig = ?',
                      (sig,)).fetchone()
    return row and row[0]


def _has_audio(con, uid):
    return con.execute('SELECT 1 FROM audio_sigs WHERE track_uid = ?',
                       (uid,)).fetchone() is not None


def _add_track(con, item, length_ms, uid=None):
    uid = uid or uuid.uuid4().hex
    con.execute(
        'INSERT INTO tracks (track_uid, artist, title, track_key, length_ms,'
        ' created_at) VALUES (?, ?, ?, ?, ?, ?)',
        (uid, item.artist, item.title, match_key(item.artist, item.title),
         length_ms or None, now_ms()))
    return uid


def _add_sigs(con, uid, *sigs):
    con.executemany('INSERT OR IGNORE INTO audio_sigs VALUES (?, ?)',
                    [(s, uid) for s in sigs if s])


# ── Links and questions ──────────────────────────────────────────────────

def _link(con, uid, other, state, code):
    """Store a link ('auto') or a question ('open') between two tracks. A pair
    the user has already been asked about is left as it is."""
    a, b = _track(con, uid), _track(con, other)
    merged = None
    if state == 'auto':
        if a['merged_into']:
            return
        merged = uid
    params = {'artist': a['artist'], 'title': a['title'],
              'other_artist': b['artist'], 'other_title': b['title'],
              'length_ms': a['length_ms'], 'other_length_ms': b['length_ms']}
    new = con.execute(
        'INSERT OR IGNORE INTO track_links (track_uid, other_uid, state,'
        ' merged_uid, code, params, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)',
        (uid, other, state, merged, code,
         json.dumps(params, ensure_ascii=False), now_ms())).rowcount
    if new and merged:
        con.execute('UPDATE tracks SET merged_into = ? WHERE track_uid = ?',
                    (root(con, other), uid))


def links(con, state=None):
    """Links and questions, newest first, with code and values for the UI."""
    where, args = ('WHERE state = ?', (state,)) if state else ('', ())
    return [{**dict(r), 'params': json.loads(r['params'])} for r in con.execute(
        f'SELECT * FROM track_links {where} ORDER BY id DESC', args)]


def answer(con, link_id, same):
    """The user's verdict: these two are, or are not, the same recording.

    Works on open questions and on links the app made itself, and can be
    changed later. Nothing is moved or copied, so nothing can be lost.
    """
    with transaction(con):
        link = con.execute('SELECT * FROM track_links WHERE id = ?',
                           (link_id,)).fetchone()
        if link is None:
            raise seguedb.SegueError('error.link_not_found')
        merged = link['merged_uid']
        if same and not merged:
            child = root(con, link['track_uid'])
            parent = root(con, link['other_uid'])
            if child != parent:
                con.execute('UPDATE tracks SET merged_into = ? WHERE track_uid = ?',
                            (parent, child))
                merged = child
        elif not same and merged:
            con.execute('UPDATE tracks SET merged_into = NULL WHERE track_uid = ?',
                        (merged,))
            merged = None
        con.execute('UPDATE track_links SET state = ?, merged_uid = ?,'
                    ' answered_at = ? WHERE id = ?',
                    ('accepted' if same else 'rejected', merged, now_ms(), link_id))


# ── Deciding ─────────────────────────────────────────────────────────────

def _file_row(con, item_id):
    return con.execute('SELECT * FROM track_files WHERE item_id = ?',
                       (item_id,)).fetchone()


def _by_path(con, item):
    """Tracks whose file used to be at this path and is gone from beets."""
    return _roots(con, con.execute(
        'SELECT DISTINCT track_uid FROM track_files'
        ' WHERE path = ? AND item_id IS NULL', (_path_key(item.raw_path),)))


def _by_name(con, keys):
    keys = [k for k in keys if k]
    return _roots(con, con.execute(
        f'''SELECT track_uid FROM track_files WHERE beets_key IN ({_marks(keys)})
            UNION SELECT track_uid FROM track_files
            WHERE tag_key IN ({_marks(keys)})''', keys + keys))


def _roots(con, rows):
    return list(dict.fromkeys(root(con, r[0]) for r in rows.fetchall()))


def _attach(con, item, uid, sig, st, tag_key):
    """Record that beets item `item` holds track `uid`, in this file."""
    size, mtime = audiosig.stat_key(st) if st else (None, None)
    path = _path_key(item.raw_path)
    row = _file_row(con, item.id)
    if row and (row['track_uid'], row['audio_sig']) != (uid, sig):
        if row['track_uid'] == uid and row['audio_sig'] is None:
            pass                     # first time this file could be read
        else:
            con.execute('UPDATE track_files SET item_id = NULL WHERE id = ?',
                        (row['id'],))
            row = None
    row = row or con.execute(        # the same file, back again
        'SELECT * FROM track_files WHERE item_id IS NULL AND track_uid = ?'
        ' AND path = ? AND audio_sig IS ?', (uid, path, sig)).fetchone()
    values = (item.id, path, sig, size, mtime, tag_key,
              *_described(item), now_ms())
    if row:
        con.execute(
            'UPDATE track_files SET item_id = ?, path = ?, audio_sig = ?, size = ?,'
            ' mtime_ns = ?, tag_key = ?, beets_key = ?, beets_ms = ?, seen_at = ?'
            ' WHERE id = ?',
            (*values, row['id']))
    else:
        con.execute(
            'INSERT INTO track_files (item_id, path, audio_sig, size, mtime_ns,'
            ' tag_key, beets_key, beets_ms, seen_at, track_uid)'
            ' VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)',
            (*values, uid))
    _rename(con, uid, item)


def _described(item):
    """What beets says about an item."""
    return match_key(item.artist, item.title), item.length_ms


def _refresh(con, item, row):
    """The file is unchanged; follow a move or a new name in beets."""
    new = _path_key(item.raw_path), *_described(item)
    if new != (row['path'], row['beets_key'], row['beets_ms']):
        with transaction(con):
            con.execute('UPDATE track_files SET path = ?, beets_key = ?, beets_ms = ?'
                        ' WHERE id = ?', (*new, row['id']))
            _rename(con, row['track_uid'], item)


def _rename(con, uid, item):
    """The track is shown under the name beets last gave one of its files."""
    con.execute(
        'UPDATE tracks SET artist = ?, title = ?, track_key = ? WHERE track_uid = ?',
        (item.artist, item.title, match_key(item.artist, item.title), uid))


def _identify(con, item, audio, pcm_sig, tag_key):
    """The track for a file whose audio could be read."""
    claimed = item.claimed
    owner = _owner(con, audio.sig) or (pcm_sig and _owner(con, pcm_sig))
    if claimed and not _track(con, claimed):
        # segue.db is newer than, or was restored without, this track. The id
        # on the item is kept, so its sg_* values still have somewhere to go.
        _add_track(con, item, audio.length_ms, claimed)
        if owner:
            _link(con, claimed, owner, 'auto', 'identity.link.same_audio')
        else:
            _add_sigs(con, claimed, audio.sig, pcm_sig)
            return claimed

    if owner:
        _add_sigs(con, owner, audio.sig, pcm_sig)
        if claimed and root(con, claimed) != root(con, owner):
            # The audio is proof and wins over the id the item carries.
            if _was_unheard(con, claimed, audio, tag_key):
                _link(con, claimed, owner, 'auto', 'identity.link.same_audio')
            else:
                _weigh(con, owner, claimed, tag_key, audio.length_ms, link=False)
        return owner

    if claimed and _was_unheard(con, claimed, audio, tag_key):
        _add_sigs(con, claimed, audio.sig, pcm_sig)
        return claimed

    # A sound never heard before.
    uid = _add_track(con, item, audio.length_ms)
    _add_sigs(con, uid, audio.sig, pcm_sig)
    before = [root(con, claimed)] if claimed else _by_path(con, item)
    for other in before:
        if _weigh(con, uid, other, tag_key, audio.length_ms) == 'auto':
            return uid
    _weigh_names(con, uid, tag_key, match_key(item.artist, item.title),
                 audio.length_ms, before)
    return uid


def _was_unheard(con, uid, audio, tag_key):
    """True if `uid` was created while its drive was away, and this is the
    file it was created for: same name and length as beets described then."""
    track = _track(con, uid)
    return (not _has_audio(con, uid) and track['track_key'] == tag_key
            and _same_length(track['length_ms'], audio.length_ms))


def _weigh(con, uid, other, tag_key, length_ms, link=True):
    """Compare a sound with the track it seems to continue: the one its item
    claims, or the one that used to be at its path."""
    in_files, in_beets = _names(con, other)
    name = tag_key in in_files | in_beets
    length = _same_length(_track(con, other)['length_ms'], length_ms)
    if link and length and tag_key in in_files and tag_key[0] == 'A':
        _link(con, uid, other, 'auto', 'identity.link.same_recording')
        return 'auto'
    if name or length:
        _link(con, uid, other, 'open', 'identity.ask.' + (
            'same_name_and_length' if name and length else
            'same_name' if name else 'same_length'))
        return 'open'
    return None


def _weigh_names(con, uid, tag_key, beets_key, length_ms, skip):
    """Compare a sound with every track of the same name.

    Only names read from files can link, on both sides: the ones in beets may
    describe a file that has been replaced since, or be a slip in an edit.
    They are still good enough to ask about.
    """
    fits, questions = [], []
    for other in _by_name(con, {tag_key, beets_key}):
        if other in skip or other == uid:
            continue
        gone = not items_for_track(con, other)
        length = _same_length(_track(con, other)['length_ms'], length_ms)
        in_files, in_beets = _names(con, other)
        shared = {tag_key, beets_key} & (in_files | in_beets)
        # Keys start with A for artist and title, T for only a title.
        full = any(key[0] == 'A' for key in shared)
        if length and full:
            fits.append((other, gone and tag_key in in_files and tag_key[0] == 'A'))
            questions.append((other, 'same_name_and_length'))
        elif length and gone:
            questions.append((other, 'same_title'))
        elif full and gone:
            questions.append((other, 'same_name'))
        # Else: another version, still in the library beside this one.
    asked = con.execute('SELECT 1 FROM track_links WHERE track_uid = ?',
                        (uid,)).fetchone()
    if len(fits) == 1 and fits[0][1] and not asked:
        _link(con, uid, fits[0][0], 'auto', 'identity.link.same_recording')
        return
    for other, code in questions[:MAX_QUESTIONS]:
        _link(con, uid, other, 'open', f'identity.ask.{code}')


def _identify_unread(con, item):
    """The track for a file that can't be read now, or None to wait."""
    if item.claimed:
        if _track(con, item.claimed):
            return None              # perhaps inherited by another file
        return _add_track(con, item, item.length_ms, item.claimed)
    key = match_key(item.artist, item.title)
    by_path = _by_path(con, item)
    by_name = _by_name(con, {key})
    for uid in by_path:
        if uid in by_name and not _has_audio(con, uid):
            return uid               # nobody has heard this track yet either
    if by_path or by_name:
        return None                  # deciding now would be a guess
    return _add_track(con, item, item.length_ms)


# Work on one item at a time; the server's requests and the background run
# would otherwise both create a track for the same new sound.
_lock = threading.Lock()


def _process(con, lib, item):
    """Bring one item up to date. Returns (what happened, track_uid or None)."""
    row = _file_row(con, item.id)
    if row and row['track_uid'] != item.claimed:
        # Another item under a reused id, or a crash before beets was written.
        con.execute('UPDATE track_files SET item_id = NULL WHERE id = ?', (row['id'],))
        row = None
    try:
        st = os.stat(item.path)
    except OSError:
        st = None
    if row and st is None:
        # Can't look at the file. If beets describes something else than it did
        # when we last could, this may be another file: wait for the drive.
        if _described(item) != (row['beets_key'], row['beets_ms']):
            return 'waiting', None
        return 'known', item.claimed
    if row and row['audio_sig'] and audiosig.stat_key(st) == (row['size'], row['mtime_ns']):
        _refresh(con, item, row)
        return 'known', item.claimed

    audio = audiosig.read(item.path) if st else None
    if audio is None:
        if row:
            # Heard before and changed since: say nothing until it's read.
            return ('waiting', None) if row['audio_sig'] else ('known', item.claimed)
        with transaction(con):
            uid = _identify_unread(con, item)
            if uid is None:
                return 'waiting', None
            _attach(con, item, uid, None, None, None)
    else:
        tag_key = match_key(audio.artist, audio.title)
        pcm_sig = _pcm_if_useful(con, item, audio, tag_key)
        with transaction(con):
            uid = _identify(con, item, audio, pcm_sig, tag_key)
            _attach(con, item, uid, audio.sig, st, tag_key)
    if uid != item.claimed and not _stamp(lib, item, uid):
        return 'waiting', None
    return ('known' if uid == item.claimed else 'linked'), uid


def _pcm_if_useful(con, item, audio, tag_key):
    """Decode ALAC only if there is a track it could turn out to be."""
    if audio.codec != 'alac' or _owner(con, audio.sig):
        return None
    others = _by_path(con, item) + _by_name(
        con, {tag_key, match_key(item.artist, item.title)})
    if item.claimed and _track(con, item.claimed):
        others.append(root(con, item.claimed))
    uids = {m for o in others for m in members(con, o)}
    if any(con.execute("SELECT 1 FROM audio_sigs WHERE track_uid = ?"
                       " AND audio_sig GLOB 'pcm:*'", (u,)).fetchone() for u in uids):
        return audiosig.decoded(item.path, audio)
    return None


def _stamp(lib, item, uid):
    """Write `sg_uid`, unless the item has changed since it was read: hashing
    takes time, and its id may belong to another file by now."""
    with lib.transaction() as tx:
        now = tx.query('SELECT path FROM items WHERE id = ?', (item.id,))
        if not now or now[0]['path'] != item.raw_path:
            return False
        obj = lib.get_item(item.id)
        obj[UID_FIELD] = uid
        obj.store()
    return True


# ── Running ──────────────────────────────────────────────────────────────

def _items(lib, item_id=None):
    """Straight SQL: building 40,000 beets objects takes seconds."""
    where, args = ('WHERE i.id = ?', (item_id,)) if item_id is not None else ('', ())
    with lib.transaction() as tx:
        rows = tx.query(
            f'''SELECT i.id, i.path, i.artist, i.title, i.length, a.value AS uid
                FROM items i LEFT JOIN item_attributes a
                ON a.entity_id = i.id AND a.key = '{UID_FIELD}' {where}''', args)
    return [Item(r['id'], r['path'],
                 os.path.join(lib.directory, bytes(r['path'])),   # maybe relative
                 r['artist'] or '', r['title'] or '',
                 round((r['length'] or 0) * 1000), r['uid'] or None) for r in rows]


def track_for_item(lib, item_id):
    """The track a beets item is, or None if that can't be known right now.

    The only safe way from an item id to a track. Instant when the file is
    unchanged; reads the file when it isn't, because an answer saved on a
    stale link would land on the wrong track.
    """
    with _lock, seguedb.session() as con:
        for item in _items(lib, item_id):
            uid = _process(con, lib, item)[1]
            return uid and root(con, uid)
    return None


def reconcile(lib, wait=lambda: None):
    """Bring every item up to date. `wait` is called before each one.

    Returns counts: `known`, `linked` (now has a track it hadn't before), and
    `waiting` (can't be decided now, tried again next time).
    """
    counts = Counter(known=0, linked=0, waiting=0)
    with seguedb.session() as con:
        items = _items(lib)
        claims = {i.id: i.claimed for i in items}
        with _lock, transaction(con):
            # First let go of everything that is gone, so a track that moved
            # to another item is free when its turn comes.
            gone = [(r['id'],) for r in con.execute(
                        'SELECT id, item_id, track_uid FROM track_files'
                        ' WHERE item_id IS NOT NULL').fetchall()
                    if claims.get(r['item_id']) != r['track_uid']]
            con.executemany('UPDATE track_files SET item_id = NULL WHERE id = ?', gone)
        for item in items:
            wait()
            try:
                with _lock:
                    counts[_process(con, lib, item)[0]] += 1
            except sqlite3.OperationalError as e:      # e.g. `beet` is writing
                log.warning('item %s left for later: %s', item.id, e)
                counts['waiting'] += 1
    return dict(counts)


_wake = threading.Event()


def request():
    """Ask for a run in the background. Returns at once; runs once however
    often it is asked. To be called after every import."""
    _wake.set()


def _wait_for_jobs():
    # beets jobs change items and files; a half-written file has no identity.
    while jobs.current():
        time.sleep(0.5)


def start(before=lambda: None, after=lambda: None):
    """Start the background thread and ask for the first run.

    `before` runs first, on the thread. The server passes the function that
    says where the library is, so an unreadable config stops the run.
    `after` runs once the items are matched.
    """
    def work():
        while True:
            _wake.wait()
            _wake.clear()
            try:
                before()
                # The library get_library() would open. Not there yet on a
                # first start, and it isn't for us to create it.
                if not os.path.exists(beetspaths.read_key('library')):
                    continue
                _wait_for_jobs()
                lib = get_library()
                register_field()
                log.info('reconciled: %s', reconcile(lib, _wait_for_jobs))
                after()
            except Exception:
                log.exception('could not match the library with segue.db')

    request()
    threading.Thread(target=work, name='identity', daemon=True).start()
