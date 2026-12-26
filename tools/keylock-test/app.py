#!/usr/bin/env python3
"""Blind listening test for Segue's key lock. Run it, a page opens:

    python3 tools/keylock-test/app.py

Standard library only. Everything it makes stays in .work/ beside this file;
your tracks are copied in through the page and never written to.
"""
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import webbrowser
from array import array
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import build

HERE = Path(__file__).resolve().parent
ENGINES = {"signalsmith": "Signalsmith Stretch", "rubberband": "Rubber Band R3", "bungee": "Bungee"}
TRACKS = 3
TRIES = 20          # scored tries per stretcher, half small moves, half big
PASS = 14           # at most this many right (docs/design/segue.md, check 1)
CONTROLS = 5        # hidden tries with a deliberately bad switch
SMALL = [0.0025, -0.0025]           # 4 cents: too little to hear as pitch
BIG = [0.02, -0.02, 0.04, -0.04]
RANK = [0.06, -0.06]
LENGTH, RAMP, HOLD = 7.0, 0.25, 2.0


def binomial_tail(right, n):
    """Chance of at least `right` out of `n` by guessing."""
    return sum(math.comb(n, k) for k in range(right, n + 1)) / 2 ** n


def decode(source, target):
    """Any file ffmpeg reads -> stereo float32 at the file's own rate."""
    env = {**os.environ, "PATH": os.environ.get("PATH", "") + ":/opt/homebrew/bin:/usr/local/bin"}
    if not shutil.which("ffmpeg", path=env["PATH"]):
        raise ValueError("ffmpeg is not installed. In Terminal: brew install ffmpeg")
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate",
                            "-of", "csv=p=0", str(source)], capture_output=True, text=True, env=env)
    rate = re.match(r"\d+", probe.stdout.strip())
    done = rate and subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(source), "-map", "0:a:0", "-ac", "2",
                                    "-f", "f32le", str(target)], capture_output=True, env=env).returncode == 0
    if not done:
        raise ValueError("That file could not be read as music.")
    return int(rate[0])


