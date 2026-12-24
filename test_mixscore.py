"""The mix score (#169): hand-picked pairs, and properties that must hold for
every pair. Pure functions, so no server, no beets and no BEETSDIR.

    python test_mixscore.py
"""
import json
import math
import random
import string
import sys
import time
from pathlib import Path

import mixscore
from mixscore import DEFAULT_WEIGHTS, DIRECTIONS, FACTORS, LOCKS, explain, locks, mix_score, \
    rank_tracks, text, transpose, whole_points

sys.path.insert(0, str(Path(__file__).resolve().parent / 'scripts'))
import mix_score_pairs  # noqa: E402

# Written out from the wheel, not calculated: this is what the arithmetic in
# mixscore.py is checked against.
MINOR = {'1A': 'Ab', '2A': 'Eb', '3A': 'Bb', '4A': 'F', '5A': 'C', '6A': 'G',
         '7A': 'D', '8A': 'A', '9A': 'E', '10A': 'B', '11A': 'F#', '12A': 'Db'}
MAJOR = {'1B': 'B', '2B': 'F#', '3B': 'Db', '4B': 'Ab', '5B': 'Eb', '6B': 'Bb',
         '7B': 'F', '8B': 'C', '9B': 'G', '10B': 'D', '11B': 'A', '12B': 'E'}
CHROMATIC = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'F#', 'G', 'Ab', 'A', 'Bb', 'B']
ALL_KEYS = [*MINOR, *MAJOR]

rng = random.Random(169)


def random_track(gaps=0.0):
    """Every field, each left out with probability `gaps`."""
    share = lambda: rng.choice([0, 1, rng.random()])  # noqa: E731
    full = {
        'bpm': rng.uniform(60, 180), 'playing_bpm': rng.uniform(60, 180),
        'key': rng.choice(ALL_KEYS), 'key_in': rng.choice(ALL_KEYS), 'key_out': rng.choice(ALL_KEYS),
        'plays': rng.randrange(30), 'played_after': rng.randrange(4),
        **{f'{n}{s}': share() for n in ('energy', 'vocal') for s in ('', '_in', '_out')},
        'tonal_in': share(), 'tonal_out': share()}
    return {k: v for k, v in full.items() if rng.random() >= gaps}


def random_question():
    return {'direction': rng.choice(DIRECTIONS), 'key_lock': rng.random() < 0.5,
            'weights': rng.choice([None, {f: rng.choice([0, rng.randrange(1, 101)]) for f in FACTORS}])}


def part(result, factor):
    return next(p for p in result['parts'] if p['factor'] == factor)


def close(a, b, tolerance=1e-9):
    return abs(a - b) <= tolerance


# ── Heard key ─────────────────────────────────────────────────────────────────

def test_transpose_matches_the_wheel():
    for wheel in (MINOR, MAJOR):
        camelot = {note: key for key, note in wheel.items()}
        for key, note in wheel.items():
            for semitones in range(-12, 13):
                want = camelot[CHROMATIC[(CHROMATIC.index(note) + semitones) % 12]]
                assert transpose(key, semitones) == want, (key, semitones, want)


def test_heard_key_by_hand():
    """Without key lock, B sounds higher or lower once it is matched to A."""
    for from_bpm, to_bpm, written, heard, cents in [
        (128, 128, '8A', '8A', 0),
        (106, 100, '8A', '3A', 1),        # sped up 6%: Am sounds as Bbm
        (100, 106, '8A', '1A', -1),       # slowed down: Am sounds as Abm
        (130, 138, '9A', '2A', -3),       # the example in the product vision
        (127, 120, '12A', '7A', -2),      # the example in the Compass mockup
        (112.25, 100, '8B', '10B', 0),    # two semitones up: C sounds as D
        (100, 112.25, '8B', '6B', 0),     # two semitones down: C sounds as Bb
        (128, 64, '8A', '8A', 0),         # half time is not an octave of pitch
        (131.84, 128, '8A', '3A', -49),   # +3%: halfway between two keys
        (130, 128, '8A', '8A', 27),
    ]:
        # A is in the key B ought to be heard in, so B must come out as "same".
        a, b = {'bpm': from_bpm, 'key': heard}, {'bpm': to_bpm, 'key': written}
        got = mixscore._heard(mixscore._Playing(a, 'hold', False), b)
        assert mixscore.key_name(got[0]) == heard and abs(got[1] - cents) <= 1, (from_bpm, to_bpm, written, got)
        locked = part(mix_score(a, b, key_lock=True), 'key')
        assert locked['values']['to'] == written


