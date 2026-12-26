---
status: draft
language: en
issues: [211, 212, 213, 160]
---

> Built in #211 from sections 1 and 4 of `segue.md` (PR #208, direction approved 2026-12-26). This document says what that design left open and how it was settled. **Not yet reviewed by FasterMadman.** Index: [README.md](README.md).

# The set model

`engine/setmodel` is a Rust library with no sound in it. The engine (#212) and the timeline screen (#213) read from it.

| File | What it holds |
|---|---|
| `set.rs` | The objects: set, place, part, join, layer, take |
| `edit.rs` | Everything you can do to a set. Timeline, live screen and takes use the same edits |
| `grid.rs` | Warp markers and metres |
| `timeline.rs` | Where everything lands, worked out from the set and the grids |
| `store.rs` | `sets.db`: saving, undo, versions |

Positions are whole ticks, 960 to an eighth note. Halves, triplets and quintuplets are exact, and a set can run for hours without drifting.

## What `segue.md` left open

| Question | Choice |
|---|---|
| How long does A play after B has entered? | `length` of its music. Rounds of a loop in that stretch come on top, which is how the tail grows |
| Two tracks with no join between them | B starts when A has played everything |
| What is a pin, when no clock time may be stored? | A number of steps into the mix, counted in the leading tracks. To say "this one at midnight", the screen asks which step is playing at that second and pins there. If an earlier track is swapped for a faster one, the pin keeps its bar, not its minute |
| Which loop fills up to a pin? | The nearest one whose whole rounds fit. If none fits alone, each gives what it can, nearest first. The set still stores the rounds you asked for |
| What do you hear when it is "2 bars short"? | A plays on for those two bars. No hole. The offered loop is a half, a quarter or another even share of the old one |
| Too much music before a pin | Loops go down to one round, then A is left early, and it says how much |
| When does B return to its own speed? | When A has gone silent, over 8 bars. Each join can change that |
| Moving, inserting and removing | The way out belongs to the track before, the way in to the track after. New neighbours get a join made of the two |
| A gap on purpose | A place with no track and a length, counted in the tempo before it |
| Keeping a sequence together | A place can be kept with the next. They move as one, and nothing can be put between them |
| A pinned track | Can't be moved until the pin is out. It can be swapped |
| A missing grid | The track enters where the join says but at its own speed, not on the beat, and the timeline says so |

## `sets.db`

It works like version control. Each place, grid and set outline is stored once under the hash of its content and never changed. The history is a list of outlines, so undo moves a pointer and an edit to one place writes one place. A version is an outline plus the grids it was made on.

- Every edit is saved when it returns, in one transaction. Undo and redo survive a restart.
- Edits with the same gesture name are one step, so a drag is saved while it goes on and undone in one go.
- A new edit after an undo drops what was undone. Save a version first to keep both.
- A take is a version plus what your hands did, added while you play, so a crash on stage loses little.
- The only dates are `saved_at`: when something was saved, never when something is heard.

Undo of a corrected grid is not here. Grids live in `segue.db` with its own change log, so the screen (#213) must send ⌘Z to the right place.

## What it changes for #160

`segue.db` gets a searchable copy of each set's track list, so `sg_set:<id>` can answer "which tracks are in it".

- `sg_set` keeps its fixed lists, recipes and temporary sets as planned.
- A set from `sets.db` appears there as one more kind of list: the set's id, its name and its tracks by `track_uid`, in order (`Set::track_list`). Gaps are left out.
- It is a copy. It is replaced whole after each saved edit, and is never edited in `segue.db`. If the two disagree, `sets.db` is right.
- Order, joins, loops and notes stay in `sets.db`.