def loud_starts(path, rate, seconds):
    """Whole seconds where a clip of `seconds` has music all the way through."""
    level = []
    with open(path, "rb") as f:
        while True:
            chunk = array("f")
            chunk.frombytes(f.read(rate * 8))
            if len(chunk) < rate * 2:
                break
            few = chunk[::37]
            level.append(math.sqrt(sum(x * x for x in few) / len(few)))
    if not level or max(level) < 1e-4:
        return []
    floor = 0.3 * sorted(level)[len(level) // 2]
    n = math.ceil(seconds) + 1
    # Two seconds in, so the stretchers have real music to warm up on.
    return [s for s in range(2, len(level) - n + 1) if min(level[s:s + n]) > floor]


def make_plan(tracks, rng):
    """The whole test, decided up front. `answer` is the clip with the switch."""
    def moment(i, speeds):
        t = i % len(tracks)
        return {"track": t, "start": rng.choice(tracks[t]["starts"]), "speed": speeds[i % len(speeds)],
                "t0": round(rng.uniform(1.6, 2.4), 2), "answer": rng.randrange(2)}

    # Every stretcher gets the same moments, so none gets the easy ones.
    scored = []
    for kind, speeds in (("small", SMALL), ("big", BIG)):
        for i in range(TRIES // 2):
            m = moment(i, speeds)
            scored += [{**m, "kind": kind, "engine": e, "answer": rng.randrange(2)} for e in ENGINES]
    scored += [{**moment(i, SMALL), "kind": "control", "engine": "rubberband"} for i in range(CONTROLS)]
    rng.shuffle(scored)
    warm = [{**moment(i, SMALL), "kind": "warmup", "engine": "rubberband"} for i in range(3)]
    rank = []
    for t in range(len(tracks)):
        for speed in RANK:
            order = list(ENGINES)
            rng.shuffle(order)
            rank.append({"kind": "rank", "track": t, "start": rng.choice(tracks[t]["starts"]), "speed": speed,
                         "order": order})
    rng.shuffle(rank)
    return warm + scored + rank


def summarise(items):
    rows = {}
    for e in ENGINES:
        mine = [i for i in items if i.get("engine") == e and i["kind"] in ("small", "big")]
        right = {k: sum(i["reply"] == i["answer"] for i in mine if i["kind"] == k) for k in ("small", "big")}
        total = sum(right.values())
        ranks = [i for i in items if i["kind"] == "rank"]
        best = sum(i["order"][i["reply"][0]] == e for i in ranks)
        worst = sum(i["order"][i["reply"][1]] == e for i in ranks)
        rows[e] = {"name": ENGINES[e], "tries": len(mine), "right": total, **right, "best": best, "worst": worst,
                   "passed": total <= PASS, "chance": binomial_tail(total, len(mine)),
                   # A half that is clearly heard must not hide behind the other half.
                   "heard": [k for k in ("small", "big") if right[k] >= 9]}
    controls = [i for i in items if i["kind"] == "control"]
    caught = sum(i["reply"] == i["answer"] for i in controls)
    ok = [e for e in rows if rows[e]["passed"] and not rows[e]["heard"]]
    order = sorted(ok, key=lambda e: (rows[e]["worst"] - rows[e]["best"], rows[e]["right"]))
    reliable = caught >= CONTROLS - 1
    return {"rows": rows, "controls": [caught, len(controls)], "reliable": reliable,
            "suggest": order[0] if order and reliable else None}


def report(result, tracks):
    out = ["# Key lock by ear: result", "", "Tracks: " + "; ".join(t["name"] for t in tracks), "",
           "| Stretcher | Switch picked | Small moves | Big moves | Pass | Best / worst at 6 % |", "|---|---|---|---|---|---|"]
    for r in result["rows"].values():
        out.append(f"| {r['name']} | {r['right']} of {r['tries']} | {r['small']} of {r['tries'] // 2} "
                   f"| {r['big']} of {r['tries'] // 2} | {'yes' if r['passed'] else 'no'} | {r['best']} / {r['worst']} |")
    c = result["controls"]
    out += ["", f"Bad switches caught: {c[0]} of {c[1]}."
            + ("" if result["reliable"] else " Too few, so this run does not count.")]
    if result["reliable"]:
        name = result["suggest"] and ENGINES[result["suggest"]]
        out.append(f"Suggested stretcher: {name}." if name else "No stretcher passed cleanly.")
    return "\n".join(out) + "\n"


class Test:
    """The session: saved after every answer, so a break or a restart is fine."""

    def __init__(self, work, seed=None):
        self.work = Path(work)
        self.work.mkdir(parents=True, exist_ok=True)
        self.file = self.work / "session.json"
        self.rng = random.Random(seed)
        self.lock = threading.RLock()
        self.data = json.loads(self.file.read_text()) if self.file.exists() else {"tracks": [], "items": []}

    def save(self):
        tmp = self.file.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data))
        tmp.replace(self.file)

    def reset(self):
        with self.lock:
            for old in self.work.glob("*.f32"):
                old.unlink()
            self.data = {"tracks": [], "items": []}
            self.save()

    def add_track(self, name, upload):
        with self.lock:
            tracks = self.data["tracks"]
            if self.data["items"] or len(tracks) >= TRACKS:
                raise ValueError("The test already has its tracks.")
            path = self.work / f"track-{len(tracks)}.f32"
            rate = decode(upload, path)
            starts = loud_starts(path, rate, LENGTH * 1.1 + 1)
            if not starts:
                raise ValueError("That track is too short or too quiet. Pick one of at least 20 seconds.")
            tracks.append({"name": name, "rate": rate, "starts": starts})
            if len(tracks) == TRACKS:
                self.data["items"] = make_plan(tracks, self.rng)
            self.save()

    @property
    def at(self):
        return next((n for n, i in enumerate(self.data["items"]) if "reply" not in i), len(self.data["items"]))

    def state(self):
        """What the page may know. Never the stretcher or the answer."""
        items, at = self.data["items"], self.at
        s = {"tracks": [t["name"] for t in self.data["tracks"]], "need": TRACKS}
        if not items:
            return s
        if at == len(items):
            result = summarise(items)
            (self.work / "results.md").write_text(report(result, self.data["tracks"]))
            return {**s, "result": result, "file": str(self.work / "results.md")}
        i = items[at]
        s["item"] = {"id": at, "of": len(items), "kind": i["kind"] if i["kind"] in ("warmup", "rank") else "try",
                     "rate": self.data["tracks"][i["track"]]["rate"], "faster": i["speed"] > 0,
                     "clips": 4 if i["kind"] == "rank" else 2}
        if i["kind"] != "rank":
            s["item"]["curve"] = [i["t0"] / LENGTH, RAMP / LENGTH, HOLD / LENGTH]
        return s

    def answer(self, n, reply):
        with self.lock:
            if n != self.at or n >= len(self.data["items"]):
                raise ValueError("That try is already answered.")
            i = self.data["items"][n]
            if i["kind"] == "rank":
                if not (isinstance(reply, list) and len(reply) == 2 and reply[0] != reply[1]
                        and all(type(x) is int and 0 <= x < len(ENGINES) for x in reply)):
                    raise ValueError("Pick a best and a worst.")
            elif type(reply) is not int or reply not in (0, 1):
                raise ValueError("Pick A or B.")
            i["reply"] = reply
            self.save()
            return {"right": reply == i["answer"]} if i["kind"] == "warmup" else {}

    def recipe(self, n, k):
        """Arguments for keylock: engine, mode, start, length, speed, t0, ramp, hold."""
        i = self.data["items"][n]
        speed = 1 + i["speed"]
        if i["kind"] == "rank":
            if k == len(ENGINES):  # the file itself, the same bars
                return ["signalsmith", "switch", i["start"], LENGTH * speed, 1, 0, RAMP, 0]
            return [i["order"][k], "always", i["start"], LENGTH, speed, -60, RAMP, 3600]
        if k == i["answer"]:
            mode = "broken" if i["kind"] in ("control", "warmup") else "switch"
        else:
            # Small: pitch may follow, nobody hears 4 cents, so this clip is
            # untouched sound. Big: key lock never lets go, so only the
            # switching differs.
            mode = "always" if i["kind"] == "big" else "varispeed"
        return [i["engine"], mode, i["start"], LENGTH, speed, i["t0"], RAMP, HOLD]

    def clip(self, n, k):
        with self.lock:
            if n != self.at or n >= len(self.data["items"]):
                raise ValueError("No such clip.")
            i = self.data["items"][n]
            if not 0 <= k < (4 if i["kind"] == "rank" else 2):
                raise ValueError("No such clip.")
            args, track = self.recipe(n, k), i["track"]
            rate = self.data["tracks"][track]["rate"]
        # Outside the lock, so the clips of one try are made side by side.
        path = self.work / f"clip-{n}-{k}-{threading.get_ident()}.f32"
        try:
            render(args, self.work / f"track-{track}.f32", rate, path)
            return path.read_bytes()
        finally:
            path.unlink(missing_ok=True)


