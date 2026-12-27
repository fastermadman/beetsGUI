#!/usr/bin/env python3
"""
Track identity (#159): the promise that what the user taught the app about a
track is never lost, and never lands on the wrong track.

1. audio_sig: unchanged by a tag write in every format, equal across lossless
   formats, different for a clean/explicit pair of the same length.
2. Each matching rule and each conflict rule, one test per rule.
3. Random histories (import, move, retag, convert, duplicate, replace, remove,
   re-import, unmount, crash) against a simulated user who teaches the app
   facts. A wrong link fails the test; a missed one is counted and reported.

Everything happens in a temp dir: throwaway BEETSDIR and app data folder.

Run: ~/.local/pipx/venvs/beets/bin/python test_identity.py [sequences] [seed]
Needs ffmpeg to make the test audio. A failing sequence prints its seed;
`test_identity.py 1 <seed>` replays it.
"""
import contextlib
import io
import os
import random
import shutil
import string
import subprocess
import sys
import tempfile
import unicodedata
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from contextlib import contextmanager
from pathlib import Path

TMP = Path(os.environ.get('SEGUE_TEST_TMP') or tempfile.mkdtemp(prefix='segue-identity-'))
os.environ['SEGUE_TEST_TMP'] = str(TMP)          # shared with worker processes
os.environ['BEETSDIR'] = str(TMP / 'beets')
os.environ['BEETSGUI_SUPPORT_DIR'] = str(TMP / 'appdata')
(TMP / 'beets').mkdir(exist_ok=True)

from beets import library                        # noqa: E402
from mediafile import MediaFile                  # noqa: E402

import audiosig                                  # noqa: E402
import identity                                  # noqa: E402
import seguedb                                   # noqa: E402

CODECS = {
    'mp3':  ['-c:a', 'libmp3lame', '-b:a', '128k'],
    'aac.m4a': ['-c:a', 'aac'],
    'flac': ['-c:a', 'flac', '-sample_fmt', 's16'],
    'aiff': ['-c:a', 'pcm_s16be'],
    'wav':  ['-c:a', 'pcm_s16le'],
    'alac.m4a': ['-c:a', 'alac', '-sample_fmt', 's16p'],
}
LOSSLESS = ('flac', 'aiff', 'wav', 'alac.m4a')

# name: (artist, title, seconds, noise seed). Chosen to be easy to confuse.
RECORDINGS = {
    'radio':    ('Ane Brun', 'Halo', 1.5, 1),
    'extended': ('Ane Brun', 'Halo', 3.0, 2),           # same name, longer
    'other':    ('Beyoncé', 'Halo', 2.0, 3),            # same title
    'length':   ('Ferhe', 'Inside the Light', 2.0, 4),  # same length as 'other'
    'cyrillic': ('Кино', 'Группа крови', 2.5, 5),
    'cyrillic2': ('Кино', 'Звезда', 2.5, 6),            # same length and artist
    'japanese': ('坂本龍一', '千のナイフ', 2.5, 7),
    'symbols':  ('!!!', '???', 2.5, 8),
    'symbols2': ('!!!', '+', 2.5, 9),
    'untitled': ('', 'Track 01', 1.8, 10),
    'untitled2': ('', 'Track 01', 2.6, 11),
    'untagged': ('', '', 2.2, 12),
    'untagged2': ('', '', 2.2, 13),
    'explicit': ('MC Test', 'Say It (Explicit)', 2.8, 14),
    'clean':    ('MC Test', 'Say It (Clean)', 2.8, 14),  # 50 ms bleeped
}

# Each history plays with two of these, so that mix-ups are likely.
GROUPS = [('radio', 'extended', 'other'), ('other', 'length'),
          ('cyrillic', 'cyrillic2', 'japanese'), ('symbols', 'symbols2'),
          ('untitled', 'untitled2'), ('untagged', 'untagged2'), ('explicit', 'clean')]


