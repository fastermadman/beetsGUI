# How Segue is built

Rules for the new app (`ui/`, `engine/`, `contracts/`). The aim is to build each thing once, right the first time. Solid and lasting, without ceremony. General working rules are in [LEAN.md](https://github.com/fastermadman/dev-workflow/blob/main/LEAN.md) and are not repeated here.

## Think before building

FasterMadman's ethos, for work where there is something to decide. A small fix just gets fixed.

- **Altitude:** start from the outcome, not the task. Each issue says what you can do or hear afterwards. If the task as written does not lead there, say so before building it.
- **Depth:** work as a leading expert in the field would, and go one level below the task: the real files, the data, the tool's source, the actual cause. Measure instead of assuming.
- **Range:** look at how other fields solved the same problem, such as instruments, games, film editing or aviation. Bring an idea in only when it makes the outcome better.

The PR says in a line or two what this changed, if it changed anything.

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

## One command

`bash scripts/check.sh` runs every check on a Mac or Linux, with throwaway libraries. CI runs the same tests on Linux only.

- A new `test_*.py` is picked up by itself; give it a CI step too (`scripts/check_repo.py` insists).
- A feature arrives with its check. A mistake found by hand gets a case (`test_promos.py` holds the first ones) before it is fixed.
- A person is asked to look only at what a check cannot judge, and the PR says what that is.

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