def render(args, track, rate, out):
    engine, mode, start, *rest = args
    subprocess.run([str(a) for a in (build.BINARY, engine, mode, track, rate, start, *rest, out)], check=True)


def handler(test):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def reply(self, body, kind="application/json", code=200):
            if not isinstance(body, bytes):
                body = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def guarded(self, work):
            # Same two checks as server.py: only this page may talk to us.
            here = f"127.0.0.1:{self.server.server_port}"
            if self.headers.get("Host") != here or self.headers.get("Origin", f"http://{here}") != f"http://{here}":
                self.close_connection = True
                return self.reply({"error": "forbidden"}, code=403)
            try:
                work(urlsplit(self.path))
            except (ValueError, KeyError, TypeError) as e:
                self.reply({"error": str(e)}, code=400)
            except (subprocess.CalledProcessError, OSError) as e:
                self.reply({"error": f"Something went wrong: {e}"}, code=500)

        def do_GET(self):
            self.guarded(self.get)

        def do_POST(self):
            self.guarded(self.post)

        def get(self, url):
            clip = re.fullmatch(r"/clip/(\d+)/(\d)", url.path)
            if url.path == "/":
                self.reply((HERE / "page.html").read_bytes(), "text/html; charset=utf-8")
            elif url.path == "/state":
                self.reply(test.state())
            elif clip:
                self.reply(test.clip(int(clip[1]), int(clip[2])), "application/octet-stream")
            else:
                self.reply({"error": "not found"}, code=404)

        def post(self, url):
            size = int(self.headers.get("Content-Length") or 0)
            if url.path == "/track":
                upload = test.work / "upload.tmp"
                try:
                    with open(upload, "wb") as f:
                        while size > 0 and (part := self.rfile.read(min(size, 1 << 20))):
                            f.write(part)
                            size -= len(part)
                    test.add_track(parse_qs(url.query)["name"][0], upload)
                finally:
                    upload.unlink(missing_ok=True)
                self.reply(test.state())
            elif url.path == "/answer":
                got = json.loads(self.rfile.read(size))
                self.reply(test.answer(got["id"], got["reply"]))
            elif url.path == "/reset":
                test.reset()
                self.reply(test.state())
            else:
                self.reply({"error": "not found"}, code=404)

    return Handler


def main():
    build.build()
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler(Test(build.WORK / "session")))
    url = f"http://127.0.0.1:{server.server_port}/"
    print(f"Listening test at {url}  (Ctrl-C to stop; your answers are kept)")
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
