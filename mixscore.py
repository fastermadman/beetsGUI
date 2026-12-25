"""How well does track B follow track A, and why (#169).

A pure function: two plain dicts in, a score with its reasons out. It opens no
file and no database and does not know beets, so the next-track ring, the set
builder and the set diagnosis (#170) can all call it, and it is cheap to test.

A track is a dict. Every field is optional; None means "we do not know".

    key         Camelot, '8A'            key_out / key_in         at the mix point
    bpm         as recorded              playing_bpm              what A runs at now
    energy      0..1                     energy_out / energy_in   at the mix point
    vocal       0..1 (see VOCAL)         vocal_out / vocal_in     at the mix point
    tonal_out / tonal_in   0..1: how much bass and chords there are at the mix point
    plays       times played in public   played_after   times B was played right after A

`_out` is read from A and `_in` from B. Pick `energy_in` where B has taken over
the floor, not in the first bars of its intro: intros and outros are all quiet,
so comparing those makes every mix look like "nothing changes".

Two numbers come back, and they answer different questions:

    score   0..100 over the factors we have data for. Show this one, with
            `coverage`, the share of the weights that is backed by data.
    rank    0..100 with a missing factor counted as neutral. Sort by this one.
            By `score`, a track with nothing but a matching tempo gets 100 and
            beats a well-known 95.

`rank` is a weighted sum of values between 0 and 1. That is the utility in a
conditional logit choice model, so the weights can be learned from which track
was actually played next (#158) without changing anything here.

The default weights and curves are UNPROVEN: chosen by reasoning, not yet
checked against real sets. docs/mix-score-pairs.md is the page for arguing
with them.
"""
import math

FACTORS = ('key', 'tempo', 'energy', 'vocal', 'history')
DIRECTIONS = ('lift', 'hold', 'breathe', 'detour')
LOCKS = ('key', 'tempo', 'vocal', 'played')

# Only the proportions matter, so sliders from 0 to 100 can be passed straight in.
DEFAULT_WEIGHTS = {'key': 30, 'tempo': 25, 'energy': 25, 'vocal': 12, 'history': 8}

# The `sg_vocal` answers as numbers.
VOCAL = {'none': 0.0, 'some': 0.5, 'full': 1.0}

NEUTRAL = 0.5            # what `rank` assumes about a factor without data
# What is ordinary for each factor. A reason is as strong as its distance from
# this, not its number of points: "the vocals do not clash" gives full points for
# nearly every pair and explains nothing.
TYPICAL = {'key': 0.75, 'tempo': 0.75, 'energy': 0.75, 'vocal': 1.0, 'history': 0.5}
TEMPO_HALF_PCT = 4.5     # a gap of this many percent gives half the tempo value
FOLD_VALUE = 0.9         # half and double time work, but never quite like a real match
IN_TUNE_CENTS = 10       # below this nobody hears that two tracks are out of tune
LOCK_TEMPO_PCT = 3.0
LOCK_CENTS = 30          # further off than this is not "a compatible key" any more
ENERGY_NOTICED = 0.05    # a smaller change in energy is not a change
KEY_JUMP_HEARD = 0.3     # share of a key clash that remains when nothing tonal overlaps


# ── Texts ─────────────────────────────────────────────────────────────────────
# Whole sentences, never joined from pieces, so a translator can reorder them.
# A dict holds plural forms by CLDR category, chosen by `times`.