def test_key_lock_can_make_or_break_a_match():
    a = {'bpm': 128, 'key': '8A'}
    makes, breaks = {'bpm': 135.6, 'key': '3A'}, {'bpm': 132, 'key': '8A'}
    value = lambda b, on: part(mix_score(a, b, key_lock=on), 'key')['value']  # noqa: E731
    assert value(makes, True) < 0.1 and value(makes, False) > 0.95
    assert value(breaks, True) == 1 and value(breaks, False) < 0.2
    assert part(mix_score(a, breaks, key_lock=False), 'key')['code'] == 'mix.key.between_keys'


def test_two_tracks_pitched_together_stay_in_tune():
    """A already runs 3% fast. B recorded at the same tempo gets the same 3%, so
    they are in tune with each other, whatever the key is called by now."""
    a = {'bpm': 128, 'playing_bpm': 131.84, 'key': '8A'}
    result = mix_score(a, {'bpm': 128, 'key': '8A'}, key_lock=False)
    assert close(part(result, 'key')['value'], 1)
    assert 'mix.key.pitched_out' in [n['code'] for n in result['notes']]


def test_heard_key_does_not_jump():
    """A hair more tempo must never flip the key factor from good to bad."""
    a, before = {'bpm': 128, 'key': '8A'}, None
    for step in range(4000):
        now = part(mix_score(a, {'bpm': 118 + step * 0.005, 'key': '9A'}, key_lock=False), 'key')['value']
        assert before is None or abs(now - before) < 0.02, step
        before = now


# ── Properties of every pair ──────────────────────────────────────────────────

def test_parts_add_up():
    for _ in range(4000):
        a, b, q = random_track(0.2), random_track(0.2), random_question()
        r = mix_score(a, b, **q)
        json.dumps(r, allow_nan=False)
        assert 0 <= r['rank'] <= 100 and 0 <= r['coverage'] <= 1 + 1e-9
        used = {p['factor'] for p in r['parts']} | {m['factor'] for m in r['missing']}
        assert used == {f for f in FACTORS if (q['weights'] or DEFAULT_WEIGHTS)[f]}
        if not r['parts']:
            assert r['score'] is None and r['coverage'] == 0
            continue
        assert 0 <= r['score'] <= 100 + 1e-9
        assert close(sum(p['points'] for p in r['parts']), r['score'])
        assert close(sum(p['weight'] for p in r['parts']), 1)
        assert all(0 <= p['value'] <= 1 for p in r['parts'])
        shown = whole_points(r)
        assert sum(shown.values()) == round(r['score'])
        assert all(abs(shown[p['factor']] - p['points']) <= 1 for p in r['parts'])
        # rank is the score pulled towards the middle by what we do not know
        assert close(r['rank'], r['score'] * r['coverage'] + 50 * (1 - r['coverage']))
        assert len(explain(r)) == min(3, len(r['parts'])) + len(r['missing'])


def test_missing_data_is_left_out():
    fields = {'key': ('key', 'key_in'), 'tempo': ('bpm',), 'energy': ('energy', 'energy_in'),
              'vocal': ('vocal', 'vocal_in'), 'history': ('plays', 'played_after')}
    for _ in range(500):
        a = {**random_track(), 'vocal_out': rng.uniform(0.1, 1)}
        b = random_track()
        q = {'direction': rng.choice(DIRECTIONS)}
        whole = mix_score(a, b, **q)
        assert not whole['missing'] and close(whole['coverage'], 1)
        for factor, names in fields.items():
            for blank in (None, math.nan) if factor != 'key' else (None, '', 'Am?', '13A'):
                r = mix_score(a, {**b, **dict.fromkeys(names, blank)}, **q)
                assert [m['factor'] for m in r['missing']] == [factor]
                assert close(r['coverage'], 1 - DEFAULT_WEIGHTS[factor] / 100)
                # The other factors say exactly what they said before.
                for p in r['parts']:
                    assert p['value'] == part(whole, p['factor'])['value']
                rest = [p for p in whole['parts'] if p['factor'] != factor]
                assert close(r['score'], sum(p['points'] for p in rest) / sum(p['weight'] for p in rest))
    nothing = mix_score({}, {})
    assert nothing['score'] is None and nothing['rank'] == 50 and len(explain(nothing)) == 5
    # beets stores an unknown tempo as 0, and that is not a tempo.
    assert mix_score({'bpm': 128}, {'bpm': 0})['score'] is None


