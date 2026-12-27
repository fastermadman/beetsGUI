#!/usr/bin/env python3
"""Check 3 (#210): do all controllers work at once, how fast is pad to sound,
and does headphone cue work on outputs 3-4?

Lists and logs every MIDI message from every port, lights pads, and plays a
click when a pad is pressed. Needs numpy, python-rtmidi and sounddevice
(requirements.txt next to this file).

Pad to sound is computed, not recorded: from the moment the MIDI message
reaches this program to the moment the audio system says the click's first
sample leaves the sound card. The controller's own USB delay (about 1 ms) and
anything after the sound card are not in it.
"""
import argparse
import collections
import json
import statistics
import sys
import threading
import time

import numpy as np

SR = 44100
BLOCK = 256
# Novation Launchpad Mini mk3: programmer mode on/off.
LAUNCHPAD_ON = [0xF0, 0x00, 0x20, 0x29, 0x02, 0x0D, 0x0E, 0x01, 0xF7]
LAUNCHPAD_OFF = [0xF0, 0x00, 0x20, 0x29, 0x02, 0x0D, 0x0E, 0x00, 0xF7]
KINDS = {0x80: 'note off', 0x90: 'note on', 0xA0: 'poly pressure', 0xB0: 'cc',
         0xC0: 'program', 0xD0: 'pressure', 0xE0: 'pitch bend'}


def parse(msg):
    """[bytes] -> (kind, channel 1-16 or None, number or None, value)."""
    status = msg[0]
    if status >= 0xF0:
        return ('sysex' if status == 0xF0 else 'system', None, None, len(msg))
    kind, channel = KINDS.get(status & 0xF0, 'other'), (status & 0x0F) + 1
    if kind in ('program', 'pressure'):
        return kind, channel, None, msg[1]
    if kind == 'pitch bend':
        return kind, channel, None, msg[1] | (msg[2] << 7)
    if kind == 'note on' and msg[2] == 0:
        kind = 'note off'
    return kind, channel, msg[1], msg[2]


def is_press(msg):
    return parse(msg)[0] == 'note on'


def summarise(events):
    """events: [(port, msg)] -> text listing every distinct control per port."""
    ports = collections.defaultdict(dict)
    for port, msg in events:
        kind, ch, num, value = parse(msg)
        if kind == 'note off':
            kind = 'note on'          # one control, not two
        seen = ports[port].setdefault((kind, ch or 0, -1 if num is None else num), [])
        seen.append(value)
    lines = []
    for port, controls in sorted(ports.items()):
        lines.append('%s: %d controls' % (port, len(controls)))
        for (kind, ch, num), values in sorted(controls.items()):
            lines.append('  %-13s ch %-2d %-4s %4d messages, values %d-%d' % (
                kind, ch, '' if num < 0 else num, len(values), min(values), max(values)))
    return '\n'.join(lines) or 'No MIDI messages arrived.'


def latency_text(ms):
    if not ms:
        return 'Pad to sound: not measured (no pad pressed with audio on).'
    med, worst = statistics.median(ms), max(ms)
    return 'Pad to sound over %d presses: median %.1f ms, worst %.1f ms. Goal < 15 ms: %s' % (
        len(ms), med, worst, 'PASS' if worst < 15 else 'NOT MET')


def tone(freq, seconds=0.05, sr=SR):
    t = np.arange(int(seconds * sr)) / sr
    return (0.4 * np.sin(2 * np.pi * freq * t) * np.exp(-t * 60)).astype(np.float32)


class Player:
    """Audio callback state. Sounds are queued from the MIDI thread."""

    def __init__(self):
        self.queue = collections.deque()     # (pad time or None, samples, channel pair)
        self.playing = []                    # [samples, position, pair]
        self.latencies = []

    def callback(self, out, frames, time_info, status):
        out.fill(0)
        while self.queue:
            pressed, samples, pair = self.queue.popleft()
            if pressed is not None:
                self.latencies.append((time_info.outputBufferDacTime - pressed) * 1000)
            self.playing.append([samples, 0, pair])
        for p in self.playing:
            samples, pos, pair = p
            chunk = samples[pos:pos + frames]
            for ch in (pair * 2, pair * 2 + 1):
                if ch < out.shape[1]:
                    out[:len(chunk), ch] += chunk
            p[1] = pos + frames
        self.playing = [p for p in self.playing if p[1] < len(p[0])]


