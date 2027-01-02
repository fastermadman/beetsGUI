---
status: approved
approved: 2026-12-27
language: en
issues: [233, 139, 140, 142, 144, 146, 147, 184, 153, 154, 168, 171, 213, 214, 215]
---

> **2027-01-02:** the places are now two, Library and Inbox (see [build-plan.md](build-plan.md)). Colours, type, parts and key colours below still hold.

> **Approved by FasterMadman on 2026-12-27,** including key colours as the one exception to "colour means sound" (a setting, off at first, built from the start), black as "what you decided" in the light theme, and Preferences as a screen. Where the build order or the changes to issues below differ from [build-plan.md](build-plan.md), the plan wins. Design only, no app code. Index: [README.md](README.md).

# How Segue looks and feels

Open [look/segue.html](look/segue.html) by double-click. It is one file, works offline, and "Walk through" at the top left plays the whole story in eight steps. All music in it is invented. When this text and the file disagree, the file shows the look and this text decides the rules.

![Shape: the whole set as one line](look/2-shape.jpg)

## The idea

**The set is one line, and it is on every screen where you choose music.** Its height is tempo or energy. The Library shows it at the foot, Shape makes it the whole screen, Explore lets it run into the map of candidates, Timeline and Play keep it at the top. The same covers travel between these places in 460 ms, so you never lose where you are.

Five rules follow from it.

| Rule | Means |
|---|---|
| **1. Colour means sound** | Hue is where a sound sits, low to high. Buttons, states and focus have no colour. One written exception: key colours, below |
| **2. The strongest tone is what you decided** | White in the dark theme, black in the light. Your words, your energy, your line, your hand on a knob |
| **3. Grey is the plan, or a machine's word** | The dotted plan, energy read from a file, a knob that follows the plan |
| **4. Unknown stays visibly unknown** | A track with no energy gets a dashed edge and a dashed line. Segue never fills in a number |
| **5. A state is a shape and a word** | Disc: needs you. Two squares: two copies. Arrow: better copy waiting. Dashed box: drive not connected. Dashed ring: no key |

### The line really goes up and down

The ruler fits the set, with at least 8 BPM from bottom to top. A set from 118 to 128 therefore fills the height, and 122 to 124 is a visible step. In the energy view the line shows what tempo cannot.

**Marking energy is one key or one drag:** 1 to 5 on a chosen track in any list, map or card, or drag a cover up or down in Shape. Dragging is refused in the tempo view, because tempo is a fact. The scale stays 1 to 5.

