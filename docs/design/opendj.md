---
status: draft
language: en
issues: [262, 240]
---

# openDJ and Segue

## Facts

Part 1 of #262, read 2026-12-28 at openDJ `main` de162c3. Read in the code and docs; **nothing was built or run**. Paths without a repository are openDJ's.

### Studio and Arrangement (what failed in 0.9.8)

- In v0.9.8, **Open in Studio** is offered only for a recording in Mixed Sets (`crates/app/ui/library_menus.slint`) and for History sessions (`library_tree.slint`).
- Playlists and crates got it in #1450 (commit 7471d61, 2026-12-24), after v0.9.8. It is in the `nightly` tag. The user guide on `main` already describes it (`website/docs/.../guide/recorded-sets.md`).
- **Arrange** on the Session bar is greyed out, tooltip "Not built yet" (`crates/app/ui/session.slint`, also on `main`; `add-session-view` task 2.11).
- The nightly upgrades the library schema from 14 to 15 (`crates/library/src/lib.rs`). Back up `~/Library/Application Support/openDJ` first. Whether 0.9.8 opens an upgraded library was not checked.

### Library: openDJ against beets

openDJ keeps one SQLite file, `library.sqlite`, in WAL mode (`crates/library/src/lib.rs`). It points at files where they are.

| Job | openDJ today | Against beets as we use it |
|---|---|---|
| Import | Scans music folders at each start; imports 7 DJ apps with cues and grids (`guide/music.md`) | beets matches whole releases and can move files in. openDJ only reads tags. openDJ is far better at bringing DJ data |
| Tags | Writes tags and star rating into files (`crates/engine/src/tags.rs`). A rescan rereads changed files, but not tracks that came from another DJ app | Comparable for the fields a DJ uses; beets has more fields |
| Lookup | Per track: AcoustID (own key) or MusicBrainz search, Discogs with a token, into a review table (`crates/app/src/lookup.rs`) | beets matches albums, which matters for albums, less for single downloads |
| Duplicates | Name and sound matching, keeper rules, merge keeps cues, lists and plays; quarantine (`dupes.rs`, `guide/library-health.md`) | openDJ is better for a DJ |
| Moving files | Inbox / In Prep / Play Ready folders, logged and reversible (`moves.rs`); relinks files moved outside (`relocate.rs`) | beets has free path templates. openDJ has fixed patterns only, as far as found |
| Fixing names | Junk rules, find and replace, case, swap, review first (`cleanup.rs`, `fix_names.rs`) | openDJ is better out of the box |
| Playlists | Playlists, crates, sets, smart lists, M3U (`sets.rs`, `smart.rs`) | openDJ is better; beets has little here |
| Undo | ⌘Z for list edits and grids (`guide/music.md`); batch undo for tag clean-up and moves | openDJ is at least as good |

- **Identity:** a row id, with the path unique (`tracks` table). There is no content identity in that table. A file moved outside openDJ shows as missing until relinked by name, or by artist, title and length (`relocate.rs`).
- **Another program, while openDJ runs:** `opendj <command>` and `opendj mcp` search, make and fill lists, rate, tag, analyse, plan an order and suggest what's next; openDJ reloads within seconds (`guide/command-line.md`, `crates/mcp`). Nothing is deleted through them, at most 500 tracks per change, no deck control, and no command adds files. `OPENDJ_CONFIG` points at another settings folder, so a throwaway library is possible (`crates/app/src/settings.rs`). Direct SQL writes are not an offered interface.

Whether beets is still needed, and what a Rust rebuild would cost, is left to part 2.

### Every Atlas and Segue idea

**Has** = in the code now. **Planned** = an OpenSpec change. **Might take** and **Own app** are judgement, not anything the maintainers said.

