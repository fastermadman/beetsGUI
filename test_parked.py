#!/usr/bin/env python3
"""
End-to-end checks for the import that never blocks (#141): automatic mode, the
ledger in parked.py, and answering parked albums.

Same throwaway-BEETSDIR harness as test_importsession.py, plus a throwaway app
data folder. The metadata source is a stub that reads what to offer from the
album's own name, so each case gets the kind of match it needs, offline.

Run: ~/.local/pipx/venvs/beets/bin/python test_parked.py
Needs ffmpeg to make the test audio.
"""
import contextlib
import json
import os
import random
import re
import shutil
import signal
import sqlite3
import subprocess
import tempfile
import time
import types
import urllib.error
import urllib.request
import zipfile
from pathlib import Path

import parked
import test_importsession as t
from test_importsession import make_album as _make_album, make_track, post


def make_album(directory, artist, album, titles, ext='mp3'):
    """These albums are meant to be asked about, so their files do not say who
    made them; with an artist and a title they would go in as they are."""
    if album.startswith(('Unsure', 'Many', 'Nothing')):
        artist = ''
    _make_album(directory, artist, album, titles, ext)

HERE = Path(__file__).parent.resolve()

# "Sure ..." gets a perfect match, "Unsure ..." one clearly different release,
# "Many ..." two, anything else none. A file called `offline` next to the
# plugin makes every lookup come back empty; `lookups` counts them.
STUB = '''
import os
import re
import time
from beets.autotag.hooks import AlbumInfo, TrackInfo
from beets.metadata_plugins import MetadataSourcePlugin

HERE = os.path.dirname(__file__)


class LedgerstubPlugin(MetadataSourcePlugin):
    def _album(self, items, artist, album, album_id, titles=None):
        return AlbumInfo(
            album=album, album_id=album_id, artist=artist, artist_id='a',
            data_source='Ledgerstub', year=1999, tracks=[
                TrackInfo(title=title, track_id=f'{album_id}-{n}', artist=artist,
                          index=n, length=1.0)
                for n, title in enumerate(titles or [i.title for i in items], 1)])

    def album_for_id(self, album_id):
        if not album_id.startswith('real-') or os.path.exists(HERE + '/offline'):
            return None
        return self._album([], 'By Id', 'Found By Id', album_id, ['Alpha', 'Beta'])

    def track_for_id(self, track_id):
        return None

    def candidates(self, items, artist, album, va_likely):
        with open(HERE + '/lookups', 'a') as f:
            f.write(album + chr(10))
        if os.path.exists(HERE + '/offline'):
            return []
        if album.startswith('Slow'):
            time.sleep(1.5)
        if album.startswith(('Sure', 'Slow')):
            return [self._album(items, artist, album, 'sure-' + album)]
        if album.startswith('Unsure'):
            return [self._album(items, 'Right Artist', 'Right ' + album, 'right',
                                [f'Right {n}' for n, _ in enumerate(items, 1)])]
        if album.startswith('Many'):
            return [self._album(items, f'Option {o}', f'{album} {o}', o,
                                [f'{o} {n}' for n, _ in enumerate(items, 1)])
                    for o in ('One', 'Two')]
        return []

    def item_candidates(self, item, artist, title):
        return []
'''


class Env:
    """A server on throwaway folders."""

    def __init__(self, config=''):
        self.tmp = Path(tempfile.mkdtemp(prefix='beetsgui-parked-'))
        self.beetsdir = self.tmp / 'beets'
        self.support = self.beetsdir / 'support'
        self.library = self.tmp / 'library'
        self.src = self.tmp / 'incoming'
        self.plugins = self.beetsdir / 'plugins'
        self.plugins.mkdir(parents=True)
        (self.plugins / 'ledgerstub.py').write_text(STUB)
        (self.beetsdir / 'config.yaml').write_text(
            f'directory: {self.library}\nlibrary: {self.beetsdir / "library.db"}\n'
            f'pluginpath: [{self.plugins}]\nplugins: [ledgerstub]\n' + config)
        self.proc = None

    def start(self):
        self.proc = t.start_server(self.beetsdir)

    def stop(self):
        t.stop_server(self.proc)

    def kill(self):
        self.proc.send_signal(signal.SIGKILL)
        self.proc.wait(timeout=10)

    def lookups(self):
        f = self.plugins / 'lookups'
        return f.read_text().splitlines() if f.exists() else []

    def items(self):
        con = sqlite3.connect(self.beetsdir / 'library.db')
        try:
            return con.execute('SELECT title, album, format, path FROM items').fetchall()
        except sqlite3.OperationalError:
            return []
        finally:
            con.close()

    def titles(self):
        return sorted(i[0] for i in self.items())


@contextlib.contextmanager
def env(config=''):
    e = Env(config)
    e.start()
    try:
        yield e
    finally:
        if e.proc.poll() is None:
            e.stop()
        shutil.rmtree(e.tmp, ignore_errors=True)


