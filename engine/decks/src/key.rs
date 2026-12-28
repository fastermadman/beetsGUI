//! Key lock: moves the pitch back to where it was, so that only the tempo changes.
//! Runs on the helper, never on the sound card's thread.

use stretch::Stretch;

use crate::Frame;

/// Frames made at a time.
pub const CHUNK: usize = 256;

pub struct Corrector {
    stretch: Stretch,
    /// Frames it must hear before a place, and after it.
    before: usize,
    ahead: usize,
    warm: usize,
    /// The next frame it wants to hear.
    fed: i64,
    input: Vec<Frame>,
    waste: Vec<Frame>,
}

impl Corrector {
    pub fn new(rate: u32) -> Corrector {
        let stretch = Stretch::new(rate);
        let (before, ahead) = (stretch.output_latency(), stretch.input_latency());
        // Its window (0.12 s) and one step (0.03 s): all that it can remember.
        let warm = rate as usize * 15 / 100 + 1;
        Corrector { stretch, before, ahead, warm, fed: 0, input: Vec::new(), waste: Vec::new() }
    }

    /// Frames between what it has heard and what it can give.
    pub fn latency(&self) -> i64 {
        (self.before + self.ahead) as i64
    }

    pub fn fed(&self) -> i64 {
        self.fed
    }

    fn hear(&mut self, count: usize, source: &impl Fn(i64) -> Frame) {
        self.input.clear();
        self.input.extend((self.fed..self.fed + count as i64).map(source));
        self.fed += count as i64;
    }

    /// Gets ready to give the sound from `at` on. It hears what comes before that
    /// place, although nobody has played it: it is in memory.
    pub fn start(&mut self, at: i64, pitch: f64, source: &impl Fn(i64) -> Frame) {
        self.stretch.reset();
        self.stretch.pitch(pitch as f32);
        self.fed = at + self.ahead as i64 - self.warm as i64;
        self.hear(self.warm, source);
        self.stretch.seek(&self.input);
        self.hear(self.before, source);
        self.waste.resize(self.before, [0.0; 2]);
        self.stretch.process(&self.input, &mut self.waste);
    }

    /// The next frames.
    pub fn next(&mut self, pitch: f64, source: &impl Fn(i64) -> Frame) -> [Frame; CHUNK] {
        self.stretch.pitch(pitch as f32);
        self.hear(CHUNK, source);
        let mut out = [[0.0f32; 2]; CHUNK];
        self.stretch.process(&self.input, &mut out);
        out
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn what_it_gives_belongs_to_the_place_asked_for() {
        // A click and a tone: with no change of pitch both come back where they were.
        let place = 20_000;
        let source = |i: i64| {
            let click = if (0..40).contains(&(i - place - 600)) { 0.7 } else { 0.0 };
            [click + 0.2 * (i as f32 * 0.03).sin(); 2]
        };
        let mut corrector = Corrector::new(44100);
        corrector.start(place, 1.0, &source);
        let got: Vec<Frame> = (0..8).flat_map(|_| corrector.next(1.0, &source)).collect();
        for (i, frame) in got.iter().enumerate() {
            let want = source(place + i as i64)[0];
            assert!((frame[0] - want).abs() < 0.02, "{i}: {} is not {want}", frame[0]);
        }
    }
}
