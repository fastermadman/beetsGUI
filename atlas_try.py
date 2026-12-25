#!/usr/bin/env python3
"""Try Atlas on your own Traktor collection (#204, docs/design/atlas.md).

    python3 atlas_try.py --check path/to/collection.nml    # look, change nothing
    python3 atlas_try.py path/to/collection.nml            # open it in Safari

A throwaway program around atlas_choices.py and atlas_route.py. Standard
library only. It reads the collection and the music files and never writes to
them. The one file it writes holds your energy marks, the current set and a
small tally. It answers this Mac only.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import xml.etree.ElementTree as ET
from collections import Counter
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import atlas_choices
import atlas_route
import mixscore

PORT = 1613                      # server.py has 1612
HERE = Path(__file__).resolve().parent
DATA = Path.home() / 'Library/Application Support/Segue/atlas-try.json'
SHORTEST = 60                    # seconds; anything shorter is a sample or a loop
AUDIO = {'.mp3': 'audio/mpeg', '.m4a': 'audio/mp4', '.mp4': 'audio/mp4', '.aac': 'audio/aac',
         '.aif': 'audio/aiff', '.aiff': 'audio/aiff', '.wav': 'audio/wav',
         '.flac': 'audio/flac', '.ogg': 'audio/ogg'}

MESSAGES = {
    'check.tracks':    '{total} tracks in the collection.',
    'check.have':      '{name}: {count} of {total}',
    'check.short':     'Entries shorter than a minute, left out: {count}.',
    'check.compare':   'Compare these with the Key column in Traktor:',
    'check.row':       '  {title}\n    MUSICAL_KEY/@VALUE={value}  INFO/@KEY={written}  Atlas reads {key}',
    'check.agrees':    'INFO/@KEY agrees with the key we read on all {count} tracks that have both.',
    'check.disagrees': 'WARNING: INFO/@KEY disagrees with the key we read on {count} of {total} tracks.',
    'check.offset':    'WARNING: they would agree on {count} tracks if C major were 1, not 0. Do not trust the keys.',
    'check.no_text':   'No track has a readable INFO/@KEY, so only your comparison can tell.',
    'start.open':      'Atlas is at {url}. Press Ctrl+C to stop.',
}


def say(code, **values):
    print(MESSAGES[code].format_map(values))


# ── Facts: the Traktor file ───────────────────────────────────────────────────

def camelot(pitch, minor):
    """Pitch class 0 = C. 8B is C major, 8A is A minor."""
    number = (7 * ((pitch + 3 if minor else pitch) % 12) + 7) % 12 + 1
    return f"{number}{'A' if minor else 'B'}"


def key_from_value(value, c_major=0):
    """MUSICAL_KEY/@VALUE: 0..11 major from C, 12..23 minor from C."""
    try:
        index = int(value) - c_major
    except (TypeError, ValueError):
        return None
    return camelot(index % 12, index >= 12) if 0 <= index < 24 else None


def key_from_text(text):
    """INFO/@KEY is written in whatever notation Traktor showed: Open Key
    ('1m'), Camelot ('8A') or a note name ('Am'). Anything else is None."""
    text = (text or '').strip().replace('♯', '#').replace('♭', 'b')
    if m := re.fullmatch(r'(1[0-2]|[1-9])([mdABab])', text):
        number, letter = int(m[1]), m[2]
        if letter in 'md':
            number = (number + 6) % 12 + 1
            letter = 'A' if letter == 'm' else 'B'
        return f'{number}{letter.upper()}'
    if m := re.fullmatch(r'([A-G])([#b]?)\s*(m|min|minor|maj|major)?', text):
        pitch = {'C': 0, 'D': 2, 'E': 4, 'F': 5, 'G': 7, 'A': 9, 'B': 11}[m[1]]
        pitch += {'#': 1, 'b': -1, '': 0}[m[2]]
        return camelot(pitch % 12, m[3] in ('m', 'min', 'minor'))
    return None


def _float(text):
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    return value if 0 < value < 10_000_000 else None


def read_collection(path):
    """(tracks, entries left out). Each track also keeps the raw key fields for
    --check, and where the file is for playing it. Neither reaches the page."""
    collection = ET.parse(path).getroot().find('COLLECTION')
    if collection is None:
        raise ValueError('This is not a Traktor collection file.')
    tracks, short, seen = [], 0, set()
    for entry in collection.findall('ENTRY'):
        loc = entry.find('LOCATION')
        if loc is None or not loc.get('FILE'):
            continue
        info = entry.find('INFO')
        info = info if info is not None else ET.Element('INFO')
        tempo, key = entry.find('TEMPO'), entry.find('MUSICAL_KEY')
        seconds = _float(info.get('PLAYTIME_FLOAT')) or _float(info.get('PLAYTIME'))
        if seconds and seconds < SHORTEST:
            short += 1
            continue
        parts = (loc.get('VOLUME', ''), loc.get('DIR', ''), loc.get('FILE', ''))
        ident = hashlib.sha1('\0'.join(parts).encode()).hexdigest()[:16]
        if ident in seen:
            continue
        seen.add(ident)
        value = None if key is None else key.get('VALUE')
        played = (info.get('LAST_PLAYED') or '').split('/')
        tracks.append({
            'id': ident,
            'title': entry.get('TITLE') or Path(parts[2]).stem,
            'artist': entry.get('ARTIST') or '',
            'genre': info.get('GENRE') or '',
            'seconds': seconds,
            'bpm': None if tempo is None else _float(tempo.get('BPM')),
            'key': key_from_value(value),
            'traktor_plays': int(_float(info.get('PLAYCOUNT')) or 0),
            'last_played': '-'.join(f'{int(p):02}' for p in played)
                           if len(played) == 3 and all(p.isdigit() for p in played) else '',
            'raw_value': value,
            'raw_text': info.get('KEY'),
            'location': parts,
        })
    return tracks, short


def find_file(track):
    """Where the file is now, or None. Traktor writes folders as '/:a/:b/:'."""
    volume, directory, name = track['location']
    relative = (directory.replace('/:', '/') + name).lstrip('/')
    for candidate in (Path('/Volumes') / volume / relative, Path('/') / relative):
        if candidate.suffix.lower() in AUDIO and candidate.is_file():
            return candidate
    return None


def check(path):
    tracks, short = read_collection(path)
    total = len(tracks)
    say('check.tracks', total=total)
    if short:
        say('check.short', count=short)
    for name, field in (('Tempo', 'bpm'), ('Key', 'key'), ('Length', 'seconds'),
                        ('Genre', 'genre'), ('Play count above 0', 'traktor_plays')):
        say('check.have', name=name, count=sum(bool(t[field]) for t in tracks), total=total)
    say('check.have', name='File found', count=sum(find_file(t) is not None for t in tracks),
        total=total)

    both = [t for t in tracks if t['key'] and key_from_text(t['raw_text'])]
    # Three different keys say more than three tracks in the same one.
    readable = both or [t for t in tracks if t['key']]
    sample = list({t['key']: t for t in readable}.values())[:3]
    sample += [t for t in readable if t not in sample][:3 - len(sample)]
    print()
    say('check.compare')
    for t in sample:
        say('check.row', title=f"{t['artist']} - {t['title']}".strip(' -'),
            value=t['raw_value'], written=t['raw_text'] or '(none)', key=t['key'])
    wrong = sum(t['key'] != key_from_text(t['raw_text']) for t in both)
    print()
    if not both:
        say('check.no_text')
    elif not wrong:
        say('check.agrees', count=len(both))
    else:
        say('check.disagrees', count=wrong, total=len(both))
        other = sum(key_from_value(t['raw_value'], 1) == key_from_text(t['raw_text']) for t in both)
        if other > len(both) - wrong:
            say('check.offset', count=other)


# ── What the page asks ────────────────────────────────────────────────────────

class Atlas:
    """The collection plus your marks. Every answer comes from the two pure
    modules; this only looks tracks up by id and keeps the one file."""

    def __init__(self, tracks, data):
        self.tracks = {t['id']: t for t in tracks}
        self.data = Path(data)
        self.lock = threading.Lock()
        try:
            self.state = json.loads(self.data.read_text())
        except FileNotFoundError:
            self.state = {}
        # A damaged file is not silently replaced: json.loads raises and we stop.
        for track in tracks:
            track['energy'] = None
        self._apply(self.state.get('marks', {}))

    def _apply(self, marks):
        for ident, track in self.tracks.items():
            level = marks.get(ident)
            track['energy'] = None if level is None else (level - 1) / 4

    def save(self, body):
        marks = body.get('marks')
        if (not isinstance(marks, dict) or not isinstance(body.get('set'), dict)
                or not isinstance(body.get('tally'), dict)
                or any(v not in (1, 2, 3, 4, 5) for v in marks.values())):
            raise ValueError('bad state')
        with self.lock:
            self.state = {'marks': marks, 'set': body['set'], 'tally': body['tally']}
            self._apply(marks)
            self.data.parent.mkdir(parents=True, exist_ok=True)
            handle, temp = tempfile.mkstemp(dir=self.data.parent, suffix='.tmp')
            with os.fdopen(handle, 'w') as out:
                json.dump(self.state, out, indent=1)
            os.replace(temp, self.data)
        return {'ok': True}

    def init(self):
        fields = ('id', 'title', 'artist', 'genre', 'seconds', 'bpm', 'key',
                  'traktor_plays', 'last_played')
        return {'tracks': [{f: t[f] for f in fields} for t in self.tracks.values()],
                'state': self.state, 'curves': atlas_route.CURVES}

    def _plan(self, body):
        plan = body['plan']
        curve = [min(max(float(y), 0.0), 1.0) for y in plan['curve']]
        if len(curve) < 2:
            raise ValueError('bad curve')
        return {'minutes': min(max(float(plan['minutes']), 1), 600), 'curve': curve,
                'end_bpm': float(plan['end_bpm']) if plan.get('end_bpm') else None}

    def _locks(self, body):
        return tuple(l for l in atlas_choices.LOCKS if l in body['locks'])

    def _set(self, body):
        return [self.tracks[i] for i in body['set'] if i in self.tracks]

    def view(self, body):
        centre = self.tracks[body['centre']]
        tracks = self._set(body)
        steered = atlas_route.direction(self._plan(body), tracks, centre)
        way = body.get('direction') or steered
        out = atlas_choices.choose(centre, list(self.tracks.values()), way,
                                   self._locks(body), tracks)
        out.update(direction=way, curve_direction=steered,
                   joins=atlas_route.joins(tracks, self._locks(body)))
        for join in out['joins']:
            join['reasons'] = [mixscore.text(r) for r in join['reasons']]
        return out

    def why(self, body):
        centre, track = self.tracks[body['centre']], self.tracks[body['id']]
        locks, tracks = self._locks(body), self._set(body)
        active, _ = atlas_choices.paused(centre, locks)
        same = track['id'] == centre['id']
        out = {'reasons': [], 'missing': [], 'stopped': [], 'factors': [],
               'leads_on': atlas_choices.leads_on(track, list(self.tracks.values()), locks, tracks),
               'file': find_file(track) is not None}
        if not same:
            result = mixscore.mix_score(centre, track, body['direction'])
            out['reasons'] = [mixscore.text(p) for p in result['parts'][:3]]
            # Atlas never passes play history on, so it does not report it missing.
            out['missing'] = [mixscore.text(m) for m in result['missing']
                              if m['factor'] != 'history']
            out['factors'] = [p['factor'] for p in result['parts']]
            checked = atlas_choices.check(centre, track, active)
            out['stopped'] = [mixscore.text(r) for r in checked['stopped'] + checked['unverified']]
        return out

    def fill(self, body):
        kept = self._set(body)
        out = atlas_route.fill(self._plan(body), kept, list(self.tracks.values()),
                               self._locks(body),
                               [i for i in body.get('prefer', []) if i in self.tracks])
        return {'tracks': [t['id'] for t in out['tracks']], 'notes': out['notes']}


# ── The server ────────────────────────────────────────────────────────────────

def handler_for(atlas, port):
    hosts = (f'localhost:{port}', f'127.0.0.1:{port}')
    origins = tuple(f'http://{h}' for h in hosts)

    class Handler(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'

        def log_message(self, *args):      # a request log would list your tracks
            pass

        def _send(self, status, body=b'', kind='application/json', headers=()):
            self.send_response(status)
            self.send_header('Content-Type', kind)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            for name, value in headers:
                self.send_header(name, value)
            self.end_headers()
            if self.command != 'HEAD':
                self.wfile.write(body)

        def _json(self, value, status=200):
            self._send(status, json.dumps(value).encode())

        def _allowed(self):
            """The same two checks as server.py: Host stops DNS rebinding,
            Origin stops another site posting to this Mac."""
            origin = self.headers.get('Origin')
            if self.headers.get('Host') in hosts and (not origin or origin in origins):
                return True
            self.close_connection = True
            self._json({'ok': False}, 403)
            return False

        def do_GET(self):
            if not self._allowed():
                return
            if self.path == '/':
                self._send(200, (HERE / 'atlas_try.html').read_bytes(), 'text/html; charset=utf-8')
            elif self.path == '/api/init':
                self._json(atlas.init())
            elif self.path.startswith('/audio/'):
                self._audio(self.path[len('/audio/'):])
            else:
                self._json({'ok': False}, 404)

        do_HEAD = do_GET

        def do_POST(self):
            if not self._allowed():
                return
            actions = {'/api/view': atlas.view, '/api/why': atlas.why,
                       '/api/fill': atlas.fill, '/api/state': atlas.save}
            try:
                length = int(self.headers.get('Content-Length', 0))
                if not 0 <= length <= 5_000_000:
                    raise ValueError('too large')
                body = json.loads(self.rfile.read(length))
                if self.path not in actions:
                    return self._json({'ok': False}, 404)
                self._json(actions[self.path](body))
            except (KeyError, TypeError, ValueError, AttributeError) as error:
                self.close_connection = True
                self._json({'ok': False, 'error': str(error)}, 400)

        def _audio(self, ident):
            """By id only, so the page can never name a file. Safari asks for
            sound in byte ranges and plays nothing without them."""
            track = atlas.tracks.get(ident)
            path = track and find_file(track)
            if not path:
                return self._json({'ok': False}, 404)
            size = path.stat().st_size
            start, end, status = 0, size - 1, 200
            m = re.fullmatch(r'bytes=(\d*)-(\d*)', self.headers.get('Range', ''))
            if m and (m[1] or m[2]):
                if m[1]:
                    start, end = int(m[1]), min(int(m[2]), size - 1) if m[2] else size - 1
                else:
                    start = max(size - int(m[2]), 0)
                if start > end:
                    return self._send(416, headers=[('Content-Range', f'bytes */{size}')])
                status = 206
            self.send_response(status)
            self.send_header('Content-Type', AUDIO[path.suffix.lower()])
            self.send_header('Accept-Ranges', 'bytes')
            self.send_header('Content-Length', str(end - start + 1))
            if status == 206:
                self.send_header('Content-Range', f'bytes {start}-{end}/{size}')
            self.end_headers()
            if self.command == 'HEAD':
                return
            try:
                with open(path, 'rb') as audio:
                    audio.seek(start)
                    left = end - start + 1
                    while left and (chunk := audio.read(min(left, 256 * 1024))):
                        self.wfile.write(chunk)
                        left -= len(chunk)
            except (BrokenPipeError, ConnectionResetError):
                self.close_connection = True     # the player moved on

    return Handler


def serve(atlas, port=PORT):
    return ThreadingHTTPServer(('127.0.0.1', port), handler_for(atlas, port))


def main():
    parser = argparse.ArgumentParser(description='Try Atlas on a Traktor collection.')
    parser.add_argument('collection', type=Path, help='path to collection.nml')
    parser.add_argument('--check', action='store_true', help='print what was read and stop')
    parser.add_argument('--data', type=Path, default=DATA, help='where marks and the set are kept')
    parser.add_argument('--port', type=int, default=PORT)
    parser.add_argument('--no-open', action='store_true', help='do not open Safari')
    args = parser.parse_args()
    if args.check:
        return check(args.collection)
    tracks, _ = read_collection(args.collection)
    server = serve(Atlas(tracks, args.data), args.port)
    url = f'http://127.0.0.1:{args.port}/'
    say('start.open', url=url)
    if sys.platform == 'darwin' and not args.no_open:
        subprocess.Popen(['open', '-a', 'Safari', url])
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