def get(path):
    try:
        with urllib.request.urlopen(t.BASE + path, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        return {**json.load(e), 'status': e.code}


def auto(path, mode='auto', **extra):
    """Run an import that must not ask anything. Returns (summary, events)."""
    events = list(t.run(path, mode=mode, **extra))
    assert not [e for e in events if e['type'] == 'decision'], events
    summary = events[-1]['summary']
    check(summary)
    return summary, events


def check(summary):
    """The promise: every file and album found has exactly one outcome."""
    for unit in ('albums', 'files'):
        n = summary[unit]
        assert n['found'] == n['imported'] + n['parked'] + n['skipped'] + n['failed'], summary
    assert summary['balanced'], summary


def counts(summary, unit='albums'):
    n = summary[unit]
    return n['imported'], n['parked'], n['skipped'], n['failed']


def waiting(album=None):
    items = get('/parked')['items']
    if album is None:
        return items
    found = [i for i in items if i['values']['album'] == album]
    assert len(found) == 1, (album, items)
    return found[0]


def idle():
    for _ in range(300):
        if not get('/jobs/current')['id']:
            return
        time.sleep(0.05)
    raise AssertionError('the job slot never became free')


def resolve(item, **answer):
    code, body = post(f'/parked/{item["id"]}/resolve', answer)
    assert code == 200 and body['ok'], (code, body)
    idle()
    summary = get(f'/import/runs/{item["run"]}')
    check(summary['summary'])
    return next(e for e in summary['entries'] if e['id'] == item['id'])


def tag(path, field):
    out = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', f'format_tags={field}',
                          '-of', 'csv=p=0', str(path)], capture_output=True, text=True)
    return out.stdout.strip()


# ── The headline ──────────────────────────────────────────────────────────────

def test_mixed_folder():
    """2 confident, 1 ambiguous, 1 duplicate: 2 in, 2 parked, no questions,
    and both parked ones resolve."""
    with env() as e:
        make_album(e.src / 'first', 'Dup Artist', 'Sure Dup', ['Same'])
        auto(e.src / 'first')
        mixed = e.src / 'mixed'
        make_album(mixed / 'a', 'Artist A', 'Sure A', ['One', 'Two'])
        make_album(mixed / 'b', 'Artist B', 'Sure B', ['Three'])
        make_album(mixed / 'c', 'Artist C', 'Unsure C', ['Four', 'Five'])
        make_album(mixed / 'd', 'Dup Artist', 'Sure Dup', ['Same'])
        summary, events = auto(mixed)
        assert counts(summary) == (2, 2, 0, 0), summary
        assert summary['files']['found'] == 6, summary
        assert get('/jobs/current')['id'] is None
        parked_events = [ev for ev in events if ev['type'] == 'parked']
        assert {ev['code'] for ev in parked_events} == {
            'import.parked.weak_match', 'import.parked.duplicate'}, parked_events
        assert all(ev['message'] and ev['values']['album'] for ev in parked_events)
        assert get('/parked/count')['count'] == 2
        assert get('/parked')['groups'] == {'import.parked.weak_match': 1,
                                            'import.parked.duplicate': 1}

        unsure = waiting('Unsure C')
        candidate = unsure['question']['candidates'][0]     # what candidateCard() reads
        assert candidate['title'] == 'Right Unsure C' and candidate['tracks'], candidate
        assert unsure['choices'][0] == 'apply', unsure

        # Offline and by the stored candidate: no second lookup.
        before = len(e.lookups())
        done = resolve(unsure, choice='apply', candidate=0)
        assert done['state'] == 'imported' and done['values']['album'] == 'Right Unsure C', done
        assert len(e.lookups()) == before, e.lookups()
        assert {'Right 1', 'Right 2'} <= set(e.titles()), e.titles()

        done = resolve(waiting('Sure Dup'), choice='keep')
        assert done['state'] == 'imported', done
        assert e.titles().count('Same') == 2, e.titles()
        assert waiting() == []
    print('mixed folder: ok')


def test_named_files_go_in_without_a_question():
    """With no good lookup, files with an artist and a title go in as they are,
    loose ones stay apart, a promo keeps its release date and an empty file is
    named as such."""
    from mutagen.id3 import ID3, TDRL

    with env() as e:
        t.make_track(e.src / 'loose' / 'a.mp3', 'Ada', 'Lone One', 'Lone One', 1)
        t.make_track(e.src / 'loose' / 'b.mp3', 'Bo', 'Lone Two', 'Lone Two', 1)
        t.make_track(e.src / 'single' / 'c.flac', 'Cy', '', 'No Record', 1)
        t.make_track(e.src / 'g.mp3', 'Ed', 'Own Record', 'Dropped Alone', 1)
        t.make_track(e.src / 'promo' / 'd.mp3', 'Di', 'Unsure Promo', 'Own Name', 1)
        tags = ID3(e.src / 'promo' / 'd.mp3')
        tags.add(TDRL(encoding=3, text='2026-05-08'))
        tags.save()
        (e.src / 'half').mkdir()
        (e.src / 'half' / 'e.flac').touch()
        (e.src / 'loose' / 'f.flac').touch()
        summary, events = auto(e.src / 'loose', paths=[
            str(e.src / d) for d in ('loose', 'single', 'promo', 'half', 'g.mp3')])
        assert waiting() == [] and get('/parked')['failed'] == [], summary
        assert summary['files']['imported'] == 5, summary
        assert summary['reasons']['import.skipped.empty'] == 2, summary
        assert e.titles() == ['Dropped Alone', 'Lone One', 'Lone Two', 'No Record',
                              'Own Name']
        # A file on its own is filed like any other record.
        filed = [os.fsdecode(row[3]) for row in e.items() if row[0] == 'Dropped Alone']
        assert filed[0].endswith('Ed - Own Record/01 Dropped Alone.mp3'), filed
        con = sqlite3.connect(e.beetsdir / 'library.db')
        rows = con.execute("SELECT album, year, month, day FROM albums "
                           "ORDER BY album").fetchall()
        con.close()
        assert rows == [('Lone One', 0, 0, 0), ('Lone Two', 0, 0, 0),
                        ('No Record', 0, 0, 0), ('Own Record', 0, 0, 0),
                        ('Unsure Promo', 2026, 5, 8)], rows
    print('named files and empty files: ok')


