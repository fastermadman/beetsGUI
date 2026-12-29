#!/usr/bin/env python3
"""Compare a Traktor X1 MK3 / Z1 / Z1 MK2 with what openDJ's scripts expect.

Expected offsets come from openDJ main de162c3 (res/controllers). Byte 0 is the
report ID. Only reads input reports; sends nothing to the device.
Needs: pip install hidapi
"""
import subprocess
import sys
import time

NI = 0x17CC


def button(name, byte, mask):
    return ("button", name, byte, mask)


def knob(name, at):
    return ("knob", name, at, None)


def encoder(name, byte, shift):
    return ("encoder", name, byte, shift)


def x1mk3():
    out = []
    for side, s in enumerate(("LEFT", "RIGHT")):
        for i in range(4):
            out.append(button(f"{s} FX button {i + 1} (top = 1)", 2, 1 << (i + 4 * side)))
        for i in range(4):
            out.append(button(f"{s} hotcue {i + 1}", 3, 1 << (i + 4 * side)))
        for i, n in enumerate(("PLAY", "CUE", "REV", "SYNC")):
            out.append(button(f"{s} {n}", 4, 1 << (i + 4 * side)))
        for i, n in enumerate(("assign left arrow", "assign right arrow",
                               "nudge left arrow", "nudge right arrow")):
            out.append(button(f"{s} {n}", 5, 1 << (i + 4 * side)))
        out.append(button(f"{s} browse encoder PUSH", 1, 0x10 if side else 0x04))
        out.append(button(f"{s} loop encoder PUSH", 1, 0x20 if side else 0x08))
        out.append(encoder(f"{s} browse encoder", 7 + side, 4))
        out.append(encoder(f"{s} loop encoder", 7 + side, 0))
        for k in range(4):
            out.append(knob(f"{s} knob {k + 1} (top = 1)", 9 + 2 * (4 * side + k)))
    return [button("SHIFT", 1, 0x01), button("MODE", 1, 0x02)] + out


def z1():
    out = [button("MODE", 29, 0x02),
           button("LEFT headphone CUE", 29, 0x10), button("RIGHT headphone CUE", 29, 0x01),
           button("LEFT FILTER ON", 29, 0x04), button("RIGHT FILTER ON", 29, 0x08)]
    for side, base in (("LEFT", 1), ("RIGHT", 11)):
        for i, n in enumerate(("GAIN", "HI", "MID", "LOW", "FILTER")):
            out.append(knob(f"{side} {n} knob", base + 2 * i))
    return out + [knob("CUE MIX knob", 21), knob("LEFT volume fader (bottom to top)", 23),
                  knob("RIGHT volume fader (bottom to top)", 25), knob("crossfader", 27)]


def z1mk2():
    b = [("LEFT EQ", 1, 0x01), ("LEFT STEMS", 1, 0x02), ("A/B - C/D", 1, 0x04),
         ("RIGHT EQ", 1, 0x08), ("RIGHT STEMS", 1, 0x10), ("LEFT FX ON", 1, 0x20),
         ("RIGHT FX ON", 1, 0x40), ("FX 1", 1, 0x80), ("FX 2", 2, 0x01), ("FX 3", 2, 0x02),
         ("FX 4", 2, 0x04), ("FILTER", 2, 0x08), ("LEFT CUE", 2, 0x10), ("RIGHT CUE", 2, 0x20)]
    k = ["LEFT GAIN", "LEFT HI", "LEFT MID", "LEFT LOW", "LEFT FX", "RIGHT GAIN", "RIGHT HI",
         "RIGHT MID", "RIGHT LOW", "RIGHT FX", "headphone MIX", "MAIN", "headphone LEVEL",
         "LEFT fader", "RIGHT fader", "crossfader"]
    return [button(*x) for x in b] + [knob(n, 3 + 2 * i) for i, n in enumerate(k)]


DEVICES = {0x2200: ("X1 MK3", x1mk3, 25), 0x1210: ("Z1", z1, 30), 0x2400: ("Z1 MK2", z1mk2, 35)}


# Controls the first real run (2026-12-29) left unanswered.
RETEST = {
    0x2200: ["MODE", "LEFT nudge left arrow", "LEFT nudge right arrow",
             "LEFT browse encoder PUSH", "RIGHT assign left arrow", "RIGHT assign right arrow",
             "LEFT knob 1 (top = 1)", "LEFT knob 2 (top = 1)", "LEFT knob 3 (top = 1)",
             "LEFT knob 4 (top = 1)"],
    0x2400: ["LEFT EQ", "FX 1", "RIGHT MID", "RIGHT LOW"],
}


def word(r, at):
    return r[at] | (r[at + 1] << 8) if at + 1 < len(r) else 0