MESSAGES = {
    'mix.key.same':            'Both tracks are in {to}.',
    'mix.key.relative_brighter': '{from} to {to} keeps the same notes with a brighter mood.',
    'mix.key.relative_darker': '{from} to {to} keeps the same notes with a darker mood.',
    'mix.key.adjacent':        '{from} and {to} are neighbouring keys.',
    'mix.key.boost_whole':     '{from} to {to} jumps a whole tone up, a clear lift if you mix it quickly.',
    'mix.key.boost_semitone':  '{from} to {to} jumps a semitone up, a bold lift if you mix it quickly.',
    'mix.key.same_root':       '{from} and {to} share the same home note, but the mood changes.',
    'mix.key.related':         '{from} and {to} are closely related keys.',
    'mix.key.loose':           '{from} and {to} are only loosely related.',
    'mix.key.clash':           '{from} and {to} clash.',
    'mix.key.masked':          '{from} and {to} clash, but there is little bass or melody where they overlap.',
    'mix.key.between_keys':    'Without key lock the next track ends up between two keys, {cents} cents off {to}.',
    'mix.key.missing':         'Key is left out: it is not known for both tracks.',
    'mix.key.needs_tempo':     'Key is left out: without key lock it depends on the tempo, which is not known for both tracks.',
    'mix.key.whole_track':     'Key is judged on the whole track, not on the mix point.',
    'mix.key.pitched':         'Without key lock you hear the next track in {heard}, not {written}.',
    'mix.key.pitched_out':     'At its current speed the playing track sounds in {heard}, not {written}.',

    'mix.tempo.same':          'Both tracks run at {to_bpm} BPM.',
    'mix.tempo.close':         'The tempo is close: {from_bpm} to {to_bpm} BPM ({percent}).',
    'mix.tempo.stretch':       'The tempo is a stretch: {from_bpm} to {to_bpm} BPM ({percent}).',
    'mix.tempo.far':           'The tempo is far off: {from_bpm} to {to_bpm} BPM ({percent}).',
    'mix.tempo.half':          '{to_bpm} BPM runs as half time against {from_bpm} BPM ({percent}).',
    'mix.tempo.double':        '{to_bpm} BPM runs as double time against {from_bpm} BPM ({percent}).',
    'mix.tempo.missing':       'Tempo is left out: it is not known for both tracks.',

    'mix.energy.steady':       'The energy stays about level.',
    'mix.energy.lift':         'The energy goes up, as you asked.',
    'mix.energy.at_top':       'The energy stays near the top, with little room to go higher.',
    'mix.energy.no_lift':      'The energy does not go up, and you asked for a lift.',
    'mix.energy.leap':         'The energy leaps up, more than a normal lift.',
    'mix.energy.rises':        'The energy goes up, and you asked to keep it level.',
    'mix.energy.falls':        'The energy goes down, and you asked to keep it level.',
    'mix.energy.breather':     'The energy comes down, as you asked.',
    'mix.energy.at_bottom':    'The energy stays low, with little room to go lower.',
    'mix.energy.no_breather':  'The energy does not come down, and you asked for a breather.',
    'mix.energy.plunge':       'The energy drops sharply, more than a normal breather.',
    'mix.energy.missing':      'Energy is left out: it is not known for both tracks.',
    'mix.energy.whole_track':  'Energy is judged on the whole track, not on the mix point.',

    'mix.vocal.none':          'At most one of the tracks has vocals, so they cannot clash.',
    'mix.vocal.some':          'Both tracks have vocals, so watch the overlap.',
    'mix.vocal.clash':         'Both tracks are full of vocals, and they will clash.',
    'mix.vocal.missing':       'Vocals are left out: they are not known for both tracks.',
    'mix.vocal.whole_track':   'Vocals are judged on the whole track, not on the mix point.',

    'mix.history.after':       {'one': 'You have played it right after this track once.',
                                'other': 'You have played it right after this track {times} times.'},
    'mix.history.played':      {'one': 'You have played it out once.',
                                'other': 'You have played it out {times} times.'},
    'mix.history.never':       'You have not played it out yet.',
    'mix.history.missing':     'Your play history is left out: there is none for this track.',

    'mix.lock.key':            'Stopped by the key lock: {from} and {to} are not compatible.',
    'mix.lock.key_off_pitch':  'Stopped by the key lock: without key lock on the deck it lands {cents} cents off {to}.',
    'mix.lock.tempo':          'Stopped by the tempo lock: {percent} is more than {limit} percent.',
    'mix.lock.vocal':          'Stopped by the vocal lock: both tracks have vocals.',
    'mix.lock.played':         'Stopped by the played-out lock: you have not played it out yet.',
    'mix.lock.key_unknown':    'The key lock cannot be checked: the heard key is not known.',
    'mix.lock.tempo_unknown':  'The tempo lock cannot be checked: a tempo is not known.',
    'mix.lock.vocal_unknown':  'The vocal lock cannot be checked: vocals are not known for both tracks.',
    'mix.lock.played_unknown': 'The played-out lock cannot be checked: there is no history for this track.',
}


