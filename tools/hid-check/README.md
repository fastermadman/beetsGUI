# Traktor X1 MK3 and Z1 MK2 on openDJ: handover

How to use the mappings: [opendj-fix/README.md](opendj-fix/README.md). This file is the
working notes.

State on 2026-12-29, measured on the owner's hardware against openDJ `de162c3`.

## What was wrong in openDJ's X1 MK3 mapping

1. The input byte map was wrong for almost every button and most knobs.
2. LED report `0x80` was sent with 48 bytes. The device wants 49, so nothing lit.
3. One byte per light (hot cues and underglow take colour codes, not RGB).
4. The first press after connecting was lost.

All four are fixed in `opendj-fix/Traktor-Kontrol-X1-MK3.js`, whose header holds
the byte and LED layout. The owner confirmed that it works. The Z1 MK2's inputs
were already correct.

The fixed script also adds: MODE switches decks A+B (effects 1+2) and C+D
(effects 3+4), replacing the mixer page. SHIFT + MODE is the controller's own
MIDI mode and is left alone.

The scripts also light idle buttons dim and active ones bright, and draw on
the screens (white on black, Spleen font; `make_font.py` writes `font.js`).

- **X1:** effect faders (solid on, dotted off), pickup arrows, deck title, time,
  key and a counter; the middle screen has master BPM and both waveforms.
  Empty hot cues are dark.
  MODE steps through A+B, C+D and a mixer (HIGH, MID, LOW, VOL). SHIFT + browse
  turn shifts the key, SHIFT + push resets it.
- **Z1:** GAIN/HIGH/MID/LOW faders, the Mixer FX and Beat FX in the middle.
  FX 1-4 are Space (red), Dub Echo (green), Noise (blue) and Crush (yellow);
  holding 1 is Pitch (purple), holding 2 Jet (light blue). Pressed again they go
  back to the filter (orange). Holding a side's FX ON while pressing them sets
  that channel only. FILTER is Beat FX on/off, held it switches every effect off.
- openDJ 0.9.8 shares no track title or key with scripts and has no
  `beat_position`; a newer build does. The counter shows openDJ's part name and
  number if it shares `part` and `part_count` (it does not yet).

`run.sh` starts openDJ with these scripts; the installed app is not changed.
Quit openDJ first.

```bash
cd /Users/valdefar/Developer/beetsGUI && git fetch origin claude/project-thread-2c30v3 && rm -rf /tmp/hidcheck/src && mkdir -p /tmp/hidcheck/src && git archive FETCH_HEAD tools/hid-check | tar -x -C /tmp/hidcheck/src && sh /tmp/hidcheck/src/tools/hid-check/run.sh
```

## Under-lights and the new screens (2026-12-30, not yet seen on the devices)

Under-lights show the track, buttons show the deck (`opendj-fix/lights.js`).

- **X1 under:** the same music lamps as the Z1 when nothing else is going on;
  green on each beat in a loop. All six blink from 8 bars before a drop, break or outro,
  every beat from 4, solid in the last bar. White blink in the last 30 s.
- **Z1 under:** bass and hats of the track in the key colour, following the EQ,
  dim with the fader down, white when clipping.
- **Buttons:** deck colours on X1 hot cues and Z1 EQ/STEMS and CUE. Z1 deck
  switch: purple A+B, lime C+D. SYNC blinks out of tempo or beat.
- **Effects:** tap to switch, hold to have it only while held. One with a
  division blinks at it; SHIFT + its knob sets it (1/8 to 4).
- **X1 pads:** eight cues a deck (hot cue buttons, the two below, REV, CUE),
  following openDJ's bank A/B; bank B in the Smart Cue colours. The arrows
  nudge; SHIFT + arrow jumps by the loop length. FX routing and flux are no
  longer on the X1.