def test_a_sure_match_fills_gaps_only():
    """The lookup ratifies the tags: nothing the file says is overwritten, what
    it lacks is filled, and an untagged file is named from its file name."""
    with env() as e:
        t.make_track(e.src / 'a' / '1.mp3', 'My Artist', 'Sure A', 'My Title', 1)
        t.make_track(e.src / 'b' / '02 Ada - From The Name.wav', '', '', '', 1)
        summary, _ = auto(e.src)
        assert waiting() == [] and summary['files']['imported'] == 2, summary
        con = sqlite3.connect(e.beetsdir / 'library.db')
        rows = dict((r[0], r[1:]) for r in con.execute(
            'SELECT title, artist, album, year FROM items'))
        con.close()
        # The stub's release is from 1999; the files had no year.
        assert rows['My Title'] == ('My Artist', 'Sure A', 1999), rows
        assert rows['From The Name'] == ('Ada', 'From The Name', 0), rows
    print('a sure match fills gaps only: ok')


def test_what_a_file_name_fills_in():
    from importsession import _names_from_filename

    def read(name, artist='', title='', track=0):
        item = types.SimpleNamespace(path=f'/x/{name}', artist=artist, title=title, track=track)
        _names_from_filename([item])
        return item.artist, item.title, item.track

    tail = ' _SomeOne_Mastering24bit:44100'
    assert read(f'2. Mutul - Nica (Original Mix){tail}.wav') == ('Mutul', 'Nica (Original Mix)', 2)
    assert read(f'1. Mutul - Bendicion{tail}.aif', 'Mutul', 'Bendicion') == ('Mutul', 'Bendicion', 1)
    assert read('0107 - Symphorine.flac') == ('', '', 0)
    assert read('7 Rings.mp3', 'A', '7 Rings') == ('A', '7 Rings', 0)
    assert read('03 Ada - Tagged.wav', 'Bo', 'Own', 9) == ('Bo', 'Own', 9)
    print('file names fill what tags lack: ok')


def test_resolve_twice_and_bad_answers():
    with env() as e:
        make_album(e.src / 'c', 'Artist C', 'Unsure C', ['Four'])
        auto(e.src)
        item = waiting('Unsure C')
        url = f'/parked/{item["id"]}/resolve'
        for answer, code in (({'choice': 'nonsense'}, 'import.answer.not_allowed'),
                             ({'choice': 'keep'}, 'import.answer.not_allowed'),
                             ({'choice': 'apply', 'candidate': 7}, 'import.answer.bad_candidate'),
                             ({'choice': 'apply', 'candidate': 'x'}, 'import.answer.bad_candidate'),
                             ({'choice': 'id'}, 'import.answer.id_required')):
            status, body = post(url, answer)
            assert status == 400 and body['code'] == code, (answer, status, body)
        status, body = post('/parked/nope/resolve', {'choice': 'skip'})
        assert status == 404 and body['code'] == 'import.answer.unknown', body

        answers = [post(url, {'choice': 'apply', 'candidate': 0}) for _ in range(3)]
        assert all(status == 200 for status, _ in answers), answers
        idle()
        status, body = post(url, {'choice': 'apply', 'candidate': 0})
        assert status == 200 and body['item']['state'] == 'imported' and not body['job_id'], body
        assert e.titles() == ['Right 1'], e.titles()

        # Skip is settled at once, and twice is the same as once.
        make_album(e.src / 'n', 'N', 'Nothing', ['N'])
        auto(e.src / 'n')
        item = waiting('Nothing')
        assert item['code'] == 'import.parked.no_match' and 'apply' not in item['choices'], item
        for _ in range(2):
            status, body = post(f'/parked/{item["id"]}/skip', {})
            assert status == 200 and body['item']['code'] == 'import.skipped.by_you', body
        assert e.titles() == ['Right 1'] and waiting() == []
    print('resolving twice, bad answers, skip: ok')


def test_every_kind_of_answer():
    with env() as e:
        make_album(e.src / 'asis', 'X', 'Unsure Asis', ['Keep Me'])
        make_album(e.src / 'id', 'X', 'Unsure Id', ['Alpha', 'Beta'])
        make_album(e.src / 'many', 'X', 'Many', ['M'])
        make_album(e.src / 'tracks', 'X', 'Unsure Tracks', ['T1', 'T2'])
        # A sub-folder with an album of its own must not come along.
        make_album(e.src / 'asis' / 'inner', 'X', 'Unsure Inner', ['Inner'])
        summary, _ = auto(e.src)
        assert counts(summary) == (0, 5, 0, 0), summary
        assert waiting('Many')['code'] == 'import.parked.several_matches'

        assert resolve(waiting('Unsure Asis'), choice='asis')['code'] == 'import.imported.as_is'
        assert e.titles() == ['Keep Me'], e.titles()

        item = waiting('Unsure Id')
        again = resolve(item, choice='id', id='wrong')
        assert again['state'] == 'parked' and again['code'] == 'import.parked.id_not_found', again
        assert again['attempts'] == 1 and again['values']['id'] == 'wrong', again
        assert resolve(item, choice='id', id='real-1')['values']['album'] == 'Found By Id'

        resolve(waiting('Many'), choice='apply', candidate=1)
        assert 'Two 1' in e.titles(), e.titles()

        # One by one: the album goes, its tracks ask for themselves.
        item = waiting('Unsure Tracks')
        code, body = post(f'/parked/{item["id"]}/resolve', {'choice': 'tracks'})
        assert code == 200, body
        idle()
        tracks = [i for i in waiting() if i['kind'] == 'item']
        assert {i['values']['album'] for i in tracks} == {'T1', 'T2'}, waiting()
        check(get(f'/import/runs/{item["run"]}')['summary'])
        assert resolve(tracks[0], choice='asis')['state'] == 'imported'
    print('every kind of answer: ok')


