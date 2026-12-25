#!/usr/bin/env python3
"""Atlas (#204): the choice of eight, the route, the Traktor reader and the
server, on a handful of hand-written tracks. Standard library only. Touches no
real library: everything lives in a temp folder."""
import hashlib
import http.client
import json
import random
import shutil
import tempfile
import threading
import time
from pathlib import Path

import atlas_choices as choices
import atlas_route as route
import atlas_try
import mixscore

failures = []


def check(name, ok):
    print(('ok   ' if ok else 'FAIL ') + name)
    if not ok:
        failures.append(name)


def track(ident, key='8A', bpm=124, energy=None, plays=1, artist=None, seconds=360):
    return {'id': ident, 'title': f'Track {ident}', 'artist': ident if artist is None else artist,
            'key': key, 'bpm': bpm, 'energy': energy, 'traktor_plays': plays, 'seconds': seconds}


# ── mixscore's additions ─────────────────────────────────────────────────────
a = track('a')
move = mixscore.relation(a, track('b', '7A', 62))
check('relation: one step down, half time matched',
      (move['steps'], move['mode'], move['octave']) == (-1, 0, 1) and abs(move['percent']) < 1e-9)
check('relation: unknown is None', mixscore.relation(a, track('b', None, None)) ==
      {'steps': None, 'mode': None, 'percent': None, 'octave': None})
four = track('b', '8A', 124 * 1.038)
check('locks: the tempo limit is an argument',
      mixscore.locks(a, four, ('tempo',))['stopped']
      and not mixscore.locks(a, four, ('tempo',), tempo_limit=4)['stopped'])

# ── The eight ────────────────────────────────────────────────────────────────
crate = [a, track('same1'), track('same2'), track('up', '9A'), track('down', '7A'),
         track('relative', '8B'), track('same3'), track('far', '3A'), track('fast', '8A', 135),
         track('nokey', None), track('new1', '9A', 125, plays=0), track('new2', '7A', 123, plays=0),
         track('quiet', '8A', 124, energy=0.0), track('twin', '9A', artist='up')]
a['energy'] = 0.5
out = choices.choose(a, crate, 'lift')
ids = [e['id'] for e in out['eight']]
by_id = {t['id']: t for t in crate}
check('nothing in the eight breaks a lock',
      all(choices.fits(choices.check(a, by_id[i], ('key', 'tempo'))) for i in ids))
check('nothing in the eight goes against the direction', 'quiet' not in ids)
check('unplayed tracks have their own two places',
      {e['id'] for e in out['eight'] if e['place'] == 'new'} == {'new1', 'new2'})
check('one track per artist', not {'up', 'twin'} <= set(ids))
check('at most four from one key column',
      sum(mixscore.relation(a, by_id[i])['steps'] == 0 for i in ids) <= 4)
check('a track without a key is counted, not chosen', out['key_unknown'] == 1 and 'nokey' not in ids)
check('what is in the set is not suggested again',
      'up' not in [e['id'] for e in choices.choose(a, crate, used=[by_id['up']])['eight']])
check('every other track has a dot', len(out['dots']) == len(crate) - 1)

blind = choices.choose(track('c', None), crate, 'hold')
check('a centre with no key pauses the key lock',
      blind['locks'] == ['tempo'] and blind['notes'][0]['code'] == 'atlas.paused.key'
      and blind['eight'])

tiny = [a, track('ok'), track('two', '10A'), track('three', '10A')]
small = choices.choose(a, tiny)
check('a tiny crate is not padded and says what would help',
      [e['id'] for e in small['eight']] == ['ok'] and small['fit'] == 1
      and small['more_without_key'] == 2)
check('leads_on counts what fits after a track', choices.leads_on(tiny[2], tiny) == 1)

# ── Direction and route ──────────────────────────────────────────────────────
plan = {'minutes': 60, 'curve': [0, 0.25, 0.5, 0.75, 1], 'end_bpm': 126}
x = track('x', energy=0.0)
check('a steep curve asks for a lift',
      route.direction(plan, [x, track('y', energy=0.0, seconds=900)], track('y', energy=0.0, seconds=900)) == 'lift')