def make_pool():
    # beets runs its migrations, noisily, on every new library: do it once.
    with contextlib.redirect_stdout(io.StringIO()):
        library.Library(str(TMP / 'empty.db'), str(TMP))._close()
    pool = TMP / 'pool'
    pool.mkdir()
    procs = []
    for name, (artist, title, seconds, seed) in RECORDINGS.items():
        source = f'anoisesrc=d={seconds}:c=pink:a=0.4:seed={seed}:r=44100'
        if name == 'clean':
            source += ",volume=0:enable='between(t,1,1.05)'"
        outputs = []
        for ext, codec in CODECS.items():
            outputs += codec
            outputs += [str(pool / f'{name}.{ext}')]
        procs.append(subprocess.Popen(
            ['ffmpeg', '-v', 'error', '-y', '-bitexact', '-f', 'lavfi', '-i', source,
             *outputs]))
    assert not any(p.wait() for p in procs)
    for f in pool.iterdir():
        artist, title = RECORDINGS[f.name.split('.')[0]][:2]
        tag(f, artist, title)


def tag(path, artist, title):
    media = MediaFile(str(path))
    media.artist, media.title = artist, title
    media.save()


class World:
    """A throwaway beets library, app data folder and music folder."""

    def __init__(self, folder):
        self.dir = Path(folder)
        self.music = self.dir / 'music'
        self.music.mkdir(parents=True)
        os.environ['BEETSGUI_SUPPORT_DIR'] = str(self.dir / 'appdata')
        shutil.copyfile(TMP / 'empty.db', self.dir / 'library.db')
        self.lib = library.Library(str(self.dir / 'library.db'), str(self.music))

    def put(self, name, ext='flac', to=None):
        """Place a recording on disk. Returns its path."""
        path = self.music / (to or f'{name}.{ext}')
        shutil.copyfile(TMP / 'pool' / f'{name}.{ext}', path)
        return path

    def add(self, path):
        item = library.Item.from_path(str(path))
        self.lib.add(item)
        return item.id

    def new(self, *args, **kw):
        return self.add(self.put(*args, **kw))

    def get(self, item_id):
        return self.lib.get_item(item_id)

    def run(self):
        return identity.reconcile(self.lib)

    def uid(self, item_id):
        return identity.track_for_item(self.lib, item_id)

    def links(self, state=None):
        with seguedb.session() as con:
            return identity.links(con, state)

    def answer(self, link_id, same):
        with seguedb.session() as con:
            identity.answer(con, link_id, same)


@contextmanager
def world():
    with tempfile.TemporaryDirectory(dir=TMP) as d:
        w = World(d)
        yield w
        w.lib._close()


# ── audio_sig ────────────────────────────────────────────────────────────

def test_sig_survives_tag_writes():
    for ext in CODECS:
        path = TMP / f'tagged.{ext}'
        shutil.copyfile(TMP / 'pool' / f'other.{ext}', path)
        before = audiosig.read(path)
        media = MediaFile(str(path))
        # Longer than any padding, so the audio moves inside the file.
        media.title, media.comments = 'Ändret', 'x' * 50_000
        media.save()
        after = audiosig.read(path)
        assert before.sig and before.sig == after.sig, ext
        assert after.title == 'Ändret'


def test_sig_ignores_every_mp3_tag_format():
    from mutagen.apev2 import APEv2
    from mutagen.mp3 import MP3
    path = TMP / 'tags.mp3'
    shutil.copyfile(TMP / 'pool' / 'other.mp3', path)
    sig = audiosig.read(path).sig
    media = MP3(path)
    media.save(v1=2)
    assert audiosig.read(path).sig == sig
    ape = APEv2()
    ape['Title'] = 'x' * 500
    ape.save(path)
    assert b'APETAGEX' in path.read_bytes()
    assert audiosig.read(path).sig == sig


def test_sig_is_the_sound_not_the_format():
    sigs = {}
    for ext in LOSSLESS:
        path = TMP / 'pool' / f'other.{ext}'
        audio = audiosig.read(path)
        sigs[ext] = audiosig.decoded(path, audio) or audio.sig
    assert len(set(sigs.values())) == 1, sigs
    assert sigs['flac'].startswith('pcm:44100:1:16:')


