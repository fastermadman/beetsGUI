# Design documents: index

These are the **source of truth** for decisions that were expensive to make and are expensive to reverse. Issues say *what to build*; these say *why it is shaped this way*. Read the relevant one before touching the area it covers.

**Rule:** if a PR changes behaviour a design describes, it updates the design in the same PR (the PR template asks). If a design turns out wrong, change the document and say so in the PR; don't quietly drift from it. A document's header carries `status`, the approval date, and the issues it governs; `scripts/check_repo.py` (run in CI) checks the headers exist and the links resolve.

## In git

| Document | Language | Status | Governs |
|---|---|---|---|
| [track-facts-data-model.md](track-facts-data-model.md) | da | approved 2026-11-17 | `segue.db` / `sg_*` / `sg_set` / change log / cues / history; #151, #152, #159, #160, #161, #156, #158 |
| [app-shell-140.md](app-shell-140.md) | en | approved 2026-11-17 | App shell, router, view contract, legacy bridge, native drop; #140 (PRs 1-4), later views |
| [ui-stack.md](ui-stack.md) | en | draft 2026-11-26 | UI libraries (Preact, Vite, TanStack, canvas) and where Rust does and does not fit; #150 |
| [play-history-traktor.md](play-history-traktor.md) | da | reference (adopted by the data model) | `playhistory.db` from Traktor sessions; #161, #158 |
| [atlas.md](atlas.md) | en | approved 2026-12-25 | Atlas: the field, the eight next tracks, the energy curve, Fill the gaps, and the parts behind them; #203, informs #158, #160, #168, #169, #178 |
| [mixtape-render.md](mixtape-render.md) | en | draft, not approved | Set list with chosen transitions, automation lanes, offline render/bounce, master-bus VST chain; supersedes #175's scope; #164 |
| [segue.md](segue.md) | en | approved 2026-12-26 (direction) | Segue as one product: the set, grids and time signatures, the track selector, loops and hardware, the audio engine, plugins, build order; supersedes parts of mixtape-render.md and ui-stack.md; #207, #160, #175, #182 |
| [set-model.md](set-model.md) | en | draft, built in #211 | What a set is, the ripple rules, `sets.db`, undo and versions; #211, #212, #213, #160 |
| [build-plan.md](build-plan.md) | en | approved 2026-12-27 | What Segue is built on, the milestones in order, engine tests, and what happens to every open issue and PR; #235, replaces the orders in #150, #151, #164, #221 |
| [look.md](look.md) | en | approved 2026-12-27 | How Segue looks and feels: the set as one line, tokens, components, every place, key colours, words with icons, build order. Clickable file: [look/segue.html](look/segue.html); #233, changes #140, #142, #144, #146, #147 |
| [prototypes/auto-cues/](prototypes/auto-cues/README.md) | da | prototype, unapproved | Phrase-snapped mix in/out cues; to be scored in #137/#156 |
| [archive/fable-brief-2026-11-17.md](archive/fable-brief-2026-11-17.md) | en | snapshot, may be stale | Status brief written for a design session |

Language: the user writes Danish, so older design notes are Danish; the **app UI, code, issues and PRs are English**.

## Reference exports (static HTML, not approved designs)

Product vision, the Lexicon/MIXO comparison and the 19 UI mockup boards were claude.ai artifacts; they now live in git as standalone HTML under [artifacts/](artifacts/README.md) (open [artifacts/index.html](artifacts/index.html) in a browser). They are historical references: if a decision in them starts to drive code, copy the decision into a document here. The enrichment proposal (#151) and the auto-cues write-up exist as issue text and project memory.

## When code lands

- `segue.db` has numbered migrations (`seguedb.py`): a schema change needs a new number **and** an update to the data-model document. `scripts/check_repo.py` checks that the document names the current schema version.
- `sets.db` has its own migrations in `engine/setmodel/src/store.rs`, in Rust. Run its tests with `cargo test --manifest-path engine/Cargo.toml`.
- #140 PR 1 adds `test_ui_core.py`: add its step to `.github/workflows/test.yml` (the guard fails if you forget).
