// Traktor Kontrol X1 MK3, played as Traktor plays it: two effect units (or
// the mixer) on top, browse and loop encoders, four hot cues and transport
// per deck. openDJ's own mapping, written from the X1 MK3's published HID
// report layout (input report 0x01, LED report 0x80) and Native
// Instruments' manual. The five displays show deck and effect state (report
// layout from the MIT-licensed Encdr project; effect names are not available
// to a script, so effects show as numbers).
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
TraktorX1MK3.RED = 0x06;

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
    this.connectLights();
    this.lightAll();
    this.sent = {};
    this.ticks = 0;
    this.timer = engine.beginTimer(100, function() { TraktorX1MK3.tick(); });
};

TraktorX1MK3.shutdown = function() {
    engine.stopTimer(this.timer);
    for (var i = 0; i < 5; i++) {
        this.show(i, new Uint8Array(1024));
    }
    this.leds = new Uint8Array(49);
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
            this.cd = !this.cd;
            this.mode = this.cd ? this.MODE_FX34 : this.MODE_FX12;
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
    if (k === 0) {
        engine.setParameter(unit, "mix", value);
    } else {
        engine.setParameter(unit.slice(0, -1) + "_Effect" + k + "]", "meta", value);
    }
};

TraktorX1MK3.fxButton = function(side, n, down) {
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
    } else {
        script.toggleControl(unit.slice(0, -1) + "_Effect" + n + "]", "enabled");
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
    engine.setValue("[Library]", "focused_widget", this.shift ? 2 : 3);
    engine.setValue("[Library]", "MoveVertical", steps);
};

TraktorX1MK3.browsePush = function(side, down) {
    if (!down) {
        return;
    }
    if (this.shift) {
        script.triggerControl("[Library]", "GoToItem");
    } else {
        script.triggerControl(this.deck(side), "LoadSelectedTrack");
    }
};

TraktorX1MK3.loopTurn = function(side, steps) {
    var deck = this.deck(side);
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

// Colour codes as on the Z1 MK2: the code is dim, +2 is bright. Hot cues are
// blue on decks A and B and orange on C and D, as in Traktor.
TraktorX1MK3.DECK_COLORS = [0x2C, 0x0C];
TraktorX1MK3.GREEN = 0x1C;

TraktorX1MK3.lightAll = function() {
    var self = this;
    var on = function(v) { return v ? self.ON : self.DIM; };
    var fxOn = function(v) { return v ? self.FX_ON : self.FX_DIM; };
    this.setLed(1, on(this.shift));
    this.setLed(34, on(this.cd));
    this.LIGHTS.forEach(function(at, side) {
        var deck = self.deck(side);
        var color = self.DECK_COLORS[self.cd ? 1 : 0];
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
            self.setLed(at.fx[n], fxOn(lit));
            var set = engine.getValue(deck, "hotcue_" + (n + 1) + "_status") > 0;
            self.setLed(at.hotcue[n], set ? color + 2 : color);
        }
        var unitNo = side + 1 + (self.shift || self.mode === self.MODE_FX34 ? 2 : 0);
        at.assign.forEach(function(led, to) {
            self.setLed(led, fxOn(engine.getValue("[EffectRack1_EffectUnit" + unitNo + "]",
                "group_" + self.deck(to) + "_enable")));
        });
        at.nudge.forEach(function(led) { self.setLed(led, self.DIM); });
        self.setLed(at.loopPush, on(engine.getValue(deck, "loop_enabled")));
        self.setLed(at.play, on(engine.getValue(deck, "play_indicator")));
        self.setLed(at.cue, on(engine.getValue(deck, "cue_indicator")));
        self.setLed(at.rev, on(engine.getValue(deck, self.shift ? "slip_enabled" : "reverseroll")));
        self.setLed(at.sync, on(engine.getValue(deck, "sync_enabled")));
        // Underglow as in Traktor: green while a loop is active, blinking
        // red when the playing track is near its end.
        var glow = engine.getValue(deck, "loop_enabled") ? self.GREEN + 2 : 0;
        var left = self.remaining(deck);
        if (engine.getValue(deck, "play") && left > 0 && left < 30) {
            glow = self.ticks % 10 < 5 ? self.RED : 0;
        }
        at.glow.forEach(function(led) { self.setLed(led, glow); });
    });
    this.send();
};

// --- Displays ------------------------------------------------------------------

// Five 128x64 one-bit screens: reports 0xE0-0xE2 are the top row (left
// effects, mode, right effects), 0xE3-0xE4 the bottom (left and right deck). Each takes four reports of two 8-pixel
// pages: x, page, width, pages (16 bits each), then 256 column bytes, top
// pixel in bit 0.
TraktorX1MK3.FONT = {
    "0": [62, 81, 73, 69, 62], "1": [0, 66, 127, 64, 0], "2": [66, 97, 81, 73, 70],
    "3": [33, 65, 69, 75, 49], "4": [24, 20, 18, 127, 16], "5": [39, 69, 69, 69, 57],
    "6": [60, 74, 73, 73, 48], "7": [1, 113, 9, 5, 3], "8": [54, 73, 73, 73, 54],
    "9": [6, 73, 73, 41, 30], "A": [126, 17, 17, 17, 126], "B": [127, 73, 73, 73, 54],
    "C": [62, 65, 65, 65, 34], "D": [127, 65, 65, 34, 28], "E": [127, 73, 73, 73, 65],
    "F": [127, 9, 9, 9, 1], "K": [127, 8, 20, 34, 65], "L": [127, 64, 64, 64, 64],
    "M": [127, 2, 12, 2, 127], "O": [62, 65, 65, 65, 62], "P": [127, 9, 9, 9, 6],
    "W": [63, 64, 56, 64, 63], "X": [99, 20, 8, 20, 99], "Y": [7, 8, 112, 8, 7],
    "/": [32, 16, 8, 4, 2], "-": [8, 8, 8, 8, 8], ".": [0, 96, 96, 0, 0],
    ":": [0, 54, 54, 0, 0], "+": [8, 8, 62, 8, 8], " ": [0, 0, 0, 0, 0],
};