def test_sig_differs_for_every_recording():
    for ext in CODECS:
        sigs = {audiosig.read(TMP / 'pool' / f'{n}.{ext}').sig for n in RECORDINGS}
        assert len(sigs) == len(RECORDINGS), ext


def test_flac_without_md5_is_not_equal_to_another():
    sigs = set()
    for name in ('cyrillic', 'cyrillic2'):
        path = TMP / f'nomd5-{name}.flac'
        data = bytearray((TMP / 'pool' / f'{name}.flac').read_bytes())
        data[26:42] = bytes(16)                  # STREAMINFO's MD5
        path.write_bytes(data)
        assert MediaFile(str(path)).mgfile.info.md5_signature == 0
        sigs.add(audiosig.read(path).sig)
    assert len(sigs) == 2 and all(s.startswith('flac:') for s in sigs), sigs


def test_damaged_files_do_not_stop_a_run():
    """Every format cut short or scrambled in the header: any answer but an
    exception, which would end the background run at the same file each time."""
    rng = random.Random(1)
    for ext in CODECS:
        whole = (TMP / 'pool' / f'other.{ext}').read_bytes()
        path = TMP / f'damaged.{ext}'
        for _ in range(60):
            data = bytearray(whole[:rng.randrange(len(whole))])
            for _ in range(rng.randrange(20)):
                if data:
                    data[rng.randrange(min(len(data), 400))] = rng.randrange(256)
            path.write_bytes(data)
            audiosig.read(path)


def test_unreadable_files_have_no_sig():
    path = TMP / 'broken.mp3'
    path.write_bytes(b'not audio')
    assert audiosig.read(path) is None
    assert audiosig.read(TMP / 'missing.flac') is None


# ── Names ────────────────────────────────────────────────────────────────

def test_names_in_any_script():
    key = identity.match_key
    nfd = lambda s: unicodedata.normalize('NFD', s)       # noqa: E731
    for artist, title in (('Beyoncé', 'Déjà Vu'), ('Ørsted', 'Århus'),
                          ('Кино', 'Йод'), ('ガーデン', 'が')):
        assert key(artist, title) == key(nfd(artist), nfd(title))
        assert key(artist, title) == key(artist.upper(), f' {title} ')
    titles = ['Группа крови', 'Звезда', '千のナイフ', '???', '!!!', '+', 'Mø', 'M', 'é', 'e']
    assert len({key('X', t) for t in titles}) == len(titles)
    assert key('X', 'Halo (Original Mix)') == key('X', 'Halo') != key('X', 'Halo (Dub)')
    assert key('', 'Halo') != key('Halo', 'Halo')
    assert key('X', '') is None


# ── Rules ────────────────────────────────────────────────────────────────

def test_remove_and_reimport_gives_the_same_track():
    with world() as w:
        path = w.put('radio')
        first = w.add(path)
        assert w.run() == {'known': 0, 'linked': 1, 'waiting': 0}
        uid = w.uid(first)
        assert uid and w.get(first)['sg_uid'] == uid
        w.get(first).remove()
        w.run()
        with seguedb.session() as con:
            assert identity.items_for_track(con, uid) == []
        moved = path.rename(w.music / 'elsewhere.flac')
        tag(moved, 'Somebody', 'Renamed')
        assert w.uid(w.add(moved)) == uid
        assert w.run() == {'known': 1, 'linked': 0, 'waiting': 0}


def test_reused_item_id_is_not_identity():
    with world() as w:
        first = w.new('radio')
        uid = w.uid(first)
        w.get(first).remove()
        second = w.new('cyrillic')
        assert second == first, 'beets no longer reuses ids; the docs say it does'
        assert w.uid(second) not in (None, uid)


def test_copies_share_a_track_and_survive_each_other():
    with world() as w:
        a, b = w.new('radio'), w.new('radio', 'aiff')
        w.run()
        uid = w.uid(a)
        assert w.uid(b) == uid
        w.get(a).remove(delete=True)
        w.run()
        assert w.uid(b) == uid
        with seguedb.session() as con:
            assert identity.items_for_track(con, uid) == [b]


