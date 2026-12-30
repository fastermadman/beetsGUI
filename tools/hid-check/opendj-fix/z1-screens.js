
// Z1 MK2 displays and the extra buttons, appended by run.sh (after font.js and
// screens.js) to openDJ's own script. Screens 0xE0-0xE2: deck A or C, the
// effects, deck B or D. FX 1-4 pick a Mixer FX and pressed again go back to the
// filter; holding 1 picks Pitch and holding 2 Jet. With a side's FX ON held,
// they set that channel only; FX ON alone still switches the filter effect.
// FILTER and FX ON: tap to switch, or hold to have the effect only while held.
// FILTER held while the Beat FX is on switches every effect off.

TraktorZ1MK2.MIXER_FX = ["Filter", "Space", "Dub Echo", "Noise", "Crush", "Pitch", "Jet"];
// Filter, Space, Dub Echo, Noise, Crush, Pitch, Jet: orange, red, green, blue,
// yellow, purple, light blue.
TraktorZ1MK2.FX_COLOURS = [0x0C, 0x04, 0x1C, 0x2C, 0x14, 0x30, 0x24];
// What holding FX 1 and FX 2 picks, and how long that takes in ticks.
TraktorZ1MK2.HELD_PRESETS = [6, 7];
TraktorZ1MK2.LONG = 5;
TraktorZ1MK2.BEAT_FX = "[EffectRack1_EffectUnit5_Effect1]";
// The six lamps under each side: which one of ours each LED shows, so that
// ours count from the end nearest you.
TraktorZ1MK2.LAMPS = [0, 1, 2, 3, 4, 5];
// The deck switch's light: openDJ leaves this byte dark. Not checked either.
TraktorZ1MK2.SWITCH_LED = 22;

// Under one side, in the deck's key colour: the bass climbs from the near end
// with every kick, the hats spark the far lamp. It follows the EQ, is dim with
// the fader down, and all white when the deck clips. Only the top of the
// track's own range is shown, so the lamps move instead of staying lit.
TraktorZ1MK2.glow = function(deck) {
    var out = [0, 0, 0, 0, 0, 0];
    if (engine.getValue(deck, "peak_indicator") > 0) {
        return out.map(function() { return NILights.WHITE + 2; });
    }
    if (!engine.getValue(deck, "track_loaded")) {
        return out;
    }
    var colour = NILights.keyColour(deck);
    if (!engine.getValue(deck, "play")) {
        out[0] = colour;
        return out;
    }
    var perSecond = 50;
    var wave = NILights.wave(deck, perSecond);
    var at = 4 * Math.floor(NILights.seconds(deck) * perSecond);
    var band = function(n) {
        return (wave.data[at + n] || 0) / wave.peaks[n] * NILights.eq(deck, n + 1);
    };
    var lit = Math.round(6 * Math.max(0, Math.min(1, (band(0) - 0.55) / 0.45)));
    var shade = engine.getValue(deck, "volume") > 0.05 ? 2 : 0;
    for (var i = 0; i < lit; i++) {
        out[i] = colour + shade;
    }
    if (band(2) > 0.85) {
        out[5] = colour + (shade ? 3 : 0);
    }
    return out;
};

// The lights that say more than openDJ's script does, set just before sending.
TraktorZ1MK2.overlay = function() {
    for (var side = 0; side < 2; side++) {
        var deck = this.deck(side);
        var colour = NILights.deckColour(deck);
        var stems = engine.getValue(deck, "stem_count") > 0;
        // EQ or STEMS: the one in use bright.
        this.leds[side ? 23 : 20] = colour + (this.stems[side] ? 0 : 2);
        this.leds[side ? 24 : 21] = stems ? colour + (this.stems[side] ? 2 : 0) : 0;
        this.leds[32 + side] = colour + (engine.getValue(deck, "pfl") ? 2 : 0);
        var glow = this.glow(deck);
        for (var i = 0; i < 6; i++) {
            this.leds[34 + 6 * side + i] = glow[this.LAMPS[i]];
        }
    }
    this.leds[this.SWITCH_LED] = NILights.PAIR[this.cd ? 1 : 0] + 2;
    var on = engine.getValue(this.BEAT_FX, "enabled");
    var pulse = NILights.pulse(this.BEAT_FX);
    this.leds[31] = this.WHITE + (pulse === null ? (on ? 2 : 0)
        : on ? (pulse ? 3 : 1) : (pulse ? 1 : 0));
};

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

