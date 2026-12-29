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

The script also lights idle buttons dim and active ones bright, blinks the
underglow red near a track's end, and draws on the five screens. **Lights and
screens have not yet been seen on the device.** Nudge works when two tracks play.

## Run openDJ with the fix

Quit openDJ first. The installed app is not changed; `/tmp` is emptied on reboot,
so run all of it again after one.

```bash
cd /Users/valdefar/Developer/beetsGUI && git fetch origin claude/project-thread-2c30v3 && APP="$(ls -d /Applications/openDJ*.app | head -1)" && rm -rf /tmp/hidcheck/controllers && mkdir -p /tmp/hidcheck && cp -R "$APP/Contents/Resources/controllers" /tmp/hidcheck/controllers && git show FETCH_HEAD:tools/hid-check/opendj-fix/Traktor-Kontrol-X1-MK3.js > /tmp/hidcheck/controllers/Traktor-Kontrol-X1-MK3.js && open -n --env OPENDJ_CONTROLLERS=/tmp/hidcheck/controllers "$APP"
```

## Tools

All need `pip install hidapi` and openDJ and Traktor closed.

- `hid_check.py`: compares each control with what openDJ's original scripts
  expect (`--retest` for a short list).
- `led_probe.py`: lights one LED byte at a time; press the button that lit.
- `led_info.py`: prints the X1's report descriptor.

## Open

- **Screens, lights:** run `screen_probe.py` and the command above; report what
  shows. The screen report layout (8-byte header, four parts per screen) comes
  from [Encdr](https://github.com/RufusIbiza/Encdr)'s code for a sister device.
  Effect names are not available to a script.
- **Z1 MK2 screens:** unknown. `screen_probe.py` lists the reports the Z1
  accepts; nothing is sent to it.
- **Map mode skips HID controllers** (`!p.hid` in `crates/app/src/map_mode.rs`
  and `controller_editor.rs`). Supporting them is a Rust change in openDJ.
- Also seen by reading: the Z1 MK2 script loses the first press too, and holding
  SYNC to change tempo also toggles sync.
- Nothing has been posted to openDJ. The bugs above are worth reporting there.
