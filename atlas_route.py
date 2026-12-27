"""The set over time (#204, docs/design/atlas.md): which way the curve points,
the joins between tracks, and Fill the gaps.

Pure functions. How a transition is judged is `mixscore`'s business and what a
lock allows is `atlas_choices`'; this file only adds time.
"""
import bisect
import math

import mixscore
from atlas_choices import LOCKS, check, fits, paused, same_track

CURVES = {                       # five handles, evenly spread over the set, 0..1
    'slow_burn': [0.1, 0.15, 0.3, 0.45, 0.7],
    'level': [0.5, 0.5, 0.5, 0.5, 0.5],
    'waves': [0.25, 0.6, 0.35, 0.75, 0.4],
}
STEER = 0.125                    # half a step on the five-step scale
SAME_NUMBER = 3                  # tracks in a row with one Camelot number
UNMARKED = STEER                 # cost of not knowing, so marks are neither favoured nor punished
UNKNOWN_LENGTH = 360
BEAM, BRANCHES, LOOK_AT = 30, 8, 300


def value_at(curve, x):
    x = min(max(x, 0.0), 1.0) * (len(curve) - 1)
    i = min(int(x), len(curve) - 2)
    return curve[i] + (curve[i + 1] - curve[i]) * (x - i)


def minutes_of(track):
    """A track fills its length minus the minute it overlaps the next (#157)."""
    return max((track.get('seconds') or UNKNOWN_LENGTH) / 60 - 1, 0.5)


def set_minutes(tracks):
    return sum(map(minutes_of, tracks))


def direction(plan, tracks, centre):
    """Lift, breathe or hold, to get from where you are to the curve."""
    ids = [t['id'] for t in tracks]
    if not tracks:
        return 'hold'
    at = ids.index(centre['id']) if centre['id'] in ids else len(tracks)
    minutes = max(plan['minutes'], 1)
    start = set_minutes(tracks[:at])
    end = start + (minutes_of(centre) if at < len(tracks) else 0)
    want = value_at(plan['curve'], end / minutes)
    have = centre.get('energy')
    if have is None:
        have = value_at(plan['curve'], start / minutes)
    if want - have >= STEER:
        return 'lift'
    return 'breathe' if have - want >= STEER else 'hold'


def tempo_at(plan, start_bpm, x):
    end = plan.get('end_bpm') or start_bpm
    if not start_bpm or not end:
        return None
    return start_bpm + (end - start_bpm) * min(max(x, 0.0), 1.0)


def joins(tracks, locks=LOCKS):
    """One per pair of neighbours: fits, breaks a lock, or not known."""
    out = []
    for a, b in zip(tracks, tracks[1:]):
        active, _ = paused(a, locks)
        result = check(a, b, active)
        blind = [lock for lock in locks if lock not in active]
        state = 'breaks' if result['stopped'] else \
                'unknown' if result['unverified'] or blind else 'fits'
        out.append({'state': state, 'reasons': result['stopped'] + result['unverified']})
    return out


def _number(track):
    index = mixscore.parse_key(track.get('key'))
    return None if index is None else index % 12


def _off_line(bpm, line):
    """Percent from the tempo line, with half and double time counted as on it."""
    if not bpm or not line:
        return 0.0
    gap = math.log2(bpm / line)
    return 100 * (2 ** abs(gap - round(gap)) - 1)


class _Crate:
    """The crate sorted by tempo, so a tempo limit does not mean reading it all."""

    def __init__(self, crate):
        self.tracks = sorted((t for t in crate if t.get('bpm')), key=lambda t: t['bpm'])
        self.bpms = [t['bpm'] for t in self.tracks]
        self.seen = {}

    def near(self, bpm, percent):
        for factor in (0.5, 1, 2):
            low, high = bpm * factor / (1 + percent / 100), bpm * factor * (1 + percent / 100)
            yield from self.tracks[bisect.bisect_left(self.bpms, low - 1e-6):
                                   bisect.bisect_right(self.bpms, high + 1e-6)]

    def after(self, track, way, locks, limit):
        """[(how far from a perfect transition, track)] that the locks allow."""
        key = (track['id'], way)
        if key not in self.seen:
            active, _ = paused(track, locks)
            if track.get('bpm'):
                # Without a tempo lock the field still ends at 8 %.
                pool = list(self.near(track['bpm'], limit if 'tempo' in active else 8))
                if len(pool) > LOOK_AT and 'key' not in active:
                    pool = pool[::math.ceil(len(pool) / LOOK_AT)]
            else:
                pool = self.tracks[::max(1, math.ceil(len(self.tracks) / LOOK_AT))]
            pool = [t for t in pool if t['id'] != track['id']
                    and fits(check(track, t, active, limit))]
            self.seen[key] = [((100 - rank) / 100, pool[i])
                              for rank, i in mixscore.rank_tracks(track, pool, way)]
        return self.seen[key]


