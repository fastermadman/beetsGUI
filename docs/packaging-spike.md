# Can Segue ship with beets inside? Result of the packaging spike

2026-12-24, issue #183. Limits were written before measuring: [plans/183.md](plans/183.md). Raw results: [evidence/results.json](../spikes/packaging/evidence/results.json), from [this run](https://github.com/fastermadman/beetsGUI/actions/runs/51640869455) on GitHub's macOS 15 machines.

## Recommendation: Go, with conditions

Python, beets, its plugins, `ffmpeg` and `fpcalc` can live inside an ordinary Mac app. On a machine where Homebrew and every other Python were hidden, the bundled app imported music, wrote tags, converted files and played ranges, and left nothing running when it closed.

- **Bundle a complete Python, do not freeze it.** Copy a standalone Python with normally installed packages into the app ("relocatable" below) instead of using PyInstaller. Both work. They differ in how they go wrong: PyInstaller must be told about every plugin, and when it is not, the app starts and looks healthy with 0 of 19 plugins.
- **Packaging does not decide between Tauri and pywebview.** Both opened a working window. #182 is not ruled out, and this gives no reason to switch either.
- **Run beets as its own process, whichever window is chosen.** That is what makes a crash clean.

**One important part is not proven:** Apple's signing rules. See condition 1.

## Results

Apple Silicon unless noted. "Preset plugins" are the 21 in `configwriter.PLUGIN_PRESETS`; 19 can be imported in an ordinary install without `autobpm`'s packages, so 19 is full marks.

| | PyInstaller folder | PyInstaller one file | Relocatable Python | pywebview app (PyInstaller) | Tauri app (relocatable) |
|---|---|---|---|---|---|
| Installed / zipped | 116 / 54 MB | 54 / 54 MB | 218 / 81 MB | 119 / 57 MB | 227 / 97 MB |
| First start, disk cache emptied | 1.9 s | 2.1 s | 1.3 s | 7.6 s | 5.5 s |
| Second start | 0.5 s | 1.4 s | 0.3 s | 0.8 s | 1.0 s |
| Preset plugins that import | 19 of 19 | 19 of 19 | 19 of 19 | 19 of 19 | 19 of 19 |
| Plugin from the user's own folder | pass | pass | pass | pass | pass |
| `ffmpeg`, `fpcalc`, `mediafile`, empty `PATH` | pass | pass | pass | pass | pass |
| Import, tag edit, convert, ranges, live events | pass | pass | pass | pass | pass |
| Second change refused while one runs; reading still works | pass | pass | pass | pass | pass |
| Second copy on the same library refused | pass | pass | pass | not tested | not tested |
| Normal close, force quit, crash: nothing left | pass | pass | pass | pass | pass |
| Force quit during a conversion: `ffmpeg` stops | pass, 5 s | pass, 5 s | pass, 5 s | **fail** | pass, 5 s |
| Window kills only the engine it started | pass | **fail**, 1 left | pass | does not apply | not tested |
| FastAPI ranges and live events | pass | pass | pass | not tested | not tested |
| Text file, accents and non-Latin names without `LANG`, system language | pass | pass | pass | pass | pass |
| HTTPS | pass | pass | pass | pass | pass |
| Oldest macOS it can open on | 14 | not known | 12 | 14 | 12 |
| Signature still valid after use | not tested | pass | not tested | pass | pass |
| Runs under Apple's hardened runtime, enforced | not tested | not tested | not tested | not tested | not tested |
| Notarised | not tested | not tested | not tested | not tested | not tested |

- **Intel:** the folder and relocatable bundles pass the same checks (149 and 262 MB installed, second start 0.9 and 0.6 s).
- **With `autobpm`** (librosa and numba): 471 MB installed, 161 MB zipped, against 218 and 81 without.
- **Controls:** without the watchdog, a force quit or a crash leaves the engine running on every route. The clean room refused Homebrew, Python and the checkout when asked for them.
- The two finished apps were opened through macOS's `open`, as Finder does, and were not in the clean room. Their first start includes the system's own check of a new app.
- Each start time is one measurement on a 3-core virtual M1.