# ── One layer down: each of these lost or blocked something before ────────────

def test_settings_do_not_leak():
    """"keep" turned tag writing off for every later import in the process."""
    with env() as e:
        make_album(e.src / 'k', 'K', 'Sure Keep', ['K'])
        make_album(e.src / 'c', 'C', 'Unsure Copy', ['C'])
        auto(e.src / 'k', handling='keep', incremental=True)
        auto(e.src / 'c')
        resolve(waiting('Unsure Copy'), choice='apply', candidate=0)
        copied = next(e.library.rglob('*Right 1*'))
        assert tag(copied, 'album') == 'Right Unsure Copy', tag(copied, 'album')
    print('import settings do not leak: ok')


def test_option_overlay_covers_everything():
    """In-process: whatever an import sets, beets' own code included, is gone
    afterwards."""
    code = '''
import importsession as s
from beets import config
from beets.importer import ImportSession
def flat():
    return {k: v for k, v in config['import'].flatten().items()}, config['threaded'].get()
before, depth = flat(), len(config.sources)
for handling in s.HANDLING:
    for mode in s.MODES:
        job = s.ImportJob(['/x'], mode, handling, True, True, '/tmp/log')
        with s._import_options():
            s._apply_options(job)
            ImportSession(None, None, [], None).set_config(config['import'])
            config['threaded'] = False
            assert flat() != before
        assert flat() == before, (handling, mode)
assert len(config.sources) == depth
'''
    with tempfile.TemporaryDirectory() as d:
        subprocess.run([os.sys.executable, '-c', code], check=True, cwd=HERE,
                       env={**os.environ, 'BEETSDIR': d, 'BEETSGUI_SUPPORT_DIR': d})
    print('option overlay: ok')


def test_parked_is_not_hidden_by_incremental():
    """beets notes a skipped album as done in incremental mode."""
    with env() as e:
        make_album(e.src / 'c', 'C', 'Unsure C', ['C'])
        make_album(e.src / 'a', 'A', 'Sure A', ['A'])
        auto(e.src, incremental=True)
        asked = []
        for event in t.run(e.src, incremental=True):       # the interactive one
            if event['type'] == 'decision':
                asked.append(event['current']['album'])
                t.decide(event, choice='skip')
        assert asked == ['Unsure C'], asked

        # In auto mode it is still the same one question, and no new lookup.
        (e.src / 'c' / 'note.txt').write_text('not audio')
        make_album(e.src / 'd', 'D', 'Unsure D', ['D'])
        auto(e.src / 'd', incremental=True)
        before = len(e.lookups())
        summary, _ = auto(e.src, incremental=True)
        assert len(e.lookups()) == before, e.lookups()
        assert set(summary['reasons']) == {
            'import.skipped.already_waiting', 'import.skipped.skipped_before',
            'import.skipped.already_done'}, summary
        assert len(waiting()) == 1
    print('incremental does not hide parked albums: ok')


def test_dropping_a_folder_again_asks_once():
    with env() as e:
        make_album(e.src / 'c', 'C', 'Unsure C', ['C'])
        (e.plugins / 'offline').touch()
        auto(e.src)
        assert waiting('Unsure C')['code'] == 'import.parked.no_match'
        first = waiting('Unsure C')
        (e.plugins / 'offline').unlink()
        auto(e.src)                                        # back online: a real look
        second = waiting('Unsure C')
        assert second['id'] != first['id'] and second['code'] == 'import.parked.weak_match'
        old = get(f'/import/runs/{first["run"]}')
        assert old['entries'][0]['code'] == 'import.skipped.superseded', old
        check(old['summary'])
        summary, _ = auto(e.src, incremental=True)
        assert summary['reasons'] == {'import.skipped.already_waiting': 1}, summary
    print('same folder again asks once: ok')


def test_unreadable_files_are_reported():
    """beets drops a file it cannot read without a word."""
    with env() as e:
        make_album(e.src / 'a', 'A', 'Sure A', ['A'])
        (e.src / 'a' / '02 broken.mp3').write_bytes(b'not audio' * 100)
        (e.src / 'a' / '._01 A.mp3').write_bytes(b'macOS litter')
        (e.src / 'a' / 'cover.jpg').write_bytes(b'x')
        (e.src / 'b').mkdir()
        (e.src / 'b' / 'dead.flac').write_bytes(b'')
        summary, _ = auto(e.src)
        assert counts(summary) == (1, 0, 1, 1), summary
        assert counts(summary, 'files') == (1, 0, 1, 1), summary
        assert summary['reasons']['import.skipped.empty'] == 1, summary
        failed = get('/parked')['failed']
        assert len(failed) == 1 and all(f['choices'] == ['retry', 'skip'] for f in failed)

        # Repaired, then tried again.
        broken = next(f for f in failed if f['paths'] == [str(e.src / 'a' / '02 broken.mp3')])
        make_track(e.src / 'a' / '02 broken.mp3', 'A', 'Lone', 'Mended', 2)
        again = resolve(broken, choice='retry')
        assert again['state'] == 'imported' and again['code'] == 'import.imported.as_is', again
        assert 'Mended' in e.titles()
    print('unreadable files are reported: ok')


def test_tracks_outside_the_release_are_reported():
    with env() as e:
        make_album(e.src / 'x', 'X', 'Unsure X', ['Alpha', 'Beta', 'Bonus'])
        auto(e.src)
        item = waiting('Unsure X')
        resolve(item, choice='id', id='real-1')             # a release with 2 tracks
        run = get(f'/import/runs/{item["run"]}')['summary']
        assert counts(run, 'files') == (2, 0, 1, 0), run
        assert run['reasons'] == {'import.imported.matched': 1,
                                  'import.skipped.not_in_release': 1}, run
    print('tracks outside the release are reported: ok')