check('above the curve asks for a breather', route.direction(plan, [x], track('x', energy=0.9)) == 'breathe')
check('with no set the direction rests on hold', route.direction(plan, [], x) == 'hold')

random.seed(1)
pool = [track(f'p{i}', f'{random.randint(6, 10)}A', 120 + random.random() * 8) for i in range(300)]
filled = route.fill(plan, [pool[0]], pool)
line = [pool[0], *filled['tracks']]
check('a route reaches the length', 57 <= route.set_minutes(line) <= 63 and not filled['notes'])
check('a route keeps the locks', all(j['state'] == 'fits' for j in route.joins(line)))
check('a route repeats nothing', len({t['id'] for t in line}) == len(line))
numbers = [t['key'][:-1] for t in line]
check('never more than three in a row on one Camelot number',
      not any(len(set(numbers[i:i + 4])) == 1 for i in range(len(numbers) - 3)))

stuck = route.fill(plan, [a], tiny)
check('a crate too small says where it stops and what would help',
      [n['code'] for n in stuck['notes']][:2] == ['atlas.fill.short', 'atlas.fill.loosen_key'])
marked = [track(f'm{i}', f'{8 + i % 2}A', energy=0.0) for i in range(20)]
steep = route.fill(plan, [marked[0]], marked)
check('a curve no route can follow is named',
      any(n['code'] == 'atlas.fill.below_curve' for n in steep['notes']) and steep['tracks'])
check('with no start there is no route',
      route.fill(plan, [], pool)['notes'][0]['code'] == 'atlas.fill.no_start')

# ── Speed, on random numbers ─────────────────────────────────────────────────
big = [track(f'r{i}', f'{random.randint(1, 12)}{random.choice("AB")}', random.uniform(100, 140),
             energy=random.choice((None, 0, 0.25, 0.5, 0.75, 1)), plays=random.randint(0, 3))
       for i in range(5000)]
big[0].update(key='8A', bpm=124)
start = time.perf_counter()
choices.choose(big[0], big, 'lift')
took = time.perf_counter() - start
check(f'eight from 5,000 tracks in {took * 1000:.0f} ms (under 200)', took < 0.2)
for locks in (('key', 'tempo'), ()):
    start = time.perf_counter()
    route.fill(plan, [big[0]], big, locks)
    took = time.perf_counter() - start
    check(f'an hour from 5,000 tracks, locks {locks}, in {took:.1f} s (under 5)', took < 5)

# ── Reading Traktor ──────────────────────────────────────────────────────────
check('C major is 0 and is 8B', atlas_try.key_from_value('0') == '8B')
check('A minor is 21 and is 8A', atlas_try.key_from_value('21') == '8A')
check('no key stays unknown', atlas_try.key_from_value(None) is None
      and atlas_try.key_from_value('24') is None)
check('Open Key, note names and Camelot are read the same',
      {atlas_try.key_from_text(s) for s in ('1m', 'Am', '8A')} == {'8A'}
      and atlas_try.key_from_text('1d') == atlas_try.key_from_text('C') == '8B'
      and atlas_try.key_from_text('F#m') == '11A' and atlas_try.key_from_text('?') is None)

