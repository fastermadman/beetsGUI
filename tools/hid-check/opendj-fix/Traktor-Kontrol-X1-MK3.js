// Traktor Kontrol X1 MK3, played as Traktor plays it: two effect units (or
// the mixer) on top, browse and loop encoders, four hot cues and transport
// per deck. openDJ's own mapping, written from the X1 MK3's published HID
// report layout (input report 0x01, LED report 0x80) and Native
// Instruments' manual. The five displays are drawn by x1-screens.js and
// screens.js (report layout from the MIT-licensed Encdr project), which run.sh
// appends.
//
// Input report 0x01 (byte 0 is the ID), measured on an X1 MK3 (17cc:2200):
//   byte 1  SHIFT 01, PLAY L 02, SYNC L 04, PLAY R 08, SYNC R 10, CUE L 20,
//           REV L 40, CUE R 80
//   byte 2  REV R 01, nudge L 02 04, nudge R 08 10, hotcue L3 20, L4 40, R3 80
//   byte 3  hotcue R4 01, L1 02, L2 04, R1 08, R2 10, FX L4 20, R4 40, L3 80
//   byte 4  FX R3 01, L2 02, R2 04, L1 08, R1 10, assign L 20 40, MODE 80
//   byte 5  assign R 01 02, loop push L 04 / R 08, browse push L 10 / R 20
//   byte 7  loop encoders: left (low nibble), right (high nibble)
//   byte 8  browse encoders: left (low nibble), right (high nibble)
//   bytes 9-24  knobs, 12 bits little-endian, bottom row first:
//           L4 R4 L3 R3 L2 R2 L1 R1
// LED report 0x80, 49 bytes after the ID, one byte per light, measured on the
// same controller (positions count from 1):
//   1 SHIFT, 2-3 loop push L R, 4-11 PLAY/SYNC/CUE/REV, 12-15 nudge,
//   16-23 hot cues (colour code), 24-31 FX buttons, 32-33 assign L, 34 MODE,
//   35-36 assign R, 37-42 right underglow, 44-49 left (colour code)
//
// MODE switches between decks A+B with effect units 1+2 and decks C+D with
// units 3+4.

var TraktorX1MK3 = {};

// Modes of the top section, stepped by MODE.
TraktorX1MK3.MODE_FX12 = 0;
TraktorX1MK3.MODE_FX34 = 1;
TraktorX1MK3.MODE_MIXER = 2;

// A light's byte is a palette colour: (colour << 2) + brightness 0-3.
// Idle buttons are dim and active ones bright, as in Traktor: deck buttons
// white, the effect section orange. White's dimmest code is 0x7D.
TraktorX1MK3.ON = 0x7F;
TraktorX1MK3.DIM = 0x7D;
TraktorX1MK3.FX_ON = 0x0E;
TraktorX1MK3.FX_DIM = 0x0C;

TraktorX1MK3.init = function() {
    this.mode = this.MODE_FX12;
    this.shift = false;
    this.cd = false;
    this.syncHeld = [false, false];
    this.loopPushed = [false, false];
    this.last = null;
    this.leds = new Uint8Array(49);
    this.connections = [];
    // Knobs pick up where the software is, as the X1 MK3 does in Traktor.
    for (var u = 1; u <= 4; u++) {
        engine.softTakeover("[EffectRack1_EffectUnit" + u + "]", "mix", true);
        for (var e = 1; e <= 3; e++) {
            engine.softTakeover("[EffectRack1_EffectUnit" + u + "_Effect" + e + "]", "meta", true);
        }
    }
    for (var d = 1; d <= 4; d++) {
        var eq = "[EqualizerRack1_[Channel" + d + "]_Effect1]";
        for (var p = 1; p <= 3; p++) {
            engine.softTakeover(eq, "parameter" + p, true);
        }
        engine.softTakeover("[Channel" + d + "]", "volume", true);
    }
    // Start from where the controls are now, so the first press counts.
    var now = new Uint8Array(controller.getInputReport(0x01));
    if (now.length >= 24) {
        this.last = [0x01].concat(Array.from(now)).slice(0, 25);
    }
    this.sent = {};
    this.ticks = 0;
    this.waves = [null, null];
    this.held = [null, null];
    this.division = [null, null];
    this.sentLights = null;
    this.connectLights();
    this.lightAll();
    this.touched = [null, null];
    this.view = [null, null];
    this.knobs = [[], []];
    // Where the effect knobs stand, for the pickup arrows.
    if (this.last) {
        for (var side = 0; side < 2; side++) {
            for (var k = 0; k < 4; k++) {
                var word = 9 + 2 * (2 * (3 - k) + side);
                this.knobs[side][k] = ((this.last[word] | (this.last[word + 1] << 8)) & 0x0FFF) / 4095;
            }
        }
    }
    this.timer = engine.beginTimer(100, function() { TraktorX1MK3.tick(); });
    // Faster than the screens, so the beat lands on the beat.
    this.lightTimer = engine.beginTimer(40, function() { TraktorX1MK3.lightAll(); });
};

