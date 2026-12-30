// What the lights say, shared by the X1 MK3 and Z1 MK2: under-lights show the
// track (key colour), buttons show the deck. run.sh appends this to both.
var NILights = {};

// Palette codes: the code is dim, +2 bright, +3 brightest.
// Decks A-D: openDJ's blue, red, green, yellow. A script can't read a changed one.
NILights.DECK = [0x2C, 0x04, 0x1C, 0x14];
NILights.WHITE = 0x44;
// The deck switch: blue + red is purple, green + yellow is lime.
NILights.PAIR = [0x34, 0x18];
// Camelot 1-12, the nearest palette colour to the hue Segue gives each.
NILights.CAMELOT = [0x20, 0x1C, 0x18, 0x10, 0x0C, 0x04, 0x3C, 0x38, 0x34, 0x2C, 0x28, 0x24];
// openDJ's Smart Cues on bank B: pad, and what starts there.
NILights.PARTS = [[13, "DROP"], [14, "BREAK"], [15, "DROP"], [16, "OUTRO"]];

NILights.number = function(deck) {
    return Number(deck.replace(/\D/g, ""));
};

NILights.deckColour = function(deck) {
    return this.DECK[this.number(deck) - 1];
};

// The deck's key colour, white when the key is unknown. openDJ's key control
// is 1-12 for C to B major, 13-24 for C to B minor.
NILights.keyColour = function(deck) {
    var n = Math.round(engine.getValue(deck, "key"));
    if (n < 1 || n > 24) {
        return this.WHITE;
    }
    var openKey = ((((n - 1) % 12 + (n > 12 ? 3 : 0)) * 7) % 12) + 1;
    return this.CAMELOT[(openKey + 6) % 12];
};

NILights.seconds = function(deck) {
    return engine.getValue(deck, "playposition") * engine.getValue(deck, "duration");
};

NILights.bpm = function(deck) {
    return engine.getValue(deck, "file_bpm") || engine.getValue(deck, "bpm");
};

// The beat the track is at, 0 on a downbeat of bar one. openDJ 0.9.8 shares
// no beat position, so it is counted from a Smart Cue, which sits on a bar
// line, or without one from the start of the file.
NILights.shift = {};

NILights.beat = function(deck) {
    var beat = engine.getValue(deck, "beat_position");
    if (beat) {
        return beat;
    }
    return this.counted(deck) - (this.shift[deck] || 0);
};

NILights.counted = function(deck) {
    var anchor = 0;
    for (var pad = 9; pad <= 16; pad++) {
        if (engine.getValue(deck, "hotcue_" + pad + "_enabled") > 0) {
            anchor = engine.getValue(deck, "hotcue_" + pad + "_position");
            break;
        }
    }
    return (this.seconds(deck) - anchor) * this.bpm(deck) / 60;
};

NILights.mod = function(a, b) {
    return ((a % b) + b) % b;
};

// openDJ raises beat_active on the grid's own beats: each time, note how far
// off our count is, so the lights follow the grid with or without Smart Cues.
NILights.follow = function() {
    var self = this;
    return [1, 2, 3, 4].map(function(d) {
        var deck = "[Channel" + d + "]";
        return engine.makeConnection(deck, "beat_active", function(on) {
            if (on > 0 && !engine.getValue(deck, "beat_position")) {
                var at = self.counted(deck);
                self.shift[deck] = at - Math.round(at);
            }
        });
    });
};

// True in the first quarter of each beat of a playing deck.
NILights.onBeat = function(deck) {
    return engine.getValue(deck, "play") > 0 && this.mod(this.beat(deck), 1) < 0.25;
};

// The next drop, break or outro of a playing deck: {name, beats} or null.
NILights.next = function(deck) {
    if (!engine.getValue(deck, "play") || engine.getValue(deck, "loop_enabled")) {
        return null;
    }
    var now = this.seconds(deck), bpm = this.bpm(deck), best = null;
    this.PARTS.forEach(function(part) {
        if (!(engine.getValue(deck, "hotcue_" + part[0] + "_enabled") > 0)) {
            return;
        }
        var beats = (engine.getValue(deck, "hotcue_" + part[0] + "_position") - now) * bpm / 60;
        if (beats > 0.05 && (best === null || beats < best.beats)) {
            best = {name: part[1], beats: beats};
        }
    });
    return best;
};

NILights.ending = function(deck) {
    var left = engine.getValue(deck, "duration") * (1 - engine.getValue(deck, "playposition"));
    return engine.getValue(deck, "play") > 0 && left > 0 && left < 30;
};