def test_remove_only_deletes_what_was_shown():
    """Two different songs can share artist and album name. "Remove" used to
    delete both, though only one was shown as the duplicate."""
    with env() as e:
        make_album(e.src / '1', 'DJ', 'Promo', ['Song One'])
        make_album(e.src / '2', 'DJ', 'Promo', ['Song Two'])
        make_album(e.src / '3', 'DJ', 'Promo', ['Song One'], ext='flac')
        auto(e.src / '1', mode='quiet')
        for n in ('1', '2'):
            for event in t.run(e.src / n):
                if event['type'] == 'decision':
                    t.decide(event, choice='asis')
        assert e.titles() == ['Song One', 'Song Two']

        # Interactive mode, where the bug was found.
        for event in t.run(e.src / '3'):
            if event['type'] == 'decision' and event['kind'] == 'duplicate':
                assert [d['track_titles'] for d in event['existing']] == [['Song One']], event
                t.decide(event, choice='remove')
            elif event['type'] == 'decision':
                t.decide(event, choice='asis')
        assert sorted(i[:3:2] for i in e.items()) == [('Song One', 'FLAC'), ('Song Two', 'MP3')]
        assert all((e.library / os.fsdecode(i[3])).exists() for i in e.items()), e.items()
    print('remove only deletes what was shown: ok')


def test_duplicate_answers():
    with env() as e:
        make_album(e.src / 'old', 'D', 'Sure D', ['Same'])
        auto(e.src / 'old')
        make_album(e.src / 'better', 'D', 'Sure D', ['Same'], ext='flac')
        auto(e.src / 'better')
        item = waiting('Sure D')
        assert item['question']['recommendation'] == 'remove', item

        # A second copy arrives before the answer does. "Remove" was not
        # about that one, so it must not be deleted.
        make_album(e.src / 'other', 'D', 'Sure D', ['Same'])
        for event in t.run(e.src / 'other'):
            if event['type'] == 'decision':
                t.decide(event, **({'choice': 'keep'} if event['kind'] == 'duplicate'
                                   else {'choice': 'apply', 'candidate': 0}))
        again = resolve(item, choice='remove')
        assert again['state'] == 'parked' and len(again['question']['existing']) == 2, again
        assert len(e.items()) == 2, e.items()

        assert resolve(again, choice='remove')['state'] == 'imported'
        assert [i[2] for i in e.items()] == ['FLAC'], e.items()

        # Worse than what is there: decided without asking, with a reason.
        summary, _ = auto(e.src / 'old')
        assert summary['reasons'] == {'import.skipped.lower_quality': 1}, summary

        # Merge: the new track joins the album that is there.
        make_album(e.src / 'm', 'D', 'Sure D', ['Same', 'Extra'], ext='flac')
        auto(e.src / 'm')
        run = waiting('Sure D')['run']
        code, body = post(f'/parked/{waiting("Sure D")["id"]}/resolve', {'choice': 'merge'})
        assert code == 200, body
        idle()
        check(get(f'/import/runs/{run}')['summary'])
        assert waiting() == [] and 'Extra' in e.titles(), (waiting(), e.titles())
    print('duplicate answers: ok')


def test_short_tracks_do_not_end_the_import():
    """Comparing the fingerprints of two one-second tracks divided by zero."""
    import importsession
    if importsession.acoustid is None:
        return print('short tracks: skipped, pyacoustid is not installed')

    class Existing:
        acoustid_fingerprint = 'AQAAAA'
    assert importsession._fingerprint_match(['AQAAAA'], [Existing()], 0.9) is None
    print('short tracks: ok')


def test_one_bad_album_does_not_stop_the_rest():
    with env() as e:
        for n in 'abcde':
            make_album(e.src / n, f'Artist {n}', f'Sure {n}', [f'Song {n}'])
        # beets needs a folder here and finds a file.
        e.library.mkdir()
        (e.library / 'Artist c - Sure c').write_text('in the way')
        summary, _ = auto(e.src)
        assert counts(summary) == (4, 0, 0, 1), summary
        assert e.titles() == [f'Song {n}' for n in 'abcde'], e.titles()
        failed = get('/parked')['failed'][0]
        assert failed['code'] == 'import.failed.incomplete' and failed['values']['error'], failed
        # The library points at the file where it really is.
        path = next(i[3] for i in e.items() if i[0] == 'Song c')
        assert os.path.exists(os.path.join(os.fsencode(e.library), path)), path
    print('one bad album does not stop the rest: ok')


def test_error_while_cleaning_up():
    """The album is in, then something breaks. The others still get in."""
    with env() as e:
        with open(e.plugins / 'ledgerstub.py', 'a') as f:
            f.write('''
    def __init__(self):
        super().__init__()
        self.register_listener('album_imported', self.broken)

    def broken(self, lib, album):
        raise RuntimeError('plugin trouble')
''')
        e.stop()
        e.start()
        for n in 'abc':
            make_album(e.src / n, f'Artist {n}', f'Sure {n}', [f'Song {n}'])
        summary, _ = auto(e.src)
        assert counts(summary) == (3, 0, 0, 0), summary
        assert e.titles() == ['Song a', 'Song b', 'Song c'], e.titles()
    print('error while cleaning up: ok')