| Idea | Answer | Evidence or reason |
|---|---|---|
| Ranked next tracks | **Has** | Match tab: versions, tracks played next to it, 30 best by key and tempo (`browser/side_match.rs`); `opendj next` |
| Suggestions using energy, links and history | **Planned** | `add-track-suggestions`, two open tasks, very thin |
| Energy of a track | **Has** | 1-10, measured; 5 of 6 tasks (`add-energy-and-set-stage`). Atlas has 1-5 marked by hand |
| The field, Lift/Hold/Breathe, locks, reasons | Might take | Nothing like the field found. A new view in Slint; features need an OpenSpec change first |
| "14 tracks fit after this one", two places for unplayed tracks | Might take | Small ranking additions |
| Curve that steers, Fill the gaps, must-plays, compare routes | **Planned** in part | `add-set-builder` (0 of 13): segments, minutes, intensity from stars. A drawn curve is out of its scope; compare routes is absent |
| Put a pile in mixing order | **Has** | `opendj plan`, Automix Order menu |
| Set with ways out, pins, versions, passed-over tracks (#207) | Own app, or a large change | openDJ has lists, sets as folders, notes and requests, not a set model |
| Notes and tracklist export | **Has** | Notes tab, cue sheet and chapters |
| Hear the join over the playing loop, the dial, turn by bars | Might take | Decks and browser preview exist; no such view found |
| Keepers (kept joins) | **Has** in part | Pair mixes saved from recordings (`pair_mixes.rs`); track links mean versions |
| Phrases in a track | **Has** | Phrase analysis; more in `add-phrase-analysis` |
| Phrase search across tracks, note-based "theory" lines | Might take | Not planned; research first |
| Grab a phrase to a pad | **Has** in part | Sampler, looper, slicer |
| Timeline with loops and drawn lanes | **Has** in part | Studio Arrangement: clips, warp, lanes, take lanes, mixer device (`add-opendj-studio` 6.1-6.14) |
| Ripple: a loop moves what follows; times never stored (#160, `segue.md` 1) | Own app, or a change to Studio | Studio stores clip times; "ripple delete" only |
| Record hands as takes | **Has** | Recording with control log, rebuilt as an arrangement |
| Warp markers, tempo changes | **Has** in part | Studio audio clips follow warp markers; the deck's grid editor is separate |
| Time signature changing inside a track, match beat or step | Might take | Beats per bar per track only (`crates/engine/src/beats.rs`) |
| Plugins on track, send, master | **Has** | CLAP, VST3, AU in helper processes |
| Headphones-only plugins | Might take | Not found |
| Controllers, stems, key lock, live play, endurance | **Has** | Far beyond Segue's plan. Listening and hardware quality not tried |
| Our look (colour means sound, white hand, grey plan) | Own app | openDJ has one theme system with skins |
| beets-backed library, parked imports, ledger | Own app | openDJ is Rust only, with its own library |

### What the maintainers welcome

- Bugs, typos and tooling need an issue only. **Features need an OpenSpec change before code**; ideas start in Discussions and become issues once accepted (`CONTRIBUTING.md`).
- Every PR links an issue, has a milestone, ticks `tasks.md`; new requests from outside get a first reply within a week. Four AI reviewer roles are part of the flow (`AGENTS.md`).
- Outside work is merged. Of 1,454 commits since 2026-10-14, most are by the maintainer and bots; 40 are by nine other names, the newest on 2026-12-28: grid, phrase and build work, controller mappings, USB export (`git log`).
- **Not checked:** open and closed issues, discussions and review tone. This session had no API access to the repository.

### Licence

- openDJ is **GPL-2.0-or-later**, with an extra permission for app store builds (`NOTICE`). Outside contributors are asked to agree to it.
- **openDJ → Segue (AGPL-3.0):** allowed. Take it under GPL-3.0, which combines with AGPL-3.0 (section 13 of both).
- **Segue → openDJ:** not as AGPL. Code FasterMadman holds the rights to can be offered to openDJ under GPL-2.0-or-later. AGPL code from others (Essentia, for example) cannot go.
- Ideas and designs move freely. openDJ's `deny.toml` allows no AGPL dependency.

### Python in openDJ

27 `.py` files, about 5,300 lines, all in `scripts/` and `website/tools/`: model conversion, icons, translations, website and checks. The app is Rust and Slint; there is also C and JavaScript in the repository.

### Building and trying a change on a 16 GB Mac

- The app's generated UI needs about **16.5 GB** to compile (`CONTRIBUTING.md`).
- Other crates (library, engine, mcp) build and test on their own with `cargo test -p`.
- Their Linux CI has 16 GB and adds swap (`ci.yml`), so a Mac with swap will likely build it, slowly. Not tried. Live preview does not avoid the compile.
- Without compiling here: in a fork, run the CI workflow by hand, or label a pull request `mac-build`, and download `openDJ.app` from the run (`macos-app.yml`). A build takes hours and is unsigned in a fork. Not tried.