TraktorX1MK3.shutdown = function() {
    engine.stopTimer(this.timer);
    engine.stopTimer(this.lightTimer);
    for (var i = 0; i < 5; i++) {
        NIScreens.show(this.sent, i, NIScreens.blank());
    }
    this.leds = new Uint8Array(49);
    this.sentLights = null;
    this.send();
};

TraktorX1MK3.deck = function(side) {
    return "[Channel" + (side + 1 + (this.cd ? 2 : 0)) + "]";
};

TraktorX1MK3.unit = function(side) {
    var n = side + 1 + (this.mode === this.MODE_FX34 ? 2 : 0);
    return "[EffectRack1_EffectUnit" + n + "]";
};

TraktorX1MK3.incomingData = function(data) {
    if (data[0] !== 0x01 || data.length < 25) {
        return;
    }
    var last = this.last;
    this.last = Array.prototype.slice.call(data, 0, 25);
    if (last === null) {
        return;
    }
    var bit = function(bytes, b, mask) {
        return (bytes[b] & mask) !== 0;
    };
    var changed = function(b, mask) {
        return bit(data, b, mask) !== bit(last, b, mask);
    };
    var self = this;
    var button = function(b, mask, fn) {
        if (changed(b, mask)) {
            fn.call(self, bit(data, b, mask));
        }
    };

    var at = function(map, fn) {
        button(map[0], map[1], fn);
    };

    at([1, 0x01], function(down) {
        this.shift = down;
        this.lightAll();
    });
    at([4, 0x80], function(down) {
        // SHIFT + MODE is the controller's own MIDI mode combination.
        if (down && !this.shift) {
            // Decks A+B, then C+D, then the mixer for A+B.
            this.mode = (this.mode + 1) % 3;
            this.cd = this.mode === this.MODE_FX34;
            this.touched = [null, null];
            this.division = [null, null];
            this.held = [null, null];
            this.lightAll();
        }
    });
    this.BUTTONS.forEach(function(map, side) {
        at(map.browsePush, function(down) { this.browsePush(side, down); });
        at(map.loopPush, function(down) { this.loopPush(side, down); });
        map.fx.forEach(function(m, n) { at(m, function(down) { this.fxButton(side, n, down); }); });
        map.hotcue.forEach(function(m, n) { at(m, function(down) { this.hotcue(side, n, down); }); });
        at(map.play, function(down) { this.play(side, down); });
        at(map.cue, function(down) { this.cue(side, down); });
        at(map.rev, function(down) { this.rev(side, down); });
        at(map.sync, function(down) { this.sync(side, down); });
        map.assign.forEach(function(m, to) { at(m, function(down) { this.assign(side, to, down); }); });
        at(map.nudge[0], function(down) { this.nudge(side, -1, down); });
        at(map.nudge[1], function(down) { this.nudge(side, 1, down); });
    });

    for (var side = 0; side < 2; side++) {
        var shift = 4 * side;
        var loop = this.step((last[7] >> shift) & 0x0F, (data[7] >> shift) & 0x0F);
        if (loop !== 0) {
            this.loopTurn(side, loop);
        }
        var browse = this.step((last[8] >> shift) & 0x0F, (data[8] >> shift) & 0x0F);
        if (browse !== 0) {
            this.browseTurn(side, browse);
        }
        for (var k = 0; k < 4; k++) {
            var word = 9 + 2 * (2 * (3 - k) + side);
            var value = (data[word] | (data[word + 1] << 8)) & 0x0FFF;
            var before = (last[word] | (last[word + 1] << 8)) & 0x0FFF;
            if (value !== before) {
                this.knob(side, k, value / 4095);
            }
        }
    }
};