def test_unknown_does_not_win_the_list():
    a = {'bpm': 126, 'key': '7A', 'energy': 0.5, 'vocal': 0}
    known = {'bpm': 126, 'key': '7A', 'energy': 0.5, 'vocal': 0, 'plays': 0}
    mystery = {'bpm': 126}
    assert mix_score(a, mystery)['score'] > mix_score(a, known)['score']
    assert [i for _, i in rank_tracks(a, [mystery, known])] == [1, 0]


def test_tempo_is_monotone_where_it_should_be():
    """Key lock on, all else equal, both tempos within the same octave."""
    for _ in range(500):
        a, b, direction = random_track(), random_track(), rng.choice(DIRECTIONS)
        a['playing_bpm'] = 120
        near, far = sorted(rng.uniform(0, 0.5) for _ in range(2))
        side = rng.choice([1, -1])
        score = lambda gap: mix_score(a, {**b, 'bpm': 120 * 2 ** (side * gap)}, direction)['score']  # noqa: E731,B023
        assert score(near) >= score(far) - 1e-9
    # And the two places where it must not hold.
    value = lambda bpm, on: mix_score({'bpm': 170, 'key': '8A'}, {'bpm': bpm, 'key': '3A'}, key_lock=on)['score']  # noqa: E731
    assert value(85, True) > value(100, True), 'half time'
    assert value(180.1, False) > value(172, False), 'without key lock, a semitone away'


def test_symmetry():
    """Going from A to B is as smooth as from B to A when you want to hold the
    level. History is not symmetric, and a direction is not either."""
    for _ in range(500):
        a, b = ({**t, 'playing_bpm': None, 'plays': None, 'played_after': None,
                 **{f'{n}_{s}': t[n] for n in ('key', 'energy', 'vocal') for s in ('in', 'out')},
                 'tonal_out': t['tonal_in']} for t in (random_track(), random_track()))
        for key_lock in (True, False):
            one, other = mix_score(a, b, key_lock=key_lock), mix_score(b, a, key_lock=key_lock)
            assert close(one['score'], other['score'], 1e-6), (a, b, key_lock)
    up, down = {'key': '8A', 'energy': 0.5}, {'key': '9A', 'energy': 0.7}
    assert mix_score(up, down, 'lift')['score'] > mix_score(down, up, 'lift')['score']
    assert mix_score(down, up, 'breathe')['score'] > mix_score(up, down, 'breathe')['score']


def test_rank_tracks_is_the_same_score():
    for _ in range(50):
        a, crate, q = random_track(0.2), [random_track(0.3) for _ in range(30)], random_question()
        ranked = rank_tracks(a, crate, **q)
        assert sorted(i for _, i in ranked) == list(range(30))
        assert [r for r, _ in ranked] == sorted((r for r, _ in ranked), reverse=True)
        for value, i in ranked:
            assert close(value, mix_score(a, crate[i], **q)['rank'])


# ── Hand-picked choices ───────────────────────────────────────────────────────

def best(a, crate, direction='hold', **q):
    return rank_tracks(a, crate, direction, **q)[0][1]


def test_choices():
    a = {'bpm': 128, 'key': '8A', 'energy': 0.6, 'vocal': 0}
    b = {'bpm': 128, 'key': '8A', 'energy': 0.6, 'vocal': 0, 'plays': 0}
    # The direction decides which of the same two tracks is right.
    crate = [{**b, 'key': '9A', 'energy': 0.75}, {**b, 'key': '7A', 'energy': 0.4}, b]
    assert [best(a, crate, d) for d in ('lift', 'breathe', 'hold')] == [0, 1, 2]
    # A surprising key with the right energy beats a perfect key that goes nowhere.
    bold = {**b, 'key': transpose('8A', 1), 'energy': 0.75}
    assert best(a, [b, bold], 'lift') == 1
    assert best(a, [b, bold], 'hold') == 0
    # Two singers at once is worse than one, and one instrumental settles it.
    singer = {**a, 'vocal': 1}
    assert best(singer, [{**b, 'vocal': 1}, {**b, 'vocal': 0.5}, b]) == 2
    assert part(mix_score({'vocal': None}, b), 'vocal')['value'] == 1
    # The same clash is worse over bass and chords than over a drum intro.
    tonal = {**a, 'tonal_out': 1}
    assert best(tonal, [{**b, 'key': '2A', 'tonal_in': t} for t in (1, 0.1)]) == 1
    # At the top there is no room to go up, so staying there is the lift.
    top = mix_score({'energy': 1}, {'energy': 1}, 'lift')
    assert top['score'] == 100 and top['parts'][0]['code'] == 'mix.energy.at_top'


