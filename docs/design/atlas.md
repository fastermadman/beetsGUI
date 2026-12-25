---
status: approved
approved: 2026-12-25
language: en
issues: [203, 158, 160, 168, 169, 178]
---

> **Approved 2026-12-25** by FasterMadman, with all five recommendations. Design only. It replaces how the mockups `Lydkort`, `LydkortSaet`, `Compass`, `Curves` and `SetBrief` behave. Transition rules come from `mixscore.py` in PR #188, read at commit `96f7f8d`. Index: [README.md](README.md).

# Atlas: how it works

Atlas helps a DJ find a next track they would not have thought of, see why it fits, and trust it. It answers two questions on one screen: **what can come next**, and **am I still on the way**.

![The main screen: the field, the list of eight and the set strip](atlas/1-main.svg)

- **The field** shows your collection as seen from one track. Sideways is the key move, up is faster (or more energy).
- **The list** names the best eight and says why.
- **The set strip** shows the set so far against the tempo or energy you planned.

## Five recommendations

All five are approved. Each keeps the strongest argument against it, for when it is tried on real tracks.

| Question | Recommendation | Strongest argument against |
|---|---|---|
| **1. What opens first?** | The field around one track, with the set strip below. With no track chosen, a search box and the tracks you played last. A map of the whole collection comes later, when we can measure how alike tracks sound. | The whole-collection map is what makes people fall for Atlas. A field around one track may feel like a better Traktor browser. |
| **2. Ring or Compass?** | One view: the Compass, with the ring's eight tracks marked on it. A dot's place in the ring means nothing; in the Compass it shows the key and tempo move. | Good candidates have nearly the same key and tempo, so they sit close together. The list may do the job alone. |
| **3. Does the curve steer?** | Yes, softly. It preselects Lift, Hold or Breathe. You can change it with one key, and it never hides a track. | The room decides, not the plan. A preselected answer is easy to follow without thinking. |
| **4. Does "Compatible key" allow +2?** | No. Keys two steps apart share five of seven notes, so they suit a quick cut and not a long blend. The track stays visible and can be added anyway. | It is the best-known energy trick, and Atlas will not suggest it unless the lock is off. |
| **5. What does "Fill the gaps" promise?** | A whole route that keeps your locks, repeats nothing, varies the key and lands near your length. If that is impossible, it says where it stops and what would help. It never claims to be the best set. | A finished list invites you to stop choosing, which is the opposite of the goal. |

## The task it is designed for

*Fill 60 minutes of warm-up from one track.*

| Step | The decision | What serves it |
|---|---|---|
| 1 | Where do I start? | Search, last played |
| 2 | What do I hand over to the next DJ? | Length, curve, end tempo |
| 3 | Up, level or down now? | Lift, Hold, Breathe |
| 4 | What fits, and what else is near? | Field and list |
| 5 | Do I believe it? | Reasons, Listen |
| 6 | Does it lead anywhere? | "14 tracks fit after this one" |
| 7 | Am I on the way? | Set strip |
| 8 | Can you do the rest? | Fill the gaps |

**Two minutes before a track ends** the same screen works without a plan: steps 3 to 6 are enough. With no curve, the direction rests on Hold.

**Cut, because they served no decision of their own:** the Tempo × Energy, Camelot and Set position views, the curve and brief pages, danceability and mood bars, and the 0 to 100 score. With only key and tempo known, nearly every good track scores between 80 and 99. The order and the reasons stay.

**Detour waits.** It means "new sound, same key", and nothing measures sound yet.

## The model

### Three kinds of knowledge

| Layer | What it says | When it is missing |
|---|---|---|
| **Theory** (calculated) | Key moves, shared notes, half and double time, tempo difference | No tempo: the track is only in search. No key: see below |
| **Measured or judged** | Energy, vocals, how alike two tracks sound | Named as left out in the reasons. Never filled in |
| **Your practice** | What you played, and after what | The reason is not shown. New music is never marked down |

**Theory stops at three points**, and the screen must not claim more:

