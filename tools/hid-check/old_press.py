#!/usr/bin/env python3
"""Light each button of an X1 MK2 / original Z1; press it; record its input bit.

LED offsets were measured with old_probe.py on 2026-12-29.
Needs: pip install hidapi
"""
import os
import select
import subprocess
import sys

LOG = "/tmp/hidcheck/old_press.txt"


def x1():
    """(name, LED byte in report 0x80)"""
    names = ["A FX MODE", "A FX 1", "A FX 2", "A FX 3", "B FX MODE", "B FX 1", "B FX 2", "B FX 3",
             "A assign left", "A assign right", "A arrow left", "A arrow right",
             "B arrow left", "B arrow right", "B assign left", "B assign right",
             "LOAD A", "SHIFT", "LOAD B"]
    out = [(n, i + 1) for i, n in enumerate(names)]
    out += [(f"{d} hotcue {c}", at) for d, c, at in (
        ("A", 1, 20), ("A", 2, 23), ("B", 1, 26), ("B", 2, 29),
        ("A", 3, 32), ("A", 4, 35), ("B", 3, 38), ("B", 4, 41))]
    return out + [("A FLUX", 44), ("A SYNC", 45), ("B FLUX", 46), ("B SYNC", 47),
                  ("A CUE", 48), ("A PLAY", 49), ("B CUE", 50), ("B PLAY", 51)]


Z1 = [("A headphone CUE", 15), ("B headphone CUE", 16), ("A FILTER ON", 18),
      ("MODE", 19), ("B FILTER ON", 21)]
# product id: (name, LED report length, input bytes that hold buttons, buttons)
DEVICES = {0x1210: ("Z1", 21, (29,), Z1), 0x1220: ("X1 MK2", 51, range(19, 25), x1())}


def press(dev, watch, last):
    """Wait for a button bit to go on and off. -> (answer, last report)."""
    hit = None
    while True:
        r = dev.read(128, 20)
        if r and r[0] == 1:
            if hit:
                if not r[hit[0]] & hit[1]:
                    return f"byte{hit[0]}:0x{hit[1]:02X}", r
            else:
                for i in watch:
                    new = r[i] & ~last[i]
                    if new:
                        hit = (i, new)
                        break
            last = r
        if select.select([sys.stdin], [], [], 0)[0]:
            return sys.stdin.readline().strip() or "-", last


def main():
    import hid

    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    found = {d["product_id"]: d for d in hid.enumerate(0x17CC, 0)}
    lines = []
    print("Press the lit button. Enter = skip it.")
    try:
        for pid, (name, length, watch, buttons) in DEVICES.items():
            if pid not in found:
                lines.append(f"== {name}: not found")
                print(lines[-1])
                continue
            input(f"\n== {name}: Enter to start ")
            lines.append(f"== {name}")
            dev = hid.device()
            dev.open_path(found[pid]["path"])
            try:
                last = [0] * 128
                for _ in range(10):
                    r = dev.read(128, 20)
                    if r and r[0] == 1:
                        last = r
                for n, (label, at) in enumerate(buttons, 1):
                    data = [0x80] + [0] * length
                    data[at] = 0x7F
                    dev.write(data)
                    print(f"[{n}/{len(buttons)}] {label}: ", end="", flush=True)
                    answer, last = press(dev, watch, last)
                    print(answer)
                    lines.append(f"{label}: {answer}")
                dev.write([0x80] + [0] * length)
            finally:
                dev.close()
    except KeyboardInterrupt:
        print()
    text = "\n".join(lines) + "\n"
    open(LOG, "w").write(text)
    if sys.platform == "darwin":
        subprocess.run(["pbcopy"], input=text.encode(), check=False)
        print("Copied to your clipboard. Also saved in " + LOG)


if __name__ == "__main__":
    main()
