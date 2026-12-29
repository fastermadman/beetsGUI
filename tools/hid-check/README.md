# Traktor X1 MK3 and Z1 MK2 on openDJ: handover

State on 2026-12-29, measured on the owner's hardware against openDJ `de162c3`.

## What was wrong in openDJ's X1 MK3 mapping

1. The input byte map was wrong for almost every button and most knobs.
2. LED report `0x80` was sent with 48 bytes. The device wants 49, so nothing lit.
3. One byte per light (hot cues and underglow take colour codes, not RGB).
4. The first press after connecting was lost.

All four are fixed in `opendj-fix/Traktor-Kontrol-X1-MK3.js`, whose header holds
the byte and LED layout. The owner confirmed that it works. The Z1 MK2's inputs
were already correct.

The fixed script also adds: MODE switches decks A+B (effects 1+2) and C+D
(effects 3+4), replacing the mixer page. SHIFT + MODE is the controller's own
MIDI mode and is left alone.

## Run openDJ with the fix

Quit openDJ first. The installed app is not changed; `/tmp` is emptied on reboot,
so run all of it again after one.

```bash
cd /Users/valdefar/Developer/beetsGUI && git fetch origin claude/project-thread-gtg2iv && APP="$(ls -d /Applications/openDJ*.app | head -1)" && rm -rf /tmp/hidcheck/controllers && mkdir -p /tmp/hidcheck && cp -R "$APP/Contents/Resources/controllers" /tmp/hidcheck/controllers && git show FETCH_HEAD:tools/hid-check/opendj-fix/Traktor-Kontrol-X1-MK3.js > /tmp/hidcheck/controllers/Traktor-Kontrol-X1-MK3.js && open -n --env OPENDJ_CONTROLLERS=/tmp/hidcheck/controllers "$APP"
```

## Tools

All need `pip install hidapi` and openDJ and Traktor closed.

- `hid_check.py`: compares each control with what openDJ's original scripts
  expect (`--retest` for a short list).
- `led_probe.py`: lights one LED byte at a time; press the button that lit.
- `led_info.py`: prints the X1's report descriptor.

## Open

- **Nudge** reported as doing nothing. The script sets `rate_temp_up/down`, a 4%
  bend only while held, on a playing deck. Not yet confirmed whether that is too
  small to notice, or the buttons are mapped wrong.
- **Screens.** [Encdr](https://github.com/RufusIbiza/Encdr) documents the X1
  MK3's five 128x64 mono screens (reports `0xE0`-`0xE4`, feature `0xF8`-`0xFC`).
  openDJ sends nothing to them. Z1 MK2 screens: no published work found; that
  they use the same protocol is a guess, so read its report descriptor first.
  Encdr's button map was wrong on this X1, so check everything on the device.
- **Map mode skips HID controllers** (`!p.hid` in `crates/app/src/map_mode.rs`
  and `controller_editor.rs`). Supporting them is a Rust change in openDJ.
- Also seen by reading: the Z1 MK2 script loses the first press too, and holding
  SYNC to change tempo also toggles sync.
- Nothing has been posted to openDJ. The bugs above are worth reporting there.
