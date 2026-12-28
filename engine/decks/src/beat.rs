//! Tempo and first beat, for the test page. Loops need a beat length that is right
//! to a hundredth, and a tag only has whole numbers. It assumes one steady tempo;
//! the real grids come with the track analysis (#137).

use std::f64::consts::TAU;

use crate::Frame;

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Grid {
    /// Frames from one beat to the next.
    pub beat: f64,
    /// Frame of a beat near the start.
    pub first: f64,
}

/// How often the loudness is looked at, in Hz.
const LOOKS: f64 = 200.0;

/// `tag` is the tempo in the file, 0 when unknown. None when nothing repeats.
pub fn find(frames: &[Frame], rate: u32, tag: f64) -> Option<Grid> {
    let hop = f64::from(rate) / LOOKS;
    let hits = hits(frames, rate, hop);
    if hits.len() < (8.0 * LOOKS) as usize || hits.iter().all(|h| *h == 0.0) {
        return None;
    }
    // How strongly the hits repeat at a tempo, also counting halves and quarters.
    let strength =
        |bpm: f64| -> f64 { [1.0, 2.0, 4.0].iter().map(|times| turn(&hits, times * bpm / 60.0 / LOOKS).0).sum() };
    let best = |from: f64, to: f64, step: f64| -> f64 {
        let count = ((to - from) / step) as usize;
        let tried = (0..=count).map(|i| from + i as f64 * step).map(|bpm| (strength(bpm), bpm));
        tried.max_by(|a, b| a.0.total_cmp(&b.0)).expect("at least one").1
    };
    // One peak is as wide as one turn over the whole track.
    let width = 60.0 * LOOKS / hits.len() as f64;
    let (from, to) = if tag > 0.0 { (tag * 0.98, tag * 1.02) } else { (90.0, 180.0) };
    let rough = best(from, to, width / 4.0);
    let bpm = best(rough - width / 4.0, rough + width / 4.0, width / 200.0);
    let beat = 60.0 / bpm * f64::from(rate);

    // Where in the beat the hits fall.
    let looks = beat / hop;
    let sum =
        |phase: f64| -> f64 { (0..).map(|n| (phase + n as f64 * looks) as usize).map_while(|i| hits.get(i)).sum() };
    let steps = (looks * 4.0) as usize;
    let phase = (0..steps).map(|i| i as f64 / 4.0).max_by(|a, b| sum(*a).total_cmp(&sum(*b)))?;
    Some(Grid { beat, first: phase * hop })
}

/// How much louder the low end gets from one look to the next.
fn hits(frames: &[Frame], rate: u32, hop: f64) -> Vec<f64> {
    let smooth = 1.0 - (-TAU * 150.0 / f64::from(rate)).exp();
    let (mut low, mut before) = (0.0, 0.0);
    let mut out = Vec::with_capacity((frames.len() as f64 / hop) as usize + 1);
    let mut from = 0;
    while from < frames.len() {
        let to = (((out.len() + 1) as f64 * hop) as usize).min(frames.len());
        let mut energy = 0.0;
        for f in &frames[from..to] {
            low += smooth * (f64::from(f[0] + f[1]) / 2.0 - low);
            energy += low * low;
        }
        let level = (energy / (to - from) as f64).sqrt();
        out.push((level - before).max(0.0));
        before = level;
        from = to;
    }
    out
}

/// Length and angle of the hits at `turns` per look.
fn turn(hits: &[f64], turns: f64) -> (f64, f64) {
    let (sin, cos) = (TAU * turns).sin_cos();
    let (mut x, mut y, mut re, mut im) = (1.0, 0.0, 0.0, 0.0);
    for h in hits {
        re += h * x;
        im += h * y;
        (x, y) = (x * cos - y * sin, x * sin + y * cos);
    }
    (re.hypot(im), im.atan2(re))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn kicks(bpm: f64, first: f64, seconds: usize) -> Vec<Frame> {
        let beat = 44100.0 * 60.0 / bpm;
        (0..seconds * 44100)
            .map(|i| {
                let since = (i as f64 - first).rem_euclid(beat) / 44100.0;
                let quiet_hum = (TAU * 110.0 * i as f64 / 44100.0).sin() * 0.05;
                [((TAU * 55.0 * since).sin() * (-since * 20.0).exp() + quiet_hum) as f32; 2]
            })
            .collect()
    }

    #[test]
    fn finds_the_tempo_a_tag_rounds_away() {
        for (bpm, tag) in [(124.37, 124.0), (126.0, 126.0), (137.5, 0.0)] {
            let grid = find(&kicks(bpm, 7000.0, 180), 44100, tag).unwrap();
            let found = 60.0 * 44100.0 / grid.beat;
            assert!((found - bpm).abs() < 0.01, "{found} is not {bpm}");
            let off = (grid.first - 7000.0 + grid.beat / 2.0).rem_euclid(grid.beat) - grid.beat / 2.0;
            assert!(off.abs() < 441.0, "the beat is {off} frames off");
        }
    }

    #[test]
    fn silence_has_no_tempo() {
        assert_eq!(find(&vec![[0.0; 2]; 44100 * 10], 44100, 120.0), None);
    }
}