def test_copies_may_have_different_names():
    with world() as w:
        a, b = w.new('radio'), w.new('radio', 'aiff')
        obj = w.get(b)
        obj.title = 'Halo (promo)'
        obj.store()
        w.run()
        uid = w.uid(a)
        w.music.rename(w.dir / 'unmounted')
        assert w.uid(a) == w.uid(b) == uid


def test_inherited_uid_on_another_song_is_not_believed():
    """What a re-import does: the new file at an old path gets the old row's
    flexible attributes, `sg_uid` included."""
    with world() as w:
        first = w.new('radio', to='x.flac')
        uid = w.uid(first)
        w.get(first).remove()
        second = w.new('cyrillic', to='x.flac')
        item = w.get(second)
        item['sg_uid'] = uid
        item.store()
        assert w.uid(second) not in (None, uid)
        assert w.links() == []                   # nothing in common: no question


def test_replaced_file_with_stale_library_tags():
    """The file is swapped on disk; beets still shows the old name."""
    with world() as w:
        item = w.new('other', to='x.flac')
        uid = w.uid(item)
        w.put('length', to='x.flac')             # same length, other song
        assert w.get(item).title == 'Halo'
        assert w.uid(item) != uid
        assert [l['code'] for l in w.links('open')] == ['identity.ask.same_length']


def test_convert_in_place_keeps_the_track():
    with world() as w:
        for ext in ('alac.m4a', 'mp3'):
            item = w.new('other', 'aiff', to=f'{ext}.aiff')
            uid = w.uid(item)
            obj = w.get(item)
            obj.path = os.fsencode(w.put('other', ext))
            obj.store()
            assert w.uid(item) == uid, ext
        # ALAC was proven to be the same sound; MP3 is a link one can undo.
        link, = w.links()
        assert (link['state'], link['code']) == ('auto', 'identity.link.same_recording')
        w.answer(link['id'], same=False)
        assert w.uid(item) != uid
        w.run()
        assert w.uid(item) != uid, 'a rejected link came back'
        w.answer(link['id'], same=True)
        assert w.uid(item) == uid


def test_same_name_other_length_is_a_question():
    with world() as w:
        a = w.new('radio')
        uid = w.uid(a)
        w.get(a).remove()
        b = w.new('extended')
        assert w.uid(b) != uid
        question, = w.links('open')
        assert question['code'] == 'identity.ask.same_name'
        w.answer(question['id'], same=True)
        assert w.uid(b) == uid
        with seguedb.session() as con:
            assert set(identity.members(con, uid)) == {uid, w.get(b)['sg_uid']}


def test_versions_side_by_side_are_not_asked_about():
    with world() as w:
        w.new('radio'), w.new('extended')
        w.run()
        assert w.links() == []


def test_two_candidates_are_a_question():
    with world() as w:
        gone = [w.new('other', 'mp3'), w.new('other', 'aac.m4a')]
        w.uid(gone[0])
        w.uid(gone[1])
        assert [l['code'] for l in w.links('open')] == [
            'identity.ask.same_name_and_length']
        for item in gone:
            w.get(item).remove()
        w.run()
        w.uid(w.new('other', 'flac', to='z.flac'))
        assert len(w.links('open')) == 3 and not w.links('auto')


def test_title_only_is_never_more_than_a_question():
    with world() as w:
        a = w.new('untitled', 'mp3')
        uid = w.uid(a)
        w.get(a).remove()
        assert w.uid(w.new('untitled', 'flac')) != uid
        assert [l['code'] for l in w.links()] == ['identity.ask.same_title']


def test_name_only_beets_knows_is_never_more_than_a_question():
    """The random histories found this: a file replaced before the app first
    looked still has the old name in beets."""
    with world() as w:
        a = w.new('other')
        uid = w.uid(a)
        w.get(a).remove()
        b = w.new('other', 'mp3', to='b.mp3')
        w.put('length', 'mp3', to='b.mp3')
        assert w.get(b).title == 'Halo'
        assert w.uid(b) != uid
        assert [l['state'] for l in w.links()] == ['open']


