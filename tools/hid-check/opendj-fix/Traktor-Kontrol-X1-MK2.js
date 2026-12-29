// Traktor Kontrol X1 MK2 (17cc:1220) for openDJ, played as the X1 MK3 mapping
// plays. Every address below was measured on a real unit on 2026-12-29 with
// old_probe.py and old_press.py.
//
// Input report 0x01 (byte 0 is the ID):
//   bytes 1-16  FX knobs, 12 bits little-endian: left 1-4, then right 1-4
//   byte 17     browse encoder (high nibble), left loop encoder (low)
//   byte 18     right loop encoder (low nibble)
//   bytes 19-23 buttons, see B
//   bytes 27-28 touch strip position, 0-1023, 0 when not touched
// Output report 0x80 (51 bytes), one byte per light, 0-127; hot cues are
//   red, green, blue. Positions below count from 1.
// Output report 0x81 (90 bytes): two 3-digit displays (bytes 1-24, 25-48,
//   eight segments a digit: dp g c b a f e d), then the 21 lights of the
//   touch strip (bytes 49-90, orange and blue in turn).

var TraktorX1MK2 = {};

TraktorX1MK2.ON = 0x7F;
TraktorX1MK2.DIM = 0x0A;

// [byte, mask], left then right.
TraktorX1MK2.B = [{
    fx: [[19, 0x80], [19, 0x40], [19, 0x20], [19, 0x10]],
    assign: [[20, 0x80], [20, 0x40]], load: [20, 0x08], loopPush: [23, 0x01],
    hotcue: [[22, 0x80], [22, 0x40], [22, 0x20], [22, 0x10]],
    flux: [22, 0x08], sync: [22, 0x04], cue: [22, 0x02], play: [22, 0x01],
}, {
    fx: [[19, 0x08], [19, 0x04], [19, 0x02], [19, 0x01]],
    assign: [[20, 0x20], [20, 0x10]], load: [20, 0x02], loopPush: [20, 0x01],
    hotcue: [[21, 0x80], [21, 0x40], [21, 0x20], [21, 0x10]],
    flux: [21, 0x08], sync: [21, 0x04], cue: [21, 0x02], play: [21, 0x01],
}];
TraktorX1MK2.SHIFT = [20, 0x04];
TraktorX1MK2.BROWSE_PUSH = [23, 0x02];

// Lights in report 0x80, left then right. hotcue is the red byte.
TraktorX1MK2.L = [{
    fx: [1, 2, 3, 4], assign: [9, 10], arrows: [11, 12], load: 17,
    hotcue: [20, 23, 32, 35], flux: 44, sync: 45, cue: 48, play: 49,
}, {
    fx: [5, 6, 7, 8], assign: [15, 16], arrows: [13, 14], load: 19,
    hotcue: [26, 29, 38, 41], flux: 46, sync: 47, cue: 50, play: 51,
}];
TraktorX1MK2.SHIFT_LED = 18;

TraktorX1MK2.init = function() {
    this.shift = false;
    this.syncHeld = [false, false];
    this.loopPushed = [false, false];
    this.last = null;
    this.side = 0; // the deck the touch strip follows: the last one used
    this.leds = new Uint8Array(51);
    this.disp = new Uint8Array(90);
    this.connections = [];
    this.sent = ["", ""];
    for (var u = 1; u <= 4; u++) {
        engine.softTakeover("[EffectRack1_EffectUnit" + u + "]", "mix", true);
        for (var e = 1; e <= 3; e++) {
            engine.softTakeover("[EffectRack1_EffectUnit" + u + "_Effect" + e + "]", "meta", true);
        }
    }
    // Start from where the controls are now, so the first press counts.
    var now = new Uint8Array(controller.getInputReport(0x01));
    if (now.length >= 28) {
        this.last = [0x01].concat(Array.from(now));
    }
    this.ticks = 0;
    this.draw();
    this.timer = engine.beginTimer(100, function() {
        TraktorX1MK2.ticks++;
        TraktorX1MK2.draw();
    });
};

TraktorX1MK2.shutdown = function() {
    engine.stopTimer(this.timer);
    controller.sendOutputReport(0x80, new Uint8Array(51).buffer);
    controller.sendOutputReport(0x81, new Uint8Array(90).buffer);
};

TraktorX1MK2.deck = function(side) {
    return "[Channel" + (side + 1) + "]";
};

TraktorX1MK2.unit = function(side) {
    return "[EffectRack1_EffectUnit" + (side + 1) + "]";
};

