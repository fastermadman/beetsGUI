---
status: approved
approved: 2026-12-26
language: en
issues: [207, 160, 175, 182, 164, 156, 166, 172, 174]
---

> **Changed 2026-12-27 by [build-plan.md](build-plan.md):** the build order (section 6) is replaced. Signalsmith is the first stretcher. JUCE is tried before vst3-host for plugins. The X1 mk3 may not send SHIFT, so REV is held instead. Key colours may be shown as a setting.

> **Direction approved 2026-12-26** by FasterMadman: the Rust engine, `sets.db`, AGPL, and folding in #207 and #175. Grids and time signatures, the plugin plan and "Older ideas, kept" were added from the same answer and have not been read by FasterMadman yet. Design only: no app code, no issue opened or changed, no other design edited. Track names in the drawings are invented. Index: [README.md](README.md).

# Segue: one design for finding, mixing and playing

Segue helps a DJ find a transition they would not have thought of, trust it, shape it in seconds, and play it, at home or live. Mixtapes come first. Nothing here rules out playing live.

## The design in five decisions

| Decision | Approved | Strongest argument against |
|---|---|---|
| **1. The set** | A set stores *what follows what*, never clock times. The timeline and the live screen are two views of it | Freely placed clips, as in a DAW, feel more open. Here a free sound must be a layer |
| **2. The selector** | You hear candidates **in the mix**, over a loop of the playing track, and search for **phrases**, not only tracks | It depends on good beat grids. Without one, a track can only be heard alone |
| **3. The engine** | A new, small audio engine in **Rust**, in its own process. Python and beets stay for the library | A second language to maintain. MixStudio would give sound sooner |
| **4. Storage** | Sets live in their own `sets.db`, owned by the engine side. `segue.db` gets a copy of the track list | A fifth database, and a change to #160 |
| **5. The look** | Colour only ever means sound. White is your hand, grey is the plan | It drops today's gold accent |

## One set, from idea to gig

| When | What you do | What serves it |
|---|---|---|
| Tuesday | Start from one track you love. Its last 16 bars loop while you sweep other tracks over them | Explore |
| Tuesday, later | One join surprises you. You keep it, though it has no set yet | Keeper |
| Wednesday | Six tracks in a row. The third comes in too early, so you turn a loop from 2× to 4× | Timeline |
| Thursday | You ride the filter on the Z1 while it plays, then fix two points with the mouse | Hands, take |
| Friday | Bounce to a file with a tracklist | Same engine |
| Saturday, gig | The same set, with two ways out after track four. You stay in a loop because the floor wants it, and the rest waits | Play |
| Sunday | What you played is there as a take. The best join becomes a keeper | Take |

## 1. The core object

```text
Set    { places[], joins[], layers[], tempo: own | fixed }
Place  { track, parts[], ways_out[], note, pinned }
Part   { from, length, times }                         a loop is times > 1
Join   { a_at, b_at, length, match, tempo, lanes{} }   a_at and b_at are places in the music
Layer  { sound, at, times }                            a pad sound laid over the set
Take   { set version, every control move, every loop and jump }

Grid   { markers: [{sound position, step}], metres: [{from step, groups}] }     one per track
```

Every place and length is counted in the track's own steps (eighth notes), never in bars or seconds. Bars are how they are shown.

**Times are calculated, never stored.** A join says "bar 1 of B meets bar 97 of A". Where that falls in the mix follows from everything before it. So when you repeat four bars, what comes after moves because there was never a position to correct. That is the loop wish, solved in the data instead of by a command.

Four rules make it predictable:

1. **Each track pushes only itself and what is joined to it later.** Repeat a part of A before B enters, and B waits. Repeat a part after B has entered, and only A's tail grows.
2. **If the loop contains the entry point, B enters on the last round.** That is why a DJ loops.
3. **A pinned place does not move.** Loops before it fill the gap. If whole rounds do not fit, it says "2 bars short" and offers a shorter loop.
4. **Lanes belong to the join** and count from its start, so they move with it.

**Live is editing the set close to the playhead.** A loop pressed on stage is the same edit as one drawn on Wednesday, made while the music runs and applied on the next beat. Timeline and Play therefore never disagree. A gig runs on a working copy, so Friday's set is untouched and everything you did is kept as a take.

**A prepared set** is a line of tracks with a few sure joins, plus *ways out*: other tracks waiting at a place, each with its own join. That is prepared and still free.

