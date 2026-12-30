
// Drawing on the 128x64 one-bit screens of the X1 MK3 and Z1 MK2; run.sh
// appends font.js and this to both scripts. A buffer holds 1024 bytes, one lit
// pixel per 1 bit. Each screen takes four reports of two 8-pixel pages: x,
// page, width, pages (16 bits each), then 256 column bytes, top pixel in bit 0.
var NIScreens = {};
// How long a screen shows what you touched, in ticks of 100 ms.
NIScreens.HOLD = 8;

NIScreens.EFFECTS = ["Echo", "Reverb", "Filter", "Flanger", "Bitcrusher", "Phaser", "Gate", "Roll",
    "Echo Out", "Brake", "Noise", "Spiral", "Drive", "Chorus", "Ladder", "Hall", "Rev Roll",
    "Filter Echo", "Tape Echo", "Ducker", "Rhythm", "Solo", "Resonator", "Stretch", "Shepard",
    "Reverse Echo", "Multi Tap", "Reverb Up", "Reverb Down", "Spiral Up", "Spiral Down", "Echo Up",
    "Echo Down", "Pan", "Helix", "Slip Roll", "Pitch Echo", "Robot"];

// The name of the effect in a slot ("[EffectRack1_EffectUnitN_EffectK]").
NIScreens.effectName = function(group) {
    var n = Math.round(engine.getValue(group, "loaded_effect"));
    return n < 1 ? "-" : this.EFFECTS[n - 1] || "Plugin";
};

NIScreens.buffer = function() {
    return new Uint8Array(1024);
};

NIScreens.pixel = function(buf, x, y, on) {
    if (x >= 0 && x < 128 && y >= 0 && y < 64) {
        if (on === 0) {
            buf[(y >> 3) * 128 + x] &= ~(1 << (y & 7));
        } else {
            buf[(y >> 3) * 128 + x] |= 1 << (y & 7);
        }
    }
};

NIScreens.lit = function(buf, x, y) {
    return (buf[(y >> 3) * 128 + x] >> (y & 7)) & 1;
};

NIScreens.box = function(buf, x, y, w, h, on) {
    for (var i = 0; i < w; i++) {
        for (var j = 0; j < h; j++) {
            this.pixel(buf, x + i, y + j, on);
        }
    }
};

NIScreens.frame = function(buf, x, y, w, h) {
    this.box(buf, x, y, w, 1);
    this.box(buf, x, y + h - 1, w, 1);
    this.box(buf, x, y, 1, h);
    this.box(buf, x + w - 1, y, 1, h);
};

NIScreens.width = function(size, str) {
    return str.length * parseInt(size, 10);
};

// Calls fn(x, y) for every lit pixel of a text.
NIScreens.each = function(x, y, size, str, fn) {
    var width = parseInt(size, 10);
    var digits = Math.ceil(width / 8) * 2;
    var font = NIFont[size];
    for (var c = 0; c < str.length; c++) {
        var rows = font[str.charCodeAt(c)] || font[63] || "";
        for (var j = 0; j * digits < rows.length; j++) {
            var bits = parseInt(rows.substr(j * digits, digits), 16);
            for (var i = 0; i < width; i++) {
                if ((bits >>> (digits * 4 - 1 - i)) & 1) {
                    fn(x + c * width + i, y + j);
                }
            }
        }
    }
};

// on = 0 draws dark text on a lit box.
NIScreens.text = function(buf, x, y, size, str, on) {
    var self = this;
    this.each(x, y, size, str, function(px, py) { self.pixel(buf, px, py, on); });
};

NIScreens.centre = function(buf, cx, y, size, str, on) {
    this.text(buf, cx - Math.floor(this.width(size, str) / 2), y, size, str, on);
};

// Two stacked chevrons, moving the way the knob has to be turned.
NIScreens.chevrons = function(buf, x, y, up, frame, k) {
    y += (up ? -frame : frame) * k;
    for (var o = 0; o < 2; o++) {
        for (var t = 0; t < 2 * k; t++) {
            for (var i = 0; i <= 4 * k; i++) {
                var rise = Math.round(i * 3 / 4);
                var row = y + o * 4 * k + t + (up ? 3 * k - rise : rise);
                this.pixel(buf, x + i, row);
                this.pixel(buf, x + 8 * k - i, row);
            }
        }
    }
};

// A row as a fader with its name inside: solid when on, dotted when off.
// pick: true to turn the knob clockwise, false the other way, null for none.
// centred: filled from the middle, so a knob at rest shows nothing.
NIScreens.fader = function(buf, y, name, value, on, pick, frame, centred) {
    var end = Math.round(126 * Math.max(0, Math.min(1, value)));
    var from = centred ? Math.min(63, end) : 0;
    var to = centred ? Math.max(63, end) : end;
    if (centred) {
        this.box(buf, 64, y, 1, 3);
        this.box(buf, 64, y + 12, 1, 3);
    }
    var self = this;
    if (on) {
        this.box(buf, 1 + from, y + 1, to - from, 13);
        this.each(4, y - 1, "8x16", name, function(px, py) {
            if (py > y && py < y + 14) {
                self.pixel(buf, px, py, self.lit(buf, px, py) ? 0 : 1);
            }
        });
    } else {
        for (var i = from + 2; i < to; i += 3) {
            for (var j = y + 2 + Math.floor(i / 3) % 2; j < y + 13; j += 3) {
                this.pixel(buf, i, j);
            }
        }
        this.each(4, y - 1, "8x16", name, function(px, py) {
            for (var a = -1; a <= 1; a++) {
                for (var b = -1; b <= 1; b++) {
                    if (py + b > y && py + b < y + 14) {
                        self.pixel(buf, px + a, py + b, 0);
                    }
                }
            }
        });
        this.text(buf, 4, y - 1, "8x16", name);
    }
    if (pick !== null) {
        this.box(buf, 110, y + 1, 14, 13, 0);
        this.chevrons(buf, 113, y + 3 + (pick ? 1 : -1), pick, frame, 1);
    }
};