def text(reason):
    """One reason, note or lock in English. The score never depends on this."""
    values = dict(reason['values'])
    message = MESSAGES[reason['code']]
    if isinstance(message, dict):
        message = message['one' if values['times'] == 1 else 'other']
    if 'percent' in values:
        values['percent'] = f"{round(values['percent'], 1) + 0.0:+.1f}%"
    for name in ('from_bpm', 'to_bpm', 'limit'):
        if name in values:
            values[name] = f'{round(values[name], 1):g}'
    if 'cents' in values:
        values['cents'] = f"{abs(values['cents']):.0f}"
    return message.format_map(values)


def explain(result, limit=3):
    """The strongest reasons first, at most `limit`, then what was left out."""
    return [text(p) for p in result['parts'][:limit]] + [text(m) for m in result['missing']]


# ── Keys ──────────────────────────────────────────────────────────────────────
# A key is a number: 0..11 for 1A..12A, 12..23 for 1B..12B. One step clockwise
# on the Camelot wheel is a fifth up, so one semitone up is seven steps.

def parse_key(key):
    """'8A' -> 7, '8B' -> 19, anything that is not Camelot -> None."""
    if not isinstance(key, str):
        return None
    key = key.strip().upper()
    number, letter = key[:-1], key[-1:]
    if letter not in ('A', 'B') or not (number.isascii() and number.isdigit()):
        return None
    number = int(number)
    return number - 1 + 12 * (letter == 'B') if 1 <= number <= 12 else None


def key_name(index):
    return f"{index % 12 + 1}{'AB'[index // 12]}"


def _transpose(index, semitones):
    return index // 12 * 12 + (index + 7 * semitones) % 12


def transpose(key, semitones):
    """The Camelot key you hear when `key` is shifted by whole semitones."""
    return key_name(_transpose(parse_key(key), semitones))


def _closeness():
    """24 x 24 table, 1 = same key, 0 = nothing in common.

    The average of two measures, because a mix is heard in two ways. While both
    tracks play, it matters how many notes the scales share: the rest rub
    against each other. After the mix, it matters how big the change feels, and
    that was measured with listeners by Krumhansl and Kessler (1982). Their
    correlation between two key profiles is the usual distance between keys.
    """
    major = (6.35, 2.23, 3.48, 2.33, 4.38, 4.09, 2.52, 5.19, 2.39, 3.66, 2.29, 2.88)
    minor = (6.33, 2.68, 3.52, 5.38, 2.60, 3.53, 2.54, 4.75, 3.98, 2.69, 3.34, 3.17)
    profiles, scales = [], []
    for index in range(24):
        is_major = index >= 12
        # 8B is C major and 8A is A minor; each step up the wheel is 7 semitones.
        tonic = (7 * (index % 12 - 7) + (0 if is_major else 9)) % 12
        steps = (0, 2, 4, 5, 7, 9, 11) if is_major else (0, 2, 3, 5, 7, 8, 10)
        profile = major if is_major else minor
        mean = sum(profile) / 12
        row = [profile[(pitch - tonic) % 12] - mean for pitch in range(12)]
        size = math.sqrt(sum(x * x for x in row))
        profiles.append([x / size for x in row])
        scales.append({(tonic + s) % 12 for s in steps})
    felt = [[sum(x * y for x, y in zip(p, q)) for q in profiles] for p in profiles]
    low = min(map(min, felt))
    return [[min(1.0, ((len(scales[a] & scales[b]) - 2) / 5
                       + (felt[a][b] - low) / (1 - low)) / 2)
             for b in range(24)] for a in range(24)]


def _relation(a, b):
    """(steps clockwise 0..11, mode change: 0, +1 to major, -1 to minor)"""
    return (b - a) % 12, b // 12 - a // 12


# Moves a direction asks for are worth at least this much, however far apart the
# keys are. A direction can open a door but never close one.
_OPENED = {
    'lift':    {(1, 0): 0.95, (2, 0): 0.8, (7, 0): 0.65},
    'breathe': {(11, 0): 0.95, (0, -1): 0.95},
    'hold':    {},
    'detour':  {},
}
_CLOSE = _closeness()
_KEY_VALUE = {d: [[max(_CLOSE[a][b], _OPENED[d].get(_relation(a, b), 0.0))
                   for b in range(24)] for a in range(24)] for d in DIRECTIONS}


# ── Reading a track ───────────────────────────────────────────────────────────