| Energy | Drawn as | From |
|---|---|---|
| Yours | Bars in the strongest tone | 1 to 5, or a drag |
| From the file | Grey bars | A tag from Mixed In Key or similar (#168). How its 1 to 10 maps to 1 to 5 is not checked |
| Worked out from the sound | Grey bars, off until #216 can do it | A setting under Mixing |
| Not marked | A dash, or a dashed cover | |

### Key colours, a setting

**Notation is a setting too** (2026-12-27): Open Key as in Traktor (`1m` moll, `1d` dur), which is the default, or Camelot (`8A`, `8B`). Only the label changes: the hue follows the key, so `1m` and `8A` look the same.

Off at first, in Preferences and as a switch above the key wheel. When on, key labels, the key wheel and the dots in Explore take one hue per Camelot number. A is stronger, B is paler. **Waves, rings and pads keep their sound colours**, so a hue never has two meanings in the same drawing. Text on a key colour is always `#171614`.

Counts are always there, colour or not: the wheel fills each key by how many tracks you have, follows the rest of your focus, and shows "no key" in the middle. The columns in Explore do the same. "Key on every cover" (#171) is its own switch. A record with several keys says "3 keys".

### Your words

A word has an icon from [Lucide](https://lucide.dev) (ISC licence, packed in the app). A new word gets a first icon by looking the word up in Lucide's own keywords, else a plain tag. You change it under Preferences, Your words. The first twelve words sit on pads, on screen and on a Launchpad, and on the keys Q W E R, A S D F, Z X C V. Those letters mean words only while pads are open.

## Places

| Place | What it holds | Replaces today |
|---|---|---|
| **Library** | Tracks (with a small cover per row), Albums, Artists, an album's page. Focus panel with words, key wheel, tempo, energy, states and the raw beets query | Library tab, filters, presets, Columns |
| **Add music** | Drop area, what happened to every file, folders watched, "How to add", "Look first" | Inbox, Scan for new music |
| **Needs you** | One question at a time, a list on the left, one answer for several alike | Import decision cards |
| **New in** | One track at a time: for sets, just listening, later, not for me | Nothing |
| **Listen through** | Twenty cards: this or that, energy, words. The tagging game | Nothing |
| **Shape** | The set as one line, six shapes or your own, pinned tracks, fill the gaps, chapters | Nothing |
| **Explore** | The map, or **Compare**: eight candidates as sound bars on one bar grid | Atlas prototype |
| **Timeline** | The whole mix to scale. One join opens as a lens | Nothing |
| **Play** | Dial, pads, hands and plan, next and ways out | Nothing |
| **Health** | Counts and one button each: keys, copies, covers, names, missing tracks, changes on disk | Duplicates, Cover art, Metadata, Fingerprint |
| **History** | Evenings, lost tracks, changes with undo | Recover tab |
| **Export** | Traktor, Rekordbox, USB, playlist, text list, the mix | Export tab |
| **Preferences** | A place, not a window over the app | Preferences dialog |

Actions on chosen tracks (fix a field, look up again, find a cover, convert, fingerprint, show in Finder, copy, remove) sit in the bar that rises when you choose more than one track, and in the right-click menu. Each opens a sheet from the foot with a before and after. **The only window that blocks is the one for removing.**

**The sidebar is 212 px in the library half and 58 px inside a set.** Sets are shown by their own line instead of an icon. Collections sit between places and sets, and fold away inside a set. A running job is one line at the foot.

![Library](look/1-library.jpg)

### The tagging game

The card asks for a word, an energy, or nothing. Each card adds a point to a line at the foot, as high as the energy you gave. A skipped card is an open dot, and the line goes on. After twenty you see the line you drew. Seven dots show which evenings this week you listened. Nothing is ever lost, broken or counted down, so there is nothing to protect by playing when you do not want to.

![Listen through](look/5-listen.jpg)

### Must-play first

A new set asks two things: what must be in it, and which shape. Pinned tracks carry a dot. Empty minutes between them are shown as minutes, and "Fill the gaps" (G) puts in faded suggestions that you keep, change or undo. The shapes are Slow burn, Peak plateau, Waves, Journey, Sunrise and Afternoon. Dragging the dotted line makes your own.

### Timeline shows the whole mix

#213 asks for a 30-minute mixtape to be edited in one place. So Timeline opens on the whole set: tracks to scale in two rows, empty minutes, pins, tempo, and pad sounds laid over. Choosing a join shows it at the foot. Enter opens it at bar scale, where [ and ] change the rounds, comma and full stop slip the track, and the bass swap can be dragged. The line under the title says what the change does: "The drums stop 4 bars before the chords."

![Timeline](look/4-timeline.jpg)

Drags snap to 8, 16 or 32 bars. Holding ⌘ slips free.

## Tokens

Copy the block at the top of [look/src/style.css](look/src/style.css) to `ui/css/tokens.css`.

| Token | Dark | Light | For |
|---|---|---|---|
| `--bg` | `#171614` | `#eeebe4` | The room |
| `--raise` | `#201e1c` | `#f8f6f1` | Pop-overs, the chosen row |
| `--line` | `#2a2825` | `#dcd7cc` | Rules |
| `--line2` | `#45413b` | `#b9b2a4` | Edges of controls |
| `--plan` | `#7d776c` | `#8a8375` | The plan, unknown. Never text |
| `--dim` | `#a39d91` | `#5f594e` | Second text |
| `--ink` | `#ece8e0` | `#24211d` | Text |
| `--hand` | `#ffffff` | `#000000` | What you decided, focus |
| `--inv`, `--invink` | `#f2eee6`, `#171614` | `#24211d`, `#f7f5f0` | The one filled button per group |

Contrast on `--bg`: `--ink` 14.8 dark and 13.5 light, `--dim` 6.7 and 5.8, `--plan` 4.1 and 3.2 (lines only). The theme follows the Mac unless you choose. Play uses the same two themes.

**Sound ramp**, low to high, in OKLCH (`RAMP` in [look/src/music.js](look/src/music.js)). Light has its own values so waves stay clear on paper. Text on a sound colour uses the dark ramp with `#171614`.

**Type:** Instrument Sans, one variable file, 56 KB, SIL Open Font Licence. Figures are tabular everywhere. Sizes 26 and 600 for a screen's title, 20 for a chosen track, 16 for the bar's title, 14 for a group, 13 for everything else, 12 for second lines, 11 only in drawings. Play goes up to 56.

**Space:** 4, 8, 12, 16, 20, 28, 40. Side margin 20. Top bar 52. Table row 36. Control 32. Radius 7 for controls, 10 for pop-overs, 2 for covers.

**Motion:** 460 ms with a soft stop for the line, 160 ms for the rest. None when macOS asks for less motion.

Every component is on the **Parts** page of the file: buttons, keycaps, segments, chips, checks, pads, energy, states, table row, missing cover, knobs, dialog.

## Rules for whoever builds it

- **One filled button per group,** always what Enter does. Its key is shown inside it.
- **Every drag has a key.** Keys: ⌘K find, ⌘1 to ⌘4 Shape, Explore, Timeline, Play, ⌘Z undo, F focus, / search, W words, 1 to 5 energy, A add, Space hear, I raw tags and fingerprint, Esc back out one step. Set keys stay as in [segue.md](segue.md).
- **G has two jobs:** fill the gaps in Shape, grab to pad in Timeline. They are never on the same screen.
- **Edit in the cell:** E or double-click, Enter saves, Tab goes on, Esc leaves.
- **Undo is offered in the message** at the top, not asked for beforehand.
- **Words:** plain and short. "Album", not "release group". Say what happened and what to do. Say "could not be read", not "failed".
- **No sentence is stored in code** (#184). Every text needs room for 40 % more. Only the reason beside a candidate in Explore may end in "…", because Compare shows it whole. Music names always may.
- **A missing cover** is a ring of the track's own sound.
- **10,412 tracks** scroll in the file by drawing only the rows on screen. The app must do the same.

| Situation | What you see |
|---|---|
| Empty library | A blank record, one button. The line is not shown |
| Drive away | A strip that says what still works. Its tracks go grey, sound becomes a dotted line |
| Job running | A thin line at the foot of the sidebar. Nothing is locked |
| Sound engine stopped | A line at the foot of the sidebar with "Start it again". Library and sets still work |
| No key or tempo | "set" underlined in the table. Not on the map, but counted beside it |
| First run | Library found, nothing there, beets missing, drive away, already open |

## What changes in the issues

Nothing on GitHub has been edited. When this is approved:

| Issue | Change |
|---|---|
| #139 | None. Still a pure move |
| #140 | PR 2 drops dark-and-gold, Jost and DM Mono for the tokens here. The sidebar has two widths, and holds Collections and Sets. Preferences becomes `#/prefs`. Add `#/set/<id>/shape`, `explore`, `timeline`, `play` as routes with a place for the line that never unmounts |
| #142 | Point at Add music, Needs you and New in here instead of `Tilfoj.html` |
| #144 | Point at Library here instead of `Main.html`. Adds the focus panel, words and energy columns |
| #146 | A collection is a kept focus. "Keep" appears once you have narrowed something |
| #147 | Done by First run here: the five cases |
| #184 | Add the "Longer words" switch from the file as a test |
| #153, #154 | One card body for both. The game is Listen through |
| #171 | Becomes the two switches under Preferences, Look |
| #213, #214, #215 | Point at Timeline, Explore with Compare, and Play |

These approved texts need a line changed on approval: [segue.md](segue.md) decision 5 (black is your hand in the light theme, key colours are the one exception) and [app-shell-140.md](app-shell-140.md) (fonts, sidebar, routes).

## Build order

1. **Tokens, font, icons and the Parts page** as real components, in #140 PR 2. Icons are picked by name with [look/icons.py](look/icons.py).
2. **Sidebar, Find, messages, pop-over, sheet.** Same PR or the next.
3. **Library, Tracks view** (#144): the table with windowed rows, focus panel, energy and words. First view a Sonnet session can build from this page alone.
4. **Add music and Needs you** (#142).
5. **Listen through and New in** (#153, #154).
6. **The line** as one component with four layouts, then Shape. Before Explore, which depends on it.
7. **Explore with Compare** (#214), **Timeline** (#213), **Play** (#215).
8. Health, History, Export, first run, in the order their issues stand.

Words and energy need storage in `segue.db` ([track-facts-data-model.md](track-facts-data-model.md)) before step 3 can save them.

## Checked, and not

[look/checks/](look/checks/) holds two scripts, run in Chromium on 2026-12-27.

- **Contrast and overflow:** 33 screens and situations, at 1440 × 900 and 1280 × 800, dark and light, and with longer words in dark at 1280. No page text under 4.5 to 1. Nothing runs outside its box. Two reasons in Explore end in "…" with longer words, as allowed above.
- **Clicks and keys:** 38 checks through marking, focus, editing, filling gaps, finding a track, the join, the game and Needs you. All pass.
- **Not covered by the script:** pop-overs, sheets and the later pages of Preferences with longer words, and text drawn inside waves, maps and the key wheel. It uses the same tokens, and was only looked at.
- **Not tested:** Safari and WKWebView, a Mac, a Launchpad, VoiceOver, and real speed with real files. The page uses `oklch()`, `color-mix()` and `:has()`, so check them on the oldest macOS we support (13) in build step 1.

## Still low fidelity

Health, History, Export and Preferences show structure and tone, not every setting. The grid editor (warp markers, "this is 1", time signature), plugin windows, layers and takes are only hinted at in Timeline. They need their own round when #213 and #219 start.

## Files

[look/segue.html](look/segue.html) is made by `python3 look/build.py` from [look/src/](look/src/). It is a drawing you can click, not code to copy into the app, apart from the tokens, the sound ramp and the icon list.
