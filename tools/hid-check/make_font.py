#!/usr/bin/env python3
"""Write opendj-fix/screens.js's font data from Spleen's BDF files.
Usage: make_font.py <spleen checkout>   (https://github.com/fcambus/spleen)
"""
import pathlib
import sys

LATIN = list(range(32, 127)) + list(range(160, 256))
SIZES = {"8x16": LATIN, "12x24": list(range(32, 127)), "16x32": list(range(32, 127)),
         "32x64": [ord(c) for c in " 0123456789ABCDm/.-"]}


def glyphs(path):
    out, code, rows = {}, None, None
    for line in open(path, encoding="latin-1"):
        word = line.split()
        if not word:
            continue
        if word[0] == "ENCODING":
            code = int(word[1])
        elif word[0] == "BITMAP":
            rows = []
        elif word[0] == "ENDCHAR":
            out[code], rows = "".join(rows), None
        elif rows is not None:
            rows.append(word[0])
    return out


def main():
    spleen = pathlib.Path(sys.argv[1])
    target = pathlib.Path(__file__).parent / "opendj-fix" / "font.js"
    lines = ["// Spleen bitmap font by Frederic Cambus, BSD 2-Clause:",
             *("// " + l if l else "//" for l in (spleen / "LICENSE").read_text().splitlines()),
             "// Written by make_font.py: hex rows of each glyph, top first.",
             "var NIFont = {};"]
    for size, codes in SIZES.items():
        found = glyphs(spleen / f"spleen-{size}.bdf")
        body = ",".join(f'{c}:"{found[c]}"' for c in codes if c in found)
        lines.append(f'NIFont["{size}"] = {{{body}}};')
    target.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
