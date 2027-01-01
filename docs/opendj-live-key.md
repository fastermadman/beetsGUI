# openDJ's live key, and what it means for Segue (1 January 2027)

Tested on openDJ 0.9.8: over OSC, `/channel1/key` follows the key a deck is actually playing, including key shift and tempo changes with key lock off. Full handover (protocol, numbers, code, limits): [maschine-mk3/docs/opendj-live-key.md](https://github.com/fastermadman/maschine-mk3/blob/main/docs/opendj-live-key.md).

## Why Segue should care

- **Segue is upstream of the pads.** The key openDJ plays from can come from the file's tag. A wrong tag that Segue lets through becomes wrong notes under your fingers, so a trustworthy key (and an easy way to check one by ear) is worth more than before.
- **One definition of "fits".** Shaping a set and lighting pads ask the same question: which notes do two tracks share? Segue could show that between neighbouring tracks, with the same rule VibeStep uses.
- **Live is not the library.** OSC gives the key as shifted right now. Segue's stored key stays the file's key (`/channel1/file_key` in openDJ). Never write the live one back to tags.

Nothing here is decided or planned. It is a note for the next time set shaping is designed.