- **Z1 screens:** progress along the top, the deck's waveform, then its key,
  the bars to the next part and the time left. A turned knob writes its amount
  over the waveform, which shrinks with the EQ. Stems and empty decks show faders.
- **X1 screens:** the deck screens have progress along the top, key and time
  left on the left, the counter and beat squares on the right. The middle one
  shows both decks' waveforms with the tempo between them.
- **Waveforms:** one bar across; bass as dots, mids and highs solid.
- **Needs** openDJ's Smart Cues on (pads 9-16) for the countdown and a
  trustworthy downbeat.
- **To check:** that lamp 1 is nearest on all four sides (`LAMPS`), whether the loop light can
  be green, whether the Z1's deck switch
  lights (`SWITCH_LED`), beat timing and how smooth the waveforms scroll.

## Tools

All need `pip install hidapi` and openDJ and Traktor closed.

- `hid_check.py`: compares each control with what openDJ's original scripts
  expect (`--retest` for a short list).
- `led_probe.py`: lights one LED byte at a time; press the button that lit.
- `led_info.py`: prints the X1's report descriptor.

## Open

- **Not yet seen on the devices:** the new screen layouts and Z1 buttons.
- **Map mode skips HID controllers** (`!p.hid` in `crates/app/src/map_mode.rs`
  and `controller_editor.rs`). Supporting them is a Rust change in openDJ.
- Also seen by reading: the Z1 MK2 script loses the first press too, and holding
  SYNC to change tempo also toggles sync.
- Nothing has been posted to openDJ. The bugs above are worth reporting there.

## Next (noted 2026-12-29)

- Use the X1's hot cue buttons for openDJ's other pad modes: pad FX 1, beat
  jump, sampler.
- All 16 hot cues: openDJ's smart cues put 9-16 on the track's parts (verse,
  breakdown and so on).

## Wishes to openDJ (not posted)

- Share the smart counter with scripts (texts `part`, `part_count` on
  `[ChannelN]`).
- Let scripts read the chosen accent colour and the hot cue colours.
- A colour per Mixer FX in the app.

## Not yet confirmed on the devices

Phase meter, track name and exact bar count (need a nightly build), and the
last round: taller progress bar, key on 0.9.8, dark empty hot cues.

## X1 MK2 and the original Z1 (2026-12-29)

On branch `claude/project-thread-nihypt`. Run with `run.sh` as above (fetch that
branch instead).

- **X1 MK2** (17cc:1220): openDJ has no mapping for it.
  `opendj-fix/Traktor-Kontrol-X1-MK2.js` adds one; its header holds the byte and
  light layout. The owner says it works. Loop fractions drawn as Traktor draws
  them (1'8, 1'16, 1'32) are not yet checked on the device.
- **Original Z1** (17cc:1210): openDJ ships a mapping. Lights and buttons were
  measured and match it. The owner saw something off with filter and cue; what
  exactly is not known yet.
- `old_probe.py` (lights, knobs) and `old_press.py` (light a button, press it)
  are the tools used to measure both.

### Later: touch strip

Today the whole strip follows the deck last used (slide nudges, SHIFT + touch
seeks). Idea, not agreed: left half is deck A, right half deck B, the middle
light (11 of 21, the ones beside it sit above the printed markers) as divider,
10 lights a side showing each deck's position. Position is 0-1023 in bytes
27-28 of the input report.

## Double-click launcher (Mac)

`install-mac.sh` puts `Start openDJ.app` in Applications. It keeps a copy of the
scripts in `~/Library/Application Support/openDJ-controllers` and rebuilds the
controller folder from the installed openDJ on every start, so it survives
reboots and openDJ updates. Run it again to update the scripts.

```bash
cd /Users/valdefar/Developer/beetsGUI && git fetch origin claude/project-thread-tl2xle && d="$(mktemp -d)" && git archive FETCH_HEAD tools/hid-check | tar -x -C "$d" && sh "$d/tools/hid-check/install-mac.sh"
```
