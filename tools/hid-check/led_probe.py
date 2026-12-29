#!/usr/bin/env python3
"""Light one byte of an X1 MK3's LED report (0x80) at a time and note what lit.

Tests how openDJ's assumed layout (48 bytes, RGB triplets) matches the
hardware. 0x2E is bright blue if the X1 takes colour codes, as the Z1 MK2
does. Only LED reports are sent. Needs: pip install hidapi
"""
import subprocess
import sys

VALUE, LENGTH = 0x2E, 48


def report(at):
    data = [0x80] + [0] * LENGTH
    if at:
        data[at] = VALUE
    return data


def main():
    import hid

    dev = hid.device()
    dev.open(0x17CC, 0x2200)
    lines = [f"X1 MK3 LED probe, value 0x{VALUE:02X}"]
    print("For each step type what lit and its colour, short is fine: 'L hc1 blue'.")
    print("Enter = nothing lit. q = stop.\n")
    try:
        for at in range(1, LENGTH + 1):
            if dev.write(report(at)) < 0:
                lines.append(f"{at}: write failed: {dev.error()}")
                break
            answer = input(f"[{at}/{LENGTH}] ").strip()
            if answer == "q":
                break
            lines.append(f"{at}: {answer or '-'}")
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