// Byte and bit of each button, left then right.
TraktorX1MK3.BUTTONS = [{
    fx: [[4, 0x08], [4, 0x02], [3, 0x80], [3, 0x20]],
    hotcue: [[3, 0x02], [3, 0x04], [2, 0x20], [2, 0x40]],
    play: [1, 0x02], cue: [1, 0x20], rev: [1, 0x40], sync: [1, 0x04],
    assign: [[4, 0x20], [4, 0x40]], nudge: [[2, 0x02], [2, 0x04]],
    browsePush: [5, 0x10], loopPush: [5, 0x04],
}, {
    fx: [[4, 0x10], [4, 0x04], [4, 0x01], [3, 0x40]],
    hotcue: [[3, 0x08], [3, 0x10], [2, 0x80], [3, 0x01]],
    play: [1, 0x08], cue: [1, 0x80], rev: [2, 0x01], sync: [1, 0x10],
    assign: [[5, 0x01], [5, 0x02]], nudge: [[2, 0x08], [2, 0x10]],
    browsePush: [5, 0x20], loopPush: [5, 0x08],
}];

// One step of a 4-bit encoder that wraps from 15 to 0.
TraktorX1MK3.step = function(before, now) {
    if (before === now) {
        return 0;
    }
    var d = (now - before + 16) % 16;
    return d < 8 ? d : d - 16;
};

// --- Top section: effect units, or the mixer -------------------------------

TraktorX1MK3.knob = function(side, k, value) {
    if (this.mode === this.MODE_MIXER) {
        var deck = this.deck(side);
        if (k === 3) {
            engine.setParameter(deck, "volume", value);
        } else {
            engine.setParameter("[EqualizerRack1_" + deck + "_Effect1]", "parameter" + (3 - k), value);
        }
        return;
    }
    var unit = this.unit(side);
    this.knobs[side][k] = value;
    var held = this.held[side];
    if (held && held.n === k) {
        // Past the knob's jitter.
        held.from = held.from === undefined ? value : held.from;
        if (held.turned || Math.abs(value - held.from) > 0.02) {
            held.turned = true;
            var size = this.DIVISIONS[Math.min(5, Math.floor(value * 6))];
            var sign = engine.getValue(held.group, "beats") < 0 ? -1 : 1;
            engine.setValue(held.group, "beats", sign * size);
            this.division[side] = {group: held.group, until: this.ticks + NIScreens.HOLD};
            this.touched[side] = null;
        }
        return;
    }
    this.division[side] = null;
    // Show this knob large on its screen for a moment.
    this.touched[side] = {k: k, until: this.ticks + NIScreens.HOLD};
    if (k === 0) {
        engine.setParameter(unit, "mix", value);
    } else {
        engine.setParameter(unit.slice(0, -1) + "_Effect" + k + "]", "meta", value);
    }
};

TraktorX1MK3.effect = function(side, n) {
    return this.unit(side).slice(0, -1) + "_Effect" + n + "]";
};

// The divisions a knob picks from; openDJ limits what an effect can't do.
TraktorX1MK3.DIVISIONS = [0.125, 0.25, 0.5, 1, 2, 4];

// Holding an effect's button and turning its knob sets its division, so such
// a button switches the effect when it is let go. Others switch at once.
TraktorX1MK3.fxButton = function(side, n, down) {
    var held = this.held[side];
    if (!down && held && held.n === n) {
        this.held[side] = null;
        if (held.turned) {
            // The knob has moved on: don't let the effect jump to it.
            engine.softTakeoverIgnoreNextValue(held.group, "meta");
        } else {
            script.toggleControl(held.group, "enabled");
        }
        return;
    }
    if (!down) {
        return;
    }
    if (this.mode === this.MODE_MIXER) {
        var deck = this.deck(side);
        if (n === 3) {
            script.toggleControl(deck, "pfl");
        } else {
            script.toggleControl("[EqualizerRack1_" + deck + "_Effect1]", "button_parameter" + (3 - n));
        }
        return;
    }
    var unit = this.unit(side);
    if (n === 0) {
        script.toggleControl(unit, "enabled");
    } else if (this.shift) {
        script.triggerControl(unit.slice(0, -1) + "_Effect" + n + "]", "next_effect");
    } else if (engine.getValue(this.effect(side, n), "beats")) {
        this.held[side] = {n: n, group: this.effect(side, n), from: this.knobs[side][n], turned: false};
    } else {
        script.toggleControl(this.effect(side, n), "enabled");
    }
};