TraktorZ1MK2.preset = function(side) {
    return Math.round(engine.getValue("[QuickEffectRack1_" + this.deck(side) + "]", "loaded_chain_preset"));
};

TraktorZ1MK2.mixerName = function(side) {
    return this.MIXER_FX[this.preset(side) - 1] || "Off";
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
    NIScreens.centre(buf, 64, 42, "12x24", this.filterText(side));
    return buf;
};

// A side screen is the deck's waveform; a knob being turned writes its amount
// across it. Stems, and a deck with no track, show the four faders.
TraktorZ1MK2.sideScreen = function(side) {
    var frame = Math.floor(this.ticks / 3) % 3 - 1;
    var touched = this.touched[side];
    var faders = this.faders(side);
    var knobs = this.knobs[side];
    var pick = function(k) { return NIScreens.pick(knobs[k], faders[k][1]); };
    var turned = touched && this.ticks < touched.until ? touched.k : null;
    if (!this.stems[side] && engine.getValue(this.deck(side), "track_loaded")) {
        var screen = this.waveScreen(side, turned !== null);
        if (turned === 4) {
            this.amount(screen, this.mixerName(side), this.filterText(side), null, frame);
        } else if (turned !== null) {
            this.amount(screen, faders[turned][0], Math.round(faders[turned][1] * 100) + "%",
                pick(turned), frame);
        }
        return screen;
    }
    if (turned === 4) {
        return this.filterScreen(side);
    }
    if (turned !== null) {
        return NIScreens.big(faders[turned][0] + " " + "ABCD"[side + (this.cd ? 2 : 0)],
            Math.round(faders[turned][1] * 100) + "%", pick(turned), frame);
    }
    var buf = NIScreens.buffer();
    for (var i = 0; i < 4; i++) {
        NIScreens.fader(buf, i * 16, faders[i][0], faders[i][1], true, pick(i), frame,
            !this.stems[side]);
    }
    return buf;
};

// A knob's name and amount over the waveform, with the way to turn it if its
// position differs from the software's value.
TraktorZ1MK2.amount = function(buf, name, value, pick, frame) {
    var room = pick === null ? 124 : 104;
    var str = name + " " + value;
    var size = NIScreens.width("12x24", str) <= room ? "12x24" : "8x16";
    var x = 64 - Math.floor(NIScreens.width(size, str) / 2) + (pick === null ? 0 : 8);
    // Its foot just above the hairline, clear of the middle of the waveform.
    var y = size === "12x24" ? 24 : 30;
    NIScreens.outlined(buf, x, y, size, str);
    if (pick !== null) {
        NIScreens.box(buf, x - 15, 27, 13, 19, 0);
        NIScreens.chevrons(buf, x - 13, 32 + (pick ? 2 : -2), pick, frame, 1);
    }
};

// The track's progress, the waveform, then under a hairline the key, the bars
// to the next part when one is coming, and the time left.
// raised: the waveform moves up, smaller, to leave room for a knob's amount.
TraktorZ1MK2.waveScreen = function(side, raised) {
    var deck = this.deck(side);
    var buf = NIScreens.buffer();
    NIScreens.progress(buf, 0, engine.getValue(deck, "playposition"));
    if (raised) {
        NIScreens.wave(buf, deck, 0, 128, 15, 9, 7);
    } else {
        NIScreens.wave(buf, deck, 0, 128, 25, 18, 11);
    }
    NIScreens.beats(buf, deck, 0, 128, 45, 3);
    NIScreens.box(buf, 0, 48, 128, 1);
    var key = NILights.keyText(deck);
    NIScreens.text(buf, 0, 49, "8x16", key);
    var left = Math.max(0, Math.round(engine.getValue(deck, "duration")
        * (1 - engine.getValue(deck, "playposition"))));
    var time = "-" + Math.floor(left / 60) + ":" + ("0" + (left % 60)).slice(-2);
    var end = 128 - NIScreens.width("8x16", time);
    NIScreens.text(buf, end, 49, "8x16", time);
    var next = NILights.next(deck);
    if (next && next.beats <= 64) {
        var room = end - NIScreens.width("8x16", key);
        var count = next.name + " " + Math.ceil(next.beats / 4);
        if (NIScreens.width("8x16", count) > room) {
            count = next.name + Math.ceil(next.beats / 4);
        }
        NIScreens.centre(buf, end - Math.floor(room / 2), 49, "8x16", count);
    }
    return buf;
};

