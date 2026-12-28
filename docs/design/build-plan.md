---
status: approved
approved: 2026-12-27
language: en
issues: [235, 150, 151, 164, 221, 139, 140, 182]
---

> **Approved 2026-12-27** by FasterMadman. Written for #235. How it is built: [docs/building.md](../building.md). It says what to build on and in what order. *What* Segue is stands in [segue.md](segue.md), how it looks in [look.md](look.md). Index: [README.md](README.md).

# Segue build plan

Segue is built in three milestones, split into thirteen smaller ones. Each ends with something you can use or hear. A last one, Share it, waits until Segue is stable. The new app grows beside today's page, so nothing you use now stops working on the way.

## Your answers, 27 December

| Question | Your answer | What it means here |
|---|---|---|
| Is the look approved? | Yes, direction A | Screens can start |
| The three smaller choices in PR #234 | Yes to all | Key colours are the one exception to "colour means sound", off at first. Black is your hand in the light theme. Preferences is a screen |
| Key colours | Built from the start | The 24 colours are tokens in the first issue. The switch comes with the Library in 1a |
| Building it right the first time | Yes, with reuse only where it is worth it | Rules and the checks behind them come before any screen |
| Build beside today's page? | Yes, and keep the old one for reference | Nothing is deleted until the new app does everything and you say so. It stays in git after that |
| Which window? | The existing one, if it makes the build faster | It does: it is written. Tauri waits |
| Explore or recording hands first? | Explore | Explore is 2c, and hands with the X1 are 2d |
| Should others install it? | Not until it is stable | Signing, Tauri and the guide for new users move to **Share it**, last and without a date |

## The whole order on one screen

| | Milestone | When it is done, you can | You check on the Mac | Engine tests alongside |
|---|---|---|---|---|
| **1** | **Library** | | | |
| 1a | See and hear | Browse your real collection in the new look, and see each track's waveform while it plays | Your library opens, scrolls and plays | 1 key lock, 2 grids, 3 gear, 5 drawing |
| 1b | Add music | Drop a folder in and answer only what Segue is unsure of | One real import, on copies | 4 and 6, on a two-deck test page you can play with |
| 1c | Tag it | Mark words and energy with one key, and play the tagging game | An evening of twenty cards | |
| 1d | Fix and find | Fix, convert, clean up and undo. Save collections and fill playlists | One fix, one undo | |
| 1e | Only Segue | Do everything in the new app | Two weeks without opening Old tools | |
| **2** | **Mixtape maker** | | | |
| 2a | Hear a set | Put tracks in a line and hear them mixed, on the beat | A 5-track set | 7 plugins |
| 2b | First mixtape | Loop, jump, slip, draw volume and EQ, correct grids, save the mix as a file | **A 30-minute mixtape you would send to a friend** | |
| 2c | Explore | Hear candidates inside the mix | One join you would not have thought of | |
| 2d | Hands | Mix with two decks on the X1 and Z1, and record what your hands do | Record a join, then fix it | |
| 2e | Plugins and phrases | Use your own plugins, and search by phrase | Your four plugins and a gater | |
| **3** | **Live** | | | |
| 3a | Play a gig | Play a prepared set, leave it and come back | 60 minutes on battery | |
| 3b | Pads and looper deck | Take bars from a track and play or place them as a loop | A set with layers | |
| 3c | Stems | Separate drums, bass and voice | | |
| **Later** | **Share it** | Give the app to a friend | One person who isn't technical tries it | 8 signing |

**What moves.** [segue.md](segue.md) and #221 made the 30-minute mixtape the *first* version. It is now 2b, after the library. The cost: you wait longer before Segue makes a mix. The tests alongside milestone 1 pay for that, because the engine's hard questions are answered before its code is written.

**How you pick tracks before Explore:** from the Library, by search, or by giving must-plays and letting Segue order them (2a). Explore then adds hearing each candidate over the track that is playing. The X1 comes a step later as the price.

**What milestone 1 must not close off for live:** the engine is its own program from its first line, controls go through one list of actions, and a set never stores clock times.

## Which language each part is in

Not everything besides beets becomes Rust.

