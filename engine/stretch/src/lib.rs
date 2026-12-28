//! Signalsmith Stretch (<https://github.com/Signalsmith-Audio/signalsmith-stretch>,
//! MIT) as a pitch shifter for stereo sound.
//!
//! `vendor/` holds version 1.3.2 (commit 88061fd) and its helper library (commit
//! 7bb1c8f), the same as in the key lock listening test (#209), with one change,
//! marked "Segue:" in the file: upstream plays deep notes up to 1 Hz sharp. The
//! test below fails without it.

use std::ffi::c_int;

#[repr(C)]
struct Raw {
    _private: [u8; 0],
}

unsafe extern "C" {
    fn stretch_new(rate: f32) -> *mut Raw;
    fn stretch_free(s: *mut Raw);
    fn stretch_reset(s: *mut Raw);
    fn stretch_input_latency(s: *const Raw) -> c_int;
    fn stretch_output_latency(s: *const Raw) -> c_int;
    fn stretch_pitch(s: *mut Raw, factor: f32);
    fn stretch_seek(s: *mut Raw, input: *const f32, frames: c_int);
    fn stretch_process(s: *mut Raw, input: *const f32, output: *mut f32, frames: c_int);
}

pub struct Stretch(*mut Raw);

// SAFETY: nothing in it belongs to one thread, and only `&mut self` changes it.
unsafe impl Send for Stretch {}

// SAFETY for all below: the pointer comes from `stretch_new` and is freed once, and
// the lengths are those of the slices.
impl Stretch {
    pub fn new(rate: u32) -> Stretch {
        Stretch(unsafe { stretch_new(rate as f32) })
    }

    pub fn reset(&mut self) {
        unsafe { stretch_reset(self.0) }
    }

    /// Frames it must hear after a place, before it can give that place.
    pub fn input_latency(&self) -> usize {
        unsafe { stretch_input_latency(self.0) as usize }
    }

    /// Frames it still gives of what came before.
    pub fn output_latency(&self) -> usize {
        unsafe { stretch_output_latency(self.0) as usize }
    }

    /// 2.0 is an octave up.
    pub fn pitch(&mut self, factor: f32) {
        unsafe { stretch_pitch(self.0, factor) }
    }

    /// Hears what came before, without giving anything.
    pub fn seek(&mut self, input: &[[f32; 2]]) {
        unsafe { stretch_seek(self.0, input.as_ptr().cast(), input.len() as c_int) }
    }

    pub fn process(&mut self, input: &[[f32; 2]], output: &mut [[f32; 2]]) {
        assert_eq!(input.len(), output.len());
        unsafe { stretch_process(self.0, input.as_ptr().cast(), output.as_mut_ptr().cast(), input.len() as c_int) }
    }
}

impl Drop for Stretch {
    fn drop(&mut self) {
        unsafe { stretch_free(self.0) }
    }
}

#[cfg(test)]
mod tests {
    use std::f64::consts::TAU;

    use super::*;

    /// The angle of the sound at `hz`, over `len` frames from `from`.
    fn angle(out: &[[f32; 2]], hz: f64, from: usize, len: usize) -> f64 {
        let (mut re, mut im) = (0.0, 0.0);
        for (i, frame) in out[from..from + len].iter().enumerate() {
            let (sin, cos) = (TAU * hz * (from + i) as f64 / 44100.0).sin_cos();
            let window = 0.5 - 0.5 * (TAU * i as f64 / len as f64).cos();
            re += f64::from(frame[0]) * cos * window;
            im -= f64::from(frame[0]) * sin * window;
        }
        im.atan2(re)
    }

    #[test]
    fn bass_is_in_tune() {
        for tempo in [1.06, 1.02, 0.96] {
            for hz in [41.2, 55.0, 82.4, 110.0, 440.0] {
                let mut stretch = Stretch::new(44100);
                stretch.pitch(1.0 / tempo as f32);
                let tone = |i: usize| [(TAU * hz * i as f64 / 44100.0).sin() as f32 * 0.5; 2];
                let input: Vec<_> = (0..66150).map(tone).collect();
                let mut out = vec![[0.0; 2]; input.len()];
                for (i, o) in input.chunks(256).zip(out.chunks_mut(256)) {
                    stretch.process(i, o);
                }
                let (want, step) = (hz / tempo, 8820);
                let turned = angle(&out, want, 30000, 17640) - angle(&out, want, 30000 - step, 17640);
                let off = (turned / TAU - (turned / TAU).round()) * 44100.0 / step as f64;
                let cents = 1200.0 * ((want + off) / want).log2();
                assert!(cents.abs() < 1.5, "{hz} Hz at {tempo}: {cents:.1} cents off");
            }
        }
    }
}