def test_title_only_at_the_same_path_is_a_question():
    with world() as w:
        ids = []
        for name in ('other', 'length'):
            path = w.put(name, to='01 Track 01.flac')
            tag(path, '', 'Track 01')
            ids.append(w.add(path))
            uid = w.uid(ids[-1])
            w.get(ids[-1]).remove()
        assert [l['state'] for l in w.links()] == ['open'] and uid


def test_file_replaced_before_it_was_ever_read():
    """Created while the drive was away; another song of the same length is
    there when it comes back."""
    with world() as w:
        item = w.new('other', to='x.flac')
        w.put('length', to='x.flac')
        away = w.music.rename(w.dir / 'unmounted')
        uid = w.uid(item)
        assert uid
        away.rename(w.music)
        assert w.uid(item) not in (None, uid)


def test_changed_in_beets_while_the_drive_is_away():
    with world() as w:
        item = w.new('other')
        assert w.uid(item)
        away = w.music.rename(w.dir / 'unmounted')
        assert w.uid(item)
        obj = w.get(item)
        obj.title = 'Something else'
        obj.store()
        assert w.uid(item) is None               # a retag, or another file?
        away.rename(w.music)
        assert w.uid(item)


def test_unmounted_drive():
    with world() as w:
        a = w.new('radio')
        uid = w.uid(a)
        b = w.new('cyrillic')
        away = w.music.rename(w.dir / 'unmounted')
        assert w.uid(a) == uid                    # known before: still known
        new = w.uid(b)                            # no candidate: safe to create
        assert new not in (None, uid)
        c = library.Item(path=os.fsencode(w.music / 'c.flac'), artist='Ane Brun',
                         title='Halo', length=1.5)
        w.lib.add(c)
        assert w.uid(c.id) is None                # could be the first: wait
        away.rename(w.music)
        assert w.uid(b) == new                    # now it has a signature
        with seguedb.session() as con:
            assert identity._has_audio(con, new)
        assert w.links() == []


def test_uid_unknown_to_segue_db_is_adopted():
    """segue.db was lost; the id on the item, and its sg_* copies, survive."""
    with world() as w:
        item = w.new('radio')
        uid = w.uid(item)
        shutil.rmtree(w.dir / 'appdata')
        w.run()
        assert w.uid(item) == uid


def test_crash_between_the_two_databases():
    with world() as w:
        item = w.new('radio')
        stamp, identity._stamp = identity._stamp, lambda *a: False
        try:
            assert w.uid(item) is None
        finally:
            identity._stamp = stamp
        assert w.get(item).get('sg_uid') is None
        assert w.uid(item)
        with seguedb.session() as con:
            assert con.execute('SELECT COUNT(*) FROM tracks').fetchone()[0] == 1


def test_item_changed_while_reading():
    """Hashing takes time; the id must not be written to another item."""
    with world() as w:
        item_id = w.new('radio')
        item, = identity._items(w.lib, item_id)
        w.get(item_id).remove()
        assert w.new('cyrillic') == item_id
        assert identity._stamp(w.lib, item, 'x') is False
        assert w.get(item_id).get('sg_uid') is None


def test_known_limit_same_name_and_length():
    """Documented, not wished for: two *different* recordings with the same
    artist, title and length, where the first is gone, are linked. The link is
    listed as made by the app, and one answer takes it away."""
    with world() as w:
        a = w.new('other')
        uid = w.uid(a)
        w.get(a).remove()
        path = w.put('length')
        tag(path, 'Beyoncé', 'Halo')
        b = w.add(path)
        assert w.uid(b) == uid
        link, = w.links('auto')
        w.answer(link['id'], same=False)
        assert w.uid(b) != uid


