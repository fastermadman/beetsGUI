#!/usr/bin/env python3
"""Why do the X1 MK3's lights stay dark? Prints its own report descriptor and
tries to light everything at once. Sends only LED reports (0x80).
Needs: pip install hidapi
"""
import subprocess
import sys


def main():
    import hid

    dev = hid.device()
    dev.open(0x17CC, 0x2200)
    lines = ["X1 MK3 LED info"]
    try:
        try:
            lines.append("descriptor: " + bytes(dev.get_report_descriptor()).hex())
        except (AttributeError, OSError, ValueError) as e:
            lines.append(f"descriptor failed: {e}")
        for value in (0x7F, 0x2E, 0xFF):
            sent = dev.write([0x80] + [value] * 48)
            seen = input(f"Everything set to 0x{value:02X}. What is lit? (Enter = nothing new) ")
            lines.append(f"0x{value:02X}: wrote {sent} ({dev.error() if sent < 0 else 'ok'}), "
                         f"lit: {seen.strip() or '-'}")
    finally:
        dev.write([0x80] + [0] * 48)
        dev.close()
    text = "\n".join(lines) + "\n"
    print("\n" + text)
    if sys.platform == "darwin":
        subprocess.run(["pbcopy"], input=text.encode(), check=False)
        print("(copied to your clipboard)")


if __name__ == "__main__":
    main()