def open_audio(sd, player, wanted):
    """Open `wanted` (name part or index) or the default output, with 4
    channels when the device has them."""
    device = int(wanted) if wanted and wanted.isdigit() else wanted
    info = sd.query_devices(device, 'output')
    channels = 4 if info['max_output_channels'] >= 4 else min(2, info['max_output_channels'])
    stream = sd.OutputStream(device=device, samplerate=SR, blocksize=BLOCK,
                             channels=channels, dtype='float32', latency='low',
                             callback=player.callback)
    stream.start()
    return stream, info['name'], channels


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--audio', help='output device: index or part of its name (the Z1)')
    ap.add_argument('--list', action='store_true', help='list MIDI ports and audio devices')
    ap.add_argument('--log', default='gear-log.jsonl')
    ap.add_argument('--out', default='gear-check.txt')
    args = ap.parse_args(argv)
    import rtmidi
    import sounddevice as sd

    ins = rtmidi.MidiIn().get_ports()
    outs = rtmidi.MidiOut().get_ports()
    print('MIDI in:\n  ' + '\n  '.join(ins or ['none']))
    print('MIDI out:\n  ' + '\n  '.join(outs or ['none']))
    print('Audio devices:\n%s' % sd.query_devices())
    if args.list:
        return

    player = Player()
    stream, name, channels = open_audio(sd, player, args.audio)
    print('\nSound card: %s, %d channels, buffer %d samples' % (name, channels, BLOCK))
    if channels == 4:
        print('Cue test: one beep on 1-2 (speakers), then two on 3-4 (headphones).')
        player.queue.append((None, tone(440, 0.2), 0))
        time.sleep(1)
        for _ in range(2):
            player.queue.append((None, tone(880, 0.2), 1))
            time.sleep(0.4)
        cue = input('Did you hear exactly that? [y/n] ').strip().lower()
        cue_text = 'Cue on 3-4: %s' % ('PASS' if cue == 'y' else 'NOT MET (answered %r)' % cue)
    else:
        cue_text = 'Cue on 3-4: not tested (%s has %d channels).' % (name, channels)

    events, lock = [], threading.Lock()
    open_ports, launchpads = [], []
    log = open(args.log, 'w', encoding='utf-8')

    def on_midi(data, ctx):
        msg, (port, out) = data[0], ctx
        now = stream.time
        if is_press(msg):
            player.queue.append((now, tone(1000), 0))
        kind, launchpad = parse(msg)[0], 'launchpad' in port.lower()
        if out is not None and launchpad and kind in ('note on', 'note off', 'cc'):
            # The value is a palette colour: 21 is green, 0 is off.
            out.send_message([msg[0], msg[1], 21 if msg[2] and kind != 'note off' else 0])
        elif out is not None and kind in ('note on', 'note off'):
            out.send_message(msg)   # lights pads that accept MIDI feedback
        with lock:
            events.append((port, msg))
            log.write(json.dumps({'t': round(now, 6), 'port': port, 'bytes': msg,
                                  'what': parse(msg)}) + '\n')
        print('%-32s %s' % (port[:32], ' '.join(str(x) for x in parse(msg) if x is not None)))

    try:
        for i, port in enumerate(ins):
            midi_in = rtmidi.MidiIn()
            midi_out = None
            # Launchpad Mini mk3 has a DAW port and a MIDI port; programmer mode
            # talks on the MIDI one.
            if port in outs and not ('launchpad' in port.lower() and 'daw' in port.lower()):
                midi_out = rtmidi.MidiOut()
                midi_out.open_port(outs.index(port))
                if 'launchpad' in port.lower():
                    midi_out.send_message(LAUNCHPAD_ON)
                    launchpads.append(midi_out)
            midi_in.open_port(i)
            midi_in.set_callback(on_midi, (port, midi_out))
            open_ports.append(midi_in)
        input('\nListening. Move every control and press pads. Press Enter to finish.\n')
    except KeyboardInterrupt:
        pass
    finally:
        for p in open_ports:
            p.close_port()
        for out in launchpads:
            out.send_message(LAUNCHPAD_OFF)
        stream.stop()
        stream.close()
        log.close()

    text = '\n'.join(['Sound card: %s (%d ch), buffer %d' % (name, channels, BLOCK),
                      latency_text(player.latencies), cue_text,
                      'MIDI inputs: ' + (', '.join(ins) or 'none'),
                      '', summarise(events)]) + '\n'
    with open(args.out, 'w', encoding='utf-8') as f:
        f.write(text)
    print('\n' + text)


if __name__ == '__main__':
    sys.exit(main())
