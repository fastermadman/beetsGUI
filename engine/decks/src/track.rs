//! A track, decoded into memory before it is needed, so that a drive can be pulled
//! out while it plays (about 130 MB for six minutes).

use std::path::Path;

use crate::Frame;
use crate::beat::{self, Grid};
use crate::sinc::{self, HALF, Sinc, TAPS};

pub struct Track {
    /// At the sound card's rate.
    pub frames: Vec<Frame>,
    pub grid: Option<Grid>,
}

impl Track {
    /// Silence outside the track.
    pub fn frame(&self, at: i64) -> Frame {
        usize::try_from(at).ok().and_then(|i| self.frames.get(i)).copied().unwrap_or_default()
    }

    /// The frames that `sinc::read` needs for the place just after `at`.
    pub fn around(&self, at: i64) -> [Frame; TAPS] {
        let first = at - (HALF as i64 - 1);
        match usize::try_from(first).ok().and_then(|i| self.frames.get(i..i + TAPS)) {
            Some(all) => all.try_into().expect("TAPS frames"),
            None => std::array::from_fn(|i| self.frame(first + i as i64)),
        }
    }
}

/// The track at `rate`, and its waveform in detail (contracts/waveform.md).
/// `bpm` is what the file's tag says, 0 when unknown.
pub fn load(path: &Path, rate: u32, bpm: f64) -> Result<(Track, Vec<u8>), String> {
    let mut frames: Vec<Frame> = Vec::new();
    let mut builder: Option<peaks::Builder> = None;
    let mut own_rate = rate;
    let case = peaks::decode(path, |r, samples, channels| {
        own_rate = r;
        builder.get_or_insert_with(|| peaks::Builder::new(r)).push(samples, channels);
        let right = usize::from(channels > 1);
        frames.extend(samples.chunks_exact(channels).map(|f| [f[0], f[right]]));
    })?;
    let wave = builder.and_then(|b| b.finish(case)).ok_or("no sound in the file")?.detail.to_bytes();
    if own_rate != rate {
        frames = at_rate(&frames, own_rate, rate);
    }
    let grid = beat::find(&frames, rate, bpm);
    Ok((Track { frames, grid }, wave))
}

fn at_rate(frames: &[Frame], from: u32, to: u32) -> Vec<Frame> {
    let step = f64::from(from) / f64::from(to);
    let sinc = Sinc::new((1.0 / step).min(1.0));
    let source = Track { frames: frames.to_vec(), grid: None };
    (0..(frames.len() as f64 / step).round() as u64)
        .map(|i| {
            let at = i as f64 * step;
            sinc::read(&sinc.weights(at.fract()), &source.around(at as i64))
        })
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn another_rate_keeps_the_tone() {
        let tone = |i: usize, rate: f64| (std::f64::consts::TAU * 1000.0 * i as f64 / rate).sin() as f32;
        let at_48: Vec<Frame> = (0..48000).map(|i| [tone(i, 48000.0); 2]).collect();
        let got = at_rate(&at_48, 48000, 44100);
        assert_eq!(got.len(), 44100);
        for i in (100..44000).step_by(97) {
            assert!((got[i][0] - tone(i, 44100.0)).abs() < 1e-3, "{i}");
        }
    }
}
