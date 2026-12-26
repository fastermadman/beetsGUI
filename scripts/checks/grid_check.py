#!/usr/bin/env python3
"""Check 2 (#210): do Traktor's beat grids line up with our decoding?

Read only: opens collection.nml and the audio files, writes only the report.
"Our decoding" is ffmpeg (what Segue uses today). The engine's decoder is not
chosen yet, so this has to be repeated if it decodes differently.

For every grid beat it finds the attack nearest to it and reports
attack minus grid line, in ms. The attack is wherever the track's own kick
starts, so a hand-placed grid's own inaccuracy is in the number too. A
decoder offset shows up as a difference between formats.
"""
import argparse
import collections
import glob
import os
import random
import subprocess
import sys
import xml.etree.ElementTree as ET

import numpy as np

SR = 44100
WINDOW = 0.040      # search this far on each side of a grid line
GRID_CUE = '4'


def default_collection():
    found = glob.glob(os.path.expanduser(
        '~/Documents/Native Instruments/Traktor*/collection.nml'))
    return max(found, key=os.path.getmtime) if found else None


def audio_path(location):
    """LOCATION element -> POSIX path. Traktor writes DIR as '/:a/:b/:'."""
    rel = location.get('DIR', '').replace('/:', '/') + location.get('FILE', '')
    external = '/Volumes/%s%s' % (location.get('VOLUME', ''), rel)
    # The startup disk is also reachable through /Volumes on macOS.
    return external if os.path.exists(external) else rel


def markers(entry):
    """[(seconds, bpm)] for the grid markers, in time order. A marker without
    its own <GRID BPM> uses the track's TEMPO."""
    tempo = entry.find('TEMPO')
    track_bpm = float(tempo.get('BPM', 0)) if tempo is not None else 0.0
    out = []
    for cue in entry.findall('CUE_V2'):
        if cue.get('TYPE') != GRID_CUE:
            continue
        grid = cue.find('GRID')
        bpm = float(grid.get('BPM', 0)) if grid is not None else 0.0
        if bpm or track_bpm:
            out.append((float(cue.get('START', 0)) / 1000.0, bpm or track_bpm))
    return sorted(out)


def entries(nml):
    collection = ET.parse(nml).getroot().find('COLLECTION')
    out = []
    for e in (collection if collection is not None else []):
        loc = e.find('LOCATION')
        if loc is not None and markers(e):
            out.append({'name': '%s - %s' % (e.get('ARTIST', ''), e.get('TITLE', '')),
                        'path': audio_path(loc), 'markers': markers(e)})
    return out