def test_albums_that_are_not_one_folder():
    """Two discs in two folders are one album; with group_albums, one folder
    is two albums. Either way the answer covers exactly those files."""
    with env() as e:
        for disc in '12':
            make_album(e.src / 'Set' / f'CD{disc}', 'X', 'Unsure Set', [f'D{disc}'])
        make_album(e.src / 'Other', 'O', 'Unsure Other', ['O'])
        summary, _ = auto(e.src)
        assert counts(summary) == (0, 2, 0, 0), summary
        assert resolve(waiting('Unsure Set'), choice='asis')['files'] == 2
        assert e.titles() == ['D1', 'D2'], e.titles()
    with env('import:\n    group_albums: yes\n') as e:
        make_track(e.src / 'pile' / '1.mp3', 'A', 'Sure A', 'A1', 1)
        make_track(e.src / 'pile' / '2.mp3', '', 'Unsure B', 'B1', 1)
        make_track(e.src / 'pile' / '3.mp3', '', 'Unsure C', 'C1', 1)
        summary, _ = auto(e.src)
        assert counts(summary) == (1, 2, 0, 0) and summary['files']['found'] == 3, summary
        assert resolve(waiting('Unsure B'), choice='asis')['state'] == 'imported'
        assert e.titles() == ['A1', 'B1'], e.titles()
    print('albums that are not one folder: ok')


def test_archive():
    """Files from a zip sit in a temporary folder that beets deletes."""
    with env() as e:
        make_album(e.src / 'Zipped', 'Z', 'Unsure Z', ['Zed'])
        archive = e.tmp / 'promo.zip'
        with zipfile.ZipFile(archive, 'w') as z:
            for f in (e.src / 'Zipped').iterdir():
                z.write(f, f'Zipped/{f.name}')
        summary, _ = auto(archive, handling='move')
        assert counts(summary) == (0, 1, 0, 0), summary
        assert archive.exists(), 'the archive must stay while an album in it waits'
        item = waiting('Unsure Z')
        assert item['paths'] == [str(archive / 'Zipped')], item
        assert resolve(item, choice='id', id='wrong')['state'] == 'parked'
        assert resolve(item, choice='apply', candidate=0)['state'] == 'imported'
        assert e.titles() == ['Right 1'] and archive.exists()
        held = e.support / 'held'
        assert not list(held.rglob('*')), list(held.rglob('*'))
    print('archive: ok')


# ── The files move, the app closes, the slot is taken ─────────────────────────

def test_files_moved_or_changed():
    with env() as e:
        make_album(e.src / 'c', 'C', 'Unsure C', ['C1', 'C2'])
        auto(e.src)
        item = waiting('Unsure C')
        (e.src / 'c').rename(e.tmp / 'away')
        gone = resolve(item, choice='apply', candidate=0)
        assert gone['state'] == 'parked' and gone['code'] == 'import.parked.files_missing', gone
        assert str(e.src / 'c') in gone['message'], gone
        (e.tmp / 'away').rename(e.src / 'c')

        # Another file in the folder: the suggestion was not judged on this.
        make_track(e.src / 'c' / '03 C3.mp3', 'C', 'Unsure C', 'C3', 3)
        changed = resolve(item, choice='apply', candidate=0)
        assert changed['code'] == 'import.parked.files_changed', changed
        assert changed['files'] == 3 and changed['question']['item_count'] == 3, changed
        assert e.items() == []
        assert resolve(item, choice='apply', candidate=0)['state'] == 'imported'
        assert len(e.items()) == 3
    print('files moved or changed: ok')


def test_unplugged_drive_is_named():
    """Without touching /Volumes: only a path that does not exist there."""
    import importsession
    drive = '/Volumes/beetsgui no such drive'
    assert not os.path.exists(drive)
    entry = {'id': 'x', 'kind': 'album', 'vals': {}, 'paths': [drive + '/a'],
             'files': [{'path': drive + '/a/1.mp3', 'held': None, 'size': 1, 'mtime_ns': 1}]}
    code = importsession._check_files(None, entry, {'choice': 'retry'})
    assert code == 'import.parked.drive_missing', code
    assert entry['vals']['drive'] == 'beetsgui no such drive'
    print('unplugged drive is named: ok')


def test_answer_during_an_import():
    """jobs.start() refuses while a job runs; the answer must not care."""
    with env() as e:
        make_album(e.src / 'c', 'C', 'Unsure C', ['C'])
        make_album(e.src / 'd', 'D', 'Unsure D', ['D'])
        make_album(e.src / 's', 'S', 'Slow S', ['S'])
        auto(e.src / 'c')
        auto(e.src / 'd')
        stream = t.run(e.src / 's', mode='auto')
        for album in ('Unsure C', 'Unsure D'):
            code, body = post(f'/parked/{waiting(album)["id"]}/resolve',
                              {'choice': 'apply', 'candidate': 0})
            assert code == 200 and body['job_id'] is None and body['item']['answered'], body
        assert list(stream)[-1]['summary']['albums']['imported'] == 1
        for _ in range(100):
            if len(e.items()) == 3 and not waiting():
                break
            time.sleep(0.1)
        assert len(e.items()) == 3 and waiting() == [], (e.items(), waiting())

        # And the other way: an import started while an answer is carried
        # out waits its turn instead of being refused.
        make_album(e.src / 'e', '', 'Slow E', ['E'])
        make_album(e.src / 'f', 'F', 'Sure F', ['F'])
        (e.plugins / 'offline').touch()
        auto(e.src / 'e')
        (e.plugins / 'offline').unlink()
        code, body = post(f'/parked/{waiting("Slow E")["id"]}/resolve', {'choice': 'retry'})
        assert code == 200 and body['job_id'], body
        summary, _ = auto(e.src / 'f')
        assert counts(summary) == (1, 0, 0, 0), summary
        idle()
        assert {'E', 'F'} <= set(e.titles()), e.titles()
    print('answer during an import: ok')