// The pulse of an effect's division on its button: true or false while
// pulsing, null to stay steady (no division, such as a slider effect, faster
// than 1/4 beat, or nothing playing). openDJ keeps "beats" at 0 for an effect
// without a division, and negative for a reversed sweep.
NILights.pulse = function(effect) {
    var size = Math.abs(engine.getValue(effect, "beats"));
    if (size < 0.25) {
        return null;
    }
    var unit = effect.replace(/_Effect\d+\]$/, "]");
    var playing = [1, 2, 3, 4].map(function(d) { return "[Channel" + d + "]"; })
        .filter(function(d) { return engine.getValue(d, "play") > 0; });
    var assigned = playing.filter(function(d) { return engine.getValue(unit, "group_" + d + "_enable") > 0; });
    var deck = assigned[0] || playing[0];
    return deck ? this.mod(this.beat(deck) / size, 1) < 0.5 : null;
};

// A division as it is written: 1/4, 1, 2.
NILights.division = function(size) {
    var n = Math.abs(size);
    return n < 1 ? "1/" + Math.round(1 / n) : String(n);
};

// A button held this long gives back what it took when let go.
NILights.LONG_PRESS = 300;

// Press: an effect that is off comes on at once. Release: a tap leaves it on,
// a hold turns it off again. One that was on goes off on release.
NILights.pressEffect = function(group) {
    var was = engine.getValue(group, "enabled") > 0;
    if (!was) {
        engine.setValue(group, "enabled", 1);
    }
    return {group: group, was: was, at: Date.now()};
};

NILights.releaseEffect = function(held) {
    if (held.was || Date.now() - held.at >= this.LONG_PRESS) {
        engine.setValue(held.group, "enabled", 0);
    }
};

// How much of a band (1 low, 2 mid, 3 high) the deck's EQ lets through, 0-1.
NILights.eq = function(deck, band) {
    var eq = "[EqualizerRack1_" + deck + "_Effect1]";
    return engine.getValue(eq, "button_parameter" + band) > 0 ? 0
        : Math.min(1, 2 * engine.getParameter(eq, "parameter" + band));
};

// The track's waveform (low, mid, high, whole per slice), fetched once per
// deck and resolution, and again every 2 s while its analysis is running.
NILights.waves = {};
NILights.wave = function(deck, perSecond) {
    var duration = engine.getValue(deck, "duration");
    var key = deck + " " + perSecond;
    var had = this.waves[key];
    var short = had && had.data.length / 4 < duration * perSecond - 2;
    if (!had || had.duration !== duration || (short && Date.now() - had.at >= 2000)) {
        var data = engine.getWaveform(deck, perSecond);
        // The level only the loudest twentieth of each band goes over.
        var peaks = [0, 1, 2].map(function(band) {
            var all = [];
            for (var i = band; i < data.length; i += 4) {
                all.push(data[i]);
            }
            all.sort(function(a, b) { return a - b; });
            return all[Math.floor(all.length * 0.95)] || 255;
        });
        had = this.waves[key] = {duration: duration, at: Date.now(), data: data, peaks: peaks};
    }
    return had;
};

// openDJ's Smart Cues in pad order (Start, Intro end, All in, Build, Drop,
// Break, Drop 2, Outro), in the colours it draws those parts.
NILights.PART_COLOURS = [0x24, 0x28, 0x1C, 0x34, 0x04, 0x0C, 0x04, 0x24];

// The deck's key as Open Key, "" when unknown.
NILights.keyText = function(deck) {
    var n = Math.round(engine.getValue(deck, "key"));
    if (n < 1 || n > 24) {
        return "";
    }
    return ((((n - 1) % 12 + (n > 12 ? 3 : 0)) * 7) % 12 + 1) + (n > 12 ? "m" : "d");
};

// Under one side, in the deck's key colour: the bass climbs from the near end
// with every kick, the hats spark the far lamp. It follows the EQ, is dim with
// the fader down, and all white when the deck clips. Only the top of the
// track's own range is shown, so the lamps move instead of staying lit.
NILights.music = function(deck) {
    var out = [0, 0, 0, 0, 0, 0];
    if (engine.getValue(deck, "peak_indicator") > 0) {
        return out.map(function() { return NILights.WHITE + 2; });
    }
    if (!engine.getValue(deck, "track_loaded")) {
        return out;
    }
    var colour = this.keyColour(deck);
    if (!engine.getValue(deck, "play")) {
        out[0] = colour;
        return out;
    }
    var perSecond = 50;
    var wave = this.wave(deck, perSecond);
    var at = 4 * Math.floor(this.seconds(deck) * perSecond);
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
