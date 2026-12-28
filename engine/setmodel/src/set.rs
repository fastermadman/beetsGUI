//! The objects. All of them are plain data: what they mean in time is in
//! `timeline.rs`, and how they change is in `edit.rs`.
//!
//! New fields need `#[serde(default)]`, so sets saved earlier still open.

use serde::{Deserialize, Serialize};

use crate::{Edit, Ticks};

pub type PlaceId = u32;

#[derive(Clone, Debug, Default, PartialEq, Serialize, Deserialize)]
pub struct Set {
    pub name: String,
    #[serde(default)]
    pub note: String,
    pub tempo: SetTempo,
    pub places: Vec<Place>,
    #[serde(default)]
    pub layers: Vec<Layer>,
    /// Rejected in this set, so not suggested again here.
    #[serde(default)]
    pub passed_over: Vec<Track>,
    /// The next place id. Ids are never used twice in a set.
    pub next_id: PlaceId,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum SetTempo {
    /// Each track at its own speed. Tempo moves only around joins.
    #[default]
    Own,
    /// One tempo throughout, in quarter notes per minute.
    Fixed(f64),
}

/// A track by its identity in `segue.db`. The rest is there so a place still
/// says what it holds when the file, the drive or `segue.db` is gone.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Track {
    pub uid: String,
    pub artist: String,
    pub title: String,
    #[serde(default)]
    pub audio_sig: Option<String>,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Place {
    pub id: PlaceId,
    /// None is a gap on purpose: silence, as long as its parts say.
    pub track: Option<Track>,
    /// What is played, in order. Never empty.
    pub parts: Vec<Part>,
    /// How this place meets the one before. None: it starts when that one has
    /// played all its parts. Kept but not used on the first place.
    pub enter: Option<Join>,
    /// Other tracks waiting here, each with its own join from this place.
    #[serde(default)]
    pub ways_out: Vec<WayOut>,
    #[serde(default)]
    pub note: String,
    /// The place stays here: steps into the mix, counted in the leading
    /// tracks. See `Timeline::position_at` for "this one at midnight".
    #[serde(default)]
    pub pinned: Option<Ticks>,
    /// Belongs together with the next place: they move as one.
    #[serde(default)]
    pub keep_with_next: bool,
}

/// A stretch of the track's own music. A loop is `times` > 1.
#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
pub struct Part {
    pub from: Ticks,
    pub length: Ticks,
    pub times: u32,
}

impl Part {
    pub fn end(&self) -> Ticks {
        self.from + self.length
    }
}

/// `a_at` in the track before meets `b_at` in this one.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Join {
    pub a_at: Ticks,
    pub b_at: Ticks,
    /// How much of A's music still plays after B has entered. Rounds of a
    /// loop in that stretch come on top. 0 is a cut.
    pub length: Ticks,
    #[serde(default)]
    pub matching: Match,
    #[serde(default)]
    pub tempo: JoinTempo,
    #[serde(default)]
    pub lanes: Vec<Lane>,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Match {
    /// Kicks together, whatever the time signatures.
    #[default]
    Beat,
    /// The eighth notes run on evenly while the beat changes.
    Step,
}

/// B follows A while A plays, then returns to its own speed.
#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
pub struct JoinTempo {
    pub pace: Pace,
    /// How much of B's music the way back to its own speed takes.
    pub glide: Ticks,
}

impl Default for JoinTempo {
    fn default() -> Self {
        // Eight bars of 4/4: a 3 % move is then too slow to notice as a jump.
        JoinTempo { pace: Pace::Same, glide: crate::steps(64) }
    }
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Pace {
    #[default]
    Same,
    /// One beat of B to two of A.
    Half,
    /// Two beats of B to one of A.
    Double,
}

impl Pace {
    pub(crate) fn b_per_a(self) -> f64 {
        match self {
            Pace::Same => 1.0,
            Pace::Half => 0.5,
            Pace::Double => 2.0,
        }
    }
}

/// How one control moves through a join.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Lane {
    pub control: Control,
    /// Grey or white on the screen.
    pub drawn_by: DrawnBy,
    pub points: Vec<Point>,
}

/// Counted from the start of the join in A's steps, so it moves with the join.
#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
pub struct Point {
    pub at: Ticks,
    /// 0 to 1, as on the hardware. EQ and filter are flat at 0.5.
    pub value: f64,
}

#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum DrawnBy {
    Plan,
    Hand,
}

#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
pub struct Control {
    pub deck: Deck,
    pub knob: Knob,
}

#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Deck {
    A,
    B,
}

#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Knob {
    Volume,
    Low,
    Mid,
    High,
    Filter,
}

/// Another track that could follow. `join.a_at` is in the place it waits at.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct WayOut {
    pub track: Track,
    pub parts: Vec<Part>,
    pub join: Join,
}

/// A pad sound laid over the set. It hangs on a place in the music, so it
/// moves with it.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Layer {
    pub sound: Sound,
    pub place: PlaceId,
    pub at: Ticks,
    pub times: u32,
}

/// A reference to bars of a track, never a copied file.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Sound {
    pub track: Track,
    pub from: Ticks,
    pub length: Ticks,
    #[serde(default)]
    pub band: Band,
}

#[derive(Clone, Copy, Debug, Default, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Band {
    #[default]
    All,
    Low,
    Mid,
    High,
}

/// One thing your hands did in a take, placed in the music: `played` counts
/// everything the place has played, rounds included.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct TakeEvent {
    pub place: PlaceId,
    pub played: Ticks,
    pub did: Did,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Did {
    Moved {
        control: Control,
        value: f64,
    },
    /// A loop or any other change to the set, the same edit as on the timeline.
    Edited(Box<Edit>),
    Jumped {
        to: Ticks,
    },
}
