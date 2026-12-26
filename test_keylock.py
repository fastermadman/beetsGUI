#!/usr/bin/env python3
"""
The blind key lock listening test (#209, tools/keylock-test): what must hold
for its verdict to be worth anything.

- At 0 % the output is bit for bit the file, also before and after a tempo move.
- Key lock keeps the pitch, shares the file's timing, and leaves without a dip.
- The page is never told which stretcher plays or where the switch is.

Needs git, a C++ compiler and ffmpeg; no beets, no library.
Run: python test_keylock.py
"""
import json
import sys
import tempfile
import threading
import urllib.error
import urllib.request
import wave
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parent / "tools/keylock-test"))
import app
import build

RATES = (44100, 48000)
TMP = Path(tempfile.mkdtemp(prefix="keylock-test-"))


def music(rate, seconds=14):
    """Kick, off-beat bass, chord, hats; the two channels differ."""
    rng, n = np.random.default_rng(1), rate * seconds
    t, x = np.arange(n) / rate, np.zeros((n, 2))
    beat = int(rate * 60 / 126)
    k = np.arange(int(.35 * rate)) / rate
    kick = .5 * np.sin(2 * np.pi * (48 * k + 3.4 * (1 - np.exp(-k * 30)))) * np.exp(-k * 9)
    hat = rng.standard_normal(rate // 20) * np.exp(-np.arange(rate // 20) / (rate * .01)) * .06
    for p in range(0, n - rate, beat):
        x[p:p + len(kick)] += kick[:, None]
        x[p + beat // 2:p + beat // 2 + len(hat), 0] += hat
    for i, f in enumerate(TONES):
        x += (.2 if f == 55 else .05) * np.sin(2 * np.pi * f * t + i)[:, None] * [1, .8]
    return x.astype("<f4")


def play(rate, engine, mode, speed, start=3.2, length=5.0, t0=1.0, ramp=.25, hold=1.5):
    out = TMP / f"{rate}-{engine}-{mode}-{speed}.f32"
    app.render([engine, mode, start, length, speed, t0, ramp, hold], TMP / f"{rate}.f32", rate, out)
    return np.fromfile(out, "<f4").reshape(-1, 2)


def db(x):
    return 20 * np.log10(max(x, 1e-9))


TONES = (55, 220, 261.63, 329.63, 1000)


def levels(x, rate):
    """The level over time of each held tone in music()."""
    f, hz, w = np.fft.rfft(x[:, 0]), np.fft.rfftfreq(len(x), 1 / rate), round(rate / 55)
    near = [np.fft.irfft(np.where(abs(hz - t) < 18, f, 0), len(x)) for t in TONES]
    return np.array([np.sqrt(np.convolve(n ** 2, np.ones(w) / w, "same")) for n in near])


def check_engine(job):
    rate, engine = job
    x, at = np.fromfile(TMP / f"{rate}.f32", "<f4").reshape(-1, 2), round(3.2 * rate)
    still = play(rate, engine, "switch", 1.0)
    assert np.array_equal(still, x[at:at + len(still)]), f"{job}: 0 % is not bit for bit the file"

    on = play(rate, engine, "always", 1.0)
    left = db(np.sqrt(np.mean((on - still) ** 2) / np.mean(still ** 2)))
    assert left < -35, f"{job}: key lock at 0 % is off by {left:.0f} dB, so probably out of time"

    for speed in (1.0025, .96):
        y, vari = play(rate, engine, "switch", speed), play(rate, engine, "varispeed", speed)
        before, after = slice(0, round(.99 * rate)), slice(round(3.6 * rate), None)
        assert np.array_equal(y[before], still[before]), f"{job} {speed}: not the file before the move"
        assert np.array_equal(y[after], vari[after]), f"{job} {speed}: lost its place in the track"
        moved = round((speed - 1) * 1.75 * rate)
        tail = at + round(3.6 * rate) + np.arange(-2, 3) + moved
        n = len(y[after])
        assert any(np.array_equal(y[after], x[p:p + n]) for p in tail), f"{job} {speed}: not the file after the move"

        # The way back: letting go must not cancel notes that both paths have.
        # (Rubber Band dips by itself when it gets back to 0 %, so it is
        # compared with itself. That dip is the stretcher's, and fair game.
        # Bungee is left out: on these pure tones it can end half a turn off,
        # where a dip is not fully avoided. See the tool's README.)
        both = [levels(z, rate) for z in (y, vari, play(rate, engine, "always", speed))]
        back = slice(round(3 * rate), round(3.6 * rate))
        dip = db((both[0] / np.minimum(both[1], both[2]))[:, back].min())
        assert dip > -3 or engine == "bungee", f"{job} {speed}: letting go dips a note by {dip:.1f} dB"

    hold = slice(round(1.75 * rate), round(2.6 * rate))
    for mode, want in (("switch", 1000), ("varispeed", 960)):
        s = play(rate, engine, mode, .96)[hold, 0]
        f = np.abs(np.fft.rfft(s * np.hanning(len(s)), 1 << 18))
        hz = np.fft.rfftfreq(1 << 18, 1 / rate)
        band = (hz > 900) & (hz < 1100)
        got = hz[band][f[band].argmax()]
        assert abs(got - want) < 1.5, f"{job}: {mode} at -4 % plays 1000 Hz as {got:.1f} Hz"


def check_scoring():
    assert .020 < app.binomial_tail(15, 20) < .021
    tracks = [{"name": str(i), "starts": [2, 9, 30], "rate": 44100} for i in range(3)]
    items = app.make_plan(tracks, app.random.Random(4))
    moments = {e: sorted((i["track"], i["start"], i["speed"], i["t0"]) for i in items
                         if i.get("engine") == e and i["kind"] in ("small", "big")) for e in app.ENGINES}
    assert len(moments["bungee"]) == 20 and len({str(m) for m in moments.values()}) == 1, "stretchers got different tries"

    def run(hears):
        """`hears(item)` -> gets it right; otherwise right every other time."""
        flip = 0
        for i in items:
            if i["kind"] == "rank":
                i["reply"] = [i["order"].index("bungee"), i["order"].index("rubberband")]
            else:
                flip ^= 1
                i["reply"] = i["answer"] if hears(i) or flip else 1 - i["answer"]
        return app.summarise(items)

    r = run(lambda i: i["kind"] == "control" or i["engine"] == "bungee")
    assert not r["rows"]["bungee"]["passed"] and r["suggest"] == "signalsmith", r
    assert run(lambda i: True)["suggest"] is None
    r = run(lambda i: i["kind"] == "control")
    assert r["reliable"] and r["suggest"] == "bungee", r
    for i in items:
        if i["kind"] == "control":
            i["reply"] = 1 - i["answer"]
    r = app.summarise(items)
    assert not r["reliable"] and r["suggest"] is None, "a listener who misses the bad switches still got a verdict"


def check_page():
    from playwright.sync_api import sync_playwright

    files = []
    for n in range(3):
        files.append(TMP / f"Track {n}.wav")
        with wave.open(str(files[-1]), "wb") as w:
            w.setnchannels(2), w.setsampwidth(2), w.setframerate(RATES[n % 2])
            w.writeframes((np.tile(music(RATES[n % 2]), (2, 1)) * 32767).astype("<i2").tobytes())
    before = [f.read_bytes() for f in files]
    test = app.Test(TMP / "session", seed=2)
    server = ThreadingHTTPServer(("127.0.0.1", 0), app.handler(test))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{server.server_port}"

    def post(path, body=b"", **headers):
        return urllib.request.urlopen(urllib.request.Request(url + path, body, headers))

    for headers in ({"Origin": "http://evil.example"}, {"Host": "evil.example"}):
        try:
            post("/reset", **headers)
            raise AssertionError(f"answered {headers}")
        except urllib.error.HTTPError as e:
            assert e.code == 403

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--autoplay-policy=no-user-gesture-required"])
        page = browser.new_page()
        problems = []
        page.on("pageerror", lambda e: problems.append(str(e)))
        page.goto(url)
        page.set_input_files("input[type=file]", files)
        page.wait_for_selector("text=1 of", timeout=60000)
        for n in range(5):
            item = test.data["items"][n]
            page.wait_for_selector(f"text={n + 1} of {len(test.data['items'])}", timeout=60000)
            shown = json.dumps(test.state())
            for secret in [*app.ENGINES, *app.ENGINES.values(), "answer", "control", "small", "big"]:
                assert secret not in shown, f"the page is told {secret!r}"
            vote = page.get_by_role("button", name=f"The switch is in {'AB'[item['answer']]}")
            assert vote.is_disabled(), "could vote before hearing both"
            page.get_by_role("button", name="A", exact=True).click()
            page.keyboard.press("b")
            page.wait_for_selector("[data-clip='1'][aria-pressed=true]")
            vote.click()
            if n < 3:
                page.wait_for_selector("text=Right.")
                page.get_by_role("button", name="Next").click()
        page.wait_for_selector("text=6 of")
        # The rest through the API, then a restart, the ranking and the result.
        for n in range(5, len(test.data["items"]) - 1):
            i = test.data["items"][n]
            test.answer(n, [0, 1] if i["kind"] == "rank" else i["answer"] if i["kind"] == "control" else 0)
        test.data = app.Test(TMP / "session").data
        page.reload()
        for key in "abco":
            page.wait_for_selector("[data-clip='3']")
            page.keyboard.press(key)
        page.locator(".row", has_text="Sounds best").get_by_role("button", name="A").click()
        page.locator(".row", has_text="Sounds worst").get_by_role("button", name="C").click()
        page.get_by_role("button", name="Next").click()
        page.wait_for_selector("table")
        assert "Rubber Band R3" in page.inner_text("table")
        assert not problems, problems
        browser.close()
    server.shutdown()
    assert "Bad switches caught: 5 of 5" in (TMP / "session/results.md").read_text()
    assert [f.read_bytes() for f in files] == before, "a track was written to"


if __name__ == "__main__":
    check_scoring()
    build.build()
    for rate in RATES:
        music(rate).tofile(TMP / f"{rate}.f32")
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(check_engine, [(r, e) for r in RATES for e in app.ENGINES]))
    check_page()
    print("test_keylock: ok")
