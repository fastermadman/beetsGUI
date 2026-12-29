
// Z1 MK2 displays and the extra buttons, appended by run.sh (after font.js and
// screens.js) to openDJ's own script. Screens 0xE0-0xE2: deck A or C, the
// effects, deck B or D. FX 1-4 pick a Mixer FX and pressed again go back to the
// filter; FILTER switches the Beat FX on and off, and held, every effect off.

TraktorZ1MK2.MIXER_FX = ["Filter", "Space", "Dub Echo", "Noise", "Crush", "Pitch", "Jet"];
// Filter, Space, Dub Echo, Noise, Crush, Pitch, Jet: red, green, blue,
// yellow, orange, purple, white.
TraktorZ1MK2.FX_COLOURS = [0x04, 0x1C, 0x2C, 0x14, 0x0C, 0x30, 0x44];
TraktorZ1MK2.BEAT_FX = "[EffectRack1_EffectUnit5_Effect1]";

// Where the knobs of one side are, from an input report.
TraktorZ1MK2.readKnobs = function(data) {
    var at = function(i) {
        var raw = (data[i] | (data[i + 1] << 8)) & 0x0FFF;
        return raw === 0x7FF ? 0.5 : raw / 4095;
    };
    return [0, 1].map(function(side) {
        var base = side ? 13 : 3;
        return [at(base), at(base + 2), at(base + 4), at(base + 6), at(base + 8)];
    });
};

// The four faders of a side: [label, value].
TraktorZ1MK2.faders = function(side) {
    var deck = this.deck(side);
    var eq = "[EqualizerRack1_" + deck + "_Effect1]";
    if (this.stems[side]) {
        var stem = "[" + deck.slice(1, -1) + "_Stem";
        return [1, 2, 3, 4].map(function(n) {
            return ["STEM " + n, engine.getValue(stem + n + "]", "volume")];
        });
    }
    return [["GAIN", engine.getParameter(deck, "pregain")],
        ["HIGH", engine.getParameter(eq, "parameter3")],
        ["MID", engine.getParameter(eq, "parameter2")],
        ["LOW", engine.getParameter(eq, "parameter1")]];
};

TraktorZ1MK2.mixerName = function(side) {
    var n = Math.round(engine.getValue("[QuickEffectRack1_" + this.deck(side) + "]", "loaded_chain_preset"));
    return this.MIXER_FX[n - 1] || "Off";
};

// The filter knob's view: the effect's name and how far it is turned.
TraktorZ1MK2.filterScreen = function(side) {
    var buf = NIScreens.buffer();
    var name = this.mixerName(side);
    NIScreens.centre(buf, 64, 0, name.length <= 8 ? "16x32" : "12x24", name);
    var v = 2 * engine.getParameter("[QuickEffectRack1_" + this.deck(side) + "]", "super1") - 1;
    NIScreens.frame(buf, 2, 32, 124, 10);
    NIScreens.box(buf, 63, 29, 2, 16);
    var n = Math.round(61 * Math.abs(v));
    NIScreens.box(buf, v > 0 ? 64 : 64 - n, 32, n, 10);
    var percent = Math.round(Math.abs(v) * 100);
    NIScreens.centre(buf, 64, 42, "12x24", (percent === 0 ? "" : v > 0 ? "+" : "-") + percent + "%");
    return buf;
};

TraktorZ1MK2.sideScreen = function(side) {
    var frame = Math.floor(this.ticks / 3) % 3 - 1;
    var touched = this.touched[side];
    var faders = this.faders(side);
    var knobs = this.knobs[side];
    var pick = function(k) { return NIScreens.pick(knobs[k], faders[k][1]); };
    if (touched && this.ticks < touched.until) {
        if (touched.k === 4) {
            return this.filterScreen(side);
        }
        var k = touched.k;
        return NIScreens.big(faders[k][0] + " " + "ABCD"[side + (this.cd ? 2 : 0)],
            Math.round(faders[k][1] * 100) + "%", pick(k), frame);
    }
    var buf = NIScreens.buffer();
    for (var i = 0; i < 4; i++) {
        NIScreens.fader(buf, i * 16, faders[i][0], faders[i][1], true, pick(i), frame);
        // The centre detent.
        NIScreens.box(buf, 64, i * 16, 1, 2);
        NIScreens.box(buf, 64, i * 16 + 13, 1, 2);
    }
    return buf;
};

// At rest: the Mixer FX in use, and the Beat FX under it.
TraktorZ1MK2.middleScreen = function() {
    if (this.middle && this.ticks < this.middle.until) {
        return NIScreens.titled(this.middle.title, this.middle.value);
    }
    var buf = NIScreens.buffer();
    var name = this.mixerName(0);
    NIScreens.centre(buf, 64, 4, name.length <= 8 ? "16x32" : "12x24", name);
    var on = engine.getValue(this.BEAT_FX, "enabled");
    NIScreens.box(buf, 0, 44, 128, on ? 20 : 1);
    NIScreens.centre(buf, 64, 46, "8x16", NIScreens.effectName(this.BEAT_FX).slice(0, 16), on ? 0 : 1);
    return buf;
};

TraktorZ1MK2.showMiddle = function(title, value) {
    this.middle = {title: title, value: value, until: this.ticks + NIScreens.HOLD};
};

TraktorZ1MK2.showBeatFx = function() {
    var beats = engine.getValue("[EffectRack1_EffectUnit5]", "beats");
    var length = !beats ? "" : beats < 1 ? " 1/" + Math.round(1 / beats) : " " + beats;
    var on = engine.getValue(this.BEAT_FX, "enabled");
    this.showMiddle((on ? "BEAT FX" : "BEAT FX OFF") + length, NIScreens.effectName(this.BEAT_FX));
};

