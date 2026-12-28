# Segue: checks on the Mac (grids and gear)

Checks 2 and 3 of the Segue design ([PR #208](https://github.com/fastermadman/beetsGUI/pull/208), issue #210).
The tools are built and tested on synthetic data. **Neither check has been run yet.**

## Set up (once)

In the beetsGUI folder. ffmpeg must be installed, as for Segue itself.

```bash
python3 -m venv ~/.segue-checks
~/.segue-checks/bin/pip install -r scripts/checks/requirements.txt
```

## Grids (about 5 minutes)

Quit Traktor first, so the collection is saved. Nothing is changed: the script only reads.

```bash
~/.segue-checks/bin/python scripts/checks/grid_check.py          # 20 tracks -> grid-check.txt
~/.segue-checks/bin/python scripts/checks/grid_check.py --dump   # how grids are saved -> grid-dump.txt
```

Before the `--dump`, take one track in Traktor 4, add a second grid marker, change its
tempo after it, and set another time signature if Traktor offers one. Then quit Traktor.

To force a track into the 20, repeat `--match "part of artist or title"`. The list
should contain MP3, M4A and some tracks that change tempo.

## Gear (about 10 minutes)

1. Plug both Z1s or X1s, Maschine mk3 and Launchpad Mini mk3 into the powered hub.
2. Put the Native Instruments devices in [MIDI mode](https://support.native-instruments.com/support/solutions/articles/69000880031-native-instruments-switching-your-controller-to-midi-mode). Quit Traktor.
3. Connect headphones and speakers to one Z1, then run:

```bash
~/.segue-checks/bin/python scripts/checks/gear_check.py --list
~/.segue-checks/bin/python scripts/checks/gear_check.py --audio Z1
```

4. Answer the cue question. Then move **every** knob, fader, button, encoder and pad on
   every device, press at least 20 pads, and press Enter.

Results: `gear-check.txt`, and every message in `gear-log.jsonl`. Note which pads lit up.

## Drawing (engine test 5, 5 minutes)

In the app: ⌘K, type "drawing", press Enter, then Start. You hear two click tracks and see
them move. Keep the window in front and do not scroll. The page gives the verdict: under 1 %
of frames later than 20 ms, the table redrawn 0 times, and the picture's clock within 17 ms
of the sound's.

The page cannot measure the screen's or the speaker's own delay. For that, film a few seconds
on a phone in slow motion (240 frames a second, with sound) and count the frames between a
click reaching the black line and hearing it: 4 frames are 17 ms.

## Loops, jumps and dropouts (engine tests 4 and 6)

Needs Rust once: `brew install rust`.

**By itself, 30 minutes, silent:**

```bash
bash scripts/dropout-test.sh
```

Two decks play 4 % fast and slow with key lock. One of them loops, jumps, is nudged or
changes tempo every second, while beets imports the test tracks over and over into a
throwaway library. It ends with a verdict on each test. `--minutes 2` is a quick look, and
`--aloud` lets you hear it.

**By ear:** ⌘K, type "decks", press Enter. Load a track, set Tempo to 4 and loop from
1/8 beat up to 32 bars with Half and Double. Then jump. Listen for a click where a round
ends, on tracks with a long bass note above all. Try the same at 0 %, and with
**Smooth loops** off: then key lock starts afresh at each round, instead of hearing the
loop as one long sound.

The tempo is measured in the track and assumed steady, so a loop in a track that drifts is
off the beat. That is not what is tested. The real grids come later.

## Results

| Check | Goal | Result |
|---|---|---|
| Grid offset | median under 5 ms, none over 10 | not run |
| Markers in tempo-changing tracks | come across | not run |
| How Traktor 4 saves movable markers, and time signatures | known | not run |
| Every control arrives | yes | not run |
| Pad to sound | under 15 ms | not run |
| Cue on 3-4 | works | not run |
| Late frames over 5 minutes | under 1 % | not run |
| Picture to sound (slow motion) | within 17 ms | not run |
| Dropouts in 30 minutes, during imports | none | not run |
| Slowest buffer | under 2.9 ms | not run |
| Loops and jumps ready in time | under 2.9 ms in 999 of 1,000 | not run |
| A click in loops or jumps | none | not listened to |

## What the numbers do not cover

- **Decoder.** Grids are compared with ffmpeg's decoding. The engine's decoder is not
  chosen, so repeat the check if it uses another one.
- **Attack detection.** An offset is grid line to the start of the nearest attack. It
  includes how precisely the grid was placed. Compare the file types: a decoder offset
  shows up as MP3 or M4A differing from WAV/AIFF.
- **Latency** is computed from MIDI arrival to the audio system's output time. It leaves
  out the controller's USB delay (about 1 ms) and is not a recording of the sound.
- **Gear tool** has never met real hardware. Lights on Maschine pads are a guess (it
  echoes the note back).
