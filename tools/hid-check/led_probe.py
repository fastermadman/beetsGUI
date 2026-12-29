#!/usr/bin/env python3
"""Light one byte of an X1 MK3's LED report (0x80) at a time; press what lit.

Tests how openDJ's assumed layout (48 bytes; the device itself asks for 49) matches the
hardware. 0x2E is bright blue if the X1 takes colour codes, as the Z1 MK2
does. Only LED reports are sent. Needs: pip install hidapi
"""
import select
import subprocess
import sys

VALUE, LENGTH = 0x2E, 49


def report(at):
    data = [0x80] + [0] * LENGTH
    if at:
        data[at] = VALUE
    return data


def names():
    """(byte, mask) of input report 0x01 -> button, as measured on an X1 MK3."""
    out = {(1, 0x01): "SHIFT", (4, 0x80): "MODE"}
    for side, m in (("L", "4:08 4:02 3:80 3:20 3:02 3:04 2:20 2:40 1:02 1:20 1:40 1:04 "
                          "4:20 4:40 2:02 2:04 5:10 5:04"),
                    ("R", "4:10 4:04 4:01 3:40 3:08 3:10 2:80 3:01 1:08 1:80 2:01 1:10 "
                          "5:01 5:02 2:08 2:10 5:20 5:08")):
        labels = ("FX1 FX2 FX3 FX4 hotcue1 hotcue2 hotcue3 hotcue4 PLAY CUE REV SYNC "
                  "assign-left assign-right nudge-left nudge-right browse-push loop-push").split()
        for label, bit in zip(labels, m.split()):
            byte, mask = bit.split(":")
            out[(int(byte), int(mask, 16))] = f"{side} {label}"
    return out


def pressed(before, now):
    """Buttons that went down between two input reports."""
    table = names()
    return [name for (b, m), name in table.items() if now[b] & m and not before[b] & m]


def wait(dev, last):
    """Until a button goes down or Enter/q is typed -> (answer, last report)."""
    while True:
        r = dev.read(64, 30)
        if r and r[0] == 0x01 and len(r) >= 6:
            hit = pressed(last, r) if last else []
            last = r
            if hit:
                return " + ".join(hit), last
        if select.select([sys.stdin], [], [], 0)[0]:
            typed = sys.stdin.readline().strip()
            return typed or "-", last


def main():
    import hid

    dev = hid.device()
    dev.open(0x17CC, 0x2200)
    lines = [f"X1 MK3 LED probe, value 0x{VALUE:02X}"]
    print("PRESS the button that lights up. Nothing lit: just Enter.")
    print("Lit, but not a button (underglow): type a word, then Enter. q = stop.\n")
    try:
        first = dev.get_input_report(1, 64)
        last = first if first else None
        for at in range(1, LENGTH + 1):
            if dev.write(report(at)) < 0:
                lines.append(f"{at}: write failed: {dev.error()}")
                break
            print(f"[{at}/{LENGTH}] ", end="", flush=True)
            answer, last = wait(dev, last)
            print(answer)
            if answer == "q":
                break
            lines.append(f"{at}: {answer}")
    except KeyboardInterrupt:
        pass
    finally:
        dev.write(report(0))
        dev.close()
    text = "\n".join(lines) + "\n"
    print("\n" + text)
    if sys.platform == "darwin":
        subprocess.run(["pbcopy"], input=text.encode(), check=False)
        print("(copied to your clipboard)")


if __name__ == "__main__":
    main()
