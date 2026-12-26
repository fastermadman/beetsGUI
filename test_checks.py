"""Tests for scripts/checks/ (#210). No hardware, no real collection: grids and
audio are synthesised in a temp dir; needs ffmpeg and numpy."""
import os
import subprocess
import sys
import tempfile
import types
import wave

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), 'scripts', 'checks'))
import gear_check
import grid_check

SR = grid_check.SR


def kicks(times, seconds):
    x = np.random.default_rng(1).normal(0, 0.003, int(seconds * SR))
    t = np.arange(int(0.12 * SR)) / SR
    kick = 0.8 * np.sin(2 * np.pi * (55 * t + 2 * (1 - np.exp(-t * 60)))) * np.exp(-t * 30)
    for at in times:
        i = int(round(at * SR))
        x[i:i + len(kick)] += kick[:len(x) - i]
    return x


def write_wav(path, x):
    with wave.open(path, 'wb') as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype('<i2').tobytes())


def entry(folder, name, marks, bpm):
    cues = ''.join('<CUE_V2 TYPE="4" START="%f"><GRID BPM="%f"/></CUE_V2>' % (s * 1000, b)
                   for s, b in marks)
    d = folder.replace('/', '/:') + '/:'
    return ('<ENTRY ARTIST="A" TITLE="%s"><LOCATION DIR="%s" FILE="%s" VOLUME="NoSuchDisk"/>'
            '<TEMPO BPM="%f"/>%s<CUE_V2 TYPE="0" START="0"/></ENTRY>' % (name, d, name, bpm, cues))


def test_grid(tmp):
    # 120 bpm for 16 s, then 128 bpm; two markers.
    a = [0.5 + i * 0.5 for i in range(32)]
    b = [16.5 + i * 60 / 128 for i in range(32)]
    marks = [(0.5, 120.0), (16.5, 128.0)]
    wav = os.path.join(tmp, 'a.wav')
    write_wav(wav, kicks(a + b, 32))
    for name, codec in (('a.mp3', 'libmp3lame'), ('a.m4a', 'aac')):
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-i', wav, '-c:a', codec,
                        '-b:a', '192k', os.path.join(tmp, name)], check=True)
    nml = os.path.join(tmp, 'collection.nml')
    with open(nml, 'w') as f:
        f.write('<NML><COLLECTION>%s</COLLECTION></NML>' % ''.join(
            entry(tmp, n, marks, 120) for n in ('a.wav', 'a.mp3', 'a.m4a')))

    tracks = grid_check.entries(nml)
    assert [t['path'] for t in tracks] == [os.path.join(tmp, n) for n in ('a.wav', 'a.mp3', 'a.m4a')]
    assert tracks[0]['markers'] == marks
    assert len(grid_check.pick(tracks, 2)) == 2
    for t in tracks:
        r = grid_check.measure(grid_check.decode(t['path']), t['markers'])
        assert abs(r['offset']) < 3, (t['path'], r)
        assert set(r['segments']) == {0, 1} and r['used'] > 55, r

    # A grid that is 12 ms early must read as +12 ms.
    r = grid_check.measure(grid_check.decode(wav), [(s - 0.012, b) for s, b in marks])
    assert abs(r['offset'] - 12) < 3, r
    assert grid_check.measure(np.zeros(SR * 30, dtype=np.float32), marks)['offset'] is None

    out = os.path.join(tmp, 'report.txt')
    grid_check.main([nml, '--out', out])
    text = open(out).read()
    assert 'n=3 of 3' in text and 'PASS' in text and 'Offset per marker' in text, text
    dumped = grid_check.dump(nml)
    assert 'CUE_V2@START' in dumped and 'more than one grid marker: 3' in dumped


def test_gear():
    assert gear_check.parse([0x90, 36, 100]) == ('note on', 1, 36, 100)
    assert gear_check.parse([0x91, 36, 0])[:2] == ('note off', 2)
    assert gear_check.parse([0xE0, 0, 64])[3] == 8192
    text = gear_check.summarise([('Z1', [0xB0, 4, 0]), ('Z1', [0xB0, 4, 127]),
                                 ('Pad', [0x90, 1, 9]), ('Pad', [0x80, 1, 0])])
    assert 'Z1: 1 controls' in text and 'values 0-127' in text and 'Pad: 1 controls' in text
    assert 'PASS' in gear_check.latency_text([8.0, 9.0])
    assert 'NOT MET' in gear_check.latency_text([8.0, 19.0])

    p = gear_check.Player()
    p.queue.append((10.0, np.ones(300, dtype=np.float32), 1))
    out = np.empty((256, 4), dtype=np.float32)
    p.callback(out, 256, types.SimpleNamespace(outputBufferDacTime=10.008), None)
    assert out[:, :2].sum() == 0 and out[:, 2:].min() == 1
    assert abs(p.latencies[0] - 8) < 1e-6
    p.callback(out, 256, None, None)
    assert out[43, 2] == 1 and out[44, 2] == 0 and not p.playing


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        test_grid(os.path.realpath(tmp))
    test_gear()
    print('test_checks: ok')