temp = Path(tempfile.mkdtemp())
try:
    (temp / 'music').mkdir()
    sound = bytes(range(256)) * 10
    (temp / 'music' / 'one.aif').write_bytes(sound)
    folder = ''.join(f'/:{p}' for p in (temp / 'music').parts[1:]) + '/:'

    def entry(name, value, seconds=360, extra=''):
        return (f'<ENTRY TITLE="{name}" ARTIST="{name}"><LOCATION DIR="{folder}" FILE="{name}.aif" '
                f'VOLUME="NoSuchDisk"/><INFO PLAYTIME="{seconds}" PLAYCOUNT="2" KEY="8A" '
                f'LAST_PLAYED="2026/3/7" {extra}/><TEMPO BPM="124.000000"/>'
                f'<MUSICAL_KEY VALUE="{value}"/></ENTRY>')

    nml = temp / 'collection.nml'
    nml.write_text('<?xml version="1.0"?><NML VERSION="19"><COLLECTION>'
                   + entry('one', 21) + entry('two', 21) + entry('loop', 21, seconds=8)
                   + '</COLLECTION></NML>')
    before = [hashlib.sha256(p.read_bytes()).digest() for p in (nml, temp / 'music' / 'one.aif')]
    tracks, short = atlas_try.read_collection(nml)
    check('the collection is read, and short samples are left out',
          [t['title'] for t in tracks] == ['one', 'two'] and short == 1
          and tracks[0]['key'] == '8A' and tracks[0]['bpm'] == 124
          and tracks[0]['last_played'] == '2026-03-07')
    atlas_try.check(nml)

    # ── The server ───────────────────────────────────────────────────────────
    data = temp / 'state' / 'atlas-try.json'
    atlas = atlas_try.Atlas(tracks, data)
    server = atlas_try.serve(atlas, 0)
    port = server.server_address[1]
    server.RequestHandlerClass = atlas_try.handler_for(atlas, port)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    def call(method, path, body=None, **headers):
        con = http.client.HTTPConnection('127.0.0.1', port, timeout=10)
        con.request(method, path, None if body is None else json.dumps(body), headers)
        r = con.getresponse()
        got = r.status, r.read(), r.headers
        con.close()
        return got

    one, two = tracks[0]['id'], tracks[1]['id']
    check('the page and the collection are served',
          call('GET', '/')[0] == 200 and b'location' not in call('GET', '/api/init')[1])
    check('a foreign Host is refused', call('GET', '/api/init', Host='evil.example')[0] == 403)
    check('a foreign Origin is refused',
          call('POST', '/api/state', {}, Origin='http://evil.example')[0] == 403)
    state = {'marks': {one: 3}, 'set': {'tracks': []}, 'tally': {}}
    check('marks are saved and used',
          call('POST', '/api/state', state)[0] == 200 and json.loads(data.read_text()) == state
          and atlas.tracks[one]['energy'] == 0.5)
    check('a bad mark is refused', call('POST', '/api/state', {**state, 'marks': {one: 9}})[0] == 400)
    ask = {'centre': one, 'set': [one], 'locks': ['key', 'tempo'], 'direction': None,
           'plan': {'minutes': 60, 'curve': [0.1, 0.5], 'end_bpm': None}}
    view = json.loads(call('POST', '/api/view', ask)[1])
    check('the view answers', [e['id'] for e in view['eight']] == [two])
    why = json.loads(call('POST', '/api/why', {**ask, 'id': two, 'direction': 'hold'})[1])
    check('why answers in sentences, without a history line',
          why['reasons'][0].endswith('.') and not any('history' in m for m in why['missing']))
    check('fill answers', call('POST', '/api/fill', ask)[0] == 200)
    status, part, headers = call('GET', f'/audio/{one}', Range='bytes=10-19')
    check('sound comes in byte ranges, AIFF included',
          status == 206 and part == sound[10:20] and headers['Content-Type'] == 'audio/aiff'
          and headers['Content-Range'] == f'bytes 10-19/{len(sound)}')
    check('a missing file and a made-up id are 404',
          call('GET', f'/audio/{two}')[0] == 404 and call('GET', '/audio/../../etc/passwd')[0] == 404)
    server.shutdown()
    server.server_close()
    check('the collection and the music are byte for byte unchanged',
          before == [hashlib.sha256(p.read_bytes()).digest() for p in (nml, temp / 'music' / 'one.aif')])
finally:
    shutil.rmtree(temp)

if failures:
    raise SystemExit(f'{len(failures)} failed')
print('All Atlas tests passed.')
