# beetsGUI

![beetsGUI logo](assets/icon.png)

A GUI for [beets](https://beets.io) — a real Mac app with its own window, Dock icon and menu bar.

No Electron. No Docker. Just a small Flask server, a single HTML file, and a native WebKit window around them.

![beetsGUI screenshot](assets/screenshot.png)

## Features

- **Inbox** — scan a folder for music not yet in your library (matches on artist/title, not path, so it's correct however previous imports were copied or moved), then import with a keyboard-driven decision queue for matches and duplicates
- **Library** — search and browse your collection by album, track or artist; tracks show as a spreadsheet-style table with a column picker (any real ID3 field — BPM, key, genre, label, ...) and click-to-sort headers; play tracks in the app with a queue and a seekable transport, manage duplicates, cover art and metadata, convert WAV/AIFF/FLAC to ALAC, remove tracks
- **Fix wrong tags** — dry-run AcoustID/MusicBrainz re-tag review for tracks whose tags are wrong (e.g. a record label sitting in the artist field): proposes candidates without writing anything until you accept one, per track or album
- **Export** — playlists and tracklists for Lexicon/Traktor, USB mirror
- **Preferences** (⚙ in the header, or ⌘,) — library/import/plugin config read from your `config.yaml`. Save writes only the settings you changed, after showing each changed line, and keeps the old file as a backup (restart to apply). Also Discogs/MusicBrainz/Beatport4 credentials, and the duplicate-detection fingerprint threshold
- Dark + light mode (follows macOS system preference)

## Requirements

- macOS 11 or later
- [beets](https://beets.io) — `pipx install beets`
- Flask, pywebview and py2app in beets' pipx environment —
  `scripts/build-app.sh` injects them for you; by hand it's:
  ```bash
  pipx inject beets flask pywebview py2app
  ```
- ffmpeg (optional, for lossless → ALAC conversion):
  ```bash
  brew install ffmpeg
  ```
- pyacoustid + the `chroma` plugin (optional, for fingerprint-based duplicate
  detection and the re-tag review — falls back to tag-only matching without it):
  ```bash
  pipx inject beets pyacoustid
  ```

No `fd` needed: the scans that once shelled out to it (Inbox's Utilities,
Library's Formats/WAV-AIFF finder) walk the tree in Python instead.

## Setup

### 1. Clone

```bash
git clone https://github.com/YOUR_USERNAME/beetsgui.git
cd beetsgui
```

### 2. Build the app

```bash
./scripts/build-app.sh
```

This puts **beetsGUI.app** in `/Applications`. Open it like any other app:
it starts its own server when you open it and stops it when you quit
(⌘Q), so there's nothing to keep running in the background. If an import
or another job is still running when you quit, it asks first.

What you get over a browser tab:

- **Browse…** opens Finder's folder picker as a sheet on the app's window
  (in a browser it's a separate dialog that can land behind Safari).
- **Drag a folder from Finder** onto Inbox or Formats and the full path is
  filled in — a browser only ever sees the folder's name.
- **Notifications** when an import is waiting for your decision or a job
  finishes while you're in another app.
- Remembers its window size and position; playback, theme and column
  choices work exactly as in Safari (same WebKit engine).

The app runs on your existing beets install (the pipx venv), so your
plugins and `config.yaml` are the ones it uses. The build is an *alias*
build: it runs the code in this checkout, so `git pull` updates the app
without rebuilding. Logs go to `~/Library/Logs/beetsGUI.log`.

To run the window without building the app (e.g. while developing):

```bash
pipx inject beets pywebview
~/.local/pipx/venvs/beets/bin/python app.py
```

### Alternative: browser / Safari Web App

The server still runs on its own, for a browser, `curl`, or the older
Safari Web App setup:

The new app (Segue) is being built beside today's page. To fetch, build and start both
(needs Node: `brew install node`):

```bash
bash scripts/start.sh
```

The new app is at http://localhost:1612/ and today's page at
http://localhost:1612/old ("Old tools" in the sidebar). Without a build, `/` shows
today's page. To run without building:

```bash
# If Flask is in beets' pipx environment:
~/.local/pipx/venvs/beets/bin/python server.py

# Or if Flask is in your system Python:
python3 server.py
```

Open http://localhost:1612 in Safari. To make it a Safari Web App:
**File → Add to Dock → name it "beetsGUI"** — the server opens it
automatically on next launch.

The Safari Web App has no code of its own to start the server, so
something else has to have it up before you click it:

**LaunchAgent:** starts the server at login and keeps it running,
restarting it if it ever crashes. (beetsGUI.app attaches to this server
when it's running, so the two can coexist — but with the app you no
longer need it.)

```bash
./scripts/install-launchagent.sh
```

Logs land at `~/Library/Logs/beetsgui-server.log`. To undo:

```bash
launchctl unload ~/Library/LaunchAgents/com.beetsgui.server.plist
rm ~/Library/LaunchAgents/com.beetsgui.server.plist
```

## Import

The importer runs **inside** the server through the beets Python API — no
`beet import` subprocess, so match decisions are made in the app instead of
in Terminal. The Inbox tab is a decision queue: candidate cards for
album/track matches, a side-by-side compare for duplicates, and full keyboard
control (`1`-`9` picks a candidate, `Enter` applies, `S` skips, `A` keeps
tags as-is; duplicates use `K`/`S`/`M`/`R` for keep/skip/merge/replace). One
import runs at a time; closing the tab mid-import is safe — reopening the app
rejoins whatever is still running.

Drag a folder (or zip/tar) from Finder anywhere onto the "Scan for new music"
or "Music path" section to fill its path field — no dedicated drop box, the
whole section is the target.

Duplicates are ranked by quality before you're ever asked: a lossy copy of an
album already in the library is skipped automatically, a lossless copy
recommends replacing the existing one, and equal-quality duplicates still ask
with no recommendation either way. See `quality_rank()` in `importsession.py`.
Whether something even counts as a duplicate prefers local AcoustID/chroma
fingerprint comparison over tag matching when a fingerprint is available on
both sides (falls back to title matching otherwise) — run "Compute
fingerprints" under Library → Metadata once to backfill existing tracks, and
tune the match threshold in Preferences. See `_decide_duplicate()` in
`importsession.py`.

The underlying endpoints also work with `curl` alone, for scripting or
debugging:

```bash
# Start: mode is interactive | fast | quiet | timid
# handling is copy | move | keep; incremental and singleton are booleans
curl -s -X POST localhost:1612/import/start -H 'Content-Type: application/json' \
     -d '{"path":"~/Downloads/some album","mode":"interactive","handling":"copy"}'

# Or a curated set of folders (e.g. found while scanning in Inbox, or via an fd search) —
# beets groups them itself, same as `beet import path1 path2`
curl -s -X POST localhost:1612/import/start -H 'Content-Type: application/json' \
     -d '{"paths":["~/Downloads/album1","~/Downloads/album2"],"mode":"interactive"}'
```

```bash
# Watch: status lines, decisions and a final done event, as SSE
curl -sN localhost:1612/import/<id>/events
```

```bash
# Answer a decision. choice is apply|skip|asis|tracks|albums for a match,
# skip|keep|remove|merge for a duplicate, or resume|restart to resume.
curl -s -X POST localhost:1612/import/<id>/decide -H 'Content-Type: application/json' \
     -d '{"decision_id":"<from the event>","choice":"apply","candidate":0}'
```

`POST /jobs/<id>/abort` cancels cleanly, and `GET /jobs/current` returns the
running job plus an import's waiting decision, so a reloaded page can rejoin.
This route is shared across every job type (import, convert, artwork, sync,
Traktor scan) — not import-specific despite the old name it used to have.
An unanswered decision times out after 15 minutes (`BEETSGUI_DECISION_TIMEOUT`)
and aborts the import rather than blocking the server forever.

Test it end to end (needs ffmpeg; runs against a throwaway library):

```bash
~/.local/pipx/venvs/beets/bin/python test_importsession.py
```

`test_smoke.py` drives the real UI in a headless browser against the same
throwaway-library harness — needs Playwright, once:

```bash
pipx inject beets playwright
~/.local/pipx/venvs/beets/bin/playwright install chromium
~/.local/pipx/venvs/beets/bin/python test_smoke.py
```

## DJ workflow notes

- Lossless files (WAV, AIFF, FLAC) convert to **ALAC 24-bit** on import — 32-bit float is handled automatically
- MP3 and AAC are never re-encoded
- Designed for Traktor / Lexicon / Rekordbox workflows
- In-app playback decodes in the browser, so it inherits the browser's codec
  support. Safari plays everything this app produces, including ALAC and AIFF;
  Chrome plays MP3, AAC, FLAC and WAV but **not ALAC or AIFF**, so a library
  converted to ALAC on import is Safari-only for preview. Unplayable files say
  so in the player bar rather than failing silently.

### Relocating a Traktor collection

Importing with **move** changes where the files live, so Traktor's collection
points at the old paths. Export the playlists *before* the import (Export tab →
"Export folders → .m3u"), then in Traktor afterwards:

1. Right-click **Track Collection** → **Check Consistency**
2. Select all missing tracks (**Cmd+A**)
3. Click **Relocate** and navigate to your beets library folder
4. Select multiple files at a time — relocating one at a time freezes Traktor 4.2
5. Cues and grids follow automatically

## Beets plugins supported in Settings UI

Metadata sources: `musicbrainz` `chroma` `beatport4` `discogs` `deezer` `spotify` `tidal`

Enrichment: `fetchart` `embedart` `lastgenre` `fromfilename` `autobpm` `keyfinder` `replaygain` `lyrics`

Maintenance: `duplicates` `missing` `mbsync` `importfeeds` `scrub` `smartplaylist` `unimported`

## Contributing

Pull requests welcome. This started as a personal tool for a DJ/electronic music collection — if you have a different workflow, open an issue.

## About

Built by DR. WARTEMAL — if you'd like to hear what this tool is for, find my music at [soundcloud.com/drwartemal](https://soundcloud.com/drwartemal).

## License

AGPLv3 — see [LICENSE](LICENSE). Licences of dependencies and what they mean for sharing: [docs/licensing.md](docs/licensing.md).
