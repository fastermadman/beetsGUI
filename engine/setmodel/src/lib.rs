//! What a Segue set is (#211). Design: docs/design/set-model.md.
//!
//! A set says *what follows what*, never when. Every place and length is
//! counted in the track's own steps. Where things land in the mix is worked
//! out by [`Timeline`] from the set and the grids, like a cell in a
//! spreadsheet, so an edit never has positions to correct.
//!
//! * [`set`]: the objects. * [`edit`]: everything you can do to a set.
//! * [`grid`]: warp markers and metres. * [`timeline`]: the ripple rules.
//! * [`store`]: `sets.db`, undo and versions.
//!
//! Nothing here may run on the audio thread: it allocates, and the store
//! waits for the disk.

pub mod edit;
pub mod grid;
pub mod set;
pub mod store;
pub mod timeline;

pub use edit::Edit;
pub use grid::{Grid, Grids, Marker, Metre};
pub use set::*;
pub use store::Store;
pub use timeline::{Fit, Problem, Timeline};

/// A place or length in music. 960 to a step (an eighth note), so halves,
/// triplets and quintuplets are whole numbers and nothing drifts.
pub type Ticks = i64;
pub const STEP: Ticks = 960;

/// Whole steps as ticks.
pub const fn steps(n: i64) -> Ticks {
    n * STEP
}

/// A message code, never a sentence: the interface owns the words (as in
/// `seguedb.py`).
#[derive(Debug)]
pub enum Error {
    /// The set can't be changed that way. Nothing was changed.
    Refused(&'static str),
    /// `sets.db` was last opened by a newer version of the app.
    TooNew {
        found: i64,
        known: i64,
    },
    NotFound(&'static str),
    Db(rusqlite::Error),
    Json(serde_json::Error),
}

pub type Result<T> = std::result::Result<T, Error>;

impl Error {
    pub fn code(&self) -> &'static str {
        match self {
            Error::Refused(code) | Error::NotFound(code) => code,
            Error::TooNew { .. } => "error.db_too_new",
            Error::Db(_) => "error.db",
            Error::Json(_) => "error.db_content",
        }
    }
}

impl std::fmt::Display for Error {
    fn fmt(&self, f: &mut std::fmt::Formatter) -> std::fmt::Result {
        match self {
            Error::Db(e) => write!(f, "{}: {e}", self.code()),
            Error::Json(e) => write!(f, "{}: {e}", self.code()),
            Error::TooNew { found, known } => {
                write!(f, "{}: found {found}, known {known}", self.code())
            }
            _ => f.write_str(self.code()),
        }
    }
}

impl std::error::Error for Error {}

impl From<rusqlite::Error> for Error {
    fn from(e: rusqlite::Error) -> Self {
        Error::Db(e)
    }
}

impl From<serde_json::Error> for Error {
    fn from(e: serde_json::Error) -> Self {
        Error::Json(e)
    }
}