// Which way to turn a knob whose position differs from the software's value.
NIScreens.pick = function(knob, value) {
    if (knob === undefined || Math.abs(knob - value) < 0.04) {
        return null;
    }
    return knob < value;
};

// A name and a value, as large as they fit.
NIScreens.big = function(name, value, pick, frame) {
    var buf = this.buffer();
    var size = name.length <= 8 ? "16x32" : name.length <= 10 ? "12x24" : "8x16";
    this.centre(buf, 64, size === "16x32" ? 0 : 4, size, name.slice(0, 16));
    if (pick === null) {
        this.centre(buf, 64, 30, "16x32", value);
    } else {
        this.centre(buf, 74, 30, "16x32", value);
        this.chevrons(buf, 8, 37, pick, frame, 2);
    }
    return buf;
};

// A word in a bar on top and something huge under it.
NIScreens.titled = function(title, value) {
    var buf = this.buffer();
    this.box(buf, 0, 0, 128, 15);
    this.centre(buf, 64, -1, "8x16", title.slice(0, 16), 0);
    var size = value.length <= 4 && /^[ 0-9ABCDm\/.-]*$/.test(value) ? "32x64" :
        value.length <= 8 ? "16x32" : "8x16";
    this.centre(buf, 64, size === "32x64" ? 9 : 26, size, value.slice(0, 16));
    return buf;
};

// A deck's scrolling waveform in a box, now at the left edge: `beats` across
// whatever the tempo, so two decks in sync show their beats under each other,
// and turning an EQ down shrinks what it takes away. tickY: where the beat
// ticks go, wider on the 1.
NIScreens.wave = function(buf, deck, x, y, width, height, beats, tickY) {
    if (!engine.getValue(deck, "track_loaded")) {
        return;
    }
    var bpm = NILights.bpm(deck) || 120;
    var perSecond = width / beats * bpm / 60;
    var wave = NILights.wave(deck, perSecond);
    var gain = [NILights.eq(deck, 1), NILights.eq(deck, 2), NILights.eq(deck, 3)];
    var from = Math.round(NILights.seconds(deck) * perSecond);
    var half = Math.floor((height - 1) / 2);
    for (var i = 0; i < width; i++) {
        var at = from + i;
        if (at >= 0 && at * 4 + 3 < wave.data.length) {
            var level = 0.7 * wave.data[at * 4] * gain[0] + 0.3 * wave.data[at * 4 + 1] * gain[1]
                + 0.2 * wave.data[at * 4 + 2] * gain[2];
            // One pixel of air above and below a full column.
            var h = Math.round(Math.min(1, level / 255) * (half - 1));
            this.box(buf, x + i, y + half - h, 1, 2 * h + 1);
        }
    }
    var beat = NILights.beat(deck), span = width / beats;
    for (var b = Math.ceil(beat); (b - beat) * span < width; b++) {
        this.box(buf, x + Math.round((b - beat) * span), tickY, NILights.mod(b, 4) === 0 ? 4 : 1, 3);
    }
};

// A text with a clear rim, readable on top of a waveform.
NIScreens.outlined = function(buf, x, y, size, str) {
    for (var dx = -3; dx <= 3; dx++) {
        for (var dy = -2; dy <= 2; dy++) {
            this.text(buf, x + dx, y + dy, size, str, 0);
        }
    }
    this.text(buf, x, y, size, str);
};

// The track's progress: two thirds of the screen wide, centred, at the bottom.
NIScreens.progress = function(buf, y, height, position) {
    this.frame(buf, 21, y, 86, height);
    this.box(buf, 21, y, Math.round(86 * Math.max(0, Math.min(1, position))), height);
};

// Everything lit before inverting, so the screen goes dark.
NIScreens.blank = function() {
    return new Uint8Array(1024).fill(0xFF);
};

// The tempo of the sync leader, else of a playing or loaded deck.
NIScreens.masterBpm = function() {
    var decks = [1, 2, 3, 4].map(function(d) { return "[Channel" + d + "]"; });
    var find = function(key) {
        return decks.filter(function(deck) { return engine.getValue(deck, key) > 0; })[0];
    };
    var deck = find("sync_leader") || find("play") || find("track_loaded");
    return deck ? engine.getValue(deck, "bpm") : 0;
};

// Sends the parts of a screen that changed.
NIScreens.show = function(sent, screen, buf) {
    for (var part = 0; part < 4; part++) {
        var report = new Uint8Array(264);
        report.set([0, 0, part * 2, 0, 128, 0, 2, 0]);
        // Lit background, dark text.
        for (var i = 0; i < 256; i++) {
            report[8 + i] = ~buf[part * 256 + i];
        }
        var key = screen * 4 + part;
        var now = report.join();
        if (sent[key] !== now) {
            sent[key] = now;
            controller.sendOutputReport(0xE0 + screen, report.buffer, true);
        }
    }
};
