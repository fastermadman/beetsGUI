"""What fits after the track you are playing from (#204, docs/design/atlas.md).

Pure functions over plain track dicts: id, title, artist, bpm, key (Camelot),
energy (0..1 or None) and traktor_plays. It knows nothing about time, files or
pixels, and `mixscore` is the only judge of a transition.

Traktor's play count includes practice, so it is called `traktor_plays` here:
`mixscore` never sees it as `plays`, which means "played in public".
"""
import mixscore

LOCKS = ('key', 'tempo')
PLACES = 8
NEW_PLACES = 2          # kept for tracks Traktor has never counted a play of
PER_COLUMN = 4
_NEEDS = {'key': lambda t: mixscore.parse_key(t.get('key')) is not None,
          'tempo': lambda t: bool(t.get('bpm'))}
_AGAINST = {'mix.energy.no_lift', 'mix.energy.no_breather',
            'mix.energy.rises', 'mix.energy.falls'}


def same_track(track):
    """The same music filed twice must count as one, or a set repeats itself."""
    title = (track.get('title') or '').strip().casefold()
    if not title:
        return track['id']
    return (track.get('artist') or '').strip().casefold(), title


def paused(centre, locks):
    """A lock that cannot be checked from the centre is paused, not obeyed:
    obeying it would stop every track. Returns (locks in force, notes)."""
    active, notes = [], []
    for lock in LOCKS:
        if lock not in locks:
            continue
        if _NEEDS[lock](centre):
            active.append(lock)
        else:
            notes.append({'code': f'atlas.paused.{lock}',
                          'values': {'title': centre.get('title') or ''}})
    return tuple(active), notes


def check(a, b, active, tempo_limit=mixscore.LOCK_TEMPO_PCT):
    return mixscore.locks(a, b, active, tempo_limit=tempo_limit)


def fits(result):
    return not result['stopped'] and not result['unverified']


def _others(centre, crate, used):
    """The crate without the centre and what is already in the set."""
    taken = {same_track(t) for t in used} | {same_track(centre)}
    return [t for t in crate if t['id'] != centre['id'] and same_track(t) not in taken]


def choose(centre, crate, direction='hold', locks=LOCKS, used=()):
    """The eight, and every other track's place and lock state.

    `used` is the tracks already in the set; they are not suggested again.
    """
    active, notes = paused(centre, locks)
    others = _others(centre, crate, used)
    dots, allowed, without_key = [], set(), 0
    for track in others:
        result = check(centre, track, active)
        move = mixscore.relation(centre, track)
        ok = fits(result)
        if ok:
            allowed.add(track['id'])
        elif 'key' in active and all(r['lock'] == 'key'
                                     for r in result['stopped'] + result['unverified']):
            without_key += 1
        dots.append({'id': track['id'], 'steps': move['steps'],
                     'percent': move['percent'], 'fits': ok, 'place': 'none'})

    ranked = mixscore.rank_tracks(centre, others, direction)
    columns, artists, picked = {}, set(), {}
    steps = {d['id']: d['steps'] for d in dots}

    def take(rank, track, place):
        column = steps[track['id']]
        artist = (track.get('artist') or '').strip().casefold()
        same = same_track(track)
        if (columns.get(column, 0) >= PER_COLUMN or (artist and artist in artists)
                or any(same == same_track(p['track']) for p in picked.values())):
            return
        energy = mixscore.mix_score(centre, track, direction)['parts']
        if any(part['code'] in _AGAINST for part in energy):
            return
        columns[column] = columns.get(column, 0) + 1
        artists.add(artist)
        picked[track['id']] = {'id': track['id'], 'rank': rank, 'place': place, 'track': track}

    def walk(limit, place, unplayed=None):
        """`unplayed` True or False takes only that kind, None takes both."""
        for rank, position in ranked:
            if len(picked) >= limit or rank < 50:    # under 50 is worse than knowing nothing
                return
            track = others[position]
            if (track['id'] in allowed and track['id'] not in picked
                    and unplayed in (None, not track.get('traktor_plays'))):
                take(rank, track, place)

    walk(PLACES - NEW_PLACES, 'best', unplayed=False)
    walk(len(picked) + NEW_PLACES, 'new', unplayed=True)
    walk(PLACES, 'best')            # one kind ran out: the places are not wasted

    for p in picked.values():
        if not p['track'].get('traktor_plays'):
            p['place'] = 'new'      # it goes under the unplayed heading however it got in
    eight = sorted(picked.values(), key=lambda p: (p['place'] != 'best', -p['rank']))
    for dot in dots:
        if dot['id'] in picked:
            dot['place'] = picked[dot['id']]['place']
    return {'eight': [{k: p[k] for k in ('id', 'rank', 'place')} for p in eight],
            'dots': dots, 'locks': list(active), 'notes': notes,
            'fit': len(allowed), 'total': len(others),
            'more_without_key': without_key,
            'key_unknown': sum(1 for d in dots if d['steps'] is None)
                           if _NEEDS['key'](centre) else 0}


def leads_on(track, crate, locks=LOCKS, used=()):
    """How many tracks fit after this one."""
    active, _ = paused(track, locks)
    return sum(1 for t in _others(track, crate, used) if fits(check(track, t, active)))
