# Traktor Kontrol controllers for openDJ

Controller scripts for four Native Instruments units on
[openDJ](https://github.com/openwave-studio/opendj), macOS. The X1 MK3 and Z1
MK2 also get their screens and under-lights. openDJ itself is not changed: it is
started with a copy of its controller folder that holds these scripts.

![The X1 MK3 and Z1 MK2 screens](screens.png)

*Rendered from the scripts with a made-up beat.*

| Unit | What you get |
|---|---|
| X1 MK3 | A rewritten mapping, five screens, button lights, under-lights |
| Z1 MK2 | openDJ's mapping plus effects buttons, three screens, lights, under-lights |
| X1 MK2 | A new mapping (openDJ ships none), lights and displays |
| Z1 (original) | openDJ's own mapping, unchanged |

## Install

Made with openDJ 0.9.8. Turn openDJ's **Smart Cues** on: the drop countdown and
the beat lights rely on them. From this repository's folder:

```sh
sh tools/hid-check/install-mac.sh
```

Then quit openDJ and double-click **Start openDJ** in Applications. Run the
install command again after updating the scripts. To go back, open openDJ the
normal way.

## X1 MK3

MODE steps through **decks A+B** with effects 1+2, **C+D** with effects 3+4, and
a **mixer** page for A+B. SHIFT + MODE stays the controller's own MIDI mode.

| Control | Does | With SHIFT |
|---|---|---|
| Top knobs | Dry/wet, then the three effects' amounts | Division of an effect that has one, 1/8 to 4 |
| Top buttons | Unit, then the three effects. Tap to switch, hold to have it only while held | Next effect |
| Top knobs and buttons, mixer page | HIGH, MID, LOW, volume. Kill HIGH, MID, LOW, then headphone cue | |
| Browse | Turn to scroll, push to load | Turn to shift key, push to reset it |
| Loop | Turn to halve or double, push for loop on/off | Turn to jump, or move an active loop |
| SYNC held + loop turn | Tempo, in bigger steps with the encoder pushed | |
| SYNC | Sync on/off | Make this deck the leader |
| Arrows | Nudge | Jump by the loop length |
| Eight pads | Hot cues 1-8, or 9-16 when openDJ shows bank B | Clear |
| PLAY | Play/pause | |

The eight pads are the four hot cue buttons, the two below them, REV and CUE.
So **REV and CUE are hot cues here**, not reverse and cue.

### Screens

- **Deck screens:** progress along the top, deck letter, title, key (Open Key),
  time left, a counter and the four beats of the bar. The counter gives the bars
  to the next drop, break or outro when one is within 16 bars, else the bars to
  the next 16. In a loop it shows the loop's size.
- **Middle screen:** both decks' waveforms, one bar across, with the master
  tempo between them. Bass is drawn as dots, mids and highs solid.
- **Effect screens:** one fader per knob, solid when on and dotted when off. A
  turned knob is shown large. Arrows show which way to turn to catch up.

### Lights

- Pads take the deck colour, or openDJ's part colours on bank B.
- PLAY pulses on the beat. SYNC blinks when this deck is out of tempo or beat.
- **Under-lights**, most urgent first: white blink in the last 30 seconds; green
  in a loop; a blink that speeds up from 8 bars before a drop, break or outro,
  solid in the last bar; otherwise the music in the track's key colour.

## Z1 MK2

Knobs, faders, CUE, EQ/STEMS and the deck switch work as in openDJ. Changed:

| Control | Does |
|---|---|
| FX 1 to 4 | Space, Dub Echo, Noise, Crush. Press again to return to the filter |
| Hold FX 1 or FX 2 | Pitch or Jet |
| FX ON held + FX 1 to 4 | Pick the effect for that channel only |
| FX ON | That channel's filter effect: tap to switch, or hold to have it only while held |
| FILTER | Beat FX: tap to switch, or hold to have it only while held. Held while the Beat FX is on, it switches every effect off |

### Screens

- **Side screens:** progress, the deck's waveform (one bar), then key, the
  countdown when one is coming, and time left. Turn a knob and its amount
  appears while the waveform moves up to make room. Cutting a band shrinks it in
  the waveform. In STEMS mode, or with no track, you see faders instead.
- **Middle screen:** the Mixer FX in use and the Beat FX.

### Lights

The under-lights follow the kick and hats in the key colour: they respond to the
EQ, dim when the fader is down and turn white on clipping. Buttons take the deck
or effect colour.

## X1 MK2

Decks A and B, effect units 1 and 2.

| Control | Does | With SHIFT |
|---|---|---|
| Effect knobs and buttons | Dry/wet and three effects | Buttons: next effect |
| Assign buttons | Send the unit to a deck | Units 3 and 4 |
| LOAD | Load the selected track | |
| Browse | Turn to scroll, push to enlarge the library | Scroll faster |
| Loop | As on the X1 MK3, also SYNC + turn for tempo | Jump or move the loop |
| Hot cues 1 to 4 | Set or play | Clear |
| FLUX / SYNC / CUE / PLAY | Slip, sync, cue, play | SYNC: leader. CUE: to start |
| Touch strip | Slide to nudge the deck last used | Touch to jump there |

The displays show the loop size and the strip shows the position in the track.

## Not tested yet

As of 30 December 2026:

- The latest X1 MK3 and Z1 MK2 screen layouts and the X1's music under-lights
  have only been run in a simulation.
- X1 MK2: loop sizes shorter than a beat on its displays.
- Original Z1: something odd with filter and cue has been seen, not yet pinned down.
- Decks C and D, and any system other than macOS.

## Credits

The screen font is [Spleen](https://github.com/fcambus/spleen) (BSD-2-Clause).
The screens' report layout comes from the MIT-licensed Encdr project.