| Part | Language | Why |
|---|---|---|
| Library, import, tags, Traktor, `segue.db` | Python | beets is Python. The code works and has 23 test suites |
| Everything you see | TypeScript | It runs in the Mac's own web view |
| Sound, sets, controllers, waveforms | Rust | No pauses while music plays |
| Window | Python, already written | PR #136. Tauri, in Rust, can replace it when Segue is shared |
| Plugin helper | C++, or Rust if test 7 allows | Plugins are made for C++ |

### Keeping three languages in step

Each kind of data is defined in one place, and the others are made from it or tested against it.

| What crosses | Defined in | The others |
|---|---|---|
| Sets, edits, engine messages | The Rust code | TypeScript types are generated |
| Tracks, grids, cues, waveform files, jobs | One folder of JSON Schemas, `contracts/` | TypeScript types are generated. Python and Rust must both read the same example files in the tests |

- **A test fails** if a generated file is out of date, or if one language reads an example differently.
- **The engine never opens beets' database.** When a track is loaded, Python hands over one card: file, sound signature, grid and cues.
- **Python never handles sound as it plays.** It starts the waveform program, which writes finished files.
- Each format carries a version number, so an old file is recognised and made again.

### How Python runs

Python is **its own local process**, started and stopped by the window. It is not only an indexer, because importing and tagging happen while you use the app.

