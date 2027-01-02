# Waveform file, version 1

Written by `engine/peaks`, read by the page. One file is one list of columns: the
overview of a track, or its full detail. Numbers are little-endian.

| Byte | Size | Field | Means |
|---|---|---|---|
| 0 | 4 | magic | `SGWV` |
| 4 | 2 | version | 1. A change that old readers cannot take raises it |
| 6 | 1 | mp3 case | 0: not an MP3. 1 to 4: cases A to D below |
| 7 | 1 | reserved | 0 |
| 8 | 4 | sample rate | Hz, as decoded |
| 12 | 8 | frames | Length in samples per channel, from time zero |
| 20 | 4 | columns | How many columns follow |
| 24 | 4 × columns | columns | `low`, `mid`, `high`, `peak`, one byte each |

- **Time zero** is where `ffmpeg` says the sound starts: the encoder's lead-in is left out.
- **Overview:** `min(1000, detail columns)` columns that share the whole length.
- **Detail:** 150 columns a second. Column `i` starts at sample `ceil(i × sample rate / 150)`.
- **`low`, `mid`, `high`:** RMS of the mono mix below 250 Hz, between, and above 2,500 Hz.
  **`peak`:** the largest sample in any channel.
- **A byte** is `round(255 × sqrt(level))`, with full scale as level 1. So `level = (byte / 255)²`.

## MP3 cases

DJ programs do not agree where some MP3s start
([source](https://dj-kb.readthedocs.io/dj_collection_converters/)). Nothing is
shifted here; an importer of another program's grids needs the case.

| Case | First frame |
|---|---|
| 1 (A) | No Xing or Info header |
| 2 (B) | Xing or Info, but no LAME tag, or one from `ffmpeg`'s libavcodec |
| 3 (C) | LAME tag, checksum zero or wrong |
| 4 (D) | LAME tag, checksum right |

`examples/waveform.sgwv` has four columns, case D, 44,100 Hz and 1,176 frames.

## Served as

`GET /waveform/<beets item id>` is the overview, `?detail=1` the full detail.
`analysis.py` stores both in `analysis.db`, keyed on the sound signature, and
answers 404 with `reason` (`no_item`, `unreadable`, `failed`) when there is none.
