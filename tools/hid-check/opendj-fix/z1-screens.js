
// Z1 MK2 displays, appended by run.sh (after screens.js) to openDJ's own
// script: reports 0xE0-0xE2 are deck A or C, Mixer FX, and deck B or D.

TraktorZ1MK2.deckScreen = function(side) {
    var buf = new Uint8Array(1024);
    var deck = this.deck(side);
    var letter = "ABCD"[side + (this.cd ? 2 : 0)];
    if (!engine.getValue(deck, "track_loaded")) {
        NIScreens.centre(buf, 64, 11, 6, letter);
        return buf;
    }
    NIScreens.text(buf, 0, 0, 2, letter);
    if (this.stems[side]) {
        NIScreens.text(buf, 69, 0, 2, "STEMS");
    }
    NIScreens.centre(buf, 64, 18, 4, engine.getValue(deck, "bpm").toFixed(1));
    var left = Math.max(0, Math.round(engine.getValue(deck, "duration") *
        (1 - engine.getValue(deck, "playposition"))));
    var time = "-" + Math.floor(left / 60) + ":" + ("0" + (left % 60)).slice(-2);
    NIScreens.centre(buf, 64, 50, 2, time);
    return buf;
};

TraktorZ1MK2.fxScreen = function() {
    var buf = new Uint8Array(1024);
    var preset = engine.getValue("[QuickEffectRack1_" + this.deck(0) + "]", "loaded_chain_preset");
    var name = preset > 1 ? "FX " + (preset - 1) : "FILTER";
    NIScreens.centre(buf, 64, 8, 3, name);
    for (var side = 0; side < 2; side++) {
        if (engine.getValue("[QuickEffectRack1_" + this.deck(side) + "]", "enabled")) {
            NIScreens.centre(buf, side ? 96 : 32, 40, 3, "ON");
        }
    }
    return buf;
};

TraktorZ1MK2.tick = function() {
    NIScreens.show(this.sent, 0, this.deckScreen(0));
    NIScreens.show(this.sent, 1, this.fxScreen());
    NIScreens.show(this.sent, 2, this.deckScreen(1));
};

(function() {
    var init = TraktorZ1MK2.init;
    var shutdown = TraktorZ1MK2.shutdown;
    TraktorZ1MK2.init = function() {
        init.apply(this, arguments);
        this.sent = {};
        this.timer = engine.beginTimer(100, function() { TraktorZ1MK2.tick(); });
    };
    TraktorZ1MK2.shutdown = function() {
        engine.stopTimer(this.timer);
        for (var i = 0; i < 3; i++) {
            NIScreens.show(this.sent, i, NIScreens.blank());
        }
        shutdown.apply(this, arguments);
    };
})();