def _share(track, name):
    """A number from 0 to 1, or None. Anything else is a mistake by the caller:
    an energy of 7 on a scale of 10 must not quietly become the maximum."""
    value = track.get(name)
    if value is None or value != value:
        return None
    if not 0 <= value <= 1:
        raise ValueError(f'{name} must be between 0 and 1, not {value!r}')
    return value


def _bpm(track, name='bpm'):
    """beets stores an unknown tempo as 0."""
    value = track.get(name)
    return value if value and 0 < value < math.inf else None


def _count(track, name):
    value = track.get(name)
    if value is None or value != value:
        return None
    if value < 0:
        raise ValueError(f'{name} cannot be negative: {value!r}')
    return value


def _at_mix_point(track, name, side, read):
    """(value, True if it is from the mix point and not the whole track)"""
    value = read(track, f'{name}_{side}')
    return (value, True) if value is not None else (read(track, name), False)


def _key(track, name):
    return parse_key(track.get(name))


class _Playing:
    """Everything about A and the question that is the same for every B."""

    def __init__(self, a, direction, key_lock):
        if direction not in DIRECTIONS:
            raise ValueError(f'unknown direction: {direction!r}')
        self.direction = direction
        self.key_lock = key_lock
        self.key, self.key_at_mix = _at_mix_point(a, 'key', 'out', _key)
        self.bpm = _bpm(a, 'playing_bpm') or _bpm(a)
        self.energy = _share(a, 'energy')
        self.energy_out = _share(a, 'energy_out')
        self.vocal, self.vocal_at_mix = _at_mix_point(a, 'vocal', 'out', _share)
        self.tonal = _share(a, 'tonal_out')
        # Without key lock A has moved too, if it is not at its recorded speed.
        # With no recorded tempo we cannot tell, so assume it was not touched.
        recorded = _bpm(a) or self.bpm
        self.shift = 0.0 if key_lock or not self.bpm else 12 * math.log2(self.bpm / recorded)
        self.heard = None if self.key is None else _transpose(self.key, round(self.shift))
        self.opened = _KEY_VALUE[direction]


# ── The five factors ──────────────────────────────────────────────────────────
# Each returns None without data, else (value 0..1, details for the reason).

def _tempo_gap(playing, b):
    """(octave, gap): `gap` is log2 of how much faster B is, after counting it
    as half time (octave 1) or double time (octave -1) if that is nearer.
    Tempo is heard as a ratio, so +6% and back again is the same distance."""
    bpm = _bpm(b)
    if bpm is None or playing.bpm is None:
        return None
    gap = math.log2(bpm / playing.bpm)
    octave = 1 if gap < -0.5 else -1 if gap > 0.5 else 0
    return octave, gap + octave


_TEMPO_HALF = math.log2(1 + TEMPO_HALF_PCT / 100)


def _tempo_factor(playing, b):
    found = _tempo_gap(playing, b)
    if found is None:
        return None
    octave, gap = found
    value = 0.5 ** ((gap / _TEMPO_HALF) ** 2)
    return (value * FOLD_VALUE if octave else value), found


def _heard(playing, b):
    """What B sounds like once it is beat-matched to A, or None if unknown:
    (key index, cents off that key, written key index, from the mix point)"""
    key, at_mix = _at_mix_point(b, 'key', 'in', _key)
    if key is None or playing.key is None:
        return None
    if playing.key_lock:
        return key, 0.0, key, at_mix
    found = _tempo_gap(playing, b)
    if found is None:
        return None
    # Relative to A, because two tracks that are equally sharp are in tune.
    apart = -12 * found[1] - playing.shift
    nearest = round(apart)
    return (_transpose(key, round(playing.shift) + nearest),
            100 * (apart - nearest), key, at_mix)


def _key_factor(playing, b):
    heard = _heard(playing, b)
    if heard is None:
        return None
    value = playing.opened[playing.heard][heard[0]]
    off = abs(heard[1]) - IN_TUNE_CENTS
    if off > 0:
        # Reaches 0 halfway between two keys, so nothing jumps when the nearest
        # key changes.
        value *= 1 - (off / (50 - IN_TUNE_CENTS)) ** 2
    tonal = _share(b, 'tonal_in')
    overlap = 1.0
    if tonal is not None and playing.tonal is not None:
        # Clashing needs two tonal sounds at once. What is left without them is
        # the jump itself, which is still heard afterwards.
        overlap = min(tonal, playing.tonal)
        value = 1 - (1 - value) * (KEY_JUMP_HEARD + (1 - KEY_JUMP_HEARD) * overlap)
    return value, (heard, overlap)