| | Python comes from | Rust parts |
|---|---|---|
| Now, on your Mac | Your pipx install of beets | Built by the start script |
| Share it | A complete Python inside the app, about 220 MB installed in the spike (PR #187) | Inside the app, signed |

Today, in PR #136, server and window are still one process. #194 separates them in 1e, because a force quit can otherwise leave a conversion running, and two copies of the app can change the same library.

## Choice 1: how the new app grows

**Beside, not inside.** The new app lives at `/`. Today's page moves to `/old` unchanged and opens from the sidebar as "Old tools". When a new screen covers an old one, that part is no longer needed. In 1e the page is deleted, once you say so.

| | Split the page first (#139, #140 today) | New app beside it (proposed) |
|---|---|---|
| Lines moved before anything new shows | About 3,500 | 0 |
| Old tests | Rewritten for new navigation | Change one address |
| Glue code | A bridge, and facades for player and jobs | None. Both read jobs from the server |
| Price | | Music stops when you open Old tools, and that page keeps its old look |

What stays from [app-shell-140.md](app-shell-140.md): the places, hash addresses, views that stay alive, macOS 13 as the oldest, and opening on Add music the first time.

**Strongest argument against:** two pages can live side by side for years. The guard is 1e: milestone 1 is not done while `/old` exists.

## Choice 2: the tool for the screens

I built the same small screen in all three and planted five mistakes: a misspelled field, a misspelled function, a wrong type, a missing value and an invalid edit to a set.

| | Preact + htm + signals | **Preact + TypeScript + Vite** | Svelte 5 + Vite |
|---|---|---|---|
| Planted mistakes found before running | 3 of 5 | **5 of 5** | 5 of 5 |
| Build step | None | Yes, 0.1 s here | Yes, 0.1 s here |
| Size sent to the page | Not measured | 8 KB | 15 KB |
| Last release | htm: April 2022 | December 2026 | December 2026 |
| Special for it | Runs as written | Ordinary TypeScript files | Styles and animation built in. Own file format |

**Pick: Preact, signals, TypeScript and Vite,** as `ui-stack.md` drafted. Sonnet will write most screens, so mistakes caught by a machine matter more than avoiding a build step. The types for sets are generated from the Rust code, so an edit the engine does not know cannot be written by mistake. The waveform, the line and the dial are own canvas drawings, where the framework matters little.

**Strongest argument against:** Svelte needs less code, and has the cover animations the design asks for built in. The gap is small. If Preact disappoints in 1a, switching then costs one screen.

One script will fetch, build and start the app, so you still paste one command. No Tailwind: `look.md` has its own tokens.

## Choice 3: the window

| | pywebview (PR #136) | **Tauri 2** |
|---|---|---|
| State | Written and tested, waits for your Mac | 42 lines in the packaging spike |
| Web view | WKWebView | The same |
| Signing, disk image, updates | To be built | Tools exist |
| Force quit during a conversion | Leaves `ffmpeg` running (PR #187) | Stops within 5 s, because the server was its own process |

**Pick: the window from #136, for as long as only you use Segue.** Tauri is looked at again in Share it, where its tools for signing and updates matter. The page talks to the window through one small file with four functions: choose a path, drop files, notify, and "am I in the app?". So a later switch touches that file and the window, not your screens.

**Strongest argument against:** if you share Segue later, about 380 lines of window code are replaced. They are already written, and waiting for Tauri would give you nothing now.

## Choice 4: open source for sound and pictures

"Checked" means version and licence read from the package registry on 27 December. "Tried" means I ran it here, on Linux.

| Need | Use | Licence | Version | Role | Checked |
|---|---|---|---|---|---|
| Decoding | [Symphonia](https://crates.io/crates/symphonia) | MPL-2.0 | 0.6.1, Aug 2026 | Build on | Tried, one fix needed, see below |
| Sound card | [cpal](https://crates.io/crates/cpal) | Apache-2.0 | 0.18.2, Aug 2026 | Build on | Checked |
| Key lock | [Signalsmith Stretch](https://crates.io/crates/signalsmith-stretch) first, [Rubber Band](https://crates.io/crates/rubberband) as the other | MIT; GPL-2.0-or-later | 0.1.3; 0.1.7 | Build on, swappable | Signalsmith tried |
| Other sample rates | [rubato](https://crates.io/crates/rubato) | MIT or Apache-2.0 | 5.1.1, Dec 2026 | Build on | Checked |
| Controllers | [midir](https://crates.io/crates/midir) | MIT | 0.11.2, Nov 2026 | Build on | Checked |
| Beats and bar starts | [beat-this](https://crates.io/crates/beat-this) | MIT | 1.1.0, Oct 2026 | Build on, in 2e | Read. Its small model is 10 MB, the full one 83 MB |
| Loudness | [ebur128](https://crates.io/crates/ebur128) | MIT | 0.1.11, Oct 2026 | Build on | Checked |
| Plugins | [JUCE](https://juce.com), else [vst3-host](https://crates.io/crates/vst3-host) | AGPL-3.0; MIT | 0.12.0, Dec 2026 | Test 7 decides | Read |
| Controller numbers | [Mixxx](https://mixxx.org) mappings | GPL, "or later" not confirmed | | Read the numbers, copy no code | Not opened |
| Beat maps, importers | MixStudio | MIT | 0.30 beta | Borrow parts | Source read earlier |
| Key | Your file tags and Traktor first | | | Own engine only if #137 shows a need | |
| Waveforms | **Own**, about 300 lines (a guess) | | | Write | See below |
| Long tables | [TanStack Virtual](https://www.npmjs.com/package/@tanstack/virtual-core) | MIT | 3.22.2, Dec 2026 | Build on | Checked |

All of these fit AGPL, if Mixxx is only read.

**Changes from `segue.md`:** Signalsmith goes first, as #209 already says. JUCE comes before vst3-host for plugins: it hosts both VST3 and Audio Units. vst3-host is six months old and its page says nothing about latency. In a separate helper program, C++ does not touch the rest. *Against JUCE:* a large library and a second build system. That is why it is a test and not a decision.

### Waveforms: why not wavesurfer.js

It is alive (8.1.7 came on 26 December), BSD-licensed, and can colour by frequency. But it draws one player's file. Segue draws the same sound in table rows, covers, the player, two scrolling decks and a timeline with loops. Its drawing would have to be replaced, and the drawing is what we came for.

**One decoder for the sound, the waveform and the grid.** I made one test track in six formats and compared where the sound starts:

| Format | Symphonia against `ffmpeg` |
|---|---|
| WAV, AIFF, FLAC, ALAC, MP3 | The same sample |
| **AAC in M4A** | **1,024 samples (23 ms) late** |

23 ms is an audible double kick in a blend. Traktor adds one more: for about 6 % of MP3 files it starts [26 ms differently](https://dj-kb.readthedocs.io/dj_collection_converters/) from Rekordbox, depending on a tag in the file. That page gives a rule for telling which. So the program that makes waveforms in 1a uses the engine's decoder with both corrections, and test 2 proves it on your files. That is the first Rust in the app, and it cannot interrupt music.

- **What is stored:** a small overview of every track (about 4 KB, 42 MB for 10,412 tracks). Full detail is about 216 KB, so it is kept only for tracks in sets and those opened lately.
- **Time:** ALAC was slowest at 310 times real speed on one core. 10,412 tracks of 6 minutes is then about 3.5 hours of one core for decoding alone, in the background.
- **Drawing:** as online maps do, in tiles drawn once and then moved.

## Choice 5: the engine

[segue.md](segue.md) section 4 stands. Four things are added.

**Jumps with key lock.** A stretcher needs to hear a little music before it sounds right. At a jump that music has not been played, but it is in memory. So a second stretcher is made ready at the landing place and takes over with a 5 ms fade. I measured getting Signalsmith ready at 200 places: usually 1.2 ms, at worst 2.4 ms, on this machine. The limit for a 256-sample buffer is 5.8 ms. The next loop round is always known, so it can be prepared off the sound thread. A sudden jump can wait for the beat, or start with pitch following for a moment. How it *sounds* is test 4.

**The screen guesses between messages,** as online games do. The engine sends "at this moment I was here, at this speed" when something changes, and once a second as a check. The page works out every frame itself. Level meters can't be guessed, so they are sent about 30 times a second.

**What moves is drawn on its own.** Playheads, waveforms, meters and the dial each have their own canvas, drawn once per frame straight from the engine's last message. They never go through the state of the screen, so the table and panels are not redrawn while music plays. Test 5 counts that.

**The engine has its own door.** Page and engine talk over a local socket with the same Host and Origin checks as the server, plus a secret made at start. Otherwise any website you visit could press play.

**All plugins share one helper program.** Ardour's developers [warn](https://ardour.org/plugins-in-process.html) that one process per plugin costs too much switching, about 30 µs each way by their estimate. One round trip per buffer for all plugins costs about 1 % of a 256-sample buffer.

### Engine tests

They run beside milestone 1. If one fails, the plan changes before the engine is written.

| # | Test | Pass | If it fails | When |
|---|---|---|---|---|
| 1 | **Key lock by ear,** round 2 (#209), Signalsmith and Rubber Band | You pick the switch in at most 14 of 20 | The other, or switch only on a beat | 1a |
| 2 | **Grids** (#210): 20 of your tracks, all formats | Median under 5 ms, none over 10, after the corrections above | A correction per format | 1a |
| 3 | **Gear** (#210) | Every control arrives. Pad to sound under 15 ms. Cue on outputs 3-4 | Fewer devices, or direct USB later | 1a |
| 4 | **Loops and jumps** with key lock on, from 1/8 beat to 32 bars | At 0 % each round is the file bit for bit, outside 5 ms at the seam. Ready within half a buffer (2.9 ms) in 999 of 1,000. You hear no click | Jumps only on the beat, or pitch follows for a moment | 1b |
| 5 | **Drawing** in the Mac's web view: two moving waveforms and the long table | Under 1 % of frames later than 20 ms over 5 minutes. Picture and sound within 17 ms. Table and panels redrawn 0 times while playing | Simpler waves, then WebGL | 1a, on a small page |
| 6 | **No dropouts:** two decks with key lock, 30 minutes, during an import | None. Slowest buffer under 2.9 ms | Larger buffer | 1b |
| 7 | **Plugins:** your four and a gater, in JUCE and vst3-host | They load, open and stay in time. Killing the helper does not stop the music | Audio Unit version, or only when saving the mix | 2a |
| 8 | **Signing:** Python, `ffmpeg` and the Rust parts, sent to Apple | Opens on another Mac without a blocking warning | Stop and rethink the package | start of Share it |

Tests 4 and 6 share one small two-deck page with play, cue, loop, jump and nudge. You can play with it already in 1b, and its sound code becomes the engine's start.

## Two decks on a set that has no decks

The set stores what follows what. A deck is only *where a track is playing right now*, so decks belong to the session and not to the set.

- A track takes the deck that is free when it enters, so tracks alternate between A and B.
- With no plan, loading a track simply writes the next place in the set. A free mix is a set that gets written while you play.
- Everything you do on a deck is an edit to the set close to the playhead, as `segue.md` says. This is what each control becomes:

| Action | Becomes in the set |
|---|---|
| Load | The next place, or a swap of the one waiting |
| Play, cue, headphones | Nothing. Session only, but kept in the take |
| Loop on, size, off | A repeat, with the rounds you actually played |
| Loop jump, beat jump, hotcue | A part ends, and a new part begins where you landed |
| Nudge | A slip of the join, finer than a beat |
| Tempo | A point on the tempo lane. **Missing today** |
| EQ, filter, volume | A point on a lane |

**Five gaps in the set model (PR #223), best closed before anyone has saved a set:**

1. Lanes exist only in joins. A filter move in the middle of a track has no home. Places need lanes too.
2. There is no tempo lane.
3. There is no key shift per track, though `segue.md` offers "shift B by a semitone".
4. Nothing refuses three tracks at once. With two decks it must say so and shorten the oldest.
5. A take cannot record that a deck was stopped.

**Later:** the looper deck is a row of *layers*, which the model already has: some bars of a track, hung on a place, played a number of times. It only lacks its own lanes. Stems are more values where the model says low, mid and high today.

## Hardware

**Can one standard controller work natively?** Almost. Most DJ controllers have the same buttons and send MIDI without a driver, but each maker numbers them differently. Games solved this with a [shared list](https://github.com/mdqinc/SDL_GameControllerDB) that turns every gamepad into the same standard one. Segue does the same in two layers:

1. **A device file** says what the gear has: "this message is play on the left".
2. **One standard layout** says what play does. You change it once, and it holds for all gear.

**Learning by pressing** makes a device file: Segue names a control, and you press it. No scripts, so a file from a stranger cannot run code. Mixxx has files for many controllers. Their numbers are worth reading, but many depend on scripts.

| Action | X1 mk3, each side (proposal) |
|---|---|
| Play, cue, sync | PLAY, CUE, SYNC |
| Browse, load | Browse encoder: turn, press |
| Loop on or off, size | Loop encoder: press, turn |
| Loop jump, beat jump | REV held, turn loop encoder |
| Nudge | The arrow buttons |
| Tempo | SYNC held, turn loop encoder, as in Traktor |
| Hotcues | The four hotcue buttons |
| Volume and EQ | The four knobs |

- **The SHIFT button may not reach us.** In MIDI mode [every button except shift sends something](https://cdm.link/2023/08/traktor-x1-mk3-hands-on/). `segue.md` uses Shift often, so REV takes that job here. Users with other DJ apps [do the same](https://community.algoriddim.com/t/ni-traktor-x1-mk3/21516?page=2). Test 3 settles it.
- **Fixed messages do not matter,** because the device file adapts to them. **Blue lights** mean on and off only, so colour stays on the screen and the Launchpad. Nothing I found says what its small screens show in MIDI mode.
- **It has no sound card.** Speakers go in Z1 outputs 1-2 and headphones in 3-4, on one Z1.
- You enter MIDI mode with SHIFT and MODE. The app should say so when it sees the X1 but hears nothing.

## Where your wishes land

| Wish | Milestone |
|---|---|
| Loop, loop jump, nudge, cue, hotcues | 1b on a test page, 2b with mouse and keys, 2d on hardware |
| Drawing volume, EQ and filter | 2b |
| Explore: hearing candidates in the mix | 2c |
| X1, Z1 and other controllers, headphone cue, recording automation from hands | 2d |
| Plugins, and drawing or recording their knobs | 2e |
| The tagging game | 1c, designed in its own thread first |
| Looper deck | 3b |
| Stems | 3c |

## How it is worked

- **One thread per shared part:** screens (`ui/`), server (Python), engine (`engine/`), design. Two threads at a time is enough, because you have to review them.
- **In parallel in milestone 1:** screens beside the two-deck test, and the game's design beside 1b.
- **Each milestone ends with one checklist,** answered in one message.
- **Sonnet by default.** It stops and says so if Opus would do clearly better. Opus is named where a wrong choice is expensive.

## Playlists and links

Added 28 December, on your choice of "Playlists and links". Research: [Segue Library: beyond old iTunes](https://claude.ai/artifact/7yXcoggJCVFJA1X6K5ovR6).

| What | Milestone |
|---|---|
| Playlists you fill by hand, in folders, under Collections beside saved filters | 1d, #146 |
| Bring in Traktor and `.m3u` playlists, folders included | 1d, #146 |
| Saved filters get "any of", "not", a limit and a sort order | 1d, #146 |
| "Where is this used?": a track's playlists and sets, and a filter for tracks in none | 1d, #146 |
| "Goes with": mark two tracks that work together. It shows on both, and Explore uses it as a keeper | 1d, #146 |
| Open a playlist as a set: its tracks become the must-play pile | 2a, Shape |
| "What else belongs here?": suggestions under a playlist, each saying why | 2c, #214 |

Playlists and pairs are stored in `segue.db`, so [track-facts-data-model.md](track-facts-data-model.md) needs a table for each before #146 starts.

## Build issues

Reused numbers are rewritten to this text. All start in plan mode unless marked auto. "+" means the first model plans and the second builds.

| Milestone | Issue | Model, effort | After | Goal metrics |
|---|---|---|---|---|
| 1a | #238 land what is waiting (#202, #186, #187, #226) | Sonnet, medium, auto | #136 | All suites green. On a copy of a library, no audio file changes |
| 1a | #237 the foundation: tokens, shared definitions, texts, and the checks | Sonnet, medium, auto | #234 | Each check fails on a planted mistake. An empty page builds, tests and starts with one command |
| 1a | #140 New app beside the old: look, sidebar, find, texts in one place (#184), `/old` | Sonnet, medium | the foundation | Every old feature reachable. Old browser test passes with only its address changed. Contrast as in `look.md` |
| 1a | #144 Library: covers, tracks, artists, record, focus | Sonnet, medium | #140 | Opens under 300 ms with 10,000 tracks. Counts equal the old page's for the same filter |
| 1a | #239 waveforms and the player bar | Sonnet, medium | #186, #140 | Start of sound within 1 ms of `ffmpeg` in six formats. Under 50 MB for 10,000 tracks. Test 5 |
| 1a | #181 Music drive isn't connected | Sonnet, low, auto | #202 | Message within 2 s. Nothing hangs |
| 1b | #142 Add music and Needs you | Sonnet, medium | #140 | A sure record needs 0 clicks, a question 1 key. Every file is accounted for |
| 1b | #191 One answer for several alike | Sonnet, medium | #142 | A changed count is refused. Nothing is deleted |
| 1b | #39 Watched folders | Sonnet, medium | #142 | A file still being copied is never imported |
| 1b | **New:** two-deck test page | Opus, medium | #209, #210 | Tests 4 and 6 |
| 1c | #152 What Segue knows: facts, energy, words | Opus, high + Sonnet, medium | #186 | An own answer is never overwritten. One mark is saved within 100 ms, also during an import |
| 1c | **New:** design the tagging game | Opus, medium | #140 | Twenty cards in under 5 minutes in the mockup. You want a second round |
| 1c | #153 Listen through | Sonnet, medium | both above | Keys only. Undo works on every card |
| 1c | #154 New in | Sonnet, medium | #153, #142 | No answer deletes a file |
| 1d | #145 Act on what you chose, with undo | Opus, high + Sonnet, medium | #144 | Undo restores every value. A second action never loses the first |
| 1d | #146 Collections and playlists, with #160 | Sonnet, medium | #144 | "Added this month" in 3 clicks. The same count everywhere. An imported playlist keeps its order and folder |
| 1d | **New:** Health and History, with #192 | Sonnet, medium | #145 | Replaces Duplicates and Recover. Every count opens its tracks |
| 1e | #80 Export and convert, with #127 | Sonnet, medium | #145 | Every old export and format is reachable |
| 1e | #196 Preferences and sign-ins | Sonnet, medium | #140 | Every setting is reachable. No login in logs |
| 1e | #194 Server as its own process, in the window from #136 | Sonnet, medium | #136 | Nothing runs 10 s after quit, force quit or crash. One copy per library |
| 1e | **New:** the old page goes | Sonnet, low, auto | all of 1 | A list of every old function and where it is now. Deleted only on your word |
| 2a | #211 Set model, second round: the five gaps | Opus, medium | #223 | Old test sets still open. 1,000 random edits undo to the start |
| 2a | #212 Engine core | Opus, high, then medium | #211, tests 1 to 6 | Playback and saved file are identical. 0 % is the file, bit for bit. 30 minutes with no dropout |
| 2a | **New:** the line and Shape, must-play first (#226) | Sonnet, high | #211, #152 | A set of 20 from 5 must-plays. The line is right with unmarked energy. Exact length (#157) |
| 2b | #213 Timeline: joins, loops, jump, slip, pin, swap | Sonnet, medium | #212 | Every drag has a key. ⌘Z undoes each |
| 2b | **New:** grid editor | Sonnet, medium | #212 | A bent grid stays in every set that uses the track. Undo goes to the right place |
| 2b | **New:** draw lanes, save the mix | Sonnet, medium | #213 | The 30-minute mixtape. A drawn bass swap sounds the same in the file |
| 2c | #214 Explore and Compare | Sonnet, high | #213 | A candidate is heard within one bar |
| 2d | **New:** two decks and the action list | Opus, medium | #212 | Keyboard, mouse and MIDI give the same edit. Nothing jumps on pick-up |
| 2d | #215 Controllers, learn, takes, lights | Sonnet, medium | above | A take plays back as heard. A new device is learned in under 5 minutes |
| 2e | #219 Plugins | Opus, medium | test 7, #213 | Killing the helper does not stop the music. The headphone plugin is never in the file |
| 2e | #216 Phrases, energy and keys from sound | Opus, high | #212 | Your own past joins beat random ones in 70 % |
| 2e | #217 Search by phrase | Sonnet, medium | #214, #216 | Under 100 ms for the whole collection |
| 3a | #220 Play a gig | Opus, medium | #215 | 60 minutes on battery during an import, no dropout. The prepared set is unchanged |
| 3b | #218 Pads | Sonnet, medium | #215 | Pad to sound under 15 ms |
| 3b | **New:** looper deck | Sonnet, medium | #218 | Four bars from a track to a placed loop in under 5 s |
| 3c | #172 Stems | Opus, medium | #220 | Licence of the model settled first |
| Share | #148 First run | Sonnet, medium | #142 | Under 60 s and 6 clicks. An existing setup is unchanged, byte for byte |
| Share | #195 Signed app to download, and Tauri or not | Sonnet, medium | #194 | Test 8. Under 300 MB. The build fails if a plugin of beets is missing |
| Share | #149 A real person tries it | Sonnet, low, auto | both above | First record within 5 minutes, unaided |

**Settle in #152 first:** `track-facts-data-model.md` holds one answer per question, such as one energy. Your words are many per track, and that has no table yet.

## Every open pull request

| PR | What to do |
|---|---|
| #136 Mac app | **You test, then merge.** After that only #194 changes it |
| #202 Find the library | **Rebase, merge** first. It stops the app opening the wrong library |
| #186 `segue.db` and identity | **Rebase onto #185, merge.** You read its marked rules first. Copy `library.db` before the first start, because it reads every audio file once and gives every item an id |
| #187 Packaging spike | **Merge without its workflow file** |
| #223 Set model | **Merge after #186.** The gaps above come in #211's second round |
| #226 Must-play and arcs | **Rebase, merge.** Only its own section is new |
| #234 The look | **Merge on your yes** |

## Every open issue

| Issues | What to do |
|---|---|
| #138 | **Now:** your test of PR #136 |
| #209, #210 | **Keep,** tests 1 to 3 in 1a |
| #135 | **Do now,** small |
| #76 | **Close** in 1a, when the app says Segue |
| #159, #193 | **Close** when PR #186 and PR #202 are merged |
| #184 | **Do as part of #140** in 1a, so no new screen has a sentence in its code |
| #39, #80, #140, #142, #144, #145, #146, #152, #153, #154, #160, #181, #191, #192, #194, #196 | **Keep, change to the table above.** Milestone 1 |
| #211 to #217, #219 | **Keep, change.** Milestone 2 |
| #172, #218, #220 | **Keep.** Milestone 3 |
| #148, #149, #195 | **Keep, park** until Share it |
| #59 | **Move to #212.** The engine sets each track's level |
| #168 | **Split.** Energy from file tags to #152, the curve to #216 |
| #171 | **Move to #144,** as two switches, from the start |
| #157 | **Move to Shape.** The length is exact |
| #156, #165, #173 | **Merge into #216** |
| #207 | **Close** when 2b is done. Its ideas are listed in `segue.md` |
| #175 | **Close** when #219 is done |
| #169, #137 | **Park until 2c and 2e.** #169 waits for you to mark the 33 pairs |
| #161, #158, #170, #155 | **Park until after 2c.** Play history then feeds Explore |
| #166, #167 | **Park** until #216 shows what the sound can tell |
| #25, #26 | **Park until 2b.** Then: which parts of a set can Traktor and Rekordbox take? |
| #139 | **Close.** You chose to build beside |
| #119, #120, #122, #124, #125, #126, #127, #89 | **Close.** They repair a page that gets deleted. What they ask for is written into #144, #145, #80 and Health first |
| #147, #233 | **Close** with PR #234 |
| #178 | **Close,** and delete `ui-prototype/` |
| #182, #183 | **Close.** Answered here and in PR #187 |
| #150, #151, #164, #221 | **Close.** One tracking issue replaces all four |
| #235 | **Close** when this is approved |

## The tracking issue and milestones

**Thirteen GitHub milestones:** 1a See and hear · 1b Add music · 1c Tag it · 1d Fix and find · 1e Only Segue · 2a Hear a set · 2b First mixtape · 2c Explore · 2d Hands · 2e Plugins and phrases · 3a Play a gig · 3b Pads and looper deck · Share it. Stems get one when 3b is near.

**One tracking issue, created 2026-12-27 as #240. It is the live version, the text here is the first one:**

> **Segue: build order (tracking)**
>
> Plan: `docs/design/build-plan.md`. Replaces #150, #151, #164 and #221.
>
> **Now:** 1a See and hear. **Next:** 1b Add music.
>
> - [ ] **1a** Browse the real collection in the new look, with waveforms
> - [ ] **1b** Drop a folder in, answer only what is unsure
> - [ ] **1c** Words, energy and the tagging game
> - [ ] **1d** Fix, clean up, undo, collections
> - [ ] **1e** Everything happens in the new app
> - [ ] **2a** Hear a set, mixed on the beat
> - [ ] **2b** A 30-minute mixtape worth sending
> - [ ] **2c** Hear candidates in the mix
> - [ ] **2d** Two decks on X1 and Z1, hands recorded
> - [ ] **2e** Plugins, and search by phrase
> - [ ] **3a** A 60-minute gig
> - [ ] **3b** Pads and the looper deck
> - [ ] **Share it** Others can install it. Not before it is stable
>
> **Engine tests:** 1 key lock · 2 grids · 3 gear · 4 loops · 5 drawing · 6 dropouts · 7 plugins · 8 signing
>
> **Rules:** one milestone at a time, except engine tests. Close a milestone only when FasterMadman has done its check. New ideas go to "Later" here, not into the open milestone.

New issues are written when their milestone is next, not all at once, so they do not go stale. For 1a that is three new ones and two rewritten.

**Corrected with this plan:** `segue.md`, `app-shell-140.md` and `ui-stack.md` say at the top what this plan changes. `CLAUDE.md` gets the build step when it exists, in the foundation issue.

## What Altitude, Depth and Range changed

**Altitude.** The measure was "an instrument you trust with your library". It cut the split of the old page, moved #136 to now, and put play history, chords and key bands on hold. It also gave milestone 1 an end that can be seen: the old page is gone.

**Depth** found the 23 ms in M4A files, that a jump needs a second stretcher ready, the missing SHIFT on the X1 mk3, and that the set model has nowhere to put a filter move in the middle of a track.

| Range: from | It changed |
|---|---|
| Game controllers | One standard layout, one small file per device |
| Online games | The screen works out positions itself |
| Online maps | Waveforms as tiles |
| Audacity 4 | It came out with old features missing, and a reviewer said ["do not uninstall Audacity 3 yet"](https://digitalproduction.com/2026/09/08/audacity-4-rebuilds-the-fast-audio-editor.md). Hence Old tools, and 1e as the finish line |
| Video editors | Nothing beyond the ripple and pin already in `segue.md` |

## Not verified

- **Nothing ran on a Mac.** My measurements are from a Linux machine with invented music. The code is in the project files under `build-plan-tests/`.
- **I did not listen to anything.** Being ready in time says nothing about how a jump sounds.
- **The five mistakes were my choice.** They show what kind of error each tool sees, not how many you will meet.
- Old tools inside the window from #136 (file picker and drop) should work as today, but was not tried.
- JUCE was read about, not built. No plugin was loaded.
- The X1 mk3 facts come from a review, its manual and forum users, not from the device. Whether its lights can be controlled together with its screens is unknown.
- How Traktor 4 stores several grid markers, and whether the 6 % holds for your files, is part of test 2.
- "300 lines" for waveforms is a guess. No time estimates are given, because I have no basis for them.