def test_server_matches_the_library_at_startup():
    """The real thing: a real import, a real server, a real re-import."""
    import sqlite3
    import time

    from test_importsession import start_server, stop_server
    base = TMP / 'server'
    beetsdir, music = base / 'beets', base / 'music'
    beetsdir.mkdir(parents=True)
    music.mkdir()
    (beetsdir / 'config.yaml').write_text(
        f'directory: {music}\nlibrary: {beetsdir / "library.db"}\nplugins: []\n')
    for name in ('radio', 'cyrillic'):
        shutil.copyfile(TMP / 'pool' / f'{name}.flac', music / f'{name}.flac')

    def beet_import():
        subprocess.run([sys.executable, '-m', 'beets', 'import', '-qACs', str(music)],
                       env={**os.environ, 'BEETSDIR': str(beetsdir)}, check=True,
                       capture_output=True)

    def uids():
        con = sqlite3.connect(beetsdir / 'library.db')
        rows = con.execute("""SELECT i.path, a.value FROM items i JOIN item_attributes a
                              ON a.entity_id = i.id AND a.key = 'sg_uid'""").fetchall()
        con.close()
        return dict(rows)

    beet_import()
    config = (beetsdir / 'config.yaml').read_bytes()

    def audio():     # the app's first start must not change a single audio file
        return {p.name: p.read_bytes() for p in music.iterdir()}

    files = audio()
    proc = start_server(beetsdir)
    try:
        for _ in range(100):
            if len(uids()) == 2:
                break
            time.sleep(.1)
    finally:
        stop_server(proc)
    assert audio() == files, 'starting the server changed an audio file'
    before = uids()
    assert len(set(before.values())) == 2, before
    assert (beetsdir / 'support' / 'segue.db').exists()
    assert (beetsdir / 'config.yaml').read_bytes() == config
    # beets carries the id over to whatever is at the path now.
    shutil.copyfile(TMP / 'pool' / 'japanese.flac', music / 'radio.flac')
    beet_import()
    assert uids() == before, 'beets no longer copies flexible attributes'


def test_messages_cover_every_code():
    source = Path(identity.__file__).read_text()
    source += Path(seguedb.__file__).read_text()
    known = {**identity.MESSAGES, **seguedb.MESSAGES}
    used = {k for k in ('identity.link.same_audio', 'identity.link.same_recording',
                        'identity.ask.same_name_and_length', 'identity.ask.same_name',
                        'identity.ask.same_length', 'identity.ask.same_title',
                        'change.undone')}
    import re
    used |= set(re.findall(r"SegueError\(\s*'([^']+)'", source))
    assert used <= set(known), used - set(known)
    with world() as w:
        a = w.new('radio')
        w.uid(a)
        w.get(a).remove()
        w.uid(w.new('extended'))
        link, = w.links()
        fields = {f for _, f, _, _ in string.Formatter().parse(known[link['code']]) if f}
        assert fields <= set(link['params']), fields


# ── Random histories ─────────────────────────────────────────────────────