# How far the energy should move, and how much too little or too much halves the
# value. A leap too far still does what was asked, so it is forgiven more than
# no movement at all: the direction is the one thing the DJ said out loud.
_ENERGY = {'lift': (0.15, 0.10, 0.30), 'hold': (0.0, 0.15, 0.15),
           'breathe': (0.20, 0.13, 0.30), 'detour': (0.0, 0.25, 0.25)}


def _energy_factor(playing, b):
    before, after = playing.energy_out, _share(b, 'energy_in')
    at_mix = before is not None and after is not None
    if not at_mix:
        # Both from the whole track, or neither: an outro against a whole-track
        # value looks like a lift that is not there.
        before, after = playing.energy, _share(b, 'energy')
        if before is None or after is None:
            return None
    target, short, over = _ENERGY[playing.direction]
    moved, room = (before - after, before) if playing.direction == 'breathe' \
        else (after - before, 1 - before)
    miss = moved - min(target, room)       # at the top, staying there is a lift
    value = 0.5 ** ((miss / (short if miss < 0 else over)) ** 2)
    return value, (moved, room, at_mix)


def _vocal_factor(playing, b):
    vocal, at_mix = _at_mix_point(b, 'vocal', 'in', _share)
    known = [v for v in (vocal, playing.vocal) if v is not None]
    if len(known) == 2:
        overlap = vocal * playing.vocal
    elif known == [0]:
        overlap = 0.0                      # one instrumental is enough to be sure
    else:
        return None
    return 1 - overlap, (overlap, at_mix)


def _history_factor(playing, b):
    after, plays = _count(b, 'played_after'), _count(b, 'plays')
    if after:
        return 1 - 0.25 * 0.5 ** (after / 2), ('after', after)
    if plays is None:
        return None
    # Never played is neutral, not bad: the past must not vote against new music.
    return 0.75 - 0.25 * 0.5 ** (plays / 3), ('played' if plays else 'never', plays)


_JUDGES = {'key': _key_factor, 'tempo': _tempo_factor, 'energy': _energy_factor,
           'vocal': _vocal_factor, 'history': _history_factor}


# ── Reasons ───────────────────────────────────────────────────────────────────

_KEY_MOVES = {(0, 0): 'same', (0, 1): 'relative_brighter', (0, -1): 'relative_darker',
              (1, 0): 'adjacent', (11, 0): 'adjacent',
              (3, 1): 'same_root', (9, -1): 'same_root'}


def _key_reason(playing, details):
    (heard, cents, _written, _at_mix), overlap = details
    values = {'from': key_name(playing.heard), 'to': key_name(heard)}
    move = _relation(playing.heard, heard)
    close = _CLOSE[playing.heard][heard]
    if abs(cents) > LOCK_CENTS:
        return 'mix.key.between_keys', {**values, 'cents': cents}
    if move in _KEY_MOVES:
        return f'mix.key.{_KEY_MOVES[move]}', values
    if playing.direction == 'lift' and move in ((2, 0), (7, 0)):
        return f"mix.key.boost_{'whole' if move[0] == 2 else 'semitone'}", values
    if close >= 0.35:
        return f"mix.key.{'related' if close >= 0.6 else 'loose'}", values
    return f"mix.key.{'masked' if overlap < 0.5 else 'clash'}", values


def _tempo_reason(playing, details, bpm):
    octave, gap = details
    percent = 100 * (2 ** gap - 1)
    if octave:
        code = 'half' if octave == 1 else 'double'
    elif abs(percent) < 0.05:
        code = 'same'
    else:
        code = 'close' if abs(percent) <= LOCK_TEMPO_PCT else \
               'stretch' if abs(percent) <= 6 else 'far'
    return f'mix.tempo.{code}', {'from_bpm': playing.bpm, 'to_bpm': bpm, 'percent': percent}


