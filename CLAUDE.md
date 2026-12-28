# CLAUDE.md — beetsGUI

Read this before making changes. It's the essence, not a re-hash — every
claim here traces to a docstring/comment at the cited location; read that
for the full reasoning, not this file.

## What this is

Local web app for [beets](https://beets.io), shipped as a Mac app.
`server.py` (Flask, port 1612) + `beetsgui.html` (single file, no build
step, no npm).

**The new app in `ui/` does have a build step** (Preact, signals, strict
TypeScript, Vite; #237). It is served at `/` from `ui/dist`, which is not
committed; `beetsgui.html` is at `/old`. `beetsgui.html` still has none.
Never assume a build step exists for it. Start both with `scripts/start.sh`.
Read `docs/building.md` before writing anything in `ui/` or `contracts/`.

- `npm --prefix ui run check`: tokens, types, shared definitions, texts, actions.
  Each fails with one line that says what to do. `test_frame.py` drives the new
  app's frame: places, keys, job line.
- Add music and Needs you (`views/AddMusic.tsx`, `NeedsYou.tsx`) always import in `auto`; `test_add.py` drives them.
- Places are hash addresses in `ui/src/router.ts`; every action and key is in
  `ui/src/actions.ts`. `test_parts.py` checks the Parts
  page (contrast and overflow, both themes, longer words) on the built page.
- Raw values live in `ui/src/tokens.css`, canvas drawing in `ui/src/draw/`, parts in `ui/src/parts/` (each one on
  the Parts page), texts in `ui/src/texts/en.json`.
- **After changing a Python `MESSAGES` list or a schema in `contracts/`, run
  `npm --prefix ui run gen`** and commit the result.
- `test_contracts.py` also needs `jsonschema` (`pipx inject beets jsonschema`).

**`engine/` is Rust.** `cargo test --manifest-path engine/Cargo.toml` (needs
`ffmpeg`, and on Linux `libasound2-dev`). `analysis.py` runs it and `engine/keytempo` (key and tempo with confidence,
`/keytempo/<id>`; never written to tags or beets) over the library and stores
`analysis.db` in the app data folder (`/analysis`, `/waveform/<id>`; build with
`cargo build --release -p peaks -p keytempo`, as `scripts/start.sh` does). `engine/peaks` reads one audio file and writes its waveform
(`contracts/waveform.md`).
`engine/decks` is the sound engine: two decks with key lock,
loops and jumps (page `#/decks`, started by `decks.py`). Its two rules: `mixer.rs` runs on
the sound card's thread and never waits or asks for memory (`tests/realtime.rs`), and
`planner.rs` makes everything ready ahead of time. `DECKS_NO_CARD=1` runs it without a
sound card. `engine/stretch/vendor` is Signalsmith Stretch with one fix, marked "Segue";
keep it when updating.

`app.py` is the desktop shell: a pywebview (WKWebView,
not Chromium — ALAC playback depends on that) window that starts the server
as its own process (`window_server.py`, #194), or attaches to one a Terminal
or the LaunchAgent already has on the port. The server process ends, ffmpeg
included, when the window's end of its stdin pipe closes. One server per
library: `serverlock.py`, taken in `get_library()`, only in a server.
`scripts/build-app.sh` wraps it as `beetsGUI.app` via a py2app alias build
(see `setup_app.py`). `python server.py` + a browser still works and
must keep working; page JS gates desktop-only behaviour on
`isDesktopApp()`.

## Design docs are the source of truth (`docs/design/`)

Approved designs live in git, not in chat threads or artifacts: start at
`docs/design/README.md`. The data model (`segue.db` / `sg_*` / change log, #159+)
and the app shell (router, view contract, legacy bridge, #140) are decided there;
don't re-derive them from the issue text, and don't diverge from them silently —
change the doc in the same PR. `scripts/check_repo.py` (CI job `guards`) checks
that every `test_*.py` has a CI step and that the design headers/links are valid.

## Local dev environment must match CI's pins (#47, #85)

CI (`.github/workflows/test.yml`) pins `beets==2.14.1` and Python `3.12`
deliberately — "a red run here should mean this PR broke something, not
beets shipped a new release." Check both before trusting any local test
result:

```
pipx list                              # look for "beets 2.14.1, installed using Python 3.12.x"
```

If either is off, rebuild rather than patch around it — the venv holds
nothing but installed packages, so this is safe and cheap:

```
pipx uninstall beets
pipx install --python python3.12 beets==2.14.1
pipx inject beets flask playwright
~/.local/pipx/venvs/beets/bin/python -m playwright install chromium
```

This bit hard, twice, in the same session:
1. An entire session's worth of local "all green" runs were against beets
   2.11.0 (pipx had silently drifted to whatever `python3` was newest at
   install time). Merging on that basis shipped a real bug (#12/config-path,
   below) that only exists on 2.13+.
2. `pipx runpip beets install beets==X` (upgrading the package without
   `pipx install`/`pipx reinstall`) changes what's actually installed but
   leaves `pipx list`'s own version label stale — don't trust that label
   alone; `pipx runpip beets show beets` reads the real installed version.

If a local run and CI disagree, assume the version mismatch first, not a
flaky test.

## Non-negotiable safety rule

**Never point a test, a script, or an experiment at `~/.config/beets` or
`/Volumes`.** The user has a real, live beets library on external drives.
Every test uses a throwaway `BEETSDIR` in a temp dir — copy the pattern in
`test_importsession.py`'s `start_server()`/`stop_server()`, don't invent a
new one. If you need to inspect real files (e.g. to check tags), reading is
fine; writing/importing/deleting through them is not, without asking.

The same goes for the app's own data, `~/Library/Application Support/beetsGUI`
(`appdata.py`): a test that starts `server.py` sets `BEETSGUI_SUPPORT_DIR` to a
temp dir, because the server writes to `segue.db` at startup.

## Which track is it? (#159)

A beets item id is not an identity (beets reuses them), and neither is `sg_uid`
on an item (a re-import copies it to whatever file is at that path). Go from
item to track with `identity.track_for_item()`, nothing else. To write a
flexible attribute on an item that may have been removed meanwhile, check it
inside the same `lib.transaction()` like `identity._stamp()`: beets stores it
anyway, and the next item to get that id inherits it.

## Request-boundary security model (#12, #28)

Two `before_request` guards in `server.py`: Host check (`_reject_foreign_host`,
blocks DNS rebinding) and Origin check (`_reject_foreign_origin`, blocks a
cross-site page's POST — Host alone doesn't catch this, a cross-site request
still carries `Host: localhost:<port>`). Both are needed; three separate
audit passes (#11, #27, #38) treated the Host check plus a "JSON needs a
preflight" assumption as sufficient, which a `text/plain` body (CORS-safelisted,
no preflight) defeats. If you add a mutating endpoint, it inherits both
guards automatically — don't add your own CSRF handling per-route.

No `subprocess` call anywhere uses `shell=True` — every one takes an argv
list. Keep it that way; string-built shell commands were the root cause the
old `/run` endpoint got deleted for (see `docs/audit-2026-08-security-review.md`).

## Scope pattern (#63/#64)

Every list/action endpoint takes `{"scope": {"query": "..."}}` or
`{"scope": {"ids": [...]}}`, never a bare hand-typed query — `libops.scope_query()`
turns either into the query string `libops.matching_ids()`/`split_query()`
consume. The Library list and every action share this same resolution path
on purpose (see `libops.matching_ids()` docstring) — don't add a second way
to filter that could disagree with it.

## Query building lives in two places that must agree

- Server: `libops.split_query()` — beets' `shlex.split()`, falls back to a
  plain whitespace split on an unbalanced quote (an apostrophe in a name
  like `O'Brien` is not an error here, #12).
- Client: `shellQuote()` in `beetsgui.html` — POSIX single-quotes filter
  values. This isn't just display: it's the actual query the app sends to
  `/library*`, and it's also what a user would paste into a real shell if
  they used the old Command box (deleted #12) or the current filter's raw
  query box. `test_filter.py` cross-checks both sides against real `bash`
  and real beets — extend it, don't hand-verify a quoting change.

## Paths in `library.db` can be relative (beets 2.11+)

`resolve_item_path()` in `server.py` handles both forms — since beets
2.11 (upstream #6460), paths under `directory:` are stored relative to it.
A relative path is normal, not corruption (#78) — don't "fix" a relative
path by treating it as a decoder gap or a broken import.

## Job model

`jobs.py`: one beets job at a time, globally — not one-per-type. beets'
own `config`/`Library` are process-global and not thread-safe for concurrent
mutation, so import/convert/artwork/sync/Traktor-scan all share one
single-flight registry. `GET /jobs/current` and `POST /jobs/<id>/abort` are
shared across every job type, not import-specific — the route names don't
say "import" despite older docs (including README, before this session)
sometimes calling them that.

Two additions from #141. A job with `short = True` (carrying out one parked
answer) makes a newly started job wait behind it instead of being refused.
`jobs.when_idle(hook)` runs a hook when the slot is free and nobody is in line;
work that must not be refused is stored first and started from there.

## The import ledger (`parked.py`, #141)

Every import, in every mode, writes down each audio file it finds *before* beets
reads it, and gives it exactly one outcome: imported, parked, skipped or failed.
The summary at the end is a check, not a tally. Things that break it silently:

- **Order.** Store the parked album first, then return beets' "skip". Never the
  other way round.
- **A new way for an album to leave the pipeline** needs a `settle(...)` call, or
  it ends as `import.failed.unaccounted`.
- **Reasons are codes with values**, never sentences. The English is in
  `parked.MESSAGES`; `test_parked.py` fails on a code without a text.
- **Import options** are set inside `_import_options()`, which takes all of them
  back. Assigning `config['import'][...]` outside it leaks into the next import.
- **"Remove" and "merge" on a duplicate:** beets searches for the duplicates
  again and acts on every hit. `_real_duplicates()` limits it to the ones shown.
- **Tests must set `BEETSGUI_SUPPORT_DIR`** when they start a server (the
  `start_server()` harness does), or they write to the user's real app data.

Resolving a parked album uses the stored files and the stored candidate. It never
walks the folder again and never looks the candidate up again.

## The library is asked of beets in-process, with no fallback (#12, #193)

`beetspaths.py` reads config, `library:` and `directory:` with beets' own
loader, on a fresh object (not the global `config`, which jobs mutate). No
`beet` subprocess: a packaged app has none. Invariants:

- **Never answer with a guessed library.** If it can't be read, raise
  `beetspaths.ConfigError` (500 with `code`/`values` for translation;
  `/status` carries it as `config_error`). Showing another library without
  an error is the worst way to fail.
- **Only a successful answer is cached** (`lru_cache` skips exceptions).
  `/config/save` clears the cache.
- **Stricter than beets on `include:`** — beets warns about an unreadable
  include and carries on with its default library. Here it's an error, and
  `importsession.get_library()` opens the library from the same strict read,
  not from the global `config`.
- `get_config_path()` is always `config.yaml` (which need not exist yet),
  never an included file, and works when the YAML is broken.

## Traps that already bit once here

- Some endpoint URLs in `beetsgui.html` are built by string concatenation
  (e.g. `'/library/'+kind` in `runMaint()`), not written as a literal.
  `git log -S'/library/write'` or a plain grep for the literal route string
  will report "never referenced" even when a real button calls it — this
  produced a wrong dead-code finding in this session's own audit. Trace the
  actual call sites (read the onclick handler through to the fetch/postJSON
  call) before concluding something is unused.
- A local test suite that's all green proves nothing if it ran against the
  wrong beets/Python version — see the pin note above. This shipped a real
  bug to `master` for about 20 minutes before CI caught it.
- `find_beet()` in `server.py` checks hardcoded macOS/Homebrew/pipx paths
  first, falling back to a `which beet` subprocess call only if none of
  them exist. That fallback is dead weight on a dev Mac but is exactly what
  runs on a bare Ubuntu CI box. If you mock `subprocess.run` broadly in a
  test that goes through `find_beet()`, that call silently consumes one of
  your staged mock responses on CI only. Patch `server.find_beet` directly.
- A CI failure's traceback and your own `print(..., flush=True)` debug
  lines can appear **out of chronological order** in `gh run view --log` —
  stdout and stderr are two different streams that the log collector
  interleaves by arrival time, not execution order. Don't debug based on
  the apparent print order in the log; trust call counts/values, not
  sequence, unless everything is on the same stream.

## Testing

Every suite is a `test_*.py` at repo root, each runnable standalone:
`~/.local/pipx/venvs/beets/bin/python test_<name>.py`. Most need `ffmpeg`
on PATH; check your beets/Python version matches CI's pin first (see
above). `test_smoke.py` drives a real headless Chromium via Playwright —
it's the only one that exercises `beetsgui.html`'s actual DOM/JS rather
than the HTTP API, and it has already caught a bug (a format preset
referencing a field that doesn't exist) that every API-level test missed.
If you touch UI behavior, extend this one, not just the API-level tests.

All of them run in CI (`.github/workflows/test.yml`, since #85/#86) — cheapest/
most self-contained first, `test_smoke.py` last (real browser + real
import + real server, by far the slowest). If you add a new `test_*.py`,
add its step to that workflow too, or it silently won't gate merges.

No `fd` or `xld` dependency — both were removed from what the app actually
calls; don't reintroduce a shell-out to either without a documented reason.