def _search(plan, kept, crate, locks, limit, prefer):
    """A beam over whole routes. Returns (reached the length, added tracks)."""
    minutes = max(plan['minutes'], 1)
    start_bpm = next((t['bpm'] for t in kept if t.get('bpm')), None)
    used = {same_track(t) for t in kept}
    run = 0
    for t in reversed(kept):
        if _number(t) is None or _number(t) != _number(kept[-1]):
            break
        run += 1
    enough = minutes - 2
    start = (0.0, set_minutes(kept), kept[-1], run, (), frozenset(used))
    beam, done, longest = [start], [], start
    if start[1] >= enough:
        return True, []
    for _ in range(int(minutes) * 2):
        grown = {}
        for cost, elapsed, last, run, added, used in beam:
            x = elapsed / minutes
            want = value_at(plan['curve'], x)
            have = last.get('energy')
            if have is None:
                have = want
            way = 'lift' if want - have >= STEER else \
                  'breathe' if have - want >= STEER else 'hold'
            line = tempo_at(plan, start_bpm, x)
            options = []
            for imperfect, t in crate.after(last, way, locks, limit):
                number = _number(t)
                again = run + 1 if number is not None and number == _number(last) else 1
                if again > SAME_NUMBER or same_track(t) in used:
                    continue
                energy = t.get('energy')
                step = (imperfect
                        + (UNMARKED if energy is None else abs(energy - want))
                        + _off_line(t['bpm'], line) / mixscore.LOCK_TEMPO_PCT * 0.5
                        - (0.3 if t['id'] in prefer else 0))
                options.append((step, t, again))
                if len(options) >= BRANCHES * 4:
                    break
            options.sort(key=lambda o: o[0])
            for step, t, again in options[:BRANCHES]:
                state = (cost + step, elapsed + minutes_of(t), t, again,
                         added + (t,), used | {same_track(t)})
                held = grown.get((t['id'], again))
                if held is None or state[0] / len(state[4]) < held[0] / len(held[4]):
                    grown[(t['id'], again)] = state
        if not grown:
            break
        states = sorted(grown.values(), key=lambda s: s[0] / len(s[4]))
        longest = max([longest, *states], key=lambda s: s[1])
        done += [s for s in states if s[1] >= enough]
        beam = [s for s in states if s[1] < enough][:BEAM]
        if not beam:
            break
    if done:
        best = min(done, key=lambda s: s[0] / len(s[4]) + abs(s[1] - minutes) / 20)
        return True, list(best[4])
    return False, list(longest[4])


def fill(plan, kept, crate, locks=LOCKS, prefer=()):
    """Fill from the last kept track up to the planned length.

    Returns the tracks added and, when something could not be done, why: a
    route that stops short, or one that cannot reach the curve.
    """
    if not kept:
        return {'tracks': [], 'notes': [{'code': 'atlas.fill.no_start', 'values': {}}]}
    index, prefer = _Crate(crate), set(prefer)
    reached, added = _search(plan, kept, index, locks, mixscore.LOCK_TEMPO_PCT, prefer)
    notes = []
    if not reached:
        total = set_minutes(kept + added)
        notes.append({'code': 'atlas.fill.short', 'values': {'minutes': round(total)}})
        looser = []
        if 'key' in locks:
            looser.append(('atlas.fill.loosen_key', tuple(l for l in locks if l != 'key'),
                           mixscore.LOCK_TEMPO_PCT))
        if 'tempo' in locks:
            looser.append(('atlas.fill.loosen_tempo', locks, 4.0))
        best = None
        for code, active, limit in looser:
            index.seen = {}
            ok, more = _search(plan, kept, index, active, limit, prefer)
            length = set_minutes(kept + more)
            if length > total + 1 and (best is None or (ok, length) > best[0]):
                best = (ok, length), {'code': code, 'values': {'minutes': round(length)}}
        if best:
            notes.append(best[1])
    notes += _off_curve(plan, kept, added, crate)
    return {'tracks': added, 'notes': notes}


def _off_curve(plan, kept, added, crate):
    """The first place a marked suggestion is far from the curve, and why."""
    elapsed = set_minutes(kept)
    for track in added:
        x = elapsed / max(plan['minutes'], 1)
        want, energy = value_at(plan['curve'], x), track.get('energy')
        if energy is not None and abs(want - energy) > 2 * STEER:
            level = round(want * 4) + 1
            count = sum(1 for t in crate if t.get('energy') is not None
                        and round(t['energy'] * 4) + 1 == level)
            code = 'atlas.fill.below_curve' if energy < want else 'atlas.fill.above_curve'
            return [{'code': code, 'values': {'minutes': round(elapsed), 'level': level,
                                              'times': count}}]
        elapsed += minutes_of(track)
    return []