def test_energy_is_compared_like_with_like():
    """A quiet outro into a track with only a whole-track value is not a lift."""
    a, b = {'energy': 0.8, 'energy_out': 0.3}, {'energy': 0.8}
    r = mix_score(a, b, 'hold')
    assert r['score'] == 100 and [n['code'] for n in r['notes']] == ['mix.energy.whole_track']
    r = mix_score(a, {**b, 'energy_in': 0.3}, 'hold')
    assert r['score'] == 100 and r['notes'] == []


def test_history_never_counts_against():
    value = lambda **b: part(mix_score({}, b), 'history')['value']  # noqa: E731
    assert value(plays=0) == mixscore.NEUTRAL
    assert value(plays=0) < value(plays=1) < value(plays=50) < value(played_after=1) < value(played_after=9)


def test_weights():
    a, b = random_track(), random_track()
    assert close(mix_score(a, b)['score'],
                 mix_score(a, b, weights={f: 7 * w for f, w in DEFAULT_WEIGHTS.items()})['score'])
    only_key = mix_score(a, b, weights={f: 0 for f in FACTORS if f != 'key'})
    assert [p['factor'] for p in only_key['parts']] == ['key'] and close(only_key['coverage'], 1)
    assert mix_score(a, b, weights=dict.fromkeys(FACTORS, 0))['score'] is None


def test_mistakes_are_loud():
    for wrong in (lambda: mix_score({}, {}, 'sideways'),
                  lambda: mix_score({}, {}, weights={'colour': 1}),
                  lambda: mix_score({}, {}, weights={'key': -1}),
                  lambda: mix_score({'energy': 7}, {'energy': 8}),      # 1-10 passed as it is
                  lambda: mix_score({}, {'plays': -1}),
                  lambda: locks({}, {}, ['door'])):
        try:
            wrong()
        except ValueError:
            continue
        raise AssertionError('expected a ValueError')


def test_weights_can_be_learned_from_choices():
    """#158 in miniature. A made-up DJ picks one of eight tracks with their own
    weights and some randomness. Fitting a conditional logit model to the picks
    must find those weights, using only what mix_score() returns today."""
    truth = {'key': 0.10, 'tempo': 0.35, 'energy': 0.30, 'vocal': 0.05, 'history': 0.20}
    sharpness, nights = 12, []
    for _ in range(1500):
        a, crate = random_track(), []
        a['playing_bpm'] = 124
        for _ in range(8):
            b = {**random_track(0.1), 'bpm': rng.uniform(114, 134)}
            r = mix_score(a, b)
            values = {**dict.fromkeys(FACTORS, mixscore.NEUTRAL), **{p['factor']: p['value'] for p in r['parts']}}
            crate.append([values[f] for f in FACTORS])
            assert close(r['rank'], sum(DEFAULT_WEIGHTS[f] * values[f] for f in FACTORS))
        odds = [math.exp(sharpness * sum(truth[f] * x for f, x in zip(FACTORS, row))) for row in crate]
        nights.append((crate, rng.choices(range(8), odds)[0]))
    fitted = [0.0] * len(FACTORS)
    for _ in range(150):
        slope = [0.0] * len(FACTORS)
        for crate, pick in nights:
            odds = [math.exp(sum(w * x for w, x in zip(fitted, row))) for row in crate]
            total = sum(odds)
            for i in range(len(FACTORS)):
                slope[i] += crate[pick][i] - sum(o * row[i] for o, row in zip(odds, crate)) / total
        fitted = [w + 8 * s / len(nights) for w, s in zip(fitted, slope)]
    shares = {f: w / sum(fitted) for f, w in zip(FACTORS, fitted)}
    assert all(abs(shares[f] - truth[f]) < 0.05 for f in FACTORS), shares


# ── Locks ─────────────────────────────────────────────────────────────────────

