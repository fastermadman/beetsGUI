//! Columns of low, mid, high and peak, and their bytes.

use crate::{Analysis, Mp3Case};

pub const VERSION: u16 = 1;
pub const DETAIL_PER_SECOND: u64 = 150;
pub const OVERVIEW_COLUMNS: usize = 1000;
const MAGIC: &[u8; 4] = b"SGWV";
const HEADER: usize = 24;
/// Where low ends and high begins, in Hz.
const LOW_HZ: f32 = 250.0;
const HIGH_HZ: f32 = 2500.0;

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct Column {
    pub low: u8,
    pub mid: u8,
    pub high: u8,
    pub peak: u8,
}

#[derive(Debug, Clone, PartialEq)]
pub struct Waveform {
    pub sample_rate: u32,
    /// Length of the sound in samples per channel, from time zero.
    pub frames: u64,
    pub mp3_case: Option<Mp3Case>,
    pub columns: Vec<Column>,
}

impl Waveform {
    pub fn to_bytes(&self) -> Vec<u8> {
        let mut out = Vec::with_capacity(HEADER + self.columns.len() * 4);
        out.extend_from_slice(MAGIC);
        out.extend_from_slice(&VERSION.to_le_bytes());
        out.push(self.mp3_case.map_or(0, |c| c as u8));
        out.push(0);
        out.extend_from_slice(&self.sample_rate.to_le_bytes());
        out.extend_from_slice(&self.frames.to_le_bytes());
        out.extend_from_slice(&(self.columns.len() as u32).to_le_bytes());
        for c in &self.columns {
            out.extend_from_slice(&[c.low, c.mid, c.high, c.peak]);
        }
        out
    }

    pub fn from_bytes(bytes: &[u8]) -> Option<Waveform> {
        let head = bytes.get(..HEADER)?;
        if &head[..4] != MAGIC || u16::from_le_bytes(head[4..6].try_into().ok()?) != VERSION {
            return None;
        }
        let count = u32::from_le_bytes(head[20..24].try_into().ok()?) as usize;
        let body = &bytes[HEADER..];
        if body.len() != count.checked_mul(4)? {
            return None;
        }
        Some(Waveform {
            sample_rate: u32::from_le_bytes(head[8..12].try_into().ok()?),
            frames: u64::from_le_bytes(head[12..20].try_into().ok()?),
            mp3_case: Mp3Case::from_byte(head[6]),
            columns: body
                .as_chunks::<4>()
                .0
                .iter()
                .map(|c| Column { low: c[0], mid: c[1], high: c[2], peak: c[3] })
                .collect(),
        })
    }
}

/// Second-order Butterworth filter.
#[derive(Clone, Copy)]
struct Filter {
    b: [f32; 3],
    a: [f32; 2],
    z: [f32; 2],
}

impl Filter {
    fn new(hz: f32, rate: u32, high_pass: bool) -> Filter {
        let w = std::f32::consts::TAU * (hz / rate as f32).min(0.49);
        let (sin, cos) = w.sin_cos();
        let alpha = sin / std::f32::consts::SQRT_2;
        let a0 = 1.0 + alpha;
        let edge = if high_pass { (1.0 + cos) / 2.0 } else { (1.0 - cos) / 2.0 };
        let middle = if high_pass { -(1.0 + cos) } else { 1.0 - cos };
        Filter { b: [edge / a0, middle / a0, edge / a0], a: [-2.0 * cos / a0, (1.0 - alpha) / a0], z: [0.0; 2] }
    }

    fn run(&mut self, x: f32) -> f32 {
        let y = self.b[0] * x + self.z[0];
        self.z[0] = self.b[1] * x - self.a[0] * y + self.z[1];
        self.z[1] = self.b[2] * x - self.a[1] * y;
        // Numbers close to zero are very slow to compute with, and silence makes them.
        for z in &mut self.z {
            if z.abs() < 1e-20 {
                *z = 0.0;
            }
        }
        y
    }
}

/// One 150th of a second, not yet rounded.
#[derive(Clone, Copy, Default)]
struct Bin {
    square: [f32; 3],
    count: u32,
    peak: f32,
}

/// Takes the sound bit by bit and ends as both waveforms.
pub struct Builder {
    rate: u32,
    frames: u64,
    low: Filter,
    mid: [Filter; 2],
    high: Filter,
    bins: Vec<Bin>,
    bin_end: u64,
}

impl Builder {
    pub fn new(rate: u32) -> Builder {
        Builder {
            rate,
            frames: 0,
            low: Filter::new(LOW_HZ, rate, false),
            mid: [Filter::new(LOW_HZ, rate, true), Filter::new(HIGH_HZ, rate, false)],
            high: Filter::new(HIGH_HZ, rate, true),
            bins: Vec::new(),
            bin_end: 0,
        }
    }

    pub fn push(&mut self, interleaved: &[f32], channels: usize) {
        for frame in interleaved.chunks_exact(channels) {
            // Bin i starts at sample i * rate / 150, so that the bins never drift.
            if self.frames >= self.bin_end {
                self.bins.push(Bin::default());
                self.bin_end = (self.bins.len() as u64 * u64::from(self.rate)).div_ceil(DETAIL_PER_SECOND);
            }
            let mono = frame.iter().sum::<f32>() / channels as f32;
            let peak = frame.iter().fold(0.0f32, |m, s| m.max(s.abs()));
            let low = self.low.run(mono);
            let mid = self.mid[0].run(mono);
            let mid = self.mid[1].run(mid);
            let high = self.high.run(mono);
            let bin = self.bins.last_mut().expect("pushed above");
            for (sum, band) in bin.square.iter_mut().zip([low, mid, high]) {
                *sum += band * band;
            }
            bin.count += 1;
            bin.peak = bin.peak.max(peak);
            self.frames += 1;
        }
    }

    pub fn finish(self, mp3_case: Option<Mp3Case>) -> Option<Analysis> {
        if self.bins.is_empty() {
            return None;
        }
        let wave = |columns| Waveform { sample_rate: self.rate, frames: self.frames, mp3_case, columns };
        // A file shorter than 1,000 bins keeps one column per bin.
        let n = self.bins.len();
        let width = n.min(OVERVIEW_COLUMNS);
        let overview = (0..width).map(|i| column(&self.bins[i * n / width..(i + 1) * n / width])).collect();
        let detail = self.bins.iter().map(|b| column(std::slice::from_ref(b))).collect();
        Some(Analysis { overview: wave(overview), detail: wave(detail) })
    }
}

/// Loudness is stored as its square root, which keeps quiet parts apart in one byte.
fn byte(level: f32) -> u8 {
    (level.clamp(0.0, 1.0).sqrt() * 255.0).round() as u8
}

fn column(bins: &[Bin]) -> Column {
    let count: u32 = bins.iter().map(|b| b.count).sum();
    let rms = |band: usize| byte((bins.iter().map(|b| b.square[band]).sum::<f32>() / count.max(1) as f32).sqrt());
    Column { low: rms(0), mid: rms(1), high: rms(2), peak: byte(bins.iter().fold(0.0, |m, b| m.max(b.peak))) }
}