class Sequence:
    """One random history. `truth` follows which recording each file really
    is; the code under test never sees it. With the drive away, neither the
    app nor the user can hear a file, and what counts is `seen`, the recording
    it was when the app last looked, or before that `shown`, the one beets
    describes. Those differ after a file was replaced behind beets' back."""

    STEPS = 12

    def __init__(self, w, seed):
        self.w, self.rng = w, random.Random(seed)
        self.cast = sorted({n for g in self.rng.sample(GROUPS, 2) for n in g})
        self.items = {}          # item id -> (recording, path)
        self.shown = {}          # item id -> recording
        self.seen = {}           # item id -> recording
        self.offline = False
        self.trash = []          # (recording, path) of files beets has let go of
        self.taught = {}         # track_uid -> recordings the user judged there
        self.told = set()        # recordings the user has judged at all
        self.n = 0
        self.log = []
        self.stats = Counter()

    def fresh(self, ext):
        self.n += 1
        return f'{self.n}.{ext}'

    def pick(self):
        return self.rng.choice(list(self.items)) if self.items else None

    def add(self, name, path, like=None):
        item = library.Item.from_path(str(path))
        self.w.lib.add(item)
        if like:                 # what beets does when re-importing a path
            item['sg_uid'] = like
            item.store()
        self.items[item.id] = name, path
        self.shown[item.id] = name
        self.seen.pop(item.id, None)

    def let_go(self, item):
        self.w.get(item).remove()
        return self.items.pop(item)

    # -- what can happen to a library --

    def op_import(self):
        name = self.rng.choice(self.cast)
        ext = self.rng.choice(list(CODECS))
        self.add(name, self.w.put(name, ext, self.fresh(ext)))

    def op_duplicate(self):
        if item := self.pick():
            name, path = self.items[item]
            copy = self.w.music / self.fresh(path.name.split('.', 1)[1])
            shutil.copyfile(path, copy)
            self.add(name, copy)

    def op_move(self):
        if item := self.pick():
            name, path = self.items[item]
            to = path.rename(self.w.music / self.fresh(path.name.split('.', 1)[1]))
            obj = self.w.get(item)
            obj.path = os.fsencode(to)
            obj.store()
            self.items[item] = name, to

    def op_retag(self):
        """In beets, in the file, or both; possibly to another song's name,
        unless that makes two recordings impossible to tell apart (see
        test_known_limit_same_name_and_length)."""
        if item := self.pick():
            name, path = self.items[item]
            seconds = RECORDINGS[name][2]
            names = [r[:2] for n, r in RECORDINGS.items() if n in self.cast
                     and (n == name or abs(r[2] - seconds) > .3)] + [('New Name', name)]
            artist, title = self.rng.choice(names)
            if self.rng.random() < .3:
                title = unicodedata.normalize('NFD', title)
            where = self.rng.choice(('beets', 'file', 'both'))
            if where != 'beets':
                tag(path, artist, title)
            if where != 'file':
                obj = self.w.get(item)
                obj.artist, obj.title = artist, title
                obj.store()

    def convert(self, name, path):
        old = MediaFile(str(path))
        ext = self.rng.choice(list(CODECS))
        to = self.w.put(name, ext, self.fresh(ext))
        tag(to, old.artist, old.title)
        return to

    def op_convert(self):
        if item := self.pick():
            name, path = self.items[item]
            to = self.convert(name, path)
            obj = self.w.get(item)
            obj.path = os.fsencode(to)
            obj.read()
            obj.store()
            self.items[item] = name, to
            self.shown[item] = name
            if self.rng.random() < .5:
                self.trash.append((name, path))

    def op_convert_copy(self):
        if item := self.pick():
            name, path = self.items[item]
            self.add(name, self.convert(name, path))

    def op_replace(self):
        """Another song is written over the file; beets may or may not see."""
        if item := self.pick():
            path = self.items[item][1]
            ext = path.name.split('.', 1)[1]
            name = self.rng.choice(self.cast)
            self.w.put(name, ext, path.name)
            self.items[item] = name, path
            if self.rng.random() < .5:
                obj = self.w.get(item)
                obj.read()
                obj.store()
                self.shown[item] = name

    def op_remove(self):
        if item := self.pick():
            self.trash.append(self.let_go(item))

    def op_reimport(self):
        if self.trash:
            name, path = self.trash.pop(self.rng.randrange(len(self.trash)))
            self.add(name, path)

    def op_import_same_path(self):
        if item := self.pick():
            uid = self.w.get(item).get('sg_uid')
            name, path = self.let_go(item)
            if self.rng.random() < .5:
                name = self.rng.choice(self.cast)
                self.w.put(name, path.name.split('.', 1)[1], path.name)
            self.add(name, path, like=uid)

    def op_rebuild_library(self):
        """library.db is lost and everything is imported again."""
        files = [self.let_go(i) for i in list(self.items)]
        self.rng.shuffle(files)
        for name, path in files:
            self.add(name, path)

    # -- what the app and the user do --

    def op_teach(self):
        if item := self.pick():
            self.teach(item)

    def op_offline(self):
        away = self.w.music.rename(self.w.dir / 'away')
        self.offline = True
        self.w.run()
        self.check()
        if item := self.pick():
            self.teach(item)
        away.rename(self.w.music)
        self.offline = False

    def op_crash(self):
        """segue.db is written, beets isn't."""
        stamp = identity._stamp
        identity._stamp = lambda *a: self.rng.random() < .5 and stamp(*a)
        try:
            self.w.run()
        finally:
            identity._stamp = stamp
        self.seen = {i: name for i, (name, _) in self.items.items()}

    def recording(self, item):
        if self.offline:
            return self.seen.get(item, self.shown[item])
        self.seen[item] = self.items[item][0]
        return self.seen[item]

    def teach(self, item):
        name = self.recording(item)
        if self.offline and name != self.shown[item]:
            return               # beets shows the wrong name: no fair judgement
        uid = self.w.uid(item)
        if uid:
            self.taught.setdefault(uid, set()).add(name)
            self.told.add(name)

    # -- the promise --

    def check(self, final=False):
        with seguedb.session() as con:
            for item in self.items:
                name = self.recording(item)
                uid = self.w.uid(item)
                if uid is None:
                    self.stats['waiting'] += final
                    continue
                known = {r for m in identity.members(con, uid)
                         for r in self.taught.get(m, ())}
                assert known <= {name}, f'item {item} is {name}, but its track says {known}'
                if not final:
                    continue
                self.stats['items'] += 1
                if name in self.told and not known:
                    self.stats['missed'] += 1
                    asked = {u for l in identity.links(con, 'open')
                             for u in (l['track_uid'], l['other_uid'])}
                    self.stats['missed_but_asked'] += bool(
                        asked & set(identity.members(con, uid)))
                elif name in self.told:
                    self.stats['kept'] += 1

    def run(self):
        ops = [n for n in dir(self) if n.startswith('op_')]
        weights = [{'op_import': 4, 'op_teach': 4, 'op_offline': .5, 'op_crash': .5,
                    'op_rebuild_library': .5}.get(o, 1.5) for o in ops]
        for _ in range(self.STEPS):
            op, = self.rng.choices(ops, weights)
            self.log.append(op)
            getattr(self, op)()
            self.stats[op] += 1
            if self.rng.random() < .6:           # several things can happen
                self.log.append('reconcile')     # between two runs
                self.w.run()
                self.check()
        self.w.run()
        self.check(final=True)
        before = [(i, self.w.uid(i)) for i in self.items]
        assert self.w.run()['linked'] == 0, 'a second run changed something'
        assert before == [(i, self.w.uid(i)) for i in self.items]
        return self.stats


