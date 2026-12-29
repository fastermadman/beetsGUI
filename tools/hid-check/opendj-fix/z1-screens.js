
// Z1 MK2 displays, appended by run.sh (after screens.js) to openDJ's own
// script: reports 0xE0-0xE2 are deck A or C, Mixer FX, and deck B or D.

TraktorZ1MK2.deckScreen = function(side) {
    var buf = new Uint8Array(1024);
    var deck = this.deck(side);
    NIScreens.text(buf, 0, 0, 2, "ABCD"[side + (this.cd ? 2 : 0)]);
    if (this.stems[side]) {
        NIScreens.text(buf, 98, 0, 1, "STEMS");
    }
    if (!engine.getValue(deck, "track_loaded")) {
        NIScreens.text(buf, 49, 30, 1, "EMPTY");
        return buf;
    }
    var bpm = engine.getValue(deck, "bpm").toFixed(1);
    NIScreens.text(buf, 64 - bpm.length * 9, 20, 3, bpm);
    var left = Math.max(0, Math.round(engine.getValue(deck, "duration") *
        (1 - engine.getValue(deck, "playposition"))));
    var time = "-" + Math.floor(left / 60) + ":" + ("0" + (left % 60)).slice(-2);
    NIScreens.text(buf, 64 - time.length * 6, 48, 2, time);
    return buf;
};

TraktorZ1MK2.fxScreen = function() {
    var buf = new Uint8Array(1024);
    var preset = engine.getValue("[QuickEffectRack1_" + this.deck(0) + "]", "loaded_chain_preset");
    var name = preset > 1 ? "FX " + (preset - 1) : "FILTER";
    NIScreens.text(buf, 64 - name.length * 6, 24, 2, name);
    for (var side = 0; side < 2; side++) {
        if (engine.getValue("[QuickEffectRack1_" + this.deck(side) + "]", "enabled")) {
            NIScreens.text(buf, side ? 110 : 6, 50, 1, "ON");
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
            NIScreens.show(this.sent, i, new Uint8Array(1024));
        }
        shutdown.apply(this, arguments);
    };
})();
