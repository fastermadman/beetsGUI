# Licences: what Segue can be shared as (#174)

Checked 2026-12-24. **Not legal advice.** Have a lawyer review this before any public or paid release.

**Today:** the repository's `LICENSE` is GNU AGPL v3, and the README says "AGPLv3". Nothing states "or later", so read it as v3.

**Decision (FasterMadman, 2026-12-26): Segue stays AGPLv3.** VST plugin support is wanted. Pedalboard fits AGPLv3, but whether it ships inside the app or as an add-on (A or B below) has not been decided.

## Dependencies

"Fits" means: can be combined with an AGPLv3 app and passed on to others. Versions are the latest on PyPI on the check date unless marked pinned. "Planned" means not in the code yet.

| Dependency (version) | Code | Models or data | Fits | What it restricts | Used for |
|---|---|---|---|---|---|
| beets (2.14.1, pinned) | MIT | | yes | keep the notice | engine, shipped today |
| mutagen (1.48.1) | GPL-2.0-or-later | | yes | source to recipients | tag writing, via mediafile and the beets `scrub` extra |
| Unidecode (1.4.0) | GPL-2.0-or-later | | yes | source to recipients | required by beets |
| Flask (3.1.3), mediafile, confuse, jellyfish, numpy and similar | BSD / MIT | | yes | keep the notices | server and beets |
| pyacoustid (1.3.1), Chromaprint | MIT; Chromaprint LGPL-2.1 | AcoustID is a web service with its own terms (needs check) | yes | LGPL terms for `fpcalc` | fingerprinting |
| ffmpeg | LGPL-2.1+, or GPL if built with `--enable-gpl` | | yes, unless built `--enable-nonfree` | a bundled build needs its own source offer; check the build's flags | decoding, converting |
| pywebview (6.2.1) | BSD-3-Clause | | yes | keep the notice | app window (PR #136) |
| PyInstaller (6.22.3) | GPL-2.0-or-later with a bootloader exception | | yes | none on the built app | packaging (#183) |
| librosa (1.1.0) | ISC | | yes | keep the notice | BPM via beets `autobpm` |
| libKeyFinder, keyfinder-cli | GPL-3 | | yes | source to recipients | planned (#137) |
| [Essentia](https://essentia.upf.edu/licensing_information.html) (2.1b6.dev) | AGPL-3.0 | | yes | source to recipients and network users; a proprietary licence is sold by UPF | planned (#137, #156, #166) |
| [Essentia models](https://essentia.upf.edu/models.html) (TempoCNN, mood, embeddings) | | CC BY-NC-SA 4.0 | **no**, not as part of an AGPL release | **no commercial use**; proprietary licence on request | planned, optional |
| [Pedalboard](https://github.com/spotify/pedalboard) (0.9.26), bundles JUCE and Rubber Band | GPL-3 | | yes (GPLv3 §13) | source to recipients; the combined work carries the AGPL network clause | planned (#175, mixtape render) |
| Rubber Band | GPL-2.0-or-later, or paid | | yes | source to recipients | planned, time stretch |
| Signalsmith Stretch | MIT | | yes | keep the notice | candidate stretcher |
| [Demucs](https://github.com/facebookresearch/demucs) (4.1.0) | MIT | weights tagged MIT, but [users question it](https://huggingface.co/adefossez/HTDemucs/discussions/1) with no answer; training data includes research-only sets | code yes, **weights need check** | unclear for commercial use | parked (#172) |
| madmom (0.16.1) | BSD | CC BY-NC-SA 4.0 | code yes, **models no** | **no commercial use** | chord candidate (#167) |
| Chordino (via chord-extractor 0.1.3) | GPL-2.0 (check whether "or later") | | needs check | GPL-2.0-only would not fit | chord candidate (#167) |
| All-In-One (`allin1` 1.1.0) | MIT | weights: needs check | code yes | its own dependencies (madmom among them, to verify) | possible for structure (#156) |
| [VST 3 SDK](https://www.soundonsound.com/news/steinberg-adopt-mit-license-vst3) (3.8) | MIT since October 2025 | | yes | keep the notice; the VST name has its own trademark rules | plugin hosting |
| Third-party VST3/AU plugins | each vendor's own | | not shipped | the user loads their own; never bundle one | #175, mixtape render |
| Bundled fonts (Jost, Drafting Mono, Gnomon) | [SIL OFL](https://indestructible-type.github.io/Drafting) (needs check: no licence file in the repo) | | yes | ship the OFL text; not sold on their own | the UI |

Not covered: the UI prototype and UI libraries (MIT, ISC, BSD or Apache-2.0 according to `docs/design/ui-stack.md`), and the Tauri crates in PR #187. A real app bundle needs a generated list of every transitive dependency.

## The three choices for Pedalboard

| | A: AGPL, Pedalboard inside | B: Pedalboard as a separate optional add-on | C: No Pedalboard |
|---|---|---|---|
| Licence of the app | AGPLv3, as today | AGPLv3, as today | AGPLv3, as today |
| Transition preview with plugins | built in | works after the user installs the add-on | ffmpeg effects only, no VST3/AU |
| Extra work | none | installer, version checks, a second test path | own render code for stretch and effects |
| Extra duty | ship Pedalboard's source (with JUCE and Rubber Band) | the same if we distribute the add-on | none |
| Later move to a non-copyleft or paid licence | blocked by Pedalboard | still blocked by other parts, see below | still blocked by other parts |

B and C change little on their own. mutagen and Unidecode are already GPL, and Essentia is AGPL. A closed-source Segue would need all of those replaced or relicensed, whatever happens to Pedalboard. Whether an add-on loaded by the app counts as a separate work is a legal question.

## What it means when Segue leaves your Mac

| Situation | What you must do | What blocks it |
|---|---|---|
| Personal use | nothing | nothing |
| Share the source on GitHub | keep `LICENSE` and notices | nothing; do not commit model files |
| Give someone a Mac app bundle | offer the complete matching source, include every licence text and notice | NC models inside the bundle are only safe if it is free and non-commercial; simplest is that the user downloads them |
| Run it as a website | offer the source to every network user (AGPL §13) | NC models if the service earns money |
| Sell it | allowed under GPL/AGPL, but buyers may copy it freely | NC models and madmom models, unless licensed |
| Mac App Store | | App Store terms have [conflicted with the GPL](https://lwn.net/Articles/391423) before; only realistic if every (A)GPL part is replaced or relicensed. Notarised direct download avoids this |

FasterMadman is the only author in the git history (two names). That keeps the option to relicense Segue's own code; it needs a contributor agreement if others send code. It does not change the licences of dependencies.
