# How Segue is built

Rules for the new app (`ui/`, `engine/`, `contracts/`). The aim is to build each thing once, right the first time. Solid and lasting, without ceremony. General working rules are in [LEAN.md](https://github.com/fastermadman/dev-workflow/blob/main/LEAN.md) and are not repeated here.

## Right from the first line

These are expensive to change later, so they come before any screen:

| What | Lives in | Never |
|---|---|---|
| Colours, sizes, space, corners, motion, both themes, and the 24 key colours | `ui/src/tokens.css` | A raw colour, size or `style=` in a screen |
| Buttons, chips, rows, sheets, key labels, energy, waveform | `ui/src/parts/`, all shown on the Parts page | A second version of a part inside a screen |
| Every text | One English catalogue | A sentence in code |
| Data that crosses between languages | `contracts/`, or the Rust set types | Types written by hand in two places |
| Every action and its key | One action list | A key handler inside a screen |
| Changes to tracks and sets | The change log, or `sets.db` | A write that cannot be undone |

## Cost is counted over the app's whole life

What is quick to build can be expensive to live with. When two ways differ, compare what each costs to change, test, debug and keep up to date over the years, not only to write. Take the one that is cheapest over time, also when it takes longer now, and say so in the PR. That is no reason to build for needs nobody has yet: extra code costs something every year too.

## Reuse only when it is worth it

Look before writing: parts, tokens, `libops.py`, then a library. Reuse it if all three are yes:

1. **Solid:** alive, tested, with a licence that fits AGPL.
2. **It fits:** it does what we need without being bent or wrapped heavily.
3. **It does not box us in:** we can replace it without touching the screens or the saved data.

If not, write a small one of our own. Two things that only look alike may stay apart. Share when the same *reason* to change appears a second time.

## Lazy in the right place

- **Build only what this milestone needs.** No setting, layer or option "for later". The table above is the exception.
- **One screen all the way through first.** The Library's track list is built, seen on the Mac and corrected before other screens copy its pattern.
- **Fix the cause.** A mistake found twice becomes a check, not a note.
- **Delete what is replaced** in the same PR.
- **The PR says** what was reused, and what was written new and why.

## Checks, not promises

A rule without a check is forgotten. Each one fails CI with a single line, and each is proven once with a planted mistake.

| Check | Catches |
|---|---|
| Tokens | Raw colours and sizes, `style=`, outside tokens, parts and canvas drawing |
| Types | Strict TypeScript, unused code |
| Shared definitions | Generated files out of date, or two languages reading an example differently |
| Texts | A sentence in code, or a missing entry |
| Parts page | Each part in both themes, with 40 % longer words: contrast and overflow |
| Actions | Two actions on one key |