// The arrows over each effect unit send it to the left or right deck.
TraktorX1MK3.assign = function(side, to, down) {
    if (!down || this.mode === this.MODE_MIXER) {
        return;
    }
    var n = side + 1 + (this.shift || this.mode === this.MODE_FX34 ? 2 : 0);
    script.toggleControl("[EffectRack1_EffectUnit" + n + "]", "group_" + this.deck(to) + "_enable");
};

// --- Browse and loop -------------------------------------------------------

TraktorX1MK3.browseTurn = function(side, steps) {
    // SHIFT: the deck's key, a semitone at a time.
    if (this.shift) {
        script.triggerControl(this.deck(side), steps > 0 ? "pitch_up" : "pitch_down");
        this.view[side] = {kind: "key", until: this.ticks + NIScreens.HOLD};
        return;
    }
    engine.setValue("[Library]", "focused_widget", 3);
    engine.setValue("[Library]", "MoveVertical", steps);
};

TraktorX1MK3.browsePush = function(side, down) {
    if (!down) {
        return;
    }
    if (this.shift) {
        script.triggerControl(this.deck(side), "reset_key");
        this.view[side] = {kind: "key", until: this.ticks + NIScreens.HOLD};
    } else {
        script.triggerControl(this.deck(side), "LoadSelectedTrack");
    }
};

TraktorX1MK3.loopTurn = function(side, steps) {
    var deck = this.deck(side);
    if (!this.syncHeld[side] && !this.shift) {
        this.view[side] = {kind: "loop", until: this.ticks + NIScreens.HOLD};
    }
    if (this.syncHeld[side]) {
        // Hold SYNC and turn: tempo, in bigger steps with the encoder pushed.
        var key = steps > 0 ? "rate_perm_up" : "rate_perm_down";
        script.triggerControl(deck, this.loopPushed[side] ? key : key + "_small");
        return;
    }
    if (this.shift) {
        // Jump by the loop's length; an active loop moves along.
        if (engine.getValue(deck, "loop_enabled")) {
            engine.setValue(deck, "loop_move_loops", steps > 0 ? 1 : -1);
        } else {
            engine.setValue(deck, "beatjump", (steps > 0 ? 1 : -1) * engine.getValue(deck, "beatloop_size"));
        }
        return;
    }
    script.triggerControl(deck, steps > 0 ? "loop_double" : "loop_halve");
};

TraktorX1MK3.loopPush = function(side, down) {
    this.loopPushed[side] = down;
    if (!down || this.syncHeld[side]) {
        return;
    }
    var deck = this.deck(side);
    this.view[side] = {kind: "loop", until: this.ticks + NIScreens.HOLD};
    if (engine.getValue(deck, "loop_enabled")) {
        script.triggerControl(deck, "reloop_toggle");
    } else {
        script.triggerControl(deck, "beatloop_activate");
    }
};

// --- Hot cues and transport --------------------------------------------------

TraktorX1MK3.hotcue = function(side, n, down) {
    var key = "hotcue_" + (n + 1) + (this.shift ? "_clear" : "_activate");
    engine.setValue(this.deck(side), key, down ? 1 : 0);
};

TraktorX1MK3.play = function(side, down) {
    if (down) {
        script.toggleControl(this.deck(side), "play");
    }
};

TraktorX1MK3.cue = function(side, down) {
    engine.setValue(this.deck(side), this.shift ? "start" : "cue_default", down ? 1 : 0);
};

// REV plays backwards while held, in flux; SHIFT + REV turns flux on or off.
TraktorX1MK3.rev = function(side, down) {
    var deck = this.deck(side);
    if (this.shift) {
        if (down) {
            script.toggleControl(deck, "slip_enabled");
        }
        return;
    }
    engine.setValue(deck, "reverseroll", down ? 1 : 0);
};

TraktorX1MK3.sync = function(side, down) {
    this.syncHeld[side] = down;
    if (!down) {
        return;
    }
    var deck = this.deck(side);
    if (this.shift) {
        var leader = engine.getValue(deck, "sync_leader") > 0;
        engine.setValue(deck, "sync_leader", leader ? 0 : 1);
    } else {
        script.toggleControl(deck, "sync_enabled");
    }
};