### Grids: warp markers, changing tempo and other time signatures

A grid is a list of **warp markers**. Each says "this point in the sound is this step". Between two markers the tempo is steady. One marker and a tempo is an ordinary techno track. Many markers follow a live drummer or a track that speeds up. It is the same kind of grid, so nothing needs a special case.

- **Nudging moves the whole grid. Moving one marker bends only the two stretches beside it.** The rest of the track stays put.
- **A track that changes tempo is not forced straight.** The set follows the leading track, so it plays untouched, and the next track follows it through the join.
- **A corrected grid helps every set.** Joins and loops follow the music. Saved versions remember the grid they were made with, so an old version still sounds the same.

**A time signature is a way to group steps:** 4/4 is 2+2+2+2, 3/4 is 2+2+2, 6/8 is 3+3 and 7/8 is 2+2+3. It can change inside a track. Regrouping never moves sound.

**Mixing two time signatures** needs one choice per join, `match`:

| Match | Example | What you hear |
|---|---|---|
| **Beat to beat** (default) | 3/4 over 4/4 | Kicks together. The two 1s meet every 12 beats |
| | 6/8 over 4/4 | Beats together, 6/8 rolling in threes on top |
| **Step to step** | 6/8 into 3/4 | The eighth notes run on evenly while the beat changes |

The dial gives each ring its own bar lines and marks where the 1s meet. Repeat and Pin suggest loop lengths that end there. The mix is counted in the leading track's bars.

| | First version | Later |
|---|---|---|
| Warp markers | Add, move, delete. Traktor's grid as the start | Suggested by analysis (H) |
| Changing tempo | Plays, loops and joins | |
| Time signature | You set it, also partway through a track. Both kinds of match | Dial shows where the 1s meet (F). Detected (H) |

