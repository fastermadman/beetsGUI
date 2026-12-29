#!/usr/bin/env python3
"""Ask the X1 MK3 and Z1 MK2 which reports they take, then draw each screen's
report number on it (X1: 0-4, Z1: 0-2). Close openDJ and Traktor first.
Needs: pip install hidapi
"""
import subprocess
import sys

# 5x7 digits, one byte per column, top pixel in bit 0.
DIGITS = [(62, 81, 73, 69, 62), (0, 66, 127, 64, 0), (66, 97, 81, 73, 70),
          (33, 65, 69, 75, 49), (24, 20, 18, 127, 16)]


def reports(desc):
    """{(kind, report id): bytes after the ID} from a HID report descriptor."""
    out, i, rid, size, count = {}, 0, 0, 0, 0
    kinds = {0x80: "input", 0x90: "output", 0xB0: "feature"}
    while i < len(desc):
        head = desc[i]
        n = (0, 1, 2, 4)[head & 3]
        value = int.from_bytes(bytes(desc[i + 1:i + 1 + n]), "little")
        tag = head & 0xFC
        if tag == 0x84:
            rid = value
        elif tag == 0x74:
            size = value
        elif tag == 0x94:
            count = value
        elif tag in kinds:
            key = (kinds[tag], rid)
            out[key] = out.get(key, 0) + size * count
        i += 1 + n
    return {key: bits // 8 for key, bits in out.items()}


def frame(number):
    """A screen showing a border and one big digit, as 8 pages of 128 bytes."""
    buf = bytearray(1024)

    def dot(x, y):
        buf[(y >> 3) * 128 + x] |= 1 << (y & 7)

    for x in range(128):
        dot(x, 0)
        dot(x, 63)
    for y in range(64):
        dot(0, y)
        dot(127, y)
    for col, bits in enumerate(DIGITS[number]):
        for row in range(7):
            if bits >> row & 1:
                for dx in range(6):
                    for dy in range(6):
                        dot(49 + col * 6 + dx, 11 + row * 6 + dy)
    return buf


def main():
    import hid

    lines = []
    for name, pid in (("X1 MK3", 0x2200), ("Z1 MK2", 0x2400)):
        dev = hid.device()
        try:
            dev.open(0x17CC, pid)
        except OSError as e:
            lines.append(f"{name}: not found ({e})")
            continue
        try:
            found = {}
            try:
                found = reports(dev.get_report_descriptor())
                lines.append(f"{name}: " + ", ".join(
                    f"{kind} {rid:02X}={n}" for (kind, rid), n in sorted(found.items())))
            except (AttributeError, OSError, ValueError) as e:
                lines.append(f"{name}: descriptor failed: {e}")
            for screen in range(5 if pid == 0x2200 else 3):
                    # Only to screens the device says it has, at this size.
                    if found.get(("output", 0xE0 + screen)) != 264:
                        continue
                    buf, sent = frame(screen), []
                    for part in range(4):
                        head = [0, 0, part * 2, 0, 128, 0, 2, 0]
                        sent.append(dev.write([0xE0 + screen] + head + list(buf[part * 256:part * 256 + 256])))
                    lines.append(f"{name} screen E{screen}: wrote {sent}")
        finally:
            dev.close()
    text = "\n".join(lines) + "\n"
    print(text)
    print("Look at both: where is each framed number?")
    if sys.platform == "darwin":
        subprocess.run(["pbcopy"], input=text.encode(), check=False)
        print("(copied to your clipboard)")


if __name__ == "__main__":
    main()