def test_killed_and_restarted():
    with env() as e:
        for n in range(1, 7):
            kind = 'Unsure' if n % 2 else 'Slow'
            make_album(e.src / f'{n}', f'Artist {n}', f'{kind} {n}', [f'Song {n}'])
        for event in t.run(e.src, mode='auto'):
            if event.get('code') == 'import.imported.matched':
                break
        e.kill()
        e.start()
        # The server settles what the killed run left behind when it first
        # opens its store, which may be after /status answers. So ask first.
        waiting()
        run = sqlite3.connect(e.support / 'imports.db').execute(
            'SELECT id, status FROM runs').fetchall()
        assert len(run) == 1 and run[0][1] == 'interrupted', run
        summary = get(f'/import/runs/{run[0][0]}')['summary']
        check(summary)
        assert summary['albums']['imported'] >= 1 and summary['albums']['failed'] >= 1, summary
        before = waiting()
        assert before, 'parked albums survive a kill'

        # Dropping the folder again finishes the job. Nothing twice, no loss.
        summary, _ = auto(e.src)
        assert summary['albums']['found'] == 6, summary
        assert sorted(i['values']['album'] for i in waiting()) == [
            'Unsure 1', 'Unsure 3', 'Unsure 5'], waiting()
        assert e.titles() == ['Song 2', 'Song 4', 'Song 6'], e.titles()
        assert get('/parked')['failed'] == [], get('/parked')['failed']

        # An answer given just before a kill is carried out after it.
        con = sqlite3.connect(e.support / 'imports.db')
        item = waiting('Unsure 1')
        e.kill()
        with con:
            con.execute('UPDATE entries SET answer = ? WHERE id = ?',
                        (json.dumps({'choice': 'apply', 'candidate': 0}), item['id']))
        con.close()
        e.start()
        for _ in range(100):
            if len(waiting()) == 2:
                break
            time.sleep(0.1)
        assert len(waiting()) == 2 and 'Right 1' in e.titles(), (waiting(), e.titles())
    print('killed and restarted: ok')


def test_killed_while_placing_files():
    """One file is in the library folder, two are not, and the library may
    still point at the place the first one left."""
    # What runs first afterwards: the server's own start, or an import that
    # gets the job slot before the server has looked (the second script alone).
    for handling, first in (('move', 'server'), ('copy', 'server'),
                            ('move', 'import'), ('copy', 'import')):
        with env() as e:
            make_album(e.src / 'a', 'A', 'Sure A', ['One', 'Two', 'Three'])
            e.stop()
            code = '''
import os, signal, importsession, server
from beets import plugins
real, placed = plugins.send, []
def send(event, **k):
    out = real(event, **k)
    if event in ('item_moved', 'item_copied'):
        placed.append(event)
        if len(placed) == 2:
            os.kill(os.getpid(), signal.SIGKILL)
    return out
plugins.send = send
importsession.start(os.environ['SRC'], 'auto', handling=os.environ['HOW']).done.wait(60)
'''
            def script(code):
                return subprocess.run([os.sys.executable, '-c', code], cwd=HERE, env={
                    **os.environ, 'BEETSDIR': str(e.beetsdir), 'SRC': str(e.src),
                    'HOW': handling, 'BEETSGUI_SUPPORT_DIR': str(e.support)},
                    capture_output=True, text=True)
            done = script(code)
            assert done.returncode == -signal.SIGKILL, done
            assert len(list(e.library.rglob('*.mp3'))) == 2
            if first == 'import':
                done = script("""
import os, importsession, server
importsession.start(os.environ['SRC'], 'auto', handling=os.environ['HOW']).done.wait(60)
""")
                assert done.returncode == 0, done
            e.start()
            for _ in range(100):
                if not get('/parked')['failed']:
                    break
                time.sleep(0.1)
            assert get('/parked')['failed'] == [] and waiting() == []
            assert e.titles() == ['One', 'Three', 'Two'], e.titles()
            assert len(list(e.src.rglob('*.mp3'))) == (0 if handling == 'move' else 3)
            for _, _, _, path in e.items():
                assert not os.path.isabs(path), path       # inside the library folder
                assert os.path.exists(os.path.join(os.fsencode(e.library), path)), path
            assert len(list(e.library.rglob('*.mp3'))) == 3
    print('killed while placing files: ok')


def test_killed_at_random_moments():
    """Killed four times over the same folder, then left alone: every track is
    in the library or waiting, once, and the library points at real files."""
    for seed, handling in ((3, 'copy'), (12, 'move')):
        rnd = random.Random(seed)
        with env() as e:
            want = []
            for n in range(12):
                titles = [f'{n}-{i}' for i in range(rnd.randint(1, 3))]
                want += titles
                make_album(e.src / f'{n:02}', f'A{n}',
                           f'{rnd.choice(["Sure", "Sure", "Unsure"])} {n}', titles)
            for _ in range(4):
                assert post('/import/start', {'path': str(e.src), 'mode': 'auto',
                                              'handling': handling})[0] == 200
                time.sleep(rnd.uniform(0, 0.4))
                e.kill()
                e.start()
                idle()
            auto(e.src, handling=handling)
            asked = [f[3:-4] for i in waiting() for p in i['paths'] for f in os.listdir(p)]
            assert sorted(e.titles() + asked) == sorted(want), (e.titles(), asked)
            assert get('/parked')['failed'] == [], get('/parked')['failed']
            for title, _, _, path in e.items():
                assert os.path.exists(os.path.join(os.fsencode(e.library), path)), title
    print('killed at random moments: ok')