def _fast_disk():
    """These databases are thrown away; don't wait for the disk."""
    connect = seguedb.connect

    def fast():
        con = connect()
        con.execute('PRAGMA synchronous = OFF')
        return con
    seguedb.connect = fast


def run_sequences(seeds):
    _fast_disk()
    total = Counter()
    for seed in seeds:
        with world() as w:
            sequence = Sequence(w, seed)
            try:
                total += sequence.run()
            except Exception as e:
                raise AssertionError(
                    f'seed {seed}: {type(e).__name__}: {e}\n  {sequence.log}') from e
    return total


def test_random_histories(count=1000, first=0):
    workers = min(os.cpu_count() or 1, 4, count)
    seeds = [range(first + i, first + count, workers) for i in range(workers)]
    total = Counter()
    with ProcessPoolExecutor(workers) as pool:
        for stats in pool.map(run_sequences, seeds):
            total += stats
    print(f'  {count} histories, {sum(v for k, v in total.items() if k[:3] == "op_")}'
          f' events: 0 wrong links')
    print(f'  at the end: {total["items"]} files; of those with a recording the user '
          f'had judged, {total["kept"]} kept the answer and {total["missed"]} did not '
          f'({total["missed_but_asked"]} of them have an open question); '
          f'{total["waiting"]} waiting')


def main():
    if not shutil.which('ffmpeg'):
        raise SystemExit('ffmpeg needed to generate test audio')
    args = [int(a) for a in sys.argv[1:]]
    try:
        make_pool()
        for name, test in list(globals().items()):
            if name.startswith('test_') and (not args or name == 'test_random_histories'):
                test(*args) if name == 'test_random_histories' else test()
                print(f'ok {name}', flush=True)
    finally:
        shutil.rmtree(TMP, ignore_errors=True)


if __name__ == '__main__':
    main()