![pywebview window](../spikes/packaging/evidence/pywebview.jpg)
![Tauri window](../spikes/packaging/evidence/tauri.jpg)

## Conditions for Go

1. **Prove signing with a real Apple developer account.** The apps carry a test signature with the hardened runtime flag, but GitHub's machines have System Integrity Protection off and let a deliberately wrong program through, so running there proves nothing about enforcement. macOS rejects both apps for distribution, as expected for a test signature. Since macOS Sequoia a user can no longer Control-click past that ([Apple](https://developer.apple.com/news/?id=saqachfa)), so notarisation is required for the intended audience.
2. **`server.py` must ask beets directly where the library is.** Today it runs a `beet` command. In a bundle there is none, and it then opens `~/.config/beets/library.db` without an error. The spike replaces two functions from outside; the app needs the change itself. Belongs with #138 or PR #136.
3. **Keep the engine in its own process with the pipe watchdog.** The window holds one end of a pipe. However the window dies, macOS closes it and the engine stops itself and `ffmpeg`. In PR #136 server and window share one process, so a force quit leaves `ffmpeg` running.
4. **One engine per library, enforced by a file lock.** `jobs.py` stops two changes inside one process, not two copies of the app.
5. **Discogs and `bpsync` need sign-in inside the app.** Without a saved login they ask for a code in a Terminal while loading. With no Terminal, beets skips them. They import, but did not become active in any bundle.
6. **Choose packages for the oldest macOS we support.** Left alone, the installer picks a numpy that needs macOS 14. The relocatable build asks for older ones and reaches macOS 12. PyInstaller builds can probably do the same; not tried.
7. **Run the plugin check on every release build**, because a missing plugin gives no visible error.

Smaller points: do not use Tauri's single-file `externalBin` with a one-file bundle, since killing it leaves its second process. Point the standard library at the bundled certificates, or HTTPS fails outside `requests`. Leave `autobpm` out or download it on demand.

## What would change this

- **To No-Go:** a properly signed build that macOS refuses to run, or that Apple refuses to notarise, with no permitted exception that fixes it.
- **To PyInstaller:** if about 100 MB of installed size matters more than the risk of a silently missing plugin.
- **To pywebview or Tauri:** nothing here. That choice belongs to the UI stack and the cost of a second language. The Tauri window took 42 lines of Rust.

## Altitude, Depth, Range

- **Altitude:** the question became "what does a person without a Terminal see?" That is why the wrong library and the silently missing plugins count as failures even though every build tool reported success.
- **Depth:** the `beet` command fallback, the plugins that wait for a Terminal, numpy's macOS 14 requirement and the two-process one-file bundle were all found by running the bundle, not by building it.
- **Range:** the pipe watchdog comes from process supervision, and it replaced the usual "parent kills child". Testing whether a check can fail at all comes from experiment design, and it is what exposed the signing result as unproven. The planned BusyBox idea was dropped: asking beets in-process is simpler than answering as a second program.

## Found along the way, not fixed

`dirfields` is offered in Preferences but does not exist in beets 2.14.1 or on PyPI under `beets-dirfields`. beets logs an error and carries on without it.

The bundled `ffmpeg` comes from the `imageio-ffmpeg` package, whose Linux copy is a GPL v3 build; the Mac copy was not checked. GPL v3 fits the app's current AGPLv3 licence and is one more input to #174.

## Run it again

`spikes/packaging/build_and_check.sh ROUTE` on a Mac with Python 3.12 and the packages in `requirements.txt`. It changes the Mac's language list and empties the disk cache, so use a test machine, not your own. `controls.sh` is safe on any Mac and shows whether that Mac enforces the signing rules.