def test_locks():
    a = {'bpm': 128, 'key': '8A', 'vocal': 1}
    b = {'bpm': 128, 'key': '8A', 'vocal': 0, 'plays': 3}
    names = lambda r, which='stopped': [x['lock'] for x in r[which]]  # noqa: E731
    assert locks(a, b) == {'stopped': [], 'unverified': []}
    fits = [k for k in ALL_KEYS if not names(locks(a, {**b, 'key': k}))]
    assert sorted(fits) == ['7A', '8A', '8B', '9A']
    assert [bpm for bpm in (124.1, 124.2, 131.8, 131.9, 64, 256, 61)
            if not names(locks(a, {**b, 'bpm': bpm}))] == [124.2, 131.8, 64, 256]
    assert names(locks(a, {**b, 'vocal': 0.5})) == ['vocal']
    assert names(locks(a, {**b, 'plays': 0})) == ['played']
    assert names(locks(a, {**b, 'plays': 0}, ['key'])) == []
    # Nothing known: nothing is stopped, and nothing is claimed to be fine.
    assert locks(a, {})['stopped'] == [] and names(locks(a, {}), 'unverified') == list(LOCKS)
    # Without key lock the tempo decides whether the key is compatible.
    assert names(locks(a, {**b, 'bpm': 135.6, 'key': '3A'}, ['key'], key_lock=False)) == []
    assert locks(a, {**b, 'bpm': 132}, ['key'], key_lock=False)['stopped'][0]['code'] == 'mix.lock.key_off_pitch'
    # A lock says stop; the score still says how good it would have been.
    assert mix_score(a, {**b, 'plays': 0})['score'] > 90


# ── Texts ─────────────────────────────────────────────────────────────────────

def test_every_code_has_a_sentence():
    seen = set()
    for _ in range(6000):
        a, b, q = random_track(0.2), random_track(0.2), random_question()
        if rng.random() < 0.3:
            b['bpm'] = a.get('playing_bpm') or a.get('bpm')
        r, held = mix_score(a, b, **q), locks(a, b, key_lock=q['key_lock'])
        for reason in r['parts'] + r['missing'] + r['notes'] + held['stopped'] + held['unverified']:
            sentence = text(reason)
            assert sentence[0].isupper() or sentence[0].isdigit() or '{' in sentence, sentence
            assert sentence.endswith('.') and '{' not in sentence and 'None' not in sentence, sentence
            seen.add(reason['code'])
    assert seen == set(mixscore.MESSAGES), set(mixscore.MESSAGES) ^ seen
    for message in mixscore.MESSAGES.values():
        for form in message.values() if isinstance(message, dict) else [message]:
            assert list(string.Formatter().parse(form))


def test_sentences():
    def says(code, **values):
        return text({'code': code, 'values': values})
    assert says('mix.key.adjacent', **{'from': '8A', 'to': '9A'}) == '8A and 9A are neighbouring keys.'
    assert says('mix.tempo.close', from_bpm=128, to_bpm=130.68, percent=2.09) == \
        'The tempo is close: 128 to 130.7 BPM (+2.1%).'
    assert says('mix.tempo.half', from_bpm=140, to_bpm=70, percent=-0.0001).endswith('(+0.0%).')
    assert says('mix.history.after', times=1).endswith('once.')
    assert says('mix.history.after', times=4).endswith('4 times.')


def test_strongest_reason_first():
    a = {'bpm': 128, 'key': '8A', 'energy': 0.6, 'vocal': 0}
    b = {'bpm': 128, 'key': '2A', 'energy': 0.6, 'vocal': 0, 'plays': 0}
    assert mix_score(a, b)['parts'][0]['code'] == 'mix.key.clash'
    # Being told that nothing clashes is never one of the reasons worth showing.
    assert mix_score(a, {**b, 'plays': 5})['parts'][-1]['code'] == 'mix.vocal.none'


# ── Page and speed ────────────────────────────────────────────────────────────

def test_pairs_page_is_up_to_date():
    assert mix_score_pairs.PAGE.read_text(encoding='utf-8') == mix_score_pairs.page(), \
        'run: python3 scripts/mix_score_pairs.py'
    assert sum(len(rows) for *_, rows in mix_score_pairs.judged()) >= 30


def test_ten_thousand_candidates():
    a, crate = random_track(), [random_track() for _ in range(10_000)]
    for key_lock in (True, False):
        times = []
        for _ in range(5):
            start = time.perf_counter()
            rank_tracks(a, crate, 'lift', key_lock=key_lock)
            times.append(1000 * (time.perf_counter() - start))
        print(f'10,000 candidates, key lock {"on" if key_lock else "off"}: '
              f'best {min(times):.0f} ms, worst {max(times):.0f} ms')
        assert min(times) < 100


def main():
    for name, test in list(globals().items()):
        if name.startswith('test_'):
            test()
            print(f'ok {name}', flush=True)


if __name__ == '__main__':
    main()