TraktorX1MK3.nudge = function(side, dir, down) {
    var deck = this.deck(side);
    if (this.shift) {
        if (down) {
            script.triggerControl(deck, dir > 0 ? "beatjump_forward" : "beatjump_backward");
        }
        return;
    }
    engine.setValue(deck, dir > 0 ? "rate_temp_up" : "rate_temp_down", down ? 1 : 0);
};

// --- Lights ------------------------------------------------------------------

TraktorX1MK3.setLed = function(offset, value) {
    this.leds[offset - 1] = value;
};

TraktorX1MK3.send = function() {
    var now = this.leds.join();
    if (now === this.sentLights) {
        return;
    }
    this.sentLights = now;
    controller.sendOutputReport(0x80, this.leds.buffer);
};

TraktorX1MK3.connectLights = function() {
    var self = this;
    var relight = function() { self.lightAll(); };
    var keys = ["play_indicator", "cue_indicator", "reverseroll", "slip_enabled", "sync_enabled",
        "sync_leader", "loop_enabled", "pfl", "track_loaded"];
    for (var d = 1; d <= 4; d++) {
        var deck = "[Channel" + d + "]";
        keys.forEach(function(key) {
            self.connections.push(engine.makeConnection(deck, key, relight));
        });
        for (var h = 1; h <= 4; h++) {
            this.connections.push(engine.makeConnection(deck, "hotcue_" + h + "_status", relight));
        }
        for (var p = 1; p <= 3; p++) {
            this.connections.push(engine.makeConnection("[EqualizerRack1_" + deck + "_Effect1]",
                "button_parameter" + p, relight));
        }
    }
    for (var u = 1; u <= 4; u++) {
        var unit = "[EffectRack1_EffectUnit" + u + "]";
        this.connections.push(engine.makeConnection(unit, "enabled", relight));
        for (var g = 1; g <= 4; g++) {
            this.connections.push(engine.makeConnection(unit, "group_[Channel" + g + "]_enable", relight));
        }
        for (var e = 1; e <= 3; e++) {
            this.connections.push(engine.makeConnection(unit.slice(0, -1) + "_Effect" + e + "]", "enabled", relight));
        }
    }
};

// Where each light is, left then right.
TraktorX1MK3.LIGHTS = [{
    loopPush: 2, play: 4, sync: 5, cue: 8, rev: 9, nudge: [12, 13],
    hotcue: [20, 21, 16, 17], fx: [30, 28, 26, 24], assign: [32, 33],
    glow: [44, 45, 46, 47, 48, 49],
}, {
    loopPush: 3, play: 6, sync: 7, cue: 10, rev: 11, nudge: [14, 15],
    hotcue: [22, 23, 18, 19], fx: [31, 29, 27, 25], assign: [35, 36],
    glow: [37, 38, 39, 40, 41, 42],
}];

TraktorX1MK3.GREEN = 0x1C;
TraktorX1MK3.BLUE = 0x2C;
TraktorX1MK3.ACCENT = 0x30;
// The six lamps under each side, front to back. Not checked on the device.
TraktorX1MK3.LAMPS = [0, 1, 2, 3, 4, 5];

// Under one side. Most urgent first: the track ending (white), a countdown to
// the next part (all lamps, faster as it nears), else the beat of the bar on
// the middle four lamps, brightest on the 1, which the end lamps frame.
TraktorX1MK3.glow = function(deck) {
    var out = [0, 0, 0, 0, 0, 0];
    var fill = function(v) { return out.map(function() { return v; }); };
    if (!engine.getValue(deck, "track_loaded")) {
        return out;
    }
    if (NILights.ending(deck)) {
        return this.ticks % 10 < 5 ? fill(NILights.WHITE + 2) : out;
    }
    var colour = NILights.keyColour(deck);
    var on = NILights.onBeat(deck);
    var next = NILights.next(deck);
    if (next && next.beats <= 32) {
        if (next.beats <= 4) {
            return fill(colour + 3);
        }
        var bar = NILights.mod(Math.floor(NILights.beat(deck)), 4);
        return fill(on && (next.beats <= 16 || bar === 0) ? colour + 3 : colour);
    }
    if (!engine.getValue(deck, "play")) {
        return fill(colour);
    }
    var step = NILights.mod(Math.floor(NILights.beat(deck)), 4);
    out[step + 1] = colour + (step === 0 ? 3 : 1);
    // The ends frame the 1.
    if (step === 0) {
        out[0] = out[5] = colour;
    }
    return out;
};