TraktorX1MK2.incomingData = function(data) {
    if (data[0] !== 0x01 || data.length < 29) {
        return;
    }
    var last = this.last;
    this.last = Array.prototype.slice.call(data, 0);
    if (last === null) {
        return;
    }
    var self = this;
    var button = function(map, fn) {
        var down = (data[map[0]] & map[1]) !== 0;
        if (down !== ((last[map[0]] & map[1]) !== 0)) {
            fn.call(self, down);
        }
    };

    button(this.SHIFT, function(down) { this.shift = down; });
    button(this.BROWSE_PUSH, function(down) {
        if (down) {
            script.toggleControl("[Skin]", "show_maximized_library");
        }
    });
    var browse = this.step(last[17] >> 4, data[17] >> 4);
    if (browse !== 0) {
        engine.setValue("[Library]", "focused_widget", 3);
        engine.setValue("[Library]", "MoveVertical", this.shift ? 10 * browse : browse);
    }

    this.B.forEach(function(map, side) {
        map.fx.forEach(function(m, n) { button(m, function(down) { this.fxButton(side, n, down); }); });
        map.assign.forEach(function(m, to) { button(m, function(down) { this.assign(side, to, down); }); });
        button(map.load, function(down) {
            if (down) {
                script.triggerControl(this.deck(side), "LoadSelectedTrack");
                this.side = side;
            }
        });
        button(map.loopPush, function(down) { this.loopPush(side, down); });
        map.hotcue.forEach(function(m, n) { button(m, function(down) { this.hotcue(side, n, down); }); });
        button(map.flux, function(down) {
            if (down) {
                script.toggleControl(this.deck(side), "slip_enabled");
            }
        });
        button(map.sync, function(down) { this.sync(side, down); });
        button(map.cue, function(down) {
            this.side = side;
            engine.setValue(this.deck(side), this.shift ? "start" : "cue_default", down ? 1 : 0);
        });
        button(map.play, function(down) {
            if (down) {
                this.side = side;
                script.toggleControl(this.deck(side), "play");
            }
        });
        var at = 17 + side;
        var loop = self.step(last[at] & 0x0F, data[at] & 0x0F);
        if (loop !== 0) {
            self.loopTurn(side, loop);
        }
        for (var k = 0; k < 4; k++) {
            var word = 1 + 2 * (4 * side + k);
            var value = (data[word] | (data[word + 1] << 8)) & 0x0FFF;
            if (value !== ((last[word] | (last[word + 1] << 8)) & 0x0FFF)) {
                self.knob(side, k, value / 4095);
            }
        }
    });
    this.strip(last[27] | (last[28] << 8), data[27] | (data[28] << 8));
};

// One step of a 4-bit encoder that wraps from 15 to 0.
TraktorX1MK2.step = function(before, now) {
    var d = (now - before + 16) % 16;
    return d < 8 ? d : d - 16;
};

// Slide to nudge the deck last used; SHIFT + touch jumps to that spot.
TraktorX1MK2.strip = function(before, now) {
    if (now === 0) {
        return;
    }
    var deck = this.deck(this.side);
    if (this.shift) {
        engine.setValue(deck, "playposition", now / 1023);
    } else if (before !== 0) {
        engine.setValue(deck, "jog", (now - before) / 40);
    }
};

TraktorX1MK2.knob = function(side, k, value) {
    var unit = this.unit(side);
    if (k === 0) {
        engine.setParameter(unit, "mix", value);
    } else {
        engine.setParameter(unit.slice(0, -1) + "_Effect" + k + "]", "meta", value);
    }
};

TraktorX1MK2.fxButton = function(side, n, down) {
    if (!down) {
        return;
    }
    var unit = this.unit(side);
    if (n === 0) {
        script.toggleControl(unit, "enabled");
    } else {
        var effect = unit.slice(0, -1) + "_Effect" + n + "]";
        if (this.shift) {
            script.triggerControl(effect, "next_effect");
        } else {
            script.toggleControl(effect, "enabled");
        }
    }
};

// Send an effect unit to the left or right deck; SHIFT for units 3 and 4.
TraktorX1MK2.assign = function(side, to, down) {
    if (down) {
        var n = side + 1 + (this.shift ? 2 : 0);
        script.toggleControl("[EffectRack1_EffectUnit" + n + "]", "group_" + this.deck(to) + "_enable");
    }
};

TraktorX1MK2.loopTurn = function(side, steps) {
    var deck = this.deck(side);
    if (this.syncHeld[side]) {
        // Hold SYNC and turn: tempo, in bigger steps with the encoder pushed.
        var key = steps > 0 ? "rate_perm_up" : "rate_perm_down";
        script.triggerControl(deck, this.loopPushed[side] ? key : key + "_small");
    } else if (this.shift) {
        if (engine.getValue(deck, "loop_enabled")) {
            engine.setValue(deck, "loop_move_loops", steps > 0 ? 1 : -1);
        } else {
            engine.setValue(deck, "beatjump", (steps > 0 ? 1 : -1) * engine.getValue(deck, "beatloop_size"));
        }
    } else {
        script.triggerControl(deck, steps > 0 ? "loop_double" : "loop_halve");
    }
};

TraktorX1MK2.loopPush = function(side, down) {
    this.loopPushed[side] = down;
    if (down && !this.syncHeld[side]) {
        var deck = this.deck(side);
        script.triggerControl(deck, engine.getValue(deck, "loop_enabled") ? "reloop_toggle" : "beatloop_activate");
    }
};

