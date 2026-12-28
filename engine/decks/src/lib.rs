//! Segue's sound: two decks with key lock, loops, jumps and nudge (engine tests 4
//! and 6 in docs/design/build-plan.md, and the start of the engine in #212).
//!
//! Two threads share the work, and one rule keeps the music going: the sound
//! card's thread never waits.
//!
//! - [`mixer`] runs on the sound card's thread. It only reads: the track from
//!   memory, and corrected sound that is already made.
//! - [`planner`] is the helper. It knows where each deck goes next, and makes the
//!   key-locked sound a little ahead of time. When it is late, that deck's pitch
//!   follows its tempo for a moment. The music does not stop.
//!
//! Two ways to count frames are used throughout. A *file* frame is a place in the
//! track. A *tape* frame counts what has been played, as if the deck recorded
//! itself: it only goes up, whatever loops and jumps do. `file = tape + shift`,
//! and a loop or a jump is a change of `shift`, called a seam.

pub mod beat;
pub mod door;
pub mod key;
pub mod messages;
pub mod mixer;
pub mod planner;
pub mod run;
pub mod sinc;
pub mod sound;
pub mod track;

/// One moment of stereo sound.
pub type Frame = [f32; 2];

/// Frames in the 5 ms it takes to go from one place to another.
pub fn fade(rate: u32) -> i64 {
    i64::from(rate) / 200
}