def pick(tracks, n, seed=0):
    """Up to a quarter multi-marker tracks first, then take turns between
    file types so MP3 and M4A are both in."""
    tracks = list(tracks)
    random.Random(seed).shuffle(tracks)

    def changes_tempo(t):
        return len({round(b, 2) for _, b in t['markers']}) > 1

    chosen = [t for t in tracks if changes_tempo(t)][:max(1, n // 4)]
    by_type = collections.defaultdict(list)
    for t in tracks:
        if t not in chosen:
            by_type[os.path.splitext(t['path'])[1].lower()].append(t)
    while len(chosen) < n and any(by_type.values()):
        for kind in sorted(by_type):
            if by_type[kind] and len(chosen) < n:
                chosen.append(by_type[kind].pop())
    return chosen


def decode(path):
    raw = subprocess.run(
        ['ffmpeg', '-v', 'error', '-i', path, '-map', '0:a:0', '-ac', '1',
         '-ar', str(SR), '-f', 'f32le', '-'],
        capture_output=True, check=True).stdout
    return np.frombuffer(raw, dtype=np.float32)


def envelope(x, sr=SR):
    """Amplitude envelope, centred 2 ms window (no delay)."""
    w = max(1, int(sr * 0.002))
    total = np.concatenate(([0.0], np.cumsum(np.square(x, dtype=np.float64))))
    mean = (total[w:] - total[:-w]) / w
    return np.sqrt(np.maximum(np.pad(mean, (w // 2, w - 1 - w // 2), mode='edge'), 0))


def onset_offset(env, t, sr=SR):
    """Seconds from grid line t to the attack near it, or None if there is no
    clear attack (breakdown, pad, silence)."""
    a, b = int((t - WINDOW) * sr), int((t + WINDOW) * sr)
    if a < 0 or b > len(env):
        return None
    seg = env[a:b]
    lag = int(sr * 0.004)
    rise = seg[lag:] - seg[:-lag]
    k = int(np.argmax(rise))
    peak = seg[k:k + int(sr * 0.015)].max()
    floor = seg[:k + 1].min()
    if peak < 0.02 or peak < 2 * floor:
        return None
    # Walk back from the steepest rise to where the attack leaves the floor.
    threshold = floor + 0.2 * (peak - floor)
    i = k + lag
    while i > 0 and seg[i - 1] > threshold:
        i -= 1
    return (a + i) / sr - t


def beats(marks, duration):
    """(segment index, seconds) for every grid beat from the first marker on."""
    for i, (start, bpm) in enumerate(marks):
        end = marks[i + 1][0] if i + 1 < len(marks) else duration
        period = 60.0 / bpm
        n = 0
        # Half a beat of slack: don't count the next marker's beat twice.
        while start + n * period < end - period / 2:
            yield i, start + n * period
            n += 1


def measure(samples, marks):
    env = envelope(samples)
    by_segment = collections.defaultdict(list)
    total = 0
    for i, t in beats(marks, len(samples) / SR):
        total += 1
        off = onset_offset(env, t)
        if off is not None:
            by_segment[i].append(off * 1000)
    offs = [o for seg in by_segment.values() for o in seg]
    if len(offs) < 16:
        return {'offset': None, 'used': len(offs), 'beats': total}
    q1, med, q3 = np.percentile(offs, [25, 50, 75])
    return {'offset': float(med), 'spread': float(q3 - q1),
            'used': len(offs), 'beats': total,
            'segments': {i: float(np.median(v)) for i, v in by_segment.items()}}


def report(results):
    """results: [(track, measurement or error string)] -> text."""
    lines = ['offset_ms  spread  beats      markers  type  track']
    good = collections.defaultdict(list)
    moving = []
    for t, r in results:
        kind = os.path.splitext(t['path'])[1].lower().lstrip('.')
        if isinstance(r, str) or r['offset'] is None:
            why = r if isinstance(r, str) else 'too few clear attacks'
            lines.append('not measured (%s)  %s  %s' % (why, kind, t['name']))
            continue
        lines.append('%+8.1f  %6.1f  %4d/%-4d  %7d  %-4s  %s%s' % (
            r['offset'], r['spread'], r['used'], r['beats'], len(t['markers']),
            kind, t['name'], '  (unsure: wide spread)' if r['spread'] > 10 else ''))
        good[kind].append(r['offset'])
        if len(t['markers']) > 1:
            moving.append('  %s: %s' % (t['name'], ', '.join(
                '%d@%.2f=%+.1f' % (i + 1, t['markers'][i][1], v)
                for i, v in sorted(r['segments'].items()))))
    every = [v for values in good.values() for v in values]
    lines.append('')
    if moving:
        lines += ['Offset per marker (marker@bpm=ms):'] + moving + ['']
    for kind, values in sorted(good.items()):
        lines.append('%-4s n=%-2d median offset %+.1f ms' % (kind, len(values), np.median(values)))
    if every:
        med, worst = np.median(np.abs(every)), max(np.abs(every))
        lines.append('All  n=%d of %d, median |offset| %.1f ms, worst %.1f ms' % (
            len(every), len(results), med, worst))
        ok = med < 5 and worst <= 10 and len(every) == len(results)
        lines.append('Goal (median < 5, none > 10): %s' % ('PASS' if ok else 'NOT MET'))
    else:
        lines.append('Nothing measured.')
    return '\n'.join(lines) + '\n'


def dump(nml):
    """How does this Traktor version save grids? Every element/attribute name in
    the collection, then the raw XML of up to 3 tracks with several markers."""
    collection = ET.parse(nml).getroot().find('COLLECTION')
    names = collections.Counter()
    several = []
    for e in (collection if collection is not None else []):
        for el in e.iter():
            names[el.tag] += 1
            for attr in el.attrib:
                names['%s@%s' % (el.tag, attr)] += 1
        if sum(c.get('TYPE') == GRID_CUE for c in e.findall('CUE_V2')) > 1:
            several.append(e)
    out = ['%6d  %s' % (n, k) for k, n in sorted(names.items())]
    out.append('\nTracks with more than one grid marker: %d' % len(several))
    for e in several[:3]:
        out.append(ET.tostring(e, encoding='unicode'))
    return '\n'.join(out) + '\n'


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('nml', nargs='?', default=default_collection())
    ap.add_argument('-n', type=int, default=20, help='number of tracks')
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--match', action='append', default=[],
                    help='only tracks whose artist/title contains this (repeatable)')
    ap.add_argument('--dump', action='store_true', help='show how grids are saved')
    ap.add_argument('--out', help='report file (default: grid-check.txt or grid-dump.txt)')
    args = ap.parse_args(argv)
    if not args.nml:
        sys.exit('No collection.nml found; give its path.')
    if args.dump:
        text = dump(args.nml)
    else:
        tracks = [t for t in entries(args.nml) if os.path.isfile(t['path'])
                  # An iCloud placeholder (size but no blocks) would download.
                  and os.stat(t['path']).st_blocks]
        if args.match:
            tracks = [t for t in tracks
                      if any(m.lower() in t['name'].lower() for m in args.match)]
        results = []
        for t in pick(tracks, args.n, args.seed):
            print('measuring', t['name'], file=sys.stderr, flush=True)
            try:
                results.append((t, measure(decode(t['path']), t['markers'])))
            except (OSError, subprocess.CalledProcessError) as e:
                results.append((t, 'decode failed: %s' % type(e).__name__))
        text = 'Collection: %s\n%s' % (args.nml, report(results))
    out = args.out or ('grid-dump.txt' if args.dump else 'grid-check.txt')
    with open(out, 'w', encoding='utf-8') as f:
        f.write(text)
    print(text if not args.dump else 'Written to %s' % out)


if __name__ == '__main__':
    main()
