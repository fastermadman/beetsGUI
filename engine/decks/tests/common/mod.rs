//! The two threads taking turns, without a sound card: one buffer, then the helper.
#![allow(dead_code)] // each test file uses its own part

use std::sync::Arc;

use decks::Frame;
use decks::beat::Grid;
use decks::messages::Command;
use decks::mixer::{Mixer, pair};
use decks::planner::{Ask, Planner};
use decks::sound::{Health, now};
use decks::track::Track;

pub const RATE: u32 = 44_100;
pub const BUFFER: usize = 256;
/// 120 beats a minute.
pub const BEAT: i64 = 22_050;

pub struct Rig {
    pub mixer: Mixer,
    pub planner: Planner,
}

pub fn track(seconds: usize, sound: impl Fn(i64) -> f32) -> Track {
    let frames = (0..seconds as i64 * i64::from(RATE)).map(|i| [sound(i), -sound(i) / 2.0]).collect();
    Track { frames, grid: Some(Grid { beat: BEAT as f64, first: 0.0 }) }
}

/// A sound in which every place differs from every other.
pub fn noise(i: i64) -> f32 {
    let x = (i as u64).wrapping_mul(0x9e37_79b9_7f4a_7c15);
    ((x ^ (x >> 29)).wrapping_mul(0xbf58_476d_1ce4_e5b9) >> 40) as f32 / (1u64 << 24) as f32 - 0.5
}

impl Rig {
    /// The track is on deck 0 and stands at its start.
    pub fn new(track: Track) -> Rig {
        let (mixer, lines) = pair(RATE);
        let mut rig = Rig { mixer, planner: Planner::new(RATE, lines, Arc::new(Health::default()), String::new()) };
        rig.load(0, track);
        rig
    }

    pub fn load(&mut self, deck: usize, track: Track) {
        let path = format!("{deck}");
        self.ask(Command::Load { deck, path: path.clone(), bpm: 0.0 });
        self.planner.ask(Ask::Loaded { deck, path, result: Ok(track) });
        self.play(8 * BUFFER);
        assert!(self.planner.deck_ready(deck));
    }

    pub fn ask(&mut self, command: Command) {
        self.planner.ask(Ask::Command(command, now()));
    }

    /// The next frames, at the level of the file.
    pub fn play(&mut self, frames: usize) -> Vec<Frame> {
        let mut out = vec![[0.0; 2]; frames.next_multiple_of(BUFFER)];
        for buffer in out.chunks_mut(BUFFER) {
            self.mixer.fill(buffer, now());
            self.planner.tick();
        }
        for frame in &mut out {
            *frame = [frame[0] * 2.0, frame[1] * 2.0];
        }
        out
    }

    /// Nothing came late and key lock was never missing.
    #[track_caller]
    pub fn all_in_time(&self) {
        let sound = self.planner.state().sound;
        assert_eq!((sound.late, sound.missing), (0, 0));
    }
}