def _energy_reason(playing, value, details):
    moved, room, _at_mix = details
    if playing.direction in ('hold', 'detour'):
        # One step on a scale of ten still counts as level.
        code = 'steady' if abs(moved) < 0.12 else 'rises' if moved > 0 else 'falls'
        return f'mix.energy.{code}', {'change': moved}
    up = playing.direction == 'lift'
    if moved > ENERGY_NOTICED:
        code = ('lift' if up else 'breather') if value >= 0.5 else ('leap' if up else 'plunge')
    elif moved >= -ENERGY_NOTICED and room < _ENERGY[playing.direction][0]:
        code = 'at_top' if up else 'at_bottom'
    else:
        code = 'no_lift' if up else 'no_breather'
    return f'mix.energy.{code}', {'change': moved if up else -moved}


def _reason(playing, b, factor, value, details):
    if factor == 'key':
        return _key_reason(playing, details)
    if factor == 'tempo':
        return _tempo_reason(playing, details, _bpm(b))
    if factor == 'energy':
        return _energy_reason(playing, value, details)
    if factor == 'vocal':
        overlap = details[0]
        code = 'none' if overlap == 0 else 'some' if overlap < 0.75 else 'clash'
        return f'mix.vocal.{code}', {}
    kind, times = details
    return f'mix.history.{kind}', {} if kind == 'never' else {'times': times}


def _notes(playing, found):
    """What the listener should know about how it was judged."""
    notes = []
    if found.get('key'):
        heard, _cents, written, at_mix = found['key'][1][0]
        if not (at_mix and playing.key_at_mix):
            notes.append(('mix.key.whole_track', {}))
        if heard != written:
            notes.append(('mix.key.pitched',
                          {'heard': key_name(heard), 'written': key_name(written)}))
        if playing.heard != playing.key:
            notes.append(('mix.key.pitched_out', {'heard': key_name(playing.heard),
                                                  'written': key_name(playing.key)}))
    if found.get('energy') and not found['energy'][1][2]:
        notes.append(('mix.energy.whole_track', {}))
    if found.get('vocal') and not (found['vocal'][1][1] and playing.vocal_at_mix):
        notes.append(('mix.vocal.whole_track', {}))
    return [{'code': code, 'values': values} for code, values in notes]


# ── The score ─────────────────────────────────────────────────────────────────

def _weights(weights):
    """Shares that add up to 1. Factors you do not mention keep their default;
    0 switches one off."""
    merged = {**DEFAULT_WEIGHTS, **(weights or {})}
    if set(merged) != set(FACTORS):
        raise ValueError(f'unknown factor: {sorted(set(merged) - set(FACTORS))}')
    if any(not 0 <= w < math.inf for w in merged.values()):
        raise ValueError(f'weights cannot be negative: {merged}')
    total = sum(merged.values())
    return [(f, merged[f] / total) for f in FACTORS if merged[f]] if total else []


def mix_score(a, b, direction='hold', weights=None, key_lock=True):
    """How well B follows A, with every part of the answer.

    `parts` add up to `score` (their `points`) and are sorted by how far each one
    is from an ordinary mix, so the first three are the ones to show.
    `missing` lists factors without data; they are left out, never counted as 0.
    """
    playing = _Playing(a, direction, key_lock)
    shares = _weights(weights)
    found = {f: _JUDGES[f](playing, b) for f, _ in shares}
    coverage = sum(w for f, w in shares if found[f])
    parts, missing = [], []
    for factor, weight in shares:
        if not found[factor]:
            code = f'mix.{factor}.missing'
            if (factor == 'key' and playing.key is not None
                    and _at_mix_point(b, 'key', 'in', _key)[0] is not None):
                code = 'mix.key.needs_tempo'
            missing.append({'factor': factor, 'code': code, 'values': {}})
            continue
        value, details = found[factor]
        code, values = _reason(playing, b, factor, value, details)
        parts.append({'factor': factor, 'value': value, 'weight': weight / coverage,
                      'points': 100 * value * weight / coverage,
                      'code': code, 'values': values})
    parts.sort(key=lambda p: -abs(p['value'] - TYPICAL[p['factor']]) * p['weight'])
    return {'score': math.fsum(p['points'] for p in parts) if parts else None,
            'rank': _rank(shares, found),
            'coverage': coverage, 'parts': parts, 'missing': missing,
            'notes': _notes(playing, found)}


def _rank(shares, found):
    return 100 * sum(w * (found[f][0] if found[f] else NEUTRAL) for f, w in shares)


