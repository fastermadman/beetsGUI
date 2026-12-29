
// Drawing on the one-bit 128x64 screens of the X1 MK3 and Z1 MK2; run.sh
// appends this to both scripts. Each screen takes four reports of two 8-pixel
// pages: x, page, width, pages (16 bits each), then 256 column bytes, top
// pixel in bit 0.
var NIScreens = {};
NIScreens.FONT = {
    "0": [62, 81, 73, 69, 62], "1": [0, 66, 127, 64, 0], "2": [66, 97, 81, 73, 70],
    "3": [33, 65, 69, 75, 49], "4": [24, 20, 18, 127, 16], "5": [39, 69, 69, 69, 57],
    "6": [60, 74, 73, 73, 48], "7": [1, 113, 9, 5, 3], "8": [54, 73, 73, 73, 54],
    "9": [6, 73, 73, 41, 30], "A": [126, 17, 17, 17, 126], "B": [127, 73, 73, 73, 54],
    "C": [62, 65, 65, 65, 34], "D": [127, 65, 65, 34, 28], "E": [127, 73, 73, 73, 65],
    "F": [127, 9, 9, 9, 1], "K": [127, 8, 20, 34, 65], "L": [127, 64, 64, 64, 64],
    "M": [127, 2, 12, 2, 127], "O": [62, 65, 65, 65, 62], "P": [127, 9, 9, 9, 6],
    "I": [0, 65, 127, 65, 0], "N": [127, 4, 8, 16, 127], "R": [127, 9, 25, 41, 70],
    "S": [70, 73, 73, 73, 49], "T": [1, 1, 127, 1, 1],
    "H": [127, 8, 8, 8, 127], "%": [35, 19, 8, 100, 98],
    "W": [63, 64, 56, 64, 63], "X": [99, 20, 8, 20, 99], "Y": [7, 8, 112, 8, 7],
    "/": [32, 16, 8, 4, 2], "-": [8, 8, 8, 8, 8], ".": [0, 96, 96, 0, 0],
    ":": [0, 54, 54, 0, 0], "+": [8, 8, 62, 8, 8], " ": [0, 0, 0, 0, 0],
};

NIScreens.pixel = function(buf, x, y) {
    if (x >= 0 && x < 128 && y >= 0 && y < 64) {
        buf[(y >> 3) * 128 + x] |= 1 << (y & 7);
    }
};

NIScreens.box = function(buf, x, y, w, h) {
    for (var i = 0; i < w; i++) {
        for (var j = 0; j < h; j++) {
            this.pixel(buf, x + i, y + j);
        }
    }
};

NIScreens.text = function(buf, x, y, size, str) {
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
NIScreens.show = function(sent, screen, buf) {
    for (var part = 0; part < 4; part++) {
        var report = new Uint8Array(264);
        report.set([0, 0, part * 2, 0, 128, 0, 2, 0]);
        // Inverted: dark text on a lit screen.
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

// Text centred on x.
NIScreens.centre = function(buf, x, y, size, str) {
    NIScreens.text(buf, x - Math.floor((str.length * 6 - 1) * size / 2), y, size, str);
};
// All lit before inverting, so the screen goes dark.
NIScreens.blank = function() {
    return new Uint8Array(1024).fill(0xFF);
};
