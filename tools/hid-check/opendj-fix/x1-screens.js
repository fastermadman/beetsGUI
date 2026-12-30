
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
            !engine.getValue(eq, "button_parameter" + (3 - n)), true];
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
        NIScreens.fader(buf, r * 16, rows[r][0], rows[r][1], rows[r][2], pick(r), frame, rows[r][3]);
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
        NIScreens.text(buf, 71 - NIScreens.width("16x32", number) + dx, 16, "16x32", number);
    }
    var beat = NILights.beat(deck);
    var inBar = Math.floor(((beat % 4) + 4) % 4);
    for (var i = 0; i < 4; i++) {
        NIScreens.frame(buf, 76 + i * 10, 32, 9, 9);
        if (i === inBar) {
            NIScreens.box(buf, 76 + i * 10, 32, 9, 9);
        }
    }
    // A loop takes the part's name's place.
    if (looping) {
        NIScreens.box(buf, 76, 17, 32, 14);
        this.loopIcon(buf, 77, 18, 0);
        if (!blink) {
            NIScreens.text(buf, 91, 16, "8x16", loop.text, 0);
            if (loop.fraction) {
                NIScreens.box(buf, 92, 17, loop.text.length * 8 - 2, 1, 0);
            }
        }
    } else {
        NIScreens.text(buf, 76, 16, "8x16", count.name.slice(0, 5));
    }
    // The key under the deck letter, the time left toward the end.
    NIScreens.text(buf, 0, 31, "12x24", this.key(deck).slice(0, 3));
    var left = Math.max(0, Math.round(this.remaining(deck)));
    var time = "-" + Math.floor(left / 60) + ":" + ("0" + (left % 60)).slice(-2);
    NIScreens.text(buf, 126 - NIScreens.width("8x16", time), 41, "8x16", time);
    NIScreens.progress(buf, 58, 5, engine.getValue(deck, "playposition"));
    return buf;
};

// The middle screen's waveforms: 8 beats wide.
TraktorX1MK3.drawWave = function(buf, side, y) {
    NIScreens.text(buf, 0, y + 4, "8x16", "ABCD"[side + (this.cd ? 2 : 0)]);
    // Beat ticks on the edge facing the other deck.
    NIScreens.wave(buf, this.deck(side), 9, y, 119, 19, 8, side ? y - 3 : y + 19);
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
    this.drawWave(buf, 1, 45);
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