TraktorX1MK3.pixel = function(buf, x, y) {
    if (x >= 0 && x < 128 && y >= 0 && y < 64) {
        buf[(y >> 3) * 128 + x] |= 1 << (y & 7);
    }
};

TraktorX1MK3.box = function(buf, x, y, w, h) {
    for (var i = 0; i < w; i++) {
        for (var j = 0; j < h; j++) {
            this.pixel(buf, x + i, y + j);
        }
    }
};

TraktorX1MK3.text = function(buf, x, y, size, str) {
    for (var c = 0; c < str.length; c++) {
        var glyph = this.FONT[str[c]] || this.FONT[" "];
        for (var i = 0; i < 5; i++) {
            for (var j = 0; j < 7; j++) {
                if (glyph[i] & (1 << j)) {
                    this.box(buf, x + (c * 6 + i) * size, y + j * size, size, size);
                }
            }
        }
    }
};

// Sends the parts of a screen that changed.
TraktorX1MK3.show = function(screen, buf) {
    for (var part = 0; part < 4; part++) {
        var report = new Uint8Array(264);
        report.set([0, 0, part * 2, 0, 128, 0, 2, 0]);
        report.set(buf.subarray(part * 256, part * 256 + 256), 8);
        var key = screen * 4 + part;
        var now = report.join();
        if (this.sent[key] !== now) {
            this.sent[key] = now;
            controller.sendOutputReport(0xE0 + screen, report.buffer, true);
        }
    }
};

TraktorX1MK3.remaining = function(deck) {
    return engine.getValue(deck, "duration") * (1 - engine.getValue(deck, "playposition"));
};

TraktorX1MK3.fxScreen = function(side) {
    var buf = new Uint8Array(1024);
    var unit = this.unit(side);
    var effect = unit.slice(0, -1) + "_Effect";
    var self = this;
    this.text(buf, 0, 0, 1, "FX" + unit.slice(-2, -1) + (engine.getValue(unit, "enabled") ? " ON" : " OFF"));
    // One column per knob: its name, a bar and its value.
    ["D/W", "1", "2", "3"].forEach(function(name, k) {
        var x = k * 32;
        var value = k === 0 ? engine.getParameter(unit, "mix") : engine.getParameter(effect + k + "]", "meta");
        var lit = k === 0 || engine.getValue(effect + k + "]", "enabled");
        var height = Math.round(value * 34);
        self.text(buf, x + (k === 0 ? 4 : 12), 12, 1, name);
        self.box(buf, x + 4, 56 - height, 20, lit ? height : 1);
        self.box(buf, x + 4, 56, 20, 1);
        var percent = String(Math.round(value * 100));
        self.text(buf, x + 14 - percent.length * 3, 57, 1, percent);
    });
    return buf;
};

TraktorX1MK3.deckScreen = function(side) {
    var buf = new Uint8Array(1024);
    var deck = this.deck(side);
    this.text(buf, 0, 0, 2, "ABCD"[side + (this.cd ? 2 : 0)]);
    if (!engine.getValue(deck, "track_loaded")) {
        this.text(buf, 40, 28, 1, "EMPTY");
        return buf;
    }
    var left = Math.max(0, Math.round(this.remaining(deck)));
    var time = "-" + Math.floor(left / 60) + ":" + ("0" + (left % 60)).slice(-2);
    this.text(buf, 128 - time.length * 12, 0, 2, time);
    var size = engine.getValue(deck, "beatloop_size");
    var loop = size < 1 ? "1/" + Math.round(1 / size) : String(size);
    this.text(buf, 64 - loop.length * 12 + 2, 21, 4, loop);
    if (engine.getValue(deck, "loop_enabled")) {
        this.box(buf, 0, 52, 128, 1);
        this.text(buf, 2, 56, 1, "LOOP");
    }
    var bpm = engine.getValue(deck, "bpm").toFixed(1);
    this.text(buf, 128 - bpm.length * 6, 56, 1, bpm);
    return buf;
};

TraktorX1MK3.modeScreen = function() {
    var buf = new Uint8Array(1024);
    this.text(buf, 31, 8, 3, this.cd ? "C D" : "A B");
    this.text(buf, 40, 46, 1, this.cd ? "FX 3+4" : "FX 1+2");
    return buf;
};

// Ten times a second: redraw what changed, and blink the underglow.
TraktorX1MK3.tick = function() {
    this.ticks++;
    this.show(0, this.fxScreen(0));
    this.show(1, this.modeScreen());
    this.show(2, this.fxScreen(1));
    this.show(3, this.deckScreen(0));
    this.show(4, this.deckScreen(1));
    if (this.ticks % 5 === 0) {
        this.lightAll();
    }
};
