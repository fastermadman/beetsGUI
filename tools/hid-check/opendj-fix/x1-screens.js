
// X1 MK3 displays, appended by run.sh. Reports 0xE0-0xE2 are the top row (left
// effects, deck pair, right effects), 0xE3-0xE4 the deck screens.

TraktorX1MK3.remaining = function(deck) {
    return engine.getValue(deck, "duration") * (1 - engine.getValue(deck, "playposition"));
};

// The mixer mode's screen: the deck's EQ and volume, in knob order.
TraktorX1MK3.mixerRows = function(side) {
    var deck = this.deck(side);
    var eq = "[EqualizerRack1_" + deck + "_Effect1]";
    var rows = ["HIGH", "MID", "LOW"].map(function(name, n) {
        // Lit while the band is in, dotted while its button kills it.
        return [name + " " + "AB"[side], engine.getParameter(eq, "parameter" + (3 - n)),
            !engine.getValue(eq, "button_parameter" + (3 - n))];
    });
    rows.push(["VOL " + "AB"[side], engine.getParameter(deck, "volume"), true]);
    return rows;
};

TraktorX1MK3.effectRows = function(side) {
    var unit = this.unit(side);
    var effect = unit.slice(0, -1) + "_Effect";
    var rows = [["Dry/Wet", engine.getParameter(unit, "mix"), engine.getValue(unit, "enabled")]];
    for (var n = 1; n <= 3; n++) {
        rows.push([NIScreens.effectName(effect + n + "]"), engine.getParameter(effect + n + "]", "meta"),
            engine.getValue(effect + n + "]", "enabled")]);
    }
    return rows;
};

TraktorX1MK3.fxScreen = function(side) {
    var frame = Math.floor(this.ticks / 3) % 3 - 1;
    var rows = this.mode === this.MODE_MIXER ? this.mixerRows(side) : this.effectRows(side);
    var self = this;
    var pick = function(k) { return NIScreens.pick(self.knobs[side][k], rows[k][1]); };
    var division = this.division[side];
    if (division && this.ticks < division.until) {
        return NIScreens.titled(NIScreens.effectName(division.group),
            NILights.division(engine.getValue(division.group, "beats")));
    }
    var touched = this.touched[side];
    if (touched && this.ticks < touched.until) {
        var k = touched.k;
        return NIScreens.big(rows[k][0], Math.round(rows[k][1] * 100) + "%", pick(k), frame);
    }
    var buf = NIScreens.buffer();
    for (var r = 0; r < 4; r++) {
        NIScreens.fader(buf, r * 16, rows[r][0], rows[r][1], rows[r][2], pick(r), frame);
    }
    return buf;
};

// The deck's key in Open Key. openDJ 0.9.8 shares no key text, so it is worked
// out from the key control: 1-12 is C to B major, 13-24 C to B minor.
TraktorX1MK3.key = function(deck) {
    var text = engine.getText(deck, "key");
    var n = Math.round(engine.getValue(deck, "key"));
    if (text || n < 1 || n > 24) {
        return text;
    }
    var minor = n > 12;
    var tonic = (n - 1) % 12;
    return (((tonic + (minor ? 3 : 0)) * 7) % 12 + 1) + (minor ? "m" : "d");
};

TraktorX1MK3.loopText = function(deck) {
    var size = engine.getValue(deck, "beatloop_size");
    // A fraction shows its lower number, with a line over it.
    return size < 1 ? {text: String(Math.round(1 / size)), fraction: true}
        : {text: String(size), fraction: false};
};

TraktorX1MK3.loopIcon = function(buf, x, y, on) {
    NIScreens.box(buf, x + 2, y + 2, 9, 2, on);
    NIScreens.box(buf, x + 2, y + 10, 9, 2, on);
    NIScreens.box(buf, x, y + 4, 2, 6, on);
    NIScreens.box(buf, x + 11, y + 4, 2, 6, on);
    NIScreens.box(buf, x + 5, y, 3, 6, on === 0 ? 1 : 0);
    for (var i = 0; i < 4; i++) {
        NIScreens.box(buf, x + 5 + i, y + i, 1, 7 - 2 * i, on);
    }
};

// Where the track is in its phrase. A build of openDJ that shares its smart
// counter gives the part and the number; otherwise bars to the next 16.
TraktorX1MK3.counter = function(deck) {
    var next = NILights.next(deck);
    if (next && next.beats <= 64) {
        return {number: String(Math.ceil(next.beats / 4)), name: next.name};
    }
    var part = engine.getText(deck, "part");
    if (part) {
        return {number: engine.getText(deck, "part_count"), name: part.toUpperCase()};
    }
    var beat = NILights.beat(deck);
    var bar = Math.floor(Math.max(0, beat) / 4);
    return {number: String(16 - bar % 16), name: "BARS"};
};