// The filter knob's amount, signed, "0%" in the middle.
TraktorZ1MK2.filterText = function(side) {
    var v = 2 * engine.getParameter("[QuickEffectRack1_" + this.deck(side) + "]", "super1") - 1;
    var percent = Math.round(Math.abs(v) * 100);
    return (percent === 0 ? "" : v > 0 ? "+" : "-") + percent + "%";
};

// At rest: the Mixer FX in use, and the Beat FX under it.
TraktorZ1MK2.middleScreen = function() {
    if (this.middle && this.ticks < this.middle.until) {
        return NIScreens.titled(this.middle.title, this.middle.value);
    }
    var buf = NIScreens.buffer();
    var name = this.mixerName(0);
    if (this.mixerName(1) === name) {
        NIScreens.centre(buf, 64, 4, name.length <= 6 ? "16x32" : "12x24", name);
    } else {
        // The channels differ: left one on top.
        var letters = this.cd ? "CD" : "AB";
        NIScreens.centre(buf, 64, 3, "8x16", letters[0] + " " + name);
        NIScreens.centre(buf, 64, 23, "8x16", letters[1] + " " + this.mixerName(1));
    }
    if (this.mixerName(1) === name) {
        NIScreens.text(buf, 0, 4, "8x16", this.cd ? "C" : "A");
        NIScreens.text(buf, 120, 4, "8x16", this.cd ? "D" : "B");
    }
    var on = engine.getValue(this.BEAT_FX, "enabled");
    NIScreens.box(buf, 0, 44, 128, on ? 20 : 1);
    NIScreens.centre(buf, 64, 46, "8x16", NIScreens.effectName(this.BEAT_FX).slice(0, 16), on ? 0 : 1);
    return buf;
};

TraktorZ1MK2.showMiddle = function(title, value) {
    this.middle = {title: title, value: value, until: this.ticks + NIScreens.HOLD};
};

TraktorZ1MK2.showBeatFx = function() {
    var beats = engine.getValue(this.BEAT_FX, "beats");
    var length = beats ? " " + NILights.division(beats) : "";
    var on = engine.getValue(this.BEAT_FX, "enabled");
    this.showMiddle((on ? "BEAT FX" : "BEAT FX OFF") + length, NIScreens.effectName(this.BEAT_FX));
};

// Loads a Mixer FX preset, or the filter if it is already there. sides is the
// channels whose FX ON is held; with none, every deck.
TraktorZ1MK2.pickMixerFx = function(preset, sides) {
    var self = this;
    var looked = sides.length ? sides : [0, 1];
    if (looked.every(function(side) { return self.preset(side) === preset; })) {
        preset = 1;
    }
    var decks = sides.length ? sides.map(function(side) { return self.deck(side); })
        : ["[Channel1]", "[Channel2]", "[Channel3]", "[Channel4]"];
    decks.forEach(function(deck) {
        engine.setValue("[QuickEffectRack1_" + deck + "]", "loaded_chain_preset", preset);
    });
    var title = sides.length === 1 ? "FX DECK " + "ABCD"[sides[0] + (this.cd ? 2 : 0)] : "MIXER FX";
    this.showMiddle(title, this.MIXER_FX[preset - 1]);
    this.lightAll();
};

// FX button n (0-3) going down: 3 and 4 act at once, 1 and 2 on release or,
// held, after LONG ticks.
TraktorZ1MK2.fxDown = function(n) {
    var sides = [];
    for (var side = 0; side < 2; side++) {
        if (this.onHeld[side]) {
            var held = this.onHeld[side];
            if (!held.used) {
                // Used to pick an effect: put ON back as it was.
                engine.setValue(held.effect.group, "enabled", held.effect.was ? 1 : 0);
                held.used = true;
            }
            sides.push(side);
        }
    }
    if (n < this.HELD_PRESETS.length) {
        this.fxHeld[n] = {at: this.ticks, sides: sides};
    } else {
        this.pickMixerFx(n + 2, sides);
    }
};

