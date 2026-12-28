//! Reads sound between two frames, with a windowed sinc. The same shape as in the
//! key lock listening test (tools/keylock-test/keylock.cpp).

use std::f64::consts::PI;

use crate::Frame;

/// Frames needed before and after the place that is read.
pub const HALF: usize = 32;
pub const TAPS: usize = 2 * HALF;
const STEPS: usize = 512;

pub struct Sinc {
    rows: Vec<[f32; TAPS]>,
}

/// The weights for one place between two frames.
pub type Weights = [f32; TAPS];

impl Default for Sinc {
    fn default() -> Self {
        Sinc::new(1.0)
    }
}

impl Sinc {
    /// `cutoff` below 1 also takes away what a lower sample rate cannot hold.
    pub fn new(cutoff: f64) -> Sinc {
        let row = |step: usize| {
            let part = step as f64 / STEPS as f64;
            let mut row = [0.0f32; TAPS];
            for (i, w) in row.iter_mut().enumerate() {
                let x = i as f64 - (HALF - 1) as f64 - part;
                let edge = x / HALF as f64;
                let window = bessel(10.0 * (1.0 - edge * edge).max(0.0).sqrt()) / bessel(10.0);
                let wave = if x == 0.0 { 1.0 } else { (PI * x * cutoff).sin() / (PI * x * cutoff) };
                *w = (wave * window * cutoff) as f32;
            }
            row
        };
        Sinc { rows: (0..=STEPS).map(row).collect() }
    }

    /// `part` is how far past a whole frame to read, from 0 up to 1.
    pub fn weights(&self, part: f64) -> Weights {
        let at = part * STEPS as f64;
        let step = (at as usize).min(STEPS - 1);
        let rest = (at - step as f64) as f32;
        let (a, b) = (&self.rows[step], &self.rows[step + 1]);
        std::array::from_fn(|i| a[i] + (b[i] - a[i]) * rest)
    }
}

/// `around` starts `HALF - 1` frames before the whole frame.
pub fn read(weights: &Weights, around: &[Frame; TAPS]) -> Frame {
    let mut sum = [0.0f32; 2];
    // In fours, so the compiler can use the processor's wide instructions.
    let mut lanes = [[0.0f32; 2]; 4];
    for (w, f) in weights.as_chunks::<4>().0.iter().zip(around.as_chunks::<4>().0) {
        for lane in 0..4 {
            lanes[lane][0] += w[lane] * f[lane][0];
            lanes[lane][1] += w[lane] * f[lane][1];
        }
    }
    for lane in lanes {
        sum[0] += lane[0];
        sum[1] += lane[1];
    }
    sum
}

fn bessel(x: f64) -> f64 {
    let (mut sum, mut term) = (1.0, 1.0);
    for i in 1..40 {
        term *= (x / 2.0 / f64::from(i)).powi(2);
        sum += term;
    }
    sum
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_tone_read_between_frames_is_the_tone() {
        let sinc = Sinc::default();
        let tone = |t: f64| (t * 0.9).sin(); // 6.3 kHz at 44.1
        for part in [0.0, 0.001, 0.25, 0.5, 0.9990234] {
            let around = std::array::from_fn(|i| [tone(1000.0 + i as f64) as f32; 2]);
            let got = read(&sinc.weights(part), &around)[0];
            let want = tone(1000.0 + (HALF - 1) as f64 + part) as f32;
            assert!((got - want).abs() < 2e-5, "{part}: {got} is not {want}");
        }
    }
}
