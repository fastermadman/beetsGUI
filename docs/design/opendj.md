---
status: draft
language: en
issues: [262, 240, 207]
---

# openDJ and Segue

> **Waiting for FasterMadman's decision.** Part 2 of #262, written 2026-12-28 on the facts at the end (openDJ `main` at de162c3). Nothing has been posted to openDJ, and #240 is unchanged. Paths without a repository are openDJ's.

## Recommendation

**Make openDJ the app, and stop building Segue as one.** Offer openDJ the two things it lacks and we know well: Atlas, and matching whole albums as beets does. Keep beets, with today's beetsGUI, as the way whole albums come in until openDJ can match them itself.

The reason is the evening, not the feature list. From new music to a played set, openDJ already covers each step or plans it:

| Step | openDJ today | What we would add |
|---|---|---|
| New music comes in | Inbox, albums as one item, clean-up | **Album matching** |
| I learn what I have | Tags, energy, phrases, duplicates | The remix fix below |
| I find what comes next | Match tab: the 30 nearest by key and tempo | **Atlas** |
| I shape a set | Lists now; Set Builder planned (#851) | Nothing yet |
| I work on the joins | Studio's Arrangement, partly built | Perhaps ripple, later |
| I play | Decks, stems, X1 MK3 and Z1 mappings | A hardware report |
| I look back | History, recordings | Nothing |

With two apps, every step between them loses something. openDJ knows a file by its path, so when beets moves a file, openDJ shows it as missing until it is relinked. **Rule until album matching exists:** beets may move a file only before openDJ has seen it.

### The strongest case against

**You would hand the idea you believe in to a project you don't steer and can't easily build.** openDJ is ten weeks old, and nearly all its commits come from its maintainer and bots. Suggestions are planned for after 1.0. Its Set Builder has already ruled out play-history rules and a drawn energy curve, which are close to Atlas's heart. Its screens need about 16.5 GB to compile; your Mac has 16 GB of memory and 5.6 GB of free disk. Atlas has to be tuned by trying it, and there each try could be a build of several hours. In Segue it takes seconds.

I still recommend openDJ, because most of Segue's thirteen milestones rebuild what openDJ already does, and because the risk can be limited:

- **Tune Atlas outside openDJ**, on the test page from PR #206, and send only what has proved itself.
- **Try openDJ for one real evening first**, with your X1 and Z1. If it doesn't feel right to play on, stop here.
- **If the Atlas idea is declined, or has no real answer after three weeks**, make Atlas a small companion instead (below).

### The other options

| Option | For | Against |
|---|---|---|
| Keep only Segue | Your design, your pace, fast to try | A long build of decks, stems and controllers that openDJ already has |
| Both as full apps | Nothing is given up | Two libraries that disagree about where files are |
| **Atlas as a companion** (the fallback) | Small, and yours | Outside the decks, so you can't hear a candidate in the mix |

**How the companion would work.** It reads through the `opendj` command and writes only lists of its own, never the database. If the two disagree, openDJ is right. One gap: I found no energy value in what the command returns (`crates/mcp`).

### Where Atlas and the timeline belong

- **Atlas:** inside openDJ. It starts in the Match tab, because the playing track, the decks and the headphones are already there. The field becomes a view of its own once the ranking has proved useful.
- **The timeline:** openDJ's Studio. Don't pitch ripple ("a loop moves what follows") until you have made one mixtape there and missed it.

## Draft 1: Atlas, for Discussions › Ideas

> **Suggestions that explain themselves, and a map around the playing track**
>
> The Match tab lists the 30 tracks nearest in key and tempo. In a large library those are often near-copies of the playing track: same key, same tempo. The DJ doesn't see why a track is there, or where it would take the set.
>
> `add-track-suggestions` already plans a Suggestions tab. I'd like to help fill it in, in three steps that each work alone:
>
> 1. **Reasons and variety.** Each row says why: "one key step up, 0.8 BPM faster, energy 6 to 7". At most four tracks from one key and one per artist, so the list offers real choices. A missing key or energy is named, not guessed.
> 2. **Direction.** Lift, Hold or Breathe: should the next track raise the energy, keep it or let it rest? The list follows. With Energy off, it says that it only judges key and tempo.
> 3. **The map.** The playing track sits in the middle. Sideways is the key step, up is faster or more energy, and closer means a smaller move. Unlike a canvas you arrange by hand, it is worked out from the playing track, so it is ready in the middle of a set.
>
> Everything is local, and nothing is loaded or queued by itself.
>
> Two questions first: is this a direction you want? And could two places go to tracks you haven't played yet? I saw that Set Builder decided against play-history rules, so I'd rather ask.
>
> I have a working prototype of the ranking and the map, and can write the OpenSpec change and a mockup.

**Against [Vibes](https://vibesdj.io):** its developer [describes](https://community.enginedj.com/t/vibes-a-visual-library-manager-with-engine-dj-export-built-by-a-dj-launched-last-week/70206) a canvas where you build sets by hand from your own tags, with sound analysis that learns them, for $49. Atlas works out the map from the playing track and says why. Vibes is ahead on how alike tracks *sound*; Atlas has nothing there yet. Their own site refused my request, so this rests on that July post.

**Left out on purpose:** the curve and Fill the gaps. Set Builder covers that ground and has made its choices.

## Draft 2: Album matching, for Discussions › Ideas

> **Look up an album as one release**
>
> Look up online matches each track alone and takes the album from the recording's earliest official release. That suits single downloads, but it can split an album. I ran the same search rules on Bonobo's *Migration*: of the ten tracks that got an answer, seven came back as "Migration", two as their own singles, and "Kerala" as "Clubbers Guide 2017".
>
> The Inbox already shows a downloaded album as one item. Before **Move to Albums**, it could offer **Match album**:
>
> - Compare the whole folder with releases on MusicBrainz: titles, order, lengths and number of tracks.
> - Show the best three with how sure each is, and which tracks are missing or left over.
> - Fill album, year, label, track and disc numbers from *one* release, in the usual review table, with Undo.
>
> beets has done this well for years. Its matcher is MIT-licensed, so the method can be reused with credit. The matching can live in `crates/library` with its own tests, without touching the UI. It would also fit the several-suggestions card in #346.
>
> Would you take this? If so, I'll write the OpenSpec change.

The matcher in beets 2.15 is about 1,100 lines of Python (`distance.py`, `match.py`). openDJ needs only part of it. That is far less than keeping two libraries in step, and the crate can be built on your Mac. **When it ships, the DJ side no longer needs beets.**

## First contribution: a remix is looked up as the original

A bug needs only an issue, it matters to every DJ, and it is useful even if both ideas are declined.

> **Look up online gives a remix the original's album, year and label**
>
> **What happens:** Clean-up moves "(X Remix)" from the title to the Remix field. Look up online then searches by artist and title only, so it finds the original and can call it 100% sure. Empty album, year, label and genre fields are ticked with the original's values.
>
> When the remix is still in the title and MusicBrainz doesn't know it, the second search drops the brackets and also finds the original.
>
> **Expected:** a match that isn't the named remix is shown, but never counted as sure.
>
> **How to see it:** take *Star 69* by Fatboy Slim with "Timo Maas Remix" in the Remix field and no album, and choose Look up online without an AcoustID key.
>
> **Cause:** `query_for` (`browser/cleanup.rs`) doesn't pass the Remix field on, and `agrees` (`lookup.rs`) compares titles without their brackets. A length more than 10 seconds off lowers the score, but three of the five recordings I got back had no length.
>
> **Suggested fix:** pass the remix on, search for "Title (Remix)" first, and keep a match that doesn't name the remix under the 80% limit. "Original Mix" and "Extended Mix" stay as today.

**What I tried:** a copy of the search rules in Python, against MusicBrainz, on 14 known remixes. Nine gave no usable remix entry or no answer. All five others came back as the original, three of them as 100% sure. MusicBrainz was often busy, so some searches were skipped. **Reproduce it in the app before posting.** I found no existing report. The code is in the app crate, so its tests have to run in openDJ's CI and not on your Mac.

**One more, without code:** the X1 MK3 mapping still waits for someone to try it on the hardware (`update-traktor-controllers` 4.4, issue #951). Your trial evening can be that report.

## What stops in Segue's plan

A proposal. Nothing changes until you decide.

| Part of #240 | Proposal |
|---|---|
| 1a to 1e, the new app | **Stop.** openDJ has the library, waveforms, tags, clean-up and lists. Today's page stays as the way in for albums |
| 2a, 2b, the engine and the timeline | **Stop.** Use Studio |
| 2c Explore | **Becomes the Atlas work.** The only step that goes on |
| 2d, 2e, 3a to 3c | **Stop.** openDJ has controllers, plugins, live play, pads and stems |
| Share it (#148, #149, #195) | **Stop.** There is no app to share |
| Checks #209 and #210 | **Stop.** The trial evening replaces them |

| Open draft PR | Proposal |
|---|---|
| #259 half-placed albums | **Finish and merge.** It fixes the import you keep using |
| #186 track identity, #223 set model | **Park.** Their ideas may be worth offering later |
| #250, #253, #254, #255, #256, #257, #258, #260, #261 | **Close unmerged,** and keep the branches |

**The price:** #260 alone is about 9,600 added lines, and 1a is well under way. That work taught us what to ask of openDJ, but it would not ship.

## If you say yes

1. You play one evening on openDJ, on a copy of your library.
2. We reproduce the remix bug, and you post the issue.
3. You post the Atlas idea, then album matching a week or so later, so the maintainer gets one question at a time.
4. #240 is rewritten to match.

## Facts

Part 1 of #262, with issues and discussions added in part 2. Read 2026-12-28 at openDJ `main` de162c3. Read in the code and docs; **nothing was built or run**. Paths without a repository are openDJ's.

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
- **Issues and discussions, read 2026-12-28 for part 2:** there are eight discussions, two of them under Ideas. I found no one proposing a map, better suggestions or album matching. Answers are friendly and quick, and say no plainly: typing into list cells was "decided against" (#1587).
- **Outside pull requests** are often merged within days. Several were closed because the maintainer had carried the commit into another PR with credit (#1580, #1759, #1824). UI changes may need a mockup first (`status: needs mockup`).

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