def judge(control, base, reports):
    """One control's reports -> (ok, what happened). base is the report before."""
    kind, _, at, arg = control
    if not reports:
        return False, "no report at all"
    seq = [base] + reports
    bits = {}
    for a, b in zip(seq, seq[1:]):
        for i in range(1, min(len(a), len(b))):
            if a[i] != b[i]:
                bits[i] = bits.get(i, 0) | (a[i] ^ b[i])
    seen = " ".join(f"byte{i}:0x{m:02X}" for i, m in sorted(bits.items())) or "nothing changed"
    if kind == "button":
        if not bits.get(at, 0) & arg:
            return False, f"expected byte{at}:0x{arg:02X}, saw {seen}"
        if base[at] & arg:
            return False, f"byte{at}:0x{arg:02X} is inverted (set while released)"
        return True, seen
    if kind == "encoder":
        values = [(r[at] >> arg) & 0x0F for r in seq if at < len(r)]
        steps = [(b - a + 16) % 16 for a, b in zip(values, values[1:]) if a != b]
        if not steps:
            return False, f"expected byte{at} {'high' if arg else 'low'} nibble, saw {seen}"
        up = sum(1 for s in steps if s < 8)
        if up * 2 <= len(steps):
            return False, f"direction reversed: clockwise counted down ({steps[:8]})"
        if any(1 < s < 15 for s in steps) and all(s % 2 == 0 for s in steps):
            return False, f"steps are not 1 per click: {steps[:8]}"
        return True, seen
    values = [word(r, at) for r in seq]
    lo, hi = min(values), max(values)
    if lo == hi:
        return False, f"expected bytes {at}-{at + 1}, saw {seen}"
    if hi > 4095 or lo > 200 or hi < 3900:
        return False, f"range {lo}..{hi} at byte{at}, expected about 0..4095 ({seen})"
    return True, f"range {lo}..{hi}"


class Reader:
    def __init__(self, dev):
        self.dev, self.last, self.lengths = dev, None, {}

    def collect(self, wait, quiet):
        """Reports from one action: wait for the first change, then for quiet."""
        got, start, changed = [], time.time(), None
        while True:
            r = self.dev.read(255, 50)
            now = time.time()
            if r:
                key = (r[0], len(r))
                self.lengths[key] = self.lengths.get(key, 0) + 1
                if r[0] == 0x01 and r != self.last:
                    self.last = r
                    got.append(r)
                    changed = now
            if changed is None and now - start > wait:
                return got
            if changed is not None and now - changed > quiet:
                return got


def drain(dev):
    while dev.read(255, 100):
        pass


def check(dev, pid, say, retest=False):
    name, table, need = DEVICES[pid]
    reader = Reader(dev)
    idle = reader.collect(2.0, 0.5)
    say(f"report on open without touching anything: {'yes' if idle else 'NO'}")
    try:
        asked = dev.get_input_report(1, 256)
    except (OSError, ValueError) as e:
        asked = []
        say(f"get_input_report(1) failed: {e}")
    say(f"get_input_report(1): {len(asked)} bytes")
    if pid == 0x1210:
        for rid in (0xD1, 0xD2):
            try:
                say(f"feature 0x{rid:02X}: {bytes(dev.get_feature_report(rid, 256)).hex()}")
            except (OSError, ValueError) as e:
                say(f"feature 0x{rid:02X} failed: {e}")

    print("\nFirst: turn any knob a little, then let go.")
    reader.collect(20, 1.0)
    if reader.last is None:
        say(f"NOTHING arrives as report 0x01. Reports seen (id, length): {reader.lengths}")
        return
    say(f"report 0x01 length: {len(reader.last)} (openDJ needs at least {need})")

    print("\nDo each thing once. It moves on by itself. Nothing there / cannot? Just wait 8 s.\n")
    todo, bad = table(), 0
    if retest:
        todo = [c for c in todo if c[1] in RETEST.get(pid, [])]
        print("Press Enter before each one, then do only that control.\n")
    for n, control in enumerate(todo, 1):
        kind, label = control[0], control[1]
        how = {"button": "press and release", "knob": "turn/slide fully to one end, then the other",
               "encoder": "turn CLOCKWISE 3 clicks"}[kind]
        print(f"[{n}/{len(todo)}] {label}: {how}")
        if retest:
            input("      Enter when ready: ")
            drain(dev)
        base = list(reader.last)
        ok, what = judge(control, base, reader.collect(8.0, 1.2))
        print("      ok" if ok else f"      MISMATCH: {what}")
        if not ok:
            bad += 1
            say(f"MISMATCH {label}: {what}")
    say(f"{len(todo) - bad} of {len(todo)} controls match openDJ; reports seen {reader.lengths}")


def main():
    import hid

    found = [d for d in hid.enumerate(NI, 0)]
    lines = ["openDJ HID check"]

    def say(line):
        lines.append(line)
        print("  > " + line)

    for d in found:
        say(f"USB 17cc:{d['product_id']:04x} '{d['product_string']}' interface "
            f"{d['interface_number']} usage {d['usage_page']:04x}/{d['usage']:04x}")
    mine = {d["product_id"]: d for d in found if d["product_id"] in DEVICES}
    if not mine:
        say("No X1 MK3 (2200), Z1 (1210) or Z1 MK2 (2400) found.")
    try:
        for pid, info in sorted(mine.items()):
            name = DEVICES[pid][0]
            say(f"--- {name} ---")
            dev = hid.device()
            try:
                dev.open_path(info["path"])
                retest = "--retest" in sys.argv
                if not retest or pid in RETEST:
                    check(dev, pid, say, retest)
            except OSError as e:
                say(f"could not open or read it: {e}")
            finally:
                dev.close()
    except KeyboardInterrupt:
        say("stopped early with Ctrl-C")
    text = "\n".join(lines) + "\n"
    print("\n===== REPORT =====\n" + text)
    if sys.platform == "darwin":
        subprocess.run(["pbcopy"], input=text.encode(), check=False)
        print("(copied to your clipboard: just paste it in the chat)")


if __name__ == "__main__":
    main()
