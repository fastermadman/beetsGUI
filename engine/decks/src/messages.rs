//! What the page and the engine say to each other: contracts/engine_command.schema.json
//! and contracts/engine_state.schema.json. A test reads the examples there.

use serde::{Deserialize, Serialize};

#[derive(Debug, Clone, PartialEq, Deserialize)]
#[serde(tag = "do", rename_all = "snake_case")]
pub enum Command {
    Load {
        deck: usize,
        path: String,
        /// The tempo in the file's tag, 0 when unknown.
        #[serde(default)]
        bpm: f64,
    },
    Play {
        deck: usize,
    },
    Cue {
        deck: usize,
    },
    /// `beats` 0 turns the loop off. Another size changes the one that is on.
    Loop {
        deck: usize,
        beats: f64,
    },
    /// Forwards, or backwards when negative. A loop moves along.
    Jump {
        deck: usize,
        beats: f64,
    },
    Nudge {
        deck: usize,
        ms: f64,
    },
    /// 1.04 is 4 % faster.
    Tempo {
        deck: usize,
        tempo: f64,
    },
    KeyLock {
        on: bool,
    },
    /// Loops and jumps start on a beat.
    Snap {
        on: bool,
    },
    /// Key lock hears a loop as one long sound, instead of starting afresh each round.
    Through {
        on: bool,
    },
    /// Start the figures again.
    Clear,
}

#[derive(Debug, Clone, PartialEq, Serialize, Deserialize)]
pub struct State {
    pub decks: Vec<DeckState>,
    pub sound: SoundState,
    pub key_lock: bool,
    pub snap: bool,
    pub through: bool,
}

#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
pub struct DeckState {
    /// The file on the deck, or on its way.
    pub path: Option<String>,
    pub loading: bool,
    /// Why the file could not be loaded.
    pub failed: Option<String>,
    /// Seconds.
    pub length: f64,
    /// Seconds into the track that is heard at this moment.
    pub at: f64,
    pub playing: bool,
    pub tempo: f64,
    /// Measured in the track, before `tempo`.
    pub bpm: Option<f64>,
    /// Seconds.
    pub loop_from: Option<f64>,
    pub loop_to: Option<f64>,
    pub loop_beats: f64,
    pub cue: f64,
}

#[derive(Debug, Clone, Default, PartialEq, Serialize, Deserialize)]
pub struct SoundState {
    pub device: String,
    pub rate: u32,
    /// Frames in a buffer.
    pub buffer: u32,
    /// Seconds since the figures began.
    pub seconds: f64,
    /// ms the slowest buffer took, and how many took more than half their time.
    pub slowest: f64,
    pub slow: u64,
    /// Times the sound card was given nothing to play.
    pub dropouts: u64,
    /// Changes of place that were made ready, the slowest in ms, and how many took over 2.9 ms.
    pub ready: u64,
    pub ready_slowest: f64,
    pub ready_slow: u64,
    /// Changes that came after their moment, and times the pitch followed the tempo.
    pub late: u32,
    pub missing: u32,
}