// Whether a deck should blink SYNC: both shown decks play, and it is the one
// out of tempo or off the beat (the follower: not the leader, else the quieter).
TraktorX1MK3.outOfSync = function(side) {
    var a = this.deck(0), b = this.deck(1);
    if (!engine.getValue(a, "play") || !engine.getValue(b, "play")) {
        return false;
    }
    var ratio = engine.getValue(a, "bpm") / engine.getValue(b, "bpm");
    var tempo = [0.5, 1, 2].some(function(r) { return Math.abs(ratio - r) < 0.001 * r; });
    var drift = NILights.mod(NILights.beat(a) - NILights.beat(b), 1);
    if (tempo && Math.min(drift, 1 - drift) < 0.12) {
        return false;
    }
    var follower;
    if (engine.getValue(a, "sync_leader") > 0) {
        follower = 1;
    } else if (engine.getValue(b, "sync_leader") > 0) {
        follower = 0;
    } else {
        follower = engine.getValue(a, "volume") < engine.getValue(b, "volume") ? 0 : 1;
    }
    return side === follower;
};

TraktorX1MK3.lightAll = function() {
    var self = this;
    var on = function(v) { return v ? self.ON : self.DIM; };
    var fxOn = function(v) { return v ? self.FX_ON : self.FX_DIM; };
    this.setLed(1, on(this.shift));
    // MODE: dim for A+B, bright for C+D, green for the mixer.
    this.setLed(34, this.mode === this.MODE_MIXER ? this.GREEN + 2 : on(this.cd));
    this.LIGHTS.forEach(function(at, side) {
        var deck = self.deck(side);
        var color = NILights.deckColour(deck);
        for (var n = 0; n < 4; n++) {
            var lit;
            if (self.mode === self.MODE_MIXER) {
                lit = n === 3 ? engine.getValue(deck, "pfl")
                    : engine.getValue("[EqualizerRack1_" + deck + "_Effect1]", "button_parameter" + (3 - n));
            } else {
                var unit = self.unit(side);
                lit = n === 0 ? engine.getValue(unit, "enabled")
                    : engine.getValue(unit.slice(0, -1) + "_Effect" + n + "]", "enabled");
            }
            // An effect with a division blinks at it, dim while off.
            var pulse = n > 0 && self.mode !== self.MODE_MIXER
                ? NILights.pulse(self.effect(side, n)) : null;
            self.setLed(at.fx[n], pulse === null ? fxOn(lit)
                : self.FX_DIM + (lit ? (pulse ? 3 : 1) : (pulse ? 1 : 0)));
            var set = engine.getValue(deck, "hotcue_" + (n + 1) + "_status") > 0;
            self.setLed(at.hotcue[n], set ? color + 2 : 0);
        }
        var unitNo = side + 1 + (self.shift || self.mode === self.MODE_FX34 ? 2 : 0);
        at.assign.forEach(function(led, to) {
            self.setLed(led, fxOn(engine.getValue("[EffectRack1_EffectUnit" + unitNo + "]",
                "group_" + self.deck(to) + "_enable")));
        });
        at.nudge.forEach(function(led) { self.setLed(led, self.DIM); });
        // Loop: blinking green while on, else barely white.
        self.setLed(at.loopPush, !engine.getValue(deck, "loop_enabled") ? self.DIM
            : self.ticks % 10 < 5 ? self.GREEN + 2 : 0);
        self.setLed(at.play, self.GREEN + (!engine.getValue(deck, "play_indicator") ? 0
            : NILights.onBeat(deck) ? 3 : 2));
        self.setLed(at.cue, self.BLUE + (engine.getValue(deck, "cue_indicator") ? 2 : 0));
        self.setLed(at.rev, on(engine.getValue(deck, self.shift ? "slip_enabled" : "reverseroll")));
        // openDJ's default accent; a script can't read the one chosen.
        self.setLed(at.sync, self.outOfSync(side) ? (self.ticks % 4 < 2 ? self.ACCENT + 3 : 0)
            : self.ACCENT + (engine.getValue(deck, "sync_enabled") ? 2 : 0));
        var glow = self.glow(deck);
        at.glow.forEach(function(led, n) { self.setLed(led, glow[self.LAMPS[n]]); });
    });
    this.send();
};
