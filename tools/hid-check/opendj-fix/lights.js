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
NILights.beat = function(deck) {
    var beat = engine.getValue(deck, "beat_position");
    if (beat) {
        return beat;
    }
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

// The pulse of an effect unit's division on a button: true or false while
// pulsing, null to stay solid (nothing playing, or faster than 1/4 beat).
NILights.pulse = function(unit) {
    var size = engine.getValue(unit, "beats");
    if (size < 0.25) {
        return null;
    }
    var playing = [1, 2, 3, 4].map(function(d) { return "[Channel" + d + "]"; })
        .filter(function(d) { return engine.getValue(d, "play") > 0; });
    var assigned = playing.filter(function(d) { return engine.getValue(unit, "group_" + d + "_enable") > 0; });
    var deck = assigned[0] || playing[0];
    return deck ? this.mod(this.beat(deck) / size, 1) < 0.5 : null;
};
