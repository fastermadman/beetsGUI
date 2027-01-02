---
status: approved
approved: 2027-01-02
language: en
issues: [240, 144, 140, 159, 145, 80, 196, 269, 270, 271, 272]
---

> **Approved 2027-01-02** by FasterMadman. It replaces the plan of 2026-12-27 (own engine, timeline and live mode), which is in this file's git history. How it is built: [docs/building.md](../building.md). Tracking: #240. Index: [README.md](README.md).

# Segue build plan

Segue is the organiser beside [openDJ](https://github.com/Hexcede/openDJ): add music, tidy it, browse it in the Atlas, shape a set and send it to openDJ. **It has no timeline and no decks of its own.**

## Two places

| Place | What is there |
|---|---|
| **Library** | Your music: tracks, covers, albums, artists, focus, playback. Later the Atlas and sets start from here |
| **Inbox** | The questions only you can answer, and Done, with Undo |

Find (⌘K) holds the rare jobs, also by their old names. Settings is a screen.

**Undo** arrives with #145, the first step that changes tracks (FasterMadman, 2027-01-02): Undo and Redo, with the usual keys (⌘Z and ⇧⌘Z). Inside a text field the keys stay the field's own.

**One rule decides what you see:** Segue fills empty fields and tidies without loss by itself. It asks before it replaces or removes something. The rest is an action on chosen tracks.

This replaces the many places in [look.md](look.md). Its colours, type, parts and key colours stay. beets, pywebview and Preact stay.

## Order

| Step | Issue | When it is done, you can | Model, effort, mode | Needs |
|---|---|---|---|---|
| 1 | #144 Finish the Library | See covers, Albums, Artists and a waveform player | Sonnet, low, auto | Your try and "merge" |
| 2 | #140 The two-place frame | Move between Library and Inbox | Sonnet, medium, plan | |
| 3 | #159 Remember and undo | Trust that a change can be taken back | Sonnet, medium, plan | |
| 4 | #145 Act on chosen tracks | Fix a field, look up again, find a cover, remove | Opus high for the plan, then Sonnet medium | 2, 3 |
| 5 | #80 Send out | Put tracks on a stick or in a folder, converted if you want | Sonnet, medium, plan | 4 |
| 6 | #196 All settings | Never open the old page for a setting or a sign-in | Sonnet, medium, plan | 2 |
| 7 | #269 Key and tempo from openDJ | See openDJ's values in Segue, read only | Sonnet, medium, plan | |
| 8 | #270 Atlas in the app | Start from one track, see what fits and hear it | Opus medium for the plan, then Sonnet medium | 3, 7 |
| 9 | #271 Shape a set | Save a set and open it in openDJ (M3U) | Opus medium for the plan, then Sonnet medium | 8 |
| 10 | #272 The old page goes | Have one app | Sonnet, low, auto | All above, and your word |

1 and 3 can run side by side. 7 can run any time.

**Checks for every step:** `bash scripts/check.sh` passes, a new feature brings its own test, and you get one short list of things to try on the Mac. Nothing merges untested.

## Identity rules (step 3)

Approved with this plan. [track-facts-data-model.md](track-facts-data-model.md) holds the design; PR #186 adds:

- The sound of the file counts more than the id written in the library.
- Same artist and title is not enough to link two files. The length must agree too.
- Two copies of the same sound count as one track.

At first start it reads every audio file once. Copy `library.db` first.

## Not in this round

Add a track at once and look it up later (#265), show what has no backup (#266), one answer for several alike (#191), watched folder (#39), playlists and importing old ones (#146).

Duplicates, fingerprint, re-tag, missing tracks and lost tracks stay on the old page until step 10, where each is ported or dropped on your word. openDJ already finds duplicates and relinks files.

Closed: the engine, timeline and live issues (#207, #209 to #220) and the later harmony ideas. Issues and pull requests labelled `parked` stay open and nobody works on them.
