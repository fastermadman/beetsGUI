# contracts

Data that crosses between languages is defined here and nowhere else.

- `*.schema.json`: one shape each. `npm --prefix ui run gen` writes the TypeScript types to `ui/src/contracts.ts`.
- `examples/`: one per shape. Every language that reads the shape reads these in its tests (Python: `test_contracts.py`).
- `waveform.md`: the one binary file, with its example in `examples/`.
- A change that old readers cannot take raises the number in `$id`, or the version in the file.

A new shape is added when something first needs it.
