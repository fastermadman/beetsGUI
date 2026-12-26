---
status: draft
language: en
issues: [150, 151, 164, 138, 139, 140, 141, 143, 159, 160, 161, 168, 174, 178]
---

> **Draft, not approved.** A map over documents and issues that already exist; it decides nothing new except the ordering recommendations marked **Recommendation**. If it disagrees with an approved design or an issue's "Depends on", the design or issue wins and this file is fixed. Index: [README.md](README.md).
> State as of **2026-12-03**, read from GitHub that day: every issue named below is still open, and the only open PR is #136 (draft). Merged since the build-order comment on #150: #162, #163, #176 (mixtape design, draft), #177 (UI stack, draft), #179 (Onlook scaffold).

# Masterplan: how Segue is built

One page that answers: in what order, what can run at the same time, what needs the Mac or the real collection, and what is waiting for a decision from FasterMadman. The details stay in the issues and designs linked here.

## The phases

| Phase | What the user gets | Tracking | Design |
|---|---|---|---|
| **0 Ground** | The app runs as a Mac app and its code is ready for a shell | #138 → #139 → #140 | [app-shell-140.md](app-shell-140.md) |
| **1 Mac app, Add music, Library, first run** | Drop music in, browse covers, collections, first-run guide | #150 (#138-#149, #39) | [app-shell-140.md](app-shell-140.md) |
| **Data (parallel to 1)** | `segue.db`, track identity, change log, sets, play history | #159 → #160 → #161 | [track-facts-data-model.md](track-facts-data-model.md) |
| **2 Enrichment** | Listen through, New in, Mixes, set ETA | #151 (#152-#158) | [track-facts-data-model.md](track-facts-data-model.md) |
| **3 Analysis and mix intelligence** | Key over time, energy, mix score, set diagnosis, cue template, render | #164 (#165-#175), #137 | [mixtape-render.md](mixtape-render.md) (draft) |

Phase 2 and 3 build on phase 1 and the data track; nothing in them changes phase 1.

## Dependency map

```
#138 (Mac) → #139 → #140 ┬→ #142 (needs #141 too) → #39
                         ├→ #144 (needs #143 too) → #145, #146
                         └→ #148 (needs #147)                      → #149 last
#141, #143, #147: start now, no dependency on the UI spine
#159 → #160 → #161            #159 → #152 (server) ; #144 → #152 (UI)
#152 + #140 → #153 → #154 (+#141, #142, #39)
#146 + #152 + #160 → #155        #161 + #152 + #156 → #158
#137 (collection) + #152 → #156 → #157, #173
#159 + #152 → #165 → #166, #168 → #169 → #170 (+#161)
#174 (licence) → #172, #175          #143 + #144 → #171
```

## Three kinds of work

### Cloud, can run in parallel today

Server-only or docs-only, no Mac or collection needed. One session per lane; merge one at a time and rebase (they share `server.py`).

| Lane | Issue | Model · effort | Mode |
|---|---|---|---|
| Data | #159 `segue.db` foundation, then #160, then #161 | Sonnet · medium | auto / plan |
| Import | #141 "Needs you" parking | Opus · high | plan |
| Albums | #143 album grid data + thumbnails | Sonnet · medium | plan |
| Design | #147 first-run mockups | Opus · medium | auto |
| Docs | #174 licence table | Sonnet · low | auto |

**Hard rule:** only one lane at a time touches `beetsgui.html` / `ui/`. That is the UI spine below; nothing else edits it until #140 PR 2 has merged.

### Needs the Mac

- **#138** run and verify the desktop app, land #136. Gates the whole UI spine. Sonnet · low, auto.
- **#140 PR 4** native drop check (needs #136 merged).
- **#149** acceptance with a real person.
- Everything involving `app.py` packaging.

### Needs the real collection (FasterMadman at home)

- **#137** key/BPM benchmark against Traktor and Mixed In Key. Gates #156, #165-#167, #173.
- Ground-truth keys for the key-over-time proof of concept (#166).
- #161 must verify Traktor field names on real files.

## The UI spine (one lane, serial)

#138 (Mac) → #139 pure move into `ui/` → #140 PR 1 core, PR 2 shell, PR 3 dock, PR 4 drop → then #142 and #144 can run as two parallel sessions (separate `ui/views/<place>.js`; the only shared line is `routes.js`) → #145, #146, #148, #39 → #152 UI part → #153.

## Waiting for a decision from FasterMadman

| Decision | Blocks | Where | Recommendation |
|---|---|---|---|
| **UI stack**: approve, change or reject [ui-stack.md](ui-stack.md) (Preact + Vite supersedes "no build step" in `CLAUDE.md`) | #140 PR 1 onwards (what language the views are written in), and the `ui-prototype/` port path | PR #177 merged as draft; #178 is the Onlook trial | Decide **after #139 and before #140 starts**. #139 is a pure move and survives either answer. Use the #178 prototype to judge the look, and run the one-component Radix-via-compat spike the doc asks for. |
| **Energy scale** 1-5 (approved) versus 1-10 | #168, and by it #169, #170 | #164, #168 | Answer when #165 is about to start; #168 itself comes later. |
| **Licence** (Essentia code AGPL, models non-commercial, Pedalboard GPLv3) | #172, #175, and any sharing of the app | #174 | Cheap (Sonnet · low) and nothing depends on it first, so run it now and decide before anything is shared. |
| **Mixtape-render design** approve or not | #175 is rewritten from it | [mixtape-render.md](mixtape-render.md), draft | After #174. |
| **App name** (Segue: trademark risk) | public release only; code keeps saying beetsGUI (#76) | project memory | Decide before the first outside user. |
| **`SUPPORT_DIR` ownership** (#136 `app.py` versus #159) | start of #159 | build-order comment on #150 | Put the resolver in a new module that `app.py` imports, so #159 does not wait for #138. |

## Recommended next five steps

1. **FasterMadman on the Mac: run #138** (Sonnet · low, auto). It is the only thing blocking the UI spine, and it needs the Mac.
2. **Start the four cloud lanes now:** #159, #141, #143, #147 (models in the table above). First check each issue has not already been run or commented on.
3. **Run #174** (licence table, Sonnet · low) alongside; it is cheap and clears the longest-waiting decision.
4. **When #138 is green: #139** (Sonnet · medium, plan → auto), then **decide the UI stack** before #140 starts.
5. **#140 PR 1-3** as Opus plan then Sonnet build; in parallel #160 after #159, then #161. Stop here and re-plan: #142/#144 two-session split, #152, and the first #137 session at the collection.

## Not now

- **Do not start:** #145 and #146 before #144; any view work before #140 PR 2; anything that writes `sg_*` before #159; #153 before #152 and #140.
- **Parked:** #172 stems, #175 transition preview (superseded in scope by the mixtape-render draft), MIDI/OSC, a live VST host.
- **Standalone, any time after the docs PRs:** #135 CI timeout and `CLAUDE.md` trim, #129 tooltips. #122's spacing part is absorbed by #140 PR 2.
- **Older design-pass issues** (#89, #119-#127, #80) are folded into phase 1 by #150's "existing issues this phase settles"; close them when their superseding issue merges, not before.

## Session rules (from the issues, restated)

- Use each issue's `model:` / `effort:` labels and its plan-mode line; ⏸ marks mean stop and ask before switching model.
- Sonnet by default; the session flags and stops if Opus would give clearly better results.
- Never chain phases in one session without asking.
- Tests run on beets 2.14.1 / Python 3.12; never against `~/.config/beets` or `/Volumes`.