TraktorX1MK2.hotcue = function(side, n, down) {
    var key = "hotcue_" + (n + 1) + (this.shift ? "_clear" : "_activate");
    engine.setValue(this.deck(side), key, down ? 1 : 0);
};

TraktorX1MK2.sync = function(side, down) {
    this.syncHeld[side] = down;
    if (!down) {
        return;
    }
    var deck = this.deck(side);
    if (this.shift) {
        engine.setValue(deck, "sync_leader", engine.getValue(deck, "sync_leader") > 0 ? 0 : 1);
    } else {
        script.toggleControl(deck, "sync_enabled");
    }
};

// --- Lights and displays, redrawn ten times a second -------------------------

// Segments a-g of 0-9, as bits 0-6.
TraktorX1MK2.DIGITS = [0x3F, 0x06, 0x5B, 0x4F, 0x66, 0x6D, 0x7D, 0x07, 0x7F, 0x6F];
// Where each segment a-g sits among a digit's eight bytes (dp g c b a f e d).
TraktorX1MK2.SEGMENT = [4, 3, 2, 7, 6, 5, 1];

// Loop size as text: "  4", " 16", or "132" for 1/32, which the display
// shows as 1'32, as Traktor does.
TraktorX1MK2.sizeText = function(size) {
    var text = size >= 1 ? String(Math.round(size)) : size > 0 ? "1" + Math.round(1 / size) : "";
    return ("   " + text).slice(-3);
};

// Each digit's dot sits at its top left: the first marks an active loop, the
// one after a fraction's 1 is its apostrophe.
TraktorX1MK2.digits = function(at, text, loop, fraction) {
    for (var i = 0; i < 3; i++) {
        var c = text[i];
        var segments = c === " " ? 0 : this.DIGITS[+c];
        var base = at + 8 * i;
        for (var s = 0; s < 7; s++) {
            this.disp[base + this.SEGMENT[s]] = segments & (1 << s) ? this.ON : 0;
        }
        var mark = fraction && i === text.indexOf("1") + 1;
        this.disp[base] = (i === 0 && loop) || mark ? this.ON : 0;
    }
};

TraktorX1MK2.draw = function() {
    var self = this;
    var set = function(at, value) { self.leds[at - 1] = value; };
    var on = function(v) { return v ? self.ON : self.DIM; };
    set(this.SHIFT_LED, on(this.shift));
    this.L.forEach(function(at, side) {
        var deck = self.deck(side);
        var unit = self.unit(side);
        at.fx.forEach(function(led, n) {
            set(led, on(engine.getValue(n === 0 ? unit : unit.slice(0, -1) + "_Effect" + n + "]", "enabled")));
        });
        var assigned = "[EffectRack1_EffectUnit" + (side + 1 + (self.shift ? 2 : 0)) + "]";
        at.assign.forEach(function(led, to) {
            var lit = engine.getValue(assigned, "group_" + self.deck(to) + "_enable");
            set(led, on(lit));
            set(at.arrows[to], lit ? self.ON : 0);
        });
        set(at.load, on(engine.getValue(deck, "track_loaded")));
        at.hotcue.forEach(function(led, n) {
            var cue = "hotcue_" + (n + 1);
            var rgb = 0;
            if (engine.getValue(deck, cue + "_status") > 0) {
                rgb = engine.getValue(deck, cue + "_color");
                rgb = rgb > 0 ? rgb : 0x0000FF;
            }
            for (var i = 0; i < 3; i++) {
                set(led + i, ((rgb >> (16 - 8 * i)) & 0xFF) >> 1);
            }
        });
        set(at.flux, on(engine.getValue(deck, "slip_enabled")));
        set(at.sync, on(engine.getValue(deck, "sync_enabled")));
        set(at.cue, on(engine.getValue(deck, "cue_indicator")));
        set(at.play, on(engine.getValue(deck, "play_indicator")));
        var size = engine.getValue(deck, "track_loaded") ? engine.getValue(deck, "beatloop_size") : 0;
        self.digits(24 * side, self.sizeText(size), engine.getValue(deck, "loop_enabled") > 0,
            size > 0 && size < 1);
    });
    // The strip shows where the deck it controls is in its track.
    var deck = this.deck(this.side);
    var here = engine.getValue(deck, "track_loaded")
        ? Math.round(engine.getValue(deck, "playposition") * 20) : -1;
    for (var n = 0; n < 21; n++) {
        this.disp[48 + 2 * n] = n === here ? this.ON : 0;
        this.disp[49 + 2 * n] = n < here ? this.DIM : 0;
    }
    [this.leds, this.disp].forEach(function(report, i) {
        var now = report.join();
        if (now !== self.sent[i]) {
            self.sent[i] = now;
            controller.sendOutputReport(0x80 + i, report.buffer);
        }
    });
};