TraktorX1MK3.deckScreen = function(side) {
    var deck = this.deck(side);
    var letter = "ABCD"[side + (this.cd ? 2 : 0)];
    var view = this.view[side];
    var looping = engine.getValue(deck, "loop_enabled");
    var blink = looping && this.ticks % 6 >= 4;
    var loop = this.loopText(deck);
    if (view && this.ticks < view.until) {
        if (view.kind === "key") {
            var shift = Math.round(engine.getValue(deck, "pitch"));
            return NIScreens.titled("KEY " + (shift > 0 ? "+" : "") + shift,
                this.key(deck) || "-");
        }
        var big = NIScreens.titled("LOOP", blink ? "" : loop.text);
        if (looping) {
            this.loopIcon(big, 28, 1, 0);
        }
        if (loop.fraction && !blink) {
            NIScreens.box(big, 64 - loop.text.length * 16, 16, loop.text.length * 32, 2);
        }
        return big;
    }
    var buf = NIScreens.buffer();
    NIScreens.box(buf, 0, 0, 20, 22);
    NIScreens.text(buf, 4, -1, "12x24", letter, 0);
    if (!engine.getValue(deck, "track_loaded")) {
        NIScreens.centre(buf, 74, 24, "8x16", "EMPTY");
        return buf;
    }
    NIScreens.text(buf, 24, 3, "8x16", engine.getText(deck, "title").slice(0, 13));
    var count = this.counter(deck);
    var number = String(count.number).slice(0, 3);
    for (var dx = 0; dx < 3; dx++) {
        NIScreens.text(buf, 49 - NIScreens.width("16x32", number) + dx, 14, "16x32", number);
    }
    NIScreens.text(buf, 55, 18, "8x16", count.name.slice(0, 5));
    var beat = NILights.beat(deck);
    var inBar = Math.floor(((beat % 4) + 4) % 4);
    for (var i = 0; i < 4; i++) {
        NIScreens.frame(buf, 55 + i * 9, 34, 7, 6);
        if (i === inBar) {
            NIScreens.box(buf, 55 + i * 9, 34, 7, 6);
        }
    }
    if (looping) {
        NIScreens.box(buf, 96, 18, 32, 19);
        this.loopIcon(buf, 97, 22, 0);
        if (!blink) {
            NIScreens.text(buf, 111, 19, "8x16", loop.text, 0);
            if (loop.fraction) {
                NIScreens.box(buf, 112, 20, loop.text.length * 8 - 2, 1, 0);
            }
        }
    }
    var left = Math.max(0, Math.round(this.remaining(deck)));
    NIScreens.text(buf, 2, 41, "8x16", "-" + Math.floor(left / 60) + ":" + ("0" + (left % 60)).slice(-2));
    var key = this.key(deck).slice(0, 3);
    NIScreens.text(buf, 126 - NIScreens.width("12x24", key), 35, "12x24", key);
    NIScreens.frame(buf, 0, 55, 128, 9);
    NIScreens.box(buf, 0, 55, Math.round(128 * engine.getValue(deck, "playposition")), 9);
    return buf;
};

// The middle screen's waveforms: 8 beats wide whatever the tempo, so two
// decks in sync show their beats under each other.
TraktorX1MK3.WAVE = {left: 9, width: 119, height: 24, beats: 8, head: 30};

// The deck's waveform at this many slices a beat, fetched once a track (and
// again every 2 s while the analysis has not reached the end).
TraktorX1MK3.wave = function(side, deck) {
    var bpm = NILights.bpm(deck);
    var duration = engine.getValue(deck, "duration");
    var perSecond = this.WAVE.width / this.WAVE.beats * bpm / 60;
    var key = deck + " " + duration + " " + bpm;
    var had = this.waves[side];
    var short = had && had.data.length / 4 < duration * perSecond - 2;
    if (!had || had.key !== key || (short && this.ticks - had.at >= 20)) {
        had = this.waves[side] = {key: key, at: this.ticks, perSecond: perSecond,
            data: engine.getWaveform(deck, perSecond)};
    }
    return had;
};

TraktorX1MK3.drawWave = function(buf, side, y) {
    var deck = this.deck(side), w = this.WAVE;
    NIScreens.text(buf, 0, y + 4, "8x16", "ABCD"[side + (this.cd ? 2 : 0)]);
    if (!engine.getValue(deck, "track_loaded") || !NILights.bpm(deck)) {
        return;
    }
    var wave = this.wave(side, deck);
    var now = NILights.seconds(deck);
    var from = Math.round(now * wave.perSecond) - w.head;
    var middle = y + w.height / 2;
    for (var i = 0; i < w.width; i++) {
        var at = from + i;
        if (at >= 0 && at * 4 + 3 < wave.data.length) {
            var h = Math.round(wave.data[at * 4 + 3] / 255 * (w.height / 2 - 3));
            NIScreens.box(buf, w.left + i, middle - h, 1, 2 * h + 1);
        }
    }
    // A tick above and below on each beat, wider on the 1.
    var beat = NILights.beat(deck), span = w.width / w.beats;
    var first = Math.ceil(beat - w.head / span);
    for (var b = first; (b - beat) * span + w.head < w.width; b++) {
        var x = w.left + Math.round((b - beat) * span + w.head);
        var wide = NILights.mod(b, 4) === 0 ? 3 : 1;
        NIScreens.box(buf, x, y, wide, 3);
        NIScreens.box(buf, x, y + w.height - 3, wide, 3);
    }
    // Where the track is now.
    for (var dot = y; dot < y + w.height; dot += 2) {
        NIScreens.pixel(buf, w.left + w.head - 1, dot);
    }
};

// The middle screen: master tempo, and the two decks' waveforms.
TraktorX1MK3.pairScreen = function() {
    var buf = NIScreens.buffer();
    var bpm = NIScreens.masterBpm();
    NIScreens.centre(buf, 64, -1, "8x16", bpm > 0 ? bpm.toFixed(1) : "-");
    if (this.mode === this.MODE_MIXER) {
        NIScreens.text(buf, 0, -1, "8x16", "MIX");
    }
    this.drawWave(buf, 0, 16);
    this.drawWave(buf, 1, 40);
    return buf;
};

// Ten times a second: redraw what changed.
TraktorX1MK3.tick = function() {
    this.ticks++;
    NIScreens.show(this.sent, 0, this.fxScreen(0));
    NIScreens.show(this.sent, 1, this.pairScreen());
    NIScreens.show(this.sent, 2, this.fxScreen(1));
    NIScreens.show(this.sent, 3, this.deckScreen(0));
    NIScreens.show(this.sent, 4, this.deckScreen(1));
};