def test_finished_folder_again_is_no_question():
    with env() as e:
        for n in 'ab':
            make_album(e.src / n, n, f'Sure {n}', [f'Song {n}'])
        auto(e.src)
        summary, _ = auto(e.src)
        assert summary['reasons'] == {'import.skipped.already_done': 2}, summary
        # Gone from the library: then the same files are welcome again.
        with sqlite3.connect(e.beetsdir / 'library.db') as con:
            for table in ('items', 'albums'):
                con.execute(f"DELETE FROM {table} WHERE album = 'Sure a'")
        con.close()
        assert e.titles() == ['Song b'], e.titles()
        summary, _ = auto(e.src)
        assert counts(summary) == (1, 0, 1, 0), summary
    print('finished folder again is no question: ok')


def test_kill_between_the_two_writes():
    """Parked in the ledger, and killed before beets heard "skip": the album
    is asked about once, not lost and not twice."""
    with env() as e:
        make_album(e.src / 'c', 'C', 'Unsure C', ['C'])
        make_album(e.src / 'a', 'A', 'Sure A', ['A'])
        e.stop()
        code = '''
import os, signal, importsession, parked, server
real = parked.Store.settle
def settle(self, entry_id, code, *a, **k):
    out = real(self, entry_id, code, *a, **k)
    if code.startswith('import.parked.'):
        os.kill(os.getpid(), signal.SIGKILL)
    return out
parked.Store.settle = settle
job = importsession.start(os.environ['SRC'], 'auto')
job.done.wait(60)
'''
        done = subprocess.run([os.sys.executable, '-c', code], cwd=HERE, env={
            **os.environ, 'BEETSDIR': str(e.beetsdir), 'SRC': str(e.src),
            'BEETSGUI_SUPPORT_DIR': str(e.support)}, capture_output=True, text=True)
        assert done.returncode == -signal.SIGKILL, done
        e.start()
        assert len(waiting()) == 1, waiting()
        summary, _ = auto(e.src)
        assert len(waiting()) == 1 and e.titles() == ['A'], (waiting(), e.titles())
    print('kill between the two writes: ok')


def test_an_answer_that_kills_the_app_is_given_up():
    with tempfile.TemporaryDirectory() as d:
        store = parked.Store(d)
        run = store.begin_run({})
        entry = store.see(run, 'album', ['/m/a'], '/m', {'/m/a/1.mp3': '/m/a/1.mp3'},
                          {'album': 'A'})
        store.settle(entry, 'import.parked.no_match', {'album': 'A'})
        store.put_answer(entry, {'choice': 'asis'})
        assert [store.start_attempt(entry) for _ in range(4)] == [True, True, True, False]
        store.put_answer(entry, {'choice': 'asis'})         # a new answer: a new chance
        assert store.start_attempt(entry)
        store.close()
    print('an answer that kills the app is given up: ok')


def test_stopping_accounts_for_the_rest():
    with env() as e:
        for n in range(4):
            make_album(e.src / f'{n}', f'S{n}', f'Slow {n}', [f'S{n}'])
        stream = t.run(e.src, mode='auto')
        for event in stream:
            if event.get('code') == 'import.imported.matched':
                assert post(f'/jobs/{t.job[0]}/abort', {})[1]['finished']
                break
        summary = list(stream)[-1]['summary']
        check(summary)
        assert summary['status'] == 'stopped' and summary['reasons'].get(
            'import.skipped.stopped'), summary
    print('stopping accounts for the rest: ok')


def test_other_modes_keep_the_ledger_too():
    with env() as e:
        make_album(e.src / 'a', 'A', 'Sure A', ['A'])
        make_album(e.src / 'b', 'B', 'Nothing B', ['B1', 'B2'])
        summary, _ = auto(e.src, mode='quiet')
        assert counts(summary) == (1, 0, 1, 0), summary
        for event in t.run(e.src / 'b'):
            if event['type'] == 'decision':
                t.decide(event, choice='tracks' if event['kind'] == 'album' else 'asis')
        check(event['summary'])
        assert counts(event['summary']) == (2, 0, 0, 0), event
        make_album(e.src / 'f', 'F', 'Fast', ['F'])
        summary, _ = auto(e.src / 'f', mode='fast')
        assert summary['reasons'] == {'import.imported.as_is': 1}, summary
        make_album(e.src / 'single', 'S', 'Sure S', ['S1', 'S2'])
        summary, _ = auto(e.src / 'single', singleton=True)
        assert counts(summary) == (2, 0, 0, 0) and summary['files']['found'] == 2, summary
    print('other modes keep the ledger too: ok')


# ── i18n ──────────────────────────────────────────────────────────────────────

def test_every_code_has_a_text():
    used = set()
    for name in ('importsession.py', 'parked.py', 'server.py'):
        used |= set(re.findall(r"['\"](import\.(?:imported|parked|skipped|failed|answer)\.\w+)",
                               (HERE / name).read_text()))
    assert used == set(parked.MESSAGES), used ^ set(parked.MESSAGES)
    for code, text in parked.MESSAGES.items():
        assert code.split('.')[1] in (*parked.STATES, 'answer'), code
        assert parked.message(code) and parked.message(code, {'album': '{x} 50%'}), text
    print('every code has a text: ok')


if __name__ == '__main__':
    if not shutil.which('ffmpeg'):
        raise SystemExit('ffmpeg needed to generate test audio — skipping')
    only = os.sys.argv[1:]
    for name, test in list(globals().items()):
        if name.startswith('test_') and callable(test) and (not only or name in only):
            test()
    print('all #141 checks passed')