- That one step up the circle *lifts* and one step down *calms* is DJ custom. A listening study found a clearer change in one direction than the other, not a lift ([Cuddy and Thompson](https://researchers.mq.edu.au/en/publications/asymmetry-of-perceived-key-movement-in-chorale-sequences-convergi/)). So the field says "one step up", never "a lift".
- Listeners seem to lose the old key about 20 seconds after a change ([Farbood](https://bpb-us-e1.wpmucdn.com/wp.nyu.edu/dist/f/11865/files/2020/08/Farbood_MP_2016_Memory_after_Modulation.pdf)). So Atlas never steers you back to your starting key. The arc of an hour is energy and tempo.
- Theory cannot say what is exciting. Only you can.

### The field

- **Centre:** the track you are playing from. **Selected:** the track you are considering. Exactly one track is selected; with no other choice, it is the centre.
- **Sideways:** steps on the circle of fifths, −5 to +6. Half-time and double-time tracks sit at their matched tempo.
- **Space follows the decision.** The three playable columns get 60 % of the width and ±3 % tempo gets two thirds of the height.
- **Up** is tempo or energy, chosen by "Up means". It starts on tempo and never switches by itself. The strip uses the same choice.
- **Distance is a promise:** closer means a smaller move. A dot's sideways place inside its column comes from a fixed hash of the track, so it is always the same and carries no meaning. A new centre slides the field instead of reshuffling it.
- **No zoom or pan.** Tracks beyond ±8 % are counted at the edge.
- Solid dots are inside your locks, pale dots are outside. Every dot can be selected.

### Which eight

`mixscore` ranks; this rule only picks from its ranking. Walk down it for the chosen direction and take a track unless:

1. a lock stops it or cannot check it,
2. its known energy goes against the direction (`mixscore` answers `no_lift`, `no_breather`, `rises` or `falls`),
3. its rank is under 50, which is worse than knowing nothing,
4. four tracks from that key column, or one by that artist, are already in.

The last two places go to tracks with no plays in Traktor, under their own heading. Without them near-copies win: with key and tempo alone, the same key at the same tempo is always first. The list is never padded.

This settles the mockup errors: nothing in the eight is outside a lock or against the direction.

### The curve steers by correcting

`want` is the curve where the next track takes over. `have` is the centre's energy, or the curve's value now if it is not marked. Energy runs from 0 to 1 here.

- `want − have` at least 0.125: Lift. At most −0.125: Breathe. Otherwise Hold.

0.125 is half a step on the five-step scale. A slow curve becomes a few clear lifts among holds, and a detour is corrected from where you are. Your own choice of direction lasts until the next track is added.

### Fill the gaps

A search over whole routes, not the best next track repeated. It adds up, per track, how far the transition is from perfect, the distance from the curve where energy is known, and the distance from the tempo line. Locks and "no repeats" are absolute. A track counts for its length minus one minute (#157).

A quick check on random numbers, not music, changed two things:

- **Dead ends are a small-crate problem.** With 30 tracks, choosing step by step finished an hour in 12 of 40 cases and searching routes in 22. From 120 tracks both always finished.
- **Boredom is the large-crate problem.** With 1,000 tracks the cheapest route stayed in *one key for the whole hour* in 12 of 12 cases. Every transition was perfect and the set was dead. So a route may keep the same Camelot number for **at most three tracks in a row**. With that rule, large crates still finished every time and used three or four numbers.

Suggested tracks are dashed. **Atlas may only change what Atlas suggested.** If you add something else, the suggestions after it are refitted, keeping those that still work, with one line: "4 suggestions changed after Track B." Your own tracks never move.

![A filled set that cannot reach the curve](atlas/3-fill.svg)

## Affordances

Every element answers a decision from the table above (number in brackets). Everything that changes the set, the plan, a lock or a mark is undone with ⌘Z.

| Element | Looks like | Do this | You see |
|---|---|---|---|
| Dot (4) | A point you can touch | Point: name only, **never sound**. Click: select | Ring and label; its reasons in the card |
| Sweep (4) | Dots under your finger | Press and drag | The nearest dot is selected as you pass |
| Row in the list (4) | A button | Click: select | Its dot gets the ring |
| Lift, Hold, Breathe (3) | Three-way switch | Click, or L, H, B | New eight. "Lift, from your curve" or "Lift, your choice" |
| Locks (4) | Two ticked buttons | Click | Dots turn solid or pale |
| Up means (4, 7) | Menu | Click | Field and strip move to the new scale |
| Listen (5) | Play button with its key | Click, or Space | Playing state and a position bar you can click |
| Energy 1 to 5 (5, 7) | Five small keys | Click, or 1 to 5; 0 clears | The number fills; the dot moves if up means energy |
| Add to set (4) | The one filled button | Click, Enter, or double-click a dot | Track lands in the strip and becomes the centre |
| Track in the strip (7) | A card | Click: becomes the centre. Delete: removes it | The field slides to it |
| Join between tracks (7) | A small mark | Point or click | Fits, breaks a lock, or not known; shape and text, not only colour |
| Curve and end tempo (2) | Line with five handles, menu, number | Drag, or focus a handle and press + or − | Line moves, direction follows |
| Fill the gaps (8) | Outlined button | Click | Dashed tracks. Enter keeps the selected one, "Keep all" the rest |

**One meaning per key.** Arrow keys always select the nearest of the eight in that direction. Up on the screen is more, so the hand learns it without a command. N selects the next best in the list. Esc selects the centre. The arrows disappear from the Lift, Hold and Breathe buttons.

**Outside a lock**, the button reads "Add anyway" and the card gives the reason, such as "Stopped by the key lock: 8A and 10A are not compatible." A lock decides what Atlas suggests, never what you may play.

**Sound has one rule: while Listen is on, you hear the selected track.** Listen is on when Atlas opens, and stays silent until you select something. In a sweep, a track starts when you have rested on it for 150 ms. It starts one third in, until we know better places. It stops on Space, at the end, or when you select a track whose file is missing. Adding a track does not interrupt it.

## When something is missing

| Case | What you see | What still works |
|---|---|---|
| **The centre has no key** | One column. "Compatible key is paused: Track A has no key in Traktor." The locks that can be checked still apply | Tempo, energy, Listen, adding |
| A candidate has no key | Counted under the field: "Key not known: 23 tracks". Opens as a list, never among the eight while the key lock is on | Everything else |
| **A crate of 30 tracks** | "3 of 30 tracks fit your locks. 8 more fit if you turn off Compatible key." One button does it for the next track only | The rest of the crate stays in sight, pale |
| **A curve no route can follow** | The nearest route, drawn against the curve, and why: "Only 1 track here is marked at energy 5." | Keep it, change the curve, or mark more tracks |
| No route reaches the length | The longest route found, and the one lock whose loosening gets furthest | Keep the part that works |
| Energy not marked | "Lift is judged on key only: energy is not marked." With "Up means energy", unmarked tracks wait on a shelf below | Key, tempo, the tempo line |
| File not found | "The file is not where Traktor last saw it." | Everything but sound |

![A playing track without a key, and a crate of 30 tracks](atlas/2-missing-data.svg)

## Architecture

Four parts pass plain data. Only the first knows where data comes from; only the last knows there is a screen.

| Part | Receives | Returns | Never knows |
|---|---|---|---|
| **Facts** | A source (Traktor file now, `segue.db` later) and your marks | `Track` rows | What fits what |
| **Choices** | Centre, crate, direction, locks, tracks in use | The eight, and every dot's place and lock state | Time, curves, files, pixels |
| **Route** | Plan, kept tracks, crate, and Choices as a function | Direction now, suggested tracks, joins, where it stopped | How a transition is judged |
| **View** | The answers above | Your actions | Whether anything fits |

```text
Track   { id, title, artist, genre, seconds, bpm, key, energy, vocal, plays, source: {field: where} }
Choice  { id, steps, mode, percent, octave, rank, place: best|new|none, stopped[], unverified[] }
Why     { reasons[], missing[], leads_on }                    asked for one track at a time
Plan    { minutes, curve: [[0..1, 0..1]], end_bpm }
Set     { tracks: [{id, by: you|atlas}], centre, plan, locks, direction: null|chosen }
Route   { direction, direction_from: curve|you, tracks[], joins[], stopped: null|{at, code, values} }
```

- `id` is opaque: a hash of the path now, a beets item id later. Choices and Route are pure functions, whichever interface is chosen (#182).
- Unknown is `null`. `source` says who claimed a value, so better data (#137, #166, #168) replaces it without a new shape.
- Energy is stored as typed, 1 to 5, and turned into 0 to 1 in Facts. If #168 picks 1 to 10, only that line changes.
- `Set` is the whole state. Undo is the previous `Set` or mark. Saving sets (#160) stores the same object.
- Text travels as a code with values. Each sentence is one message, and buttons must fit text 40 % longer (#184).

**`mixscore.py` stays the only judge**, so it needs three small additions:

1. a public `relation(a, b)` returning steps, mode, percent and octave, which are private today,
2. a tempo limit as an argument to `locks()`, so Fill can test "4 % instead of 3 %",
3. clarity on `plays`: it means *played in public*, but Traktor's play count also includes practice. Until #161, Atlas does not pass it on. It shows "Traktor counts 9 plays" and uses it only for the two new-to-you places.

## The first version

A small local program on the Mac, opened in Safari. It is separate from `server.py` and needs only Python's standard library. A page alone would need a second copy of `mixscore` in JavaScript, and the two would drift apart.

- **Kept later:** `atlas_choices.py`, `atlas_route.py`. **Thrown away:** `atlas_try.py`, `atlas_try.html`.
- It reads `collection.nml` and plays files read-only, answers only this Mac, and looks files up by `id`, never by a path from the page. It writes one file: your marks and current set.
- **Safari, not Chrome:** Chrome does not play ALAC ([MDN](https://developer.mozilla.org/docs/Web/Media/Guides/Formats/Audio_codecs)). AIFF in Safari still has to be tried on your files.
- **Energy:** you mark the track you are hearing with 1 to 5. Nothing asks you to, and nothing is guessed.

| Field | Expected in the file | Checked |
|---|---|---|
| Title, artist, play count | `ENTRY`, `INFO/@PLAYCOUNT` | Used in `traktor.py` today |
| Tempo | `TEMPO/@BPM` | In [Mixxx](https://github.com/mixxxdj/mixxx/blob/main/src/library/traktor/traktorfeature.cpp); not on your file |
| Key | `MUSICAL_KEY/@VALUE`, `INFO/@KEY` | See the trap below |
| Length, genre | `INFO/@PLAYTIME`, `INFO/@GENRE` | In Mixxx; not on your file |
| Location | `LOCATION/@VOLUME`, `@DIR`, `@FILE` | In Mixxx; not on your file |

**The trap:** two open readers disagree on the key number. Mixxx counts C major as 1, [another tool](https://github.com/phillin2082/traktor_add_camelot/blob/master/traktor_add_camelot.py) as 0. If we pick the wrong one, every key is a semitone off, but the moves between tracks still look right, so Atlas would seem to work. The first step is to compare three tracks with what Traktor shows.