TraktorZ1MK2.fxUp = function(n) {
    var held = this.fxHeld[n];
    if (held) {
        this.fxHeld[n] = null;
        this.pickMixerFx(n + 2, held.sides);
    }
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
    for (var n = 0; n < this.HELD_PRESETS.length; n++) {
        var held = this.fxHeld[n];
        if (held && this.ticks - held.at >= this.LONG) {
            this.fxHeld[n] = null;
            this.pickMixerFx(this.HELD_PRESETS[n], held.sides);
        }
    }
    // Holding it when the Beat FX was already on switches every effect off.
    if (this.filterHeld !== null && this.beatFx.was && this.ticks - this.filterHeld === 6) {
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
    var send = TraktorZ1MK2.send;

    TraktorZ1MK2.send = function() {
        if (!this.dark) {
            this.overlay();
        }
        var now = this.leds.join();
        if (now !== this.sentLights) {
            this.sentLights = now;
            send.apply(this, arguments);
        }
    };

    TraktorZ1MK2.init = function() {
        this.ticks = 0;
        this.sent = {};
        this.sentLights = null;
        this.dark = false;
        this.touched = [null, null];
        this.middle = null;
        this.filterHeld = null;
        // FX ON and FX 1-2 while they are down.
        this.onHeld = [null, null];
        this.fxHeld = [null, null];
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
        this.connections = this.connections.concat(NILights.follow());
        this.connections.push(engine.makeConnection(this.BEAT_FX, "enabled", function() { self.lightAll(); }));
        this.timer = engine.beginTimer(100, function() { TraktorZ1MK2.tick(); });
        this.lightTimer = engine.beginTimer(20, function() { TraktorZ1MK2.send(); });
    };

    TraktorZ1MK2.shutdown = function() {
        engine.stopTimer(this.timer);
        engine.stopTimer(this.lightTimer);
        this.dark = true;
        for (var i = 0; i < 3; i++) {
            NIScreens.show(this.sent, i, NIScreens.blank());
        }
        shutdown.apply(this, arguments);
    };

    // Each Mixer FX has its colour; FX ON shows the one in use on its channel.
    TraktorZ1MK2.lightAll = function() {
        lightAll.apply(this, arguments);
        for (var side = 0; side < 2; side++) {
            var group = "[QuickEffectRack1_" + this.deck(side) + "]";
            var preset = Math.round(engine.getValue(group, "loaded_chain_preset"));
            var colour = this.FX_COLOURS[preset - 1] || this.WHITE;
            this.leds[25 + side] = colour + (engine.getValue(group, "enabled") ? 2 : 0);
        }
        // FX 1-4 are bright when either channel uses them; 1 and 2 take the
        // colour of Pitch or Jet while that is on.
        var chosen = [this.preset(0), this.preset(1)];
        for (var n = 0; n < 4; n++) {
            var preset2 = n + 2;
            if (chosen.indexOf(preset2) < 0 && chosen.indexOf(this.HELD_PRESETS[n]) >= 0) {
                preset2 = this.HELD_PRESETS[n];
            }
            this.leds[27 + n] = this.FX_COLOURS[preset2 - 1] + (chosen.indexOf(preset2) >= 0 ? 2 : 0);
        }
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
        // FX ON, FILTER and FX 1-4 are handled here, not by openDJ's script.
        copy[1] &= ~0xE0;
        copy[2] &= ~0x0F;
        incoming.call(this, copy);

        if (down(b2, was[1], 0x08)) {
            this.filterHeld = this.ticks;
            this.beatFx = NILights.pressEffect(this.BEAT_FX);
            this.showBeatFx();
        } else if (!(b2 & 0x08) && this.filterHeld !== null) {
            this.filterHeld = null;
            NILights.releaseEffect(this.beatFx);
            this.showBeatFx();
        }
        // FX ON before FX 1-4, so both in one report count as held together.
        for (var on = 0; on < 2; on++) {
            var mask = on ? 0x40 : 0x20;
            if (down(b1, was[0], mask)) {
                this.onHeld[on] = {used: false,
                    effect: NILights.pressEffect("[QuickEffectRack1_" + this.deck(on) + "]")};
            } else if (!(b1 & mask) && this.onHeld[on]) {
                if (!this.onHeld[on].used) {
                    NILights.releaseEffect(this.onHeld[on].effect);
                }
                this.onHeld[on] = null;
            }
        }
        var fx = [[b1, was[0], 0x80], [b2, was[1], 0x01], [b2, was[1], 0x02], [b2, was[1], 0x04]];
        for (var n = 0; n < 4; n++) {
            if (down(fx[n][0], fx[n][1], fx[n][2])) {
                this.fxDown(n);
            } else if (!(fx[n][0] & fx[n][2]) && (fx[n][1] & fx[n][2])) {
                this.fxUp(n);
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