Grids stay in `segue.db`, in the `grids` table, with yours ranked highest. That table needs markers and metres added. Traktor 4 has [movable grid markers](https://www.digitaldjtips.com/reviews/traktor-pro-4-review/). How they are saved in the collection file, and whether it knows anything but 4/4, is part of check 2.

### What #207 asked

| Question | Answer |
|---|---|
| What a place holds | A track by its identity, plus title and sound signature. Moved or missing files keep their place, joins and notes |
| Keeping something still | **Pin** (a place in time). "Lock" keeps its Atlas meaning |
| Swapping | Hear the other track in place. Before you choose, see the new length and both joins |
| Undo | One ⌘Z per set, saved with it, so it survives a restart. One gesture is one step |
| Saving | Automatic. A version is made at every bounce, take, gig and "Name this version" |
| Rejected tracks | Not suggested again in this set. Listed under "Passed over", and can be taken back |
| Leaving Segue | A Traktor playlist can carry order. Joins, loops and lanes cannot. Not checked against Traktor's format yet |
| Starting | One track, a past set, or nothing. No page of questions |

## 2. The track selector

![Explore: the field, the dial and the set](segue/1-explore.png)

Atlas stays: the field, the eight, the locks, Lift, Hold and Breathe. What it lacks is sound in context.

**Hear the join, not the track.** The playing track loops its way-out phrase. Rest on a dot and that track comes in over it: on the beat, in tempo, with one bassline at a time. Move on and the next takes over at the next bar. You play your collection like an instrument. Space still stops it, and "Alone" plays the track by itself.

**The dial.** A loop is a circle, so it is drawn as one. The playing phrase is the inner ring, the candidate the outer, with beat 1 at the top. Turning the outer ring slips it by a bar, or by a beat with Alt. An encoder on the X1 turns the same ring. You see kicks line up and basslines collide.

**Phrases, not tracks.** Today's question is "which track follows?". The better one is "which 16 bars, anywhere, belong on top of these 16?" Each phrase gets a small fingerprint: its notes, how full each part of the spectrum is, how busy it is, its energy. Segue then looks for what fits *and* fills what is missing: chords over a drum passage, a hat pattern over a bare bassline. This is how it finds what you would not have thought of. Comparing one phrase with 140,000 others (about 10,000 tracks) took 3 ms in a test with random numbers, so it can follow your finger. Whether the results are musical is unproven (check 5).

**Theory you can act on.** Each line under the dial names a fact and, if something can be done, one button.

| Line | Based on | Buttons it can offer |
|---|---|---|
| **Notes** | The notes sounding in these bars, not the key label | Move to a drums-only part, shift B by a semitone |
| **Low end** | Bass in both tracks at once | Swap bass at bar 13 |
| **Tempo** | Stretch needed, and what key you will actually hear | Half or double time, let pitch follow |
| **Energy** | The curve | None |

The first line matters most: **where a phrase is drums only, no key can clash.** One key per track can never tell you that. When notes cannot be read, it says so and falls back to the key from Traktor.

### The ideas from APU Harmonic DJ

| Idea | Verdict |
|---|---|
| Path on a wheel | **Partly.** The last tracks are a trail in the field, which is the wheel unrolled. A small wheel becomes the set's cover. As the main view it hides time, tempo and energy |
| Six modes | **By another road.** D dorian has the notes of C major. Comparing notes catches that with no mode label, which is the unreliable part on techno. You can still name a mode yourself |
| A key for each half | **Better:** one per phrase, at the join |
| Gems | **Yes**, as keepers: a rated, one-way join, stored whole. Drawn as a line in the field, and it outranks theory |
| Search with a chord | **Yes, later.** Hold a chord over the loop, and dots that share its notes stay lit |
| Weakest first | **For showing, not for choosing.** The weakest join is marked and opens first. As the rule for Fill the gaps it changed little: 41 sets from random collections of 60, 150 and 400 tracks, median weakest join 55 to 60 against 56 to 59 today. The locks already do the work, so `atlas.md` stays |
| Lock and regenerate | Already in Atlas |

The map of the whole collection comes later, as "zoom out".

### From must-plays to a set

Added 2026-12-26 at FasterMadman's request; not yet read by them. They confirmed that "storylines" means the energy curve templates in the [`Curves` mockup](artifacts/mockups/Curves.html).

Atlas fills a set from one track, adding at the end. But a set often starts as a handful of tracks you have to play, in no order. **Fill the gaps** should take that handful.

1. **Collect.** "Must play" on any track puts it in the set's pile. The pile has no order. It is not a pin (a place in time) or a lock (a limit on suggestions).
2. **Pick a length and an arc:** Slow burn, Peak plateau, Waves, Journey, Sunrise, Afternoon open air, Closing, Party, or your own line.
3. **Compare.** Segue orders the pile and adds tracks to bind it. You see up to three routes, each a different arc drawn with its tracks on it: your must-plays solid, the added ones dashed, the weakest join marked. Change any route's arc and only that one is worked out again. Point at a track to hear it.
4. **Choose.** Nothing enters the set until you pick a route. Then swap, pin or remove as anywhere else. Fill again keeps your must-plays, what you kept and what you pinned.

Rules:

- **A must-play is never dropped or swapped out.** Locks limit what Segue adds, so a join between two must-plays may break one. It is marked, and Segue says what kind of track would bridge it.
- **Tracks already in the set keep their order.** Must-plays go between them. This widens "your own tracks never move" in `atlas.md`: the pile is not yet in the set, so ordering it moves nothing.
- **Too much for the length** is said plainly, with the length the pile needs.
- **Arcs differ only where energy is marked.** Atlas never guesses energy, so on an unmarked collection the routes come out nearly the same. The screen says how many tracks are marked and offers to mark the pile first. Phrase analysis (H) would later fill the rest. Routes that share most tracks are shown as one.

Not tried: whether a search over whole routes stays quick and varied when it must also order the pile. The route search in `atlas_route.py` today only adds after the tracks you have, and knows three of the arcs.

## 3. Loops, markers, pads and hands

![Timeline: a loop, a pin, and lanes from hand and plan](segue/2-timeline.png)

| Action | Mouse and key | On hardware | You see | Way back |
|---|---|---|---|---|
| **Repeat** a part | Select bars, **R** | Press loop encoder | Rounds fold out, the rest slides | ⌘Z |
| **More or fewer rounds** | Drag 4×, or [ and ] | Shift and turn loop encoder | Where the next track lands: "chords, 145" | ⌘Z |
| **Pin** a place | **P** | Shift and Sync | A pin. Loops before it fill up to it | P again |
| **Slip** a track | Drag, or , and . by bar | Shift and turn browse encoder | Ring and waveform turn together | ⌘Z |
| **Set the 1** | "This is 1" on a beat | Shift and Cue, tapped on the 1 | Grid jumps, every set using it is listed | ⌘Z |
| **Nudge the grid** | Alt with , or . | Hold Cue, turn loop encoder | Lines slide over the kicks | ⌘Z |
| **Warp marker** | **W**, then drag it | None | A handle on the beat. Tempo on each side | Delete, ⌘Z |
| **Time signature** | Click "4/4" by the bar number | None | Bar lines regroup | ⌘Z |
| **Marker** | **M** | Shift and hotcue | A named flag on a phrase | Delete, ⌘Z |
| **Grab to pad** | **G**, or drag to a pad | Hold pad, press loop | Pad takes the colour of its sound | ⌘Z, old pad returns |
| **Lay a pad in the set** | Drag from pad to timeline | Play it during a take | A layer under the tracks | ⌘Z |
| **Draw** a lane | Click and drag points | None | Grey line turns white | ⌘Z |
| **Record hands** | **T** | Any fader or knob | White line over the grey plan | ⌘Z. The take stays |
| **Swap, insert, remove** | Drag. Alt and arrows | Browse, press | Both joins, new length | ⌘Z |
| **Keep a join** | **K** | Hold browse encoder | A line in the field | K again |

No key collides with Atlas (L, H, B, N, 0 to 5, arrows, Enter, Delete, Space, Esc). Every drag has a key.

**Markers.** Segue proposes them only on phrase borders: where drums start, where bass arrives, where chords begin, where it thins out. You can move or refuse each one. Traktor cues appear beside them.

**Beat 1 is the foundation.** A grid that is 0.01 BPM wrong drifts 29 ms in six minutes, clearly audible in a blend. So every grid shows its state: *yours* (corrected in Traktor or here), *steady*, *changing*, or *none*. A track with no grid can be played, but not looped by bars or mixed on the beat.

**Pads hold a reference** to track and bars, not a copied file. "Element" means low, mid or high at first, split by filters, so a grabbed bassline brings some kick along. True separation (#172) comes later. Colour runs from red (low) through amber and green to blue (high), on the Launchpad too. Words and position carry it too, so colour is never the only sign.

**Hands and plan.** Each control is in one of three states: it follows the plan, it is in your hand, or it waits to be picked up. Faders on a Z1 have no motors, so after a jump the screen says "turn up to pick up" and nothing leaps. Esc goes back to the plan over one bar.

### Each controller

The gear always drives the join you are looking at, at home and live. Stopped, a knob only lets you hear. It writes when **T** is on.

| Device | Job | What was found |
|---|---|---|
| Z1 mk1, mk2 | Volume, EQ and filter for A and B. Headphone cue | mk1 is a [four-channel sound card needing no Mac driver](https://manual.mixxx.org/2.4/id/hardware/controllers/native_instruments_traktor_kontrol_z1), main on 1-2, headphones on 3-4. For mk2, [users say the same](https://community.algoriddim.com/t/traktor-z1-mk2-official-support/31683?page=3), and there are [complaints about cue routing](https://community.native-instruments.com/discussion/49881/z1-mk2-headphone-issues) |
| X1 mk2 | Loop, slip, markers. Touch strip bends tempo | MIDI, messages editable in Controller Editor |
| X1 mk3 | The same, with encoders for bending | [MIDI messages are fixed and Controller Editor is not used. Lights stay blue. No sound card](https://cdm.link/traktor-x1-mk3-hands-on/) |
| Maschine mk3 | 16 pads, 8 knobs for effects | MIDI first. Its screens need direct USB, later |
| Launchpad Mini mk3 | The next 64 phrases. Press one to jump, two to loop between | [Full colour](https://support.novationmusic.com/hc/de/articles/360000777685-Launchpad-Comparison) |

- **Every device has a [MIDI mode](https://support.native-instruments.com/support/solutions/articles/69000880031-native-instruments-switching-your-controller-to-midi-mode).** The devices [dropped from Controller Editor](https://support.native-instruments.com/support/solutions/articles/69000880035-my-native-instruments-controller-does-not-appear-in-controller-editor) are Audio Kontrol 1, Kore 1 and 2, and Rig Kontrol 3 and not yours.
- **MIDI first** also because Native Instruments [was sold to inMusic](https://www.musicbusinessworldwide.com/native-instruments-acquired-by-inmusic-owner-of-akai-and-moog-three-months-after-entering-insolvency/) this year.
- **Ordinary MIDI has 128 steps.** Enough for volume and EQ once smoothed. Tempo therefore comes from encoders or the screen, never from one 128-step fader.
- **Use one Z1 as the sound card,** the other only as a controller. Two sound cards mean two clocks.

## 4. The engine

```text
  Window (web view)  <-- positions, meters --  ENGINE (Rust)  --> sound card
        |            --------- edits ------->  sets.db        <-- MIDI, lights
        |                                         |  shared memory
        +--> Python: beets, analysis, segue.db    +--> plugin helper process
```

**One engine for timeline, listening, bounce and live.** They run the same code on the same set. Only the clock differs: the sound card's, or as fast as possible for a bounce.

**Why native.** With 256-sample buffers at 44.1 kHz, new sound is due every 5.8 ms, and one miss is a click. Python can pause longer than that by itself, and a web view gives no control of a second output for headphones. That deadline is the need `ui-stack.md` asked for before using Rust. Rust is for the engine only.

**Six rules that keep live possible from day one:**

1. The audio thread never waits: no locks, no memory allocation, no disk, no Python, no plugin.
2. An edit builds a new plan beside the old one, and they switch between two buffers.
3. Tracks are decoded into memory before they are needed (about 130 MB for six minutes). A drive can be pulled out mid-set.
4. MIDI goes straight to the engine, never through the window.
5. The music outlives the window, Python and any plugin.
6. EQ and filter at centre are bypassed exactly, as key lock is. Otherwise they colour the sound too. Native Instruments says [one of its own EQs shifts phase when centred](https://support.native-instruments.com/support/solutions/articles/69000879514-does-traktor-change-the-sound-of-my-tracks-).

### Key lock that stays out of the way

You are right about 0 %: the same page says artefacts can still occur there with key lock on.

| Situation | What happens |
|---|---|
| Tempo at 0 % | Engine bypassed. Bit for bit the file, if the sound card runs at the file's rate |
| Bending, nudging, following a slightly drifting grid (up to 0.3 %) | Pitch follows, like vinyl. That is 5 cents, about the limit of what people hear |
| Tempo moves | Speed changes at once by resampling. The pitch correction, already running silently, fades in over 20 ms |
| Tempo returns to 0 % | The corrector runs on until its output lines up with the file, then fades out over 20 ms |

**Live gives no warning, but the file does.** Only the tempo is unknown. The audio ahead is on disk, so the corrector can be kept warm.

The way back is the risky one, so I measured it on synthetic music with Rubber Band, run offline, at three tempos and four return points:

| Rubber Band | Difference from the file at 0 % | Fade straight after the return | Fade 0.25 s after |
|---|---|---|---|
| R3 (best quality) | −49 dB, so not identical | Level dips about 4 dB, bass can be out of phase | No dip |
| R2 (lighter) | −87 dB | Dips up to 0.3 dB | No dip |

So **waiting a quarter of a second before letting go** may be all it takes. Real music, live mode and your ears are still untested.

**Choice of stretcher:** Rubber Band R3 to start. [timestretch](https://docs.rs/crate/timestretch) and [Signalsmith Stretch](https://docs.rs/crate/signalsmith-stretch/0.1.3), both MIT, compete in the listening test.

**Tempo of a set:** by default each track plays at its own speed, and tempo moves only around joins. That keeps key lock off most of the time. "One tempo throughout" is a setting.

### Plugins

Yes to VST, in a helper process. Audio passes through shared memory. If the helper is late or crashes, that block plays without the effect, faded, and the music goes on: "Plugin stopped. Playing without it." Its window opens in the helper too.

**Your plugins are the effects.** Segue builds only volume, EQ and filter, because the Z1 needs them. Gates, echoes, reverbs and special filters are plugins, and any plugin should work, not a fixed list.

| Place | For | Example |
|---|---|---|
| On a track | Transitions. Any parameter can be drawn as a lane or put on a knob | Effect Rack, a gater |
| Shared send | Tails that ring on after the track is gone | Raum, Supermassive |
| Master | The whole mix | Limiter |
| **Headphones only** | What you hear, **never in the bounce or on the speakers** | Headphone Lab |

- **Plugins get the mix's tempo, position and time signature**, so a gater stays on the beat through a tempo change.
- **Settings are saved with the set.** If a plugin is missing on another Mac, its place and settings stay, and the track plays without it.
- [Headphone Lab](https://support.beyerdynamic.com/hc/en-us/articles/24729684986524-Which-plug-in-formats-are-supported) and [Supermassive](https://valhalladsp.com/?p=168069) come as VST3 and Audio Unit, and [Soundtoys](https://www.toolfarm.com/?p=87088) added VST3 in 5.3.8. Raum's formats were not checked.

VST3 first, since [its SDK became MIT in October 2025](https://www.soundonsound.com/news/steinberg-adopt-mit-license-vst3). [vst3-host](https://docs.rs/crate/vst3-host/latest) (MIT) already runs plugins in a separate process on macOS. [Summoner](https://github.com/shiehn/summoner-plugin-host) (MIT) adds Audio Units. Both are young. Pedalboard is no longer needed.

### Build or borrow

**Build the engine, borrow the parts.** MixStudio (MIT) is the best donor: beat maps, grid tools and importers. As a base, its screen code would be replaced and its model is one clip per song, while ours is parts, joins and live edits. GlideMix and MixCanvas stay references, for the reasons in the research notes.

### Checks on your Mac

A MacBook Air M4 with 16 GB.

| # | Check | Pass | If it fails |
|---|---|---|---|
| 1 | **Key lock by ear.** Three tracks, three stretchers, blind | You pick the switch in at most 14 of 20 tries. 0 % is bit-exact | Next stretcher, or switch only between beats |
| 2 | **Grids.** 20 tracks with Traktor grids against our decoding, MP3 and M4A included | Median under 5 ms, none over 10. Markers in tempo-changing tracks come across | Correct per format (#137) |
| 3 | **Gear.** Both pairs, Maschine and Launchpad at once. A MacBook Air has two USB ports, so on a powered hub | Every control arrives. Pad to sound under 15 ms. Cue works on 3-4 | Fewer devices |
| 4 | **Endurance.** Four tracks with key lock, eight pads, 60 minutes, during a beets import, on battery. The Air has no fan, so the last half hour counts most | No dropouts. Under 2 GB of memory. Slowest buffer under half its deadline | Lighter stretcher, larger buffer |
| 5 | **Phrases.** Your own past transitions against random ones | Yours rank higher in 70 % | Keep track-level ranking |
| 6 | **Plugins.** Your four, plus a gater | They load, open, stay in time, and the music survives when one is killed | Audio Unit version, or that plugin only when bouncing |

## 5. Visual direction

![Play: the dial, pads, and what your hands hold](segue/3-play.png)

- **Colour belongs to the sound.** Hue is where it sits, low to high, the same in waveforms, dots, dial and pads. No button is coloured.
- **White is your hand, grey is the plan,** so you always see who is in charge.
- **The dial is the signature.** It sits in Explore and Play, and is what your encoder turns.
- **Few frames, large type, one filled button per group.** Readable at arm's length in the dark.

Worked out for every screen in [look.md](look.md) (draft, #233), which adds a light theme and one exception for key colours. Drawings: [screens.html](segue/screens.html). Text needs room for words 40 % longer (#184).

## What Altitude, Depth and Range changed

**Altitude** cut the free clip timeline, the 0 to 100 score, mode labels and a separate live session.

**Depth** found the quarter-second rule, the fixed X1 mk3 messages, drums-only passages, and that weakest-first hardly matters here.

| Range: field | What it changed |
|---|---|
| Video editing | Ripple and pin (rules 1 and 3) |
| Samplers | The phrase as the unit for search, loops and pads |
| Instrument design | The dial: an encoder turns something round |
| Spreadsheets | Times are calculated, not entered |
| Theatre cue sheets | Ways out, and hands over plan |
| DAWs | Lanes and takes, but no copy and paste |
| Map and game interfaces | Nothing beyond what `atlas.md` already took |

## 6. Build order

**First version: a real mixtape.** Pick tracks in the Atlas test page, or by search. Traktor's grids place them, and you can correct them with warp markers and time signatures. Set joins, loops, volume, EQ and filter lanes. Bounce to WAV or FLAC with a tracklist. It has no analysis, MIDI, pads or plugins. **Plugins are the next thing after it.** **Done when** you have made a 30-minute mixtape you would send to a friend.

Proposed issues, none opened:

| # | Issue | Model, effort | After |
|---|---|---|---|
| A | Check 1: key lock by ear, with a small player | Opus, medium | |
| B | Checks 2 and 3: grids and gear | Sonnet, medium | |
| C | Engine core: play a set with warp markers, joins, lanes, key lock, bounce | Opus, high, then medium | A, B |
| D | Set model: parts, joins, grids and time signatures, ripple, pin, undo, versions, `sets.db` | Opus, medium | |
| E | Timeline screen, with loops, lanes and the grid editor. **First version ends here** | Sonnet, medium | C, D |
| K | Plugins: track, send, master and headphones (check 6) | Opus, medium | E |
| F | Explore: hear candidates in the mix, the dial, keepers, new look | Sonnet, high | E |
| G | Hands: MIDI, pick-up, takes, lights | Sonnet, medium | E |
| H | Phrase analysis: markers, grids, time signature, notes, spectrum, energy (check 5) | Opus, high | C |
| I | Phrase search and theory buttons | Sonnet, medium | F, H |
| J | Pads: grab, play, lay in the set, colours | Sonnet, medium | G, H |
| L | Play: working copy, ways out, endurance (check 4) | Opus, medium | G |
| Later | Maschine screens over USB, stems, whole-collection map, chord search | | |

D has no sound in it and can start now. K, F and G form the second version, H to J the third, and L is live.

### What earlier plans become

| Earlier | What happens |
|---|---|
| "No live VST host", "MIDI parked" (#164, #175) | **Change.** #175 is absorbed by C and K, and closes when they are done |
| `mixtape-render.md` | **Keep** bars not seconds, lanes, templates, loudness report and null tests. **Replace** the Python renderer, the 1 to 3 s wait and the browser draft sound. Mark as superseded |
| Atlas (#203, #204) | **Keep** the approved rules. The strip becomes the set, and Listen gains "in the mix" |
| #207 | **Folded in.** It closes when D and E are done |
| #160 | **Change:** `sg_set` becomes a searchable copy of a set's track list. Order and joins live in `sets.db` |
| `ui-stack.md` | **Change** "no Rust now" to "Rust for the engine". Keep Preact for new screens |
| #182 (Tauri, Svelte, FastAPI) | **Wait.** The engine works with either window. Rewriting a working backend gives the DJ nothing |
| #168 | **Keep 1 to 5** for what you set by hand. The finer curve comes from phrases |
| #156, #173 | **Merge** into H |
| #165 | **Keep**, with phrases as a kind of segment |
| #166, #167 | **Narrow:** notes per phrase first. Coloured key band and chord names wait |
| #172 (stems) | **Stay parked** until J is in use. The licence of the usual model's weights is unclear |
| #174 | **Decided: AGPL.** Rubber Band's free licence fits |
| #157 | **Change:** the length is now exact, not estimated |
| #137, #158, #161, #169, #170, #171, #183 | **Keep.** #137 also gets check 2 |

### Older ideas, kept

Nothing is thrown away. Each idea has a place, or is parked with a reason.

| From | Idea | Where it lands |
|---|---|---|
| #207 | Notes, copying a set, a gap on purpose, keeping a sequence together, "this one at midnight" | D and E |
| #207 | Comparing two versions, ways out | L |
| #175, `mixtape-render.md` | Bass swap, filter fade, long blend, cut on the one | E, as starting points you can edit |
| | Echo out, reverb throw | K, with your own plugins |
| | Match key, pitch lane, half and double time, meet in the middle, one tempo throughout | C and E |
| | Loudness report, gain per track, tracklist | C |
| | Plugin windows, saved plugin states | K |
| Atlas and the vision | Compass, the eight, curves and curve templates, Fill the gaps, vinyl mode | F |
| 2026-12-26 | Must-plays ordered and bound into a set, compared across arcs | F |
| | Map of the whole collection, more like this | After H |
| #164 | Set diagnosis, Camelot on covers | Their own issues, unchanged |
| | Key band, chord sections, energy 1 to 10, stems | Parked until H shows what the sound can tell us |
| #207, `SetBrief` | A page of questions before you start | Parked. Starting from one track is faster |
| `mixtape-render.md` | Approximate draft sound in the browser | Parked. The engine plays the real thing at once |

## Not verified

- Nothing was run on a Mac, with your gear, your music or real plugins. The numbers come from synthetic sound and random collections.
- No donor app was built. What is said about them comes from the project's research notes.
- Warp markers and mixed time signatures are designed on paper only. No sound was made with them.
- Z1 mk2 in MIDI mode, NI screens and two pairs at once are untested. The OG Control page could not be opened.
