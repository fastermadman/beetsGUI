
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

// The beat the track is at. openDJ 0.9.8 has no beat_position, so there it
// is counted from the start of the file, which ignores where the grid starts.
TraktorX1MK3.beat = function(deck) {
    var beat = engine.getValue(deck, "beat_position");
    if (beat) {
        return beat;
    }
    var bpm = engine.getValue(deck, "file_bpm") || engine.getValue(deck, "bpm");
    return engine.getValue(deck, "playposition") * engine.getValue(deck, "duration") * bpm / 60;
};

// Where the track is in its phrase. A build of openDJ that shares its smart
// counter gives the part and the number; otherwise bars to the next 16.
TraktorX1MK3.counter = function(deck) {
    var part = engine.getText(deck, "part");
    if (part) {
        return {number: engine.getText(deck, "part_count"), name: part.toUpperCase()};
    }
    var beat = this.beat(deck);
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
    var beat = this.beat(deck);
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

// How far a deck's beat is ahead of the reference deck's, -0.5 to 0.5 beats,
// or null unless both play. The reference is the sync leader, else the other
// shown deck. Needs beat_position, which openDJ 0.9.8 does not have.
TraktorX1MK3.phase = function(side) {
    var deck = this.deck(side);
    var leader = [1, 2, 3, 4].map(function(d) { return "[Channel" + d + "]"; })
        .filter(function(d) { return engine.getValue(d, "sync_leader") > 0; })[0];
    var other = leader || this.deck(0);
    if (!engine.getValue(deck, "play") || !engine.getValue(other, "play")) {
        return null;
    }
    var a = engine.getValue(other, "beat_position"), b = engine.getValue(deck, "beat_position");
    if (!a || !b) {
        return null;
    }
    return (b - a) - Math.round(b - a);
};

// The middle screen: master tempo, and a slim phase meter for each deck.
TraktorX1MK3.pairScreen = function() {
    var buf = NIScreens.buffer();
    var bpm = NIScreens.masterBpm();
    NIScreens.centre(buf, 64, 0, "16x32", bpm > 0 ? bpm.toFixed(1) : "-");
    if (this.mode === this.MODE_MIXER) {
        NIScreens.text(buf, 0, 0, "8x16", "MIX");
    }
    for (var side = 0; side < 2; side++) {
        var y = 37 + side * 14;
        NIScreens.text(buf, 0, y - 3, "8x16", "ABCD"[side + (this.cd ? 2 : 0)]);
        NIScreens.frame(buf, 14, y + 2, 114, 6);
        NIScreens.box(buf, 70, y, 2, 10);
        var phase = this.phase(side);
        if (phase !== null) {
            NIScreens.box(buf, 68 + Math.round(phase * 108), y + 1, 6, 8);
        }
    }
    return buf;
};

// Ten times a second: redraw what changed, and blink the underglow.
TraktorX1MK3.tick = function() {
    this.ticks++;
    NIScreens.show(this.sent, 0, this.fxScreen(0));
    NIScreens.show(this.sent, 1, this.pairScreen());
    NIScreens.show(this.sent, 2, this.fxScreen(1));
    NIScreens.show(this.sent, 3, this.deckScreen(0));
    NIScreens.show(this.sent, 4, this.deckScreen(1));
    if (this.ticks % 5 === 0) {
        this.lightAll();
    }
};