TraktorZ1MK2.pickMixerFx = function(n) {
    // Button n (1-4) is preset n + 1; preset 1 is the filter.
    var current = engine.getValue("[QuickEffectRack1_" + this.deck(0) + "]", "loaded_chain_preset");
    var preset = current === n + 1 ? 1 : n + 1;
    for (var d = 1; d <= 4; d++) {
        engine.setValue("[QuickEffectRack1_[Channel" + d + "]]", "loaded_chain_preset", preset);
    }
    this.showMiddle("MIXER FX", this.MIXER_FX[preset - 1]);
    this.lightAll();
};

TraktorZ1MK2.allEffectsOff = function() {
    engine.setValue(this.BEAT_FX, "enabled", 0);
    for (var u = 1; u <= 4; u++) {
        for (var e = 1; e <= 3; e++) {
            engine.setValue("[EffectRack1_EffectUnit" + u + "_Effect" + e + "]", "enabled", 0);
        }
        engine.setValue("[QuickEffectRack1_[Channel" + u + "]]", "loaded_chain_preset", 1);
    }
    this.showMiddle("ALL FX", "OFF");
    this.lightAll();
};

TraktorZ1MK2.tick = function() {
    this.ticks++;
    if (this.filterHeld !== null && this.ticks - this.filterHeld === 6) {
        this.allEffectsOff();
        this.filterHeld = null;
    }
    NIScreens.show(this.sent, 0, this.sideScreen(0));
    NIScreens.show(this.sent, 1, this.middleScreen());
    NIScreens.show(this.sent, 2, this.sideScreen(1));
};

(function() {
    var init = TraktorZ1MK2.init;
    var shutdown = TraktorZ1MK2.shutdown;
    var incoming = TraktorZ1MK2.incomingData;
    var lightAll = TraktorZ1MK2.lightAll;

    TraktorZ1MK2.init = function() {
        this.ticks = 0;
        this.sent = {};
        this.touched = [null, null];
        this.middle = null;
        this.filterHeld = null;
        this.buttons = [0, 0];
        this.knobs = [[], []];
        init.apply(this, arguments);
        // Start from where the knobs are now.
        var now = new Uint8Array(controller.getInputReport(0x01));
        if (now.length >= 34) {
            var report = [0x01].concat(Array.from(now)).slice(0, 35);
            this.knobs = this.readKnobs(report);
            this.buttons = [report[1], report[2]];
            this.last = report;
        }
        var self = this;
        this.connections.push(engine.makeConnection(this.BEAT_FX, "enabled", function() { self.lightAll(); }));
        this.timer = engine.beginTimer(100, function() { TraktorZ1MK2.tick(); });
    };

    TraktorZ1MK2.shutdown = function() {
        engine.stopTimer(this.timer);
        for (var i = 0; i < 3; i++) {
            NIScreens.show(this.sent, i, NIScreens.blank());
        }
        shutdown.apply(this, arguments);
    };

    // Each Mixer FX has its colour, as in openDJ's S4 mapping; FX ON shows the
    // one in use. The FILTER button's light shows the Beat FX.
    TraktorZ1MK2.lightAll = function() {
        lightAll.apply(this, arguments);
        for (var side = 0; side < 2; side++) {
            var group = "[QuickEffectRack1_" + this.deck(side) + "]";
            var preset = Math.round(engine.getValue(group, "loaded_chain_preset"));
            var colour = this.FX_COLOURS[preset - 1] || this.WHITE;
            this.leds[25 + side] = colour + (engine.getValue(group, "enabled") ? 2 : 0);
        }
        var chosen = Math.round(engine.getValue("[QuickEffectRack1_" + this.deck(0) + "]", "loaded_chain_preset"));
        for (var n = 0; n < 4; n++) {
            this.leds[27 + n] = this.FX_COLOURS[n + 1] + (chosen === n + 2 ? 2 : 0);
        }
        this.leds[31] = this.WHITE + (engine.getValue(this.BEAT_FX, "enabled") ? 2 : 0);
        this.send();
    };

    TraktorZ1MK2.incomingData = function(data) {
        if (data[0] !== 0x01 || data.length < 35) {
            return;
        }
        var copy = Array.prototype.slice.call(data, 0, 35);
        var b1 = copy[1], b2 = copy[2];
        var down = function(now, before, mask) { return (now & mask) && !(before & mask); };
        var was = this.buttons;
        this.buttons = [b1, b2];
        // FILTER and FX 1-4 are handled here, not by openDJ's script.
        copy[1] &= ~0x80;
        copy[2] &= ~0x0F;
        incoming.call(this, copy);

        if (down(b2, was[1], 0x08)) {
            this.filterHeld = this.ticks;
        } else if (!(b2 & 0x08) && this.filterHeld !== null) {
            this.filterHeld = null;
            script.toggleControl(this.BEAT_FX, "enabled");
            this.showBeatFx();
        }
        if (down(b1, was[0], 0x80)) {
            this.pickMixerFx(1);
        }
        for (var n = 0; n < 3; n++) {
            if (down(b2, was[1], 1 << n)) {
                this.pickMixerFx(n + 2);
            }
        }

        var knobs = this.readKnobs(copy);
        for (var side = 0; side < 2; side++) {
            for (var k = 0; k < 5; k++) {
                // Past the knob's jitter.
                if (this.knobs[side][k] === undefined || Math.abs(knobs[side][k] - this.knobs[side][k]) > 0.004) {
                    if (this.knobs[side][k] !== undefined) {
                        this.touched[side] = {k: k, until: this.ticks + NIScreens.HOLD};
                    }
                    this.knobs[side][k] = knobs[side][k];
                }
            }
        }
    };
})();
