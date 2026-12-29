#!/usr/bin/env python3
"""Map the lights and controls of an X1 MK2 or an original Z1.

Lights one byte of an LED report at a time; press what lit. The press is then
looked up in the input report, so one press gives both addresses. Controls
without a light are asked for by name. Only LED reports are sent. Nothing is
assumed about the layout. Quit openDJ and Traktor first.
Needs: pip install hidapi
"""
import select
import subprocess
import sys
import time

DEVICES = {0x1210: "Z1", 0x1220: "X1 MK2"}
# X1 MK2 controls that have no light (or move rather than press).
UNLIT = [f"{s} FX knob {i} (top = 1)" for s in ("LEFT", "RIGHT") for i in range(1, 5)] + [
    f"{s} {n}" for s in ("LEFT", "RIGHT") for n in (
        "browse encoder: turn right", "browse encoder: push",
        "loop encoder: turn right", "loop encoder: push")
] + ["touch strip: slide left to right"]
LOG = "/tmp/hidcheck/old_probe.txt"


def say(lines, line):
    lines.append(line)
    with open(LOG, "a") as f:
        f.write(line + "\n")


def output_reports(desc):
    """Report descriptor bytes -> {output report id: data length in bytes}."""
    bits, at, rid, size, count = {}, 0, 0, 0, 0
    while at < len(desc):
        head = desc[at]
        n = (0, 1, 2, 4)[head & 3]
        value = int.from_bytes(bytes(desc[at + 1:at + 1 + n]), "little")
        tag = head & 0xFC
        if tag == 0x84:
            rid = value
        elif tag == 0x74:
            size = value
        elif tag == 0x94:
            count = value
        elif tag == 0x90:
            bits[rid] = bits.get(rid, 0) + size * count
        at += 1 + n
    return {r: b // 8 for r, b in bits.items()}


def typed():
    """The line typed so far, or None."""
    if select.select([sys.stdin], [], [], 0)[0]:
        return sys.stdin.readline().strip()
    return None


def read(dev):
    r = dev.read(128, 20)
    return list(r) if r else None


def settle(dev, seconds=1.5):
    """Hands off: -> (last report per id, bytes that move by themselves)."""
    last, noisy, end = {}, set(), time.time() + seconds
    while time.time() < end:
        r = read(dev)
        if not r:
            continue
        old = last.get(r[0])
        if old:
            noisy |= {(r[0], i) for i in range(1, len(r)) if r[i] != old[i]}
        last[r[0]] = r
    return last, noisy


def wait_press(dev, last, noisy):
    """Until a bit goes on and off again, or Enter. -> (presses, words)."""
    down, done = set(), []
    while True:
        r = read(dev)
        if r:
            old = last.get(r[0])
            last[r[0]] = r
            if old:
                for i in range(1, len(r)):
                    diff = r[i] ^ old[i]
                    if (r[0], i) in noisy or bin(diff).count("1") != 1:
                        continue
                    bit = (r[0], i, diff)
                    if r[i] & diff:
                        down.add(bit)
                    elif bit in down:
                        down.discard(bit)
                        done.append(bit)
            if done and not down:
                return done, None
        words = typed()
        if words is not None:
            return done, words


def wait_move(dev, last):
    """Move one control, then Enter. -> what changed."""
    seen = {}
    while True:
        r = read(dev)
        if r:
            old = last.get(r[0])
            last[r[0]] = r
            if old:
                for i in range(1, len(r)):
                    if r[i] != old[i]:
                        s = seen.setdefault((r[0], i), [old[i], old[i], 0, []])
                        s[0], s[1] = min(s[0], r[i]), max(s[1], r[i])
                        s[2] |= r[i] ^ old[i]
                        if len(s[3]) < 6:
                            s[3].append(r[i])
        words = typed()
        if words is not None:
            out = [f"r{rid} byte{i} bits=0x{m:02X} min={lo} max={hi} first={first}"
                   for (rid, i), (lo, hi, m, first) in sorted(seen.items())]
            return "; ".join(out) or "nothing changed", words


def lights(dev, lines, rid, length):
    say(lines, f"-- lights, report 0x{rid:02X}, {length} bytes")
    print("\nPRESS AND RELEASE the button that lights up (no Enter needed).")
    print("Lit, but not a button (meter, digit): type what you see, then Enter.")
    print("Nothing lit: just Enter.  q = stop.\n")
    last, noisy = settle(dev)
    for at in range(1, length + 1):
        data = [rid] + [0] * length
        data[at] = 0x7F
        if dev.write(data) < 0:
            say(lines, f"{at}: write failed: {dev.error()}")
            return
        print(f"[{at}/{length}] ", end="", flush=True)
        presses, words = wait_press(dev, last, noisy)
        got = " + ".join(f"r{r} byte{i}:0x{m:02X}" for r, i, m in presses)
        answer = " ".join(x for x in (got, words) if x) or "-"
        print(answer)
        say(lines, f"led {at}: {answer}")
        if words == "q":
            break
    dev.write([rid] + [0] * length)


def controls(dev, lines):
    say(lines, "-- controls")
    print("\nNow the rest. Move only the named control, then Enter.")
    print("Not on your unit: just Enter.  q = stop.\n")
    last, _ = settle(dev, 0.5)
    for name in UNLIT:
        print(f"{name}: ", end="", flush=True)
        changed, words = wait_move(dev, last)
        say(lines, f"{name}: {changed}" + (f"  [{words}]" if words else ""))
        if words == "q":
            break


def main():
    import hid

    import os
    os.makedirs(os.path.dirname(LOG), exist_ok=True)
    open(LOG, "w").close()
    found = {d["product_id"]: d for d in hid.enumerate(0x17CC, 0)}
    print("Native Instruments devices:",
          ", ".join(f"0x{p:04X} {d['product_string']}" for p, d in found.items()) or "none")
    lines = []
    for pid, name in DEVICES.items():
        if pid not in found:
            say(lines, f"== {name}: not found")
            print(f"{name}: not found")
            continue
        if input(f"\n== {name}: Enter to start, s + Enter to skip: ").strip() == "s":
            continue
        dev = hid.device()
        dev.open_path(found[pid]["path"])
        try:
            desc = list(dev.get_report_descriptor())
            reports = output_reports(desc)
            say(lines, f"== {name} 0x{pid:04X}, output reports {reports}")
            say(lines, "descriptor " + bytes(desc).hex())
            for rid, length in sorted(reports.items()):
                lights(dev, lines, rid, length)
            if pid == 0x1220:
                controls(dev, lines)
        finally:
            dev.close()
    text = "\n".join(lines) + "\n"
    if sys.platform == "darwin":
        subprocess.run(["pbcopy"], input=text.encode(), check=False)
        print("\nCopied to your clipboard. Also saved in " + LOG)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nStopped. What you did is saved in " + LOG)