def rank_tracks(a, candidates, direction='hold', weights=None, key_lock=True):
    """[(rank, position in `candidates`)], best first. The same numbers as
    mix_score() without the reasons, for a whole crate. Ask mix_score() about
    the few that are shown."""
    playing = _Playing(a, direction, key_lock)
    shares = _weights(weights)
    judges = [(w, _JUDGES[f]) for f, w in shares]
    ranked = []
    for position, b in enumerate(candidates):
        total = 0
        for weight, judge in judges:
            found = judge(playing, b)
            total += weight * (found[0] if found else NEUTRAL)
        ranked.append((100 * total, position))
    ranked.sort(key=lambda r: (-r[0], r[1]))
    return ranked


def whole_points(result):
    """{factor: points} as whole numbers that still add up to the rounded score.

    Rounding each part on its own can miss by one or two, and then the sum on
    the screen looks wrong. This is how seats are shared out in an election:
    round down, then give the rest to the largest remainders.
    """
    parts = result['parts']
    points = {p['factor']: math.floor(p['points']) for p in parts}
    left = round(result['score'] or 0) - sum(points.values())
    by_remainder = sorted(parts, key=lambda p: math.floor(p['points']) - p['points'])
    for part in by_remainder[:left]:
        points[part['factor']] += 1
    return points


# ── Locks ─────────────────────────────────────────────────────────────────────

def relation(a, b, key_lock=True):
    """Where B sits as seen from A, for drawing it. Unknown is None.

    `steps` -5..6 around the circle of fifths, `mode` 0, +1 to major or -1 to
    minor, `percent` how much faster B is once half or double time is matched,
    and `octave` 1 for half time, -1 for double time.
    """
    playing = _Playing(a, 'hold', key_lock)
    heard, gap = _heard(playing, b), _tempo_gap(playing, b)
    steps, mode = (None, None) if heard is None else _relation(playing.heard, heard[0])
    return {'steps': None if steps is None else (steps + 5) % 12 - 5,
            'mode': mode,
            'percent': None if gap is None else 100 * (2 ** gap[1] - 1),
            'octave': None if gap is None else gap[0]}


def locks(a, b, active=LOCKS, key_lock=True, tempo_limit=LOCK_TEMPO_PCT):
    """Hard limits, kept apart from the score: a score weighs one thing against
    another, a lock does not. (`key_lock` is the button on the deck, which is
    something else than the lock 'key'.)

    `stopped` lists the locks this track breaks. `unverified` lists the ones that
    cannot be checked because data is missing. The caller decides whether to hide
    those; dropping them silently would make half-analysed music vanish.
    """
    if set(active) - set(LOCKS):
        raise ValueError(f'unknown lock: {sorted(set(active) - set(LOCKS))}')
    playing = _Playing(a, 'hold', key_lock)
    stopped, unverified = [], []

    def add(where, lock, code=None, **values):
        where.append({'lock': lock, 'code': f'mix.lock.{code or lock}', 'values': values})

    if 'key' in active:
        heard = _heard(playing, b)
        if heard is None:
            add(unverified, 'key', 'key_unknown')
        else:
            names = {'from': key_name(playing.heard), 'to': key_name(heard[0])}
            steps, mode = _relation(playing.heard, heard[0])
            if abs(heard[1]) > LOCK_CENTS:
                add(stopped, 'key', 'key_off_pitch', **names, cents=heard[1])
            elif not (steps == 0 or (mode == 0 and steps in (1, 11))):
                add(stopped, 'key', **names)
    if 'tempo' in active:
        gap = _tempo_gap(playing, b)
        if gap is None:
            add(unverified, 'tempo', 'tempo_unknown')
        else:
            percent = 100 * (2 ** gap[1] - 1)
            if abs(percent) > tempo_limit + 1e-9:
                add(stopped, 'tempo', percent=percent, limit=tempo_limit)
    if 'vocal' in active:
        found = _vocal_factor(playing, b)
        if found is None:
            add(unverified, 'vocal', 'vocal_unknown')
        elif found[1][0] >= VOCAL['some'] ** 2:
            add(stopped, 'vocal')
    if 'played' in active:
        found = _history_factor(playing, b)
        if found is None:
            add(unverified, 'played', 'played_unknown')
        elif found[1][0] == 'never':
            add(stopped, 'played')
    return {'stopped': stopped, 'unverified': unverified}
