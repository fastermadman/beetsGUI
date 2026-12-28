//! `sets.db`: every set, every step back, every version.
//!
//! It works like version control. Places, grids and the outline of a set are
//! stored once under the hash of their content, and never changed. A step in
//! the history points at an outline, so undo moves a pointer, a version is a
//! pointer that stays, and an edit to one place writes one place.
//!
//! Every edit is saved when `edit` returns. The set and its history are
//! written in one transaction, so a killed process loses nothing it reported
//! as done and never leaves half an edit.
//!
//! `saved_at` is the date something was saved. No column or field says when
//! something is heard: that is always worked out by `Timeline`.

use std::path::Path;
use std::time::{Duration, SystemTime, UNIX_EPOCH};

use rusqlite::{Connection, OptionalExtension, Transaction, TransactionBehavior, params};
use serde::{Deserialize, Serialize, de::DeserializeOwned};
use sha2::{Digest, Sha256};

use crate::{Edit, Error, Grid, Grids, Layer, Place, PlaceId, Result, Set, SetTempo, TakeEvent, Track};

pub const FILENAME: &str = "sets.db";

/// Add the next one; never edit one that has shipped.
const MIGRATIONS: &[&str] = &["
    CREATE TABLE objects (
        hash        TEXT PRIMARY KEY,
        body        TEXT NOT NULL
    ) WITHOUT ROWID;
    CREATE TABLE sets (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        head        INTEGER NOT NULL,       -- the step in history you are at
        copied_from INTEGER REFERENCES sets(id),
        saved_at    INTEGER NOT NULL
    );
    CREATE TABLE history (
        set_id      INTEGER NOT NULL REFERENCES sets(id),
        step        INTEGER NOT NULL,
        outline     TEXT NOT NULL REFERENCES objects(hash),
        code        TEXT NOT NULL,          -- what was done, as a message code
        gesture     TEXT,                   -- edits of one drag share a step
        PRIMARY KEY (set_id, step)
    ) WITHOUT ROWID;
    CREATE TABLE versions (
        id          INTEGER PRIMARY KEY AUTOINCREMENT,
        set_id      INTEGER NOT NULL REFERENCES sets(id),
        kind        TEXT NOT NULL CHECK (kind IN ('named', 'bounce', 'take', 'gig')),
        name        TEXT NOT NULL,
        outline     TEXT NOT NULL REFERENCES objects(hash),
        saved_at    INTEGER NOT NULL
    );
    CREATE INDEX versions_set ON versions(set_id);
    CREATE TABLE version_grids (
        version_id  INTEGER NOT NULL REFERENCES versions(id),
        track_uid   TEXT NOT NULL,
        grid        TEXT NOT NULL REFERENCES objects(hash),
        PRIMARY KEY (version_id, track_uid)
    ) WITHOUT ROWID;
    -- A take is the version it was played from, and what your hands did.
    CREATE TABLE take_events (
        version_id  INTEGER NOT NULL REFERENCES versions(id),
        seq         INTEGER NOT NULL,
        body        TEXT NOT NULL,
        PRIMARY KEY (version_id, seq)
    ) WITHOUT ROWID;
"];

/// A set with its places taken out and named by hash.
#[derive(Serialize, Deserialize)]
struct Outline {
    name: String,
    note: String,
    tempo: SetTempo,
    places: Vec<String>,
    layers: Vec<Layer>,
    passed_over: Vec<Track>,
    next_id: PlaceId,
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Kind {
    Named,
    Bounce,
    Take,
    Gig,
}

impl Kind {
    fn as_str(self) -> &'static str {
        match self {
            Kind::Named => "named",
            Kind::Bounce => "bounce",
            Kind::Take => "take",
            Kind::Gig => "gig",
        }
    }
}

#[derive(Clone, Debug, PartialEq)]
pub struct SetInfo {
    pub id: i64,
    pub name: String,
    pub copied_from: Option<i64>,
    pub saved_at: i64,
}

#[derive(Clone, Debug, PartialEq)]
pub struct VersionInfo {
    pub id: i64,
    pub kind: String,
    pub name: String,
    pub saved_at: i64,
}

pub struct Store {
    con: Connection,
}

fn now_ms() -> i64 {
    SystemTime::now().duration_since(UNIX_EPOCH).map_or(0, |d| d.as_millis() as i64)
}

impl Store {
    /// Open or create the database. The caller chooses the folder; nothing
    /// here knows where the user's real data is.
    pub fn open(path: &Path) -> Result<Store> {
        Store::open_with(path, MIGRATIONS)
    }

    fn open_with(path: &Path, migrations: &[&str]) -> Result<Store> {
        let mut con = Connection::open(path)?;
        // The window and the engine may both have it open.
        con.busy_timeout(Duration::from_secs(30))?;
        let known = migrations.len() as i64;
        let version = |con: &Connection| con.query_row("PRAGMA user_version", [], |r| r.get::<_, i64>(0));
        let found = version(&con)?;
        if found > known {
            return Err(Error::TooNew { found, known });
        }
        con.pragma_update(None, "journal_mode", "WAL")?;
        // On a Mac, only a full fsync survives the power going.
        con.pragma_update(None, "synchronous", "FULL")?;
        con.pragma_update(None, "fullfsync", true)?;
        con.pragma_update(None, "foreign_keys", true)?;
        if 0 < found && found < known {
            back_up(&con, path, found)?;
        }
        for (i, sql) in migrations.iter().enumerate() {
            let tx = con.transaction_with_behavior(TransactionBehavior::Immediate)?;
            // Read again under the write lock: another process may have won.
            if version(&tx)? == i as i64 {
                tx.execute_batch(sql)?;
                tx.pragma_update(None, "user_version", i as i64 + 1)?;
                tx.commit()?;
            }
        }
        Ok(Store { con })
    }

    fn write(&mut self) -> Result<Transaction<'_>> {
        // Take the lock before reading, so two windows can't both build on
        // the same step and lose one edit.
        Ok(self.con.transaction_with_behavior(TransactionBehavior::Immediate)?)
    }

    // ── Sets ─────────────────────────────────────────────────────────────

    pub fn create(&mut self, set: &Set) -> Result<i64> {
        let tx = self.write()?;
        let outline = put_set(&tx, set)?;
        let id = new_set(&tx, &outline, None, "set.created")?;
        tx.commit()?;
        Ok(id)
    }

    /// A copy to try something bold on, or to play from. Its history starts here.
    pub fn copy(&mut self, set_id: i64, name: &str) -> Result<i64> {
        let tx = self.write()?;
        let mut set = get_set(&tx, &head(&tx, set_id)?.1)?;
        set.name = name.into();
        let outline = put_set(&tx, &set)?;
        let id = new_set(&tx, &outline, Some(set_id), "set.copied")?;
        tx.commit()?;
        Ok(id)
    }

    pub fn load(&self, set_id: i64) -> Result<Set> {
        // One snapshot, so another window can't change it halfway.
        let tx = self.con.unchecked_transaction()?;
        get_set(&tx, &head(&tx, set_id)?.1)
    }

    /// All sets, last worked on first.
    pub fn list(&self) -> Result<Vec<SetInfo>> {
        let mut rows = self.con.prepare(
            "SELECT s.id, o.body ->> 'name', s.copied_from, s.saved_at FROM sets s
             JOIN history h ON h.set_id = s.id AND h.step = s.head
             JOIN objects o ON o.hash = h.outline ORDER BY s.saved_at DESC, s.id DESC",
        )?;
        let rows = rows.query_map([], |r| {
            Ok(SetInfo { id: r.get(0)?, name: r.get(1)?, copied_from: r.get(2)?, saved_at: r.get(3)? })
        })?;
        Ok(rows.collect::<rusqlite::Result<_>>()?)
    }

    // ── Editing and undo ─────────────────────────────────────────────────

    /// Do something to a set and save it. Edits with the same `gesture` in a
    /// row are one step back, so a drag can be saved while it goes on.
    pub fn edit(&mut self, set_id: i64, edit: &Edit, gesture: Option<&str>) -> Result<Set> {
        let tx = self.write()?;
        let (step, outline) = head(&tx, set_id)?;
        let mut set = get_set(&tx, &outline)?;
        let before = set.clone();
        set.apply(edit)?;
        if set != before {
            save_step(&tx, set_id, step, &put_set(&tx, &set)?, edit.code(), gesture)?;
        }
        tx.commit()?;
        Ok(set)
    }

    /// One step back. None if there is nothing to undo.
    pub fn undo(&mut self, set_id: i64) -> Result<Option<Set>> {
        self.go(set_id, -1)
    }

    /// One step forward again. None if nothing was undone.
    pub fn redo(&mut self, set_id: i64) -> Result<Option<Set>> {
        self.go(set_id, 1)
    }

    fn go(&mut self, set_id: i64, by: i64) -> Result<Option<Set>> {
        let tx = self.write()?;
        let step = head(&tx, set_id)?.0 + by;
        let outline: Option<String> = tx
            .query_row("SELECT outline FROM history WHERE set_id = ? AND step = ?", [set_id, step], |r| r.get(0))
            .optional()?;
        let Some(outline) = outline else { return Ok(None) };
        tx.execute("UPDATE sets SET head = ?, saved_at = ? WHERE id = ?", [step, now_ms(), set_id])?;
        let set = get_set(&tx, &outline)?;
        tx.commit()?;
        Ok(Some(set))
    }

    /// What undo and redo would do, as message codes.
    pub fn next_steps(&self, set_id: i64) -> Result<(Option<String>, Option<String>)> {
        let step = head(&self.con, set_id)?.0;
        let code = |step: i64| {
            self.con
                .query_row("SELECT code FROM history WHERE set_id = ? AND step = ?", [set_id, step], |r| r.get(0))
                .optional()
        };
        Ok((if step > 0 { code(step)? } else { None }, code(step + 1)?))
    }

    // ── Versions ─────────────────────────────────────────────────────────

    /// Keep the set as it is now, with the grids it is made on.
    pub fn save_version(&mut self, set_id: i64, kind: Kind, name: &str, grids: &Grids) -> Result<i64> {
        let tx = self.write()?;
        let outline = head(&tx, set_id)?.1;
        let set = get_set(&tx, &outline)?;
        tx.execute(
            "INSERT INTO versions (set_id, kind, name, outline, saved_at) VALUES (?, ?, ?, ?, ?)",
            params![set_id, kind.as_str(), name, outline, now_ms()],
        )?;
        let id = tx.last_insert_rowid();
        let ways_out = set.places.iter().flat_map(|p| &p.ways_out).map(|w| &w.track);
        let layers = set.layers.iter().map(|l| &l.sound.track);
        for track in set.track_list().into_iter().chain(ways_out).chain(layers) {
            if let Some(grid) = grids.get(&track.uid) {
                tx.execute(
                    "INSERT OR IGNORE INTO version_grids (version_id, track_uid, grid) VALUES (?, ?, ?)",
                    params![id, track.uid, put(&tx, grid)?],
                )?;
            }
        }
        tx.commit()?;
        Ok(id)
    }

    pub fn versions(&self, set_id: i64) -> Result<Vec<VersionInfo>> {
        let mut rows =
            self.con.prepare("SELECT id, kind, name, saved_at FROM versions WHERE set_id = ? ORDER BY id DESC")?;
        let rows = rows.query_map([set_id], |r| {
            Ok(VersionInfo { id: r.get(0)?, kind: r.get(1)?, name: r.get(2)?, saved_at: r.get(3)? })
        })?;
        Ok(rows.collect::<rusqlite::Result<_>>()?)
    }

    /// A version with its own grids, so it sounds as it did.
    pub fn version(&self, version_id: i64) -> Result<(Set, Grids)> {
        let outline = version_of(&self.con, version_id)?.1;
        let mut rows = self.con.prepare("SELECT track_uid, grid FROM version_grids WHERE version_id = ?")?;
        let rows = rows.query_map([version_id], |r| Ok((r.get::<_, String>(0)?, r.get::<_, String>(1)?)))?;
        let mut grids = Grids::new();
        for row in rows {
            let (uid, hash) = row?;
            grids.insert(uid, get::<Grid>(&self.con, &hash)?);
        }
        Ok((get_set(&self.con, &outline)?, grids))
    }

    /// Go back to a version. That is a step like any other, so it can be undone.
    pub fn restore(&mut self, version_id: i64) -> Result<Set> {
        let tx = self.write()?;
        let (set_id, outline) = version_of(&tx, version_id)?;
        let (step, now) = head(&tx, set_id)?;
        if now != outline {
            save_step(&tx, set_id, step, &outline, "set.restored", None)?;
        }
        let set = get_set(&tx, &outline)?;
        tx.commit()?;
        Ok(set)
    }

    // ── Takes ────────────────────────────────────────────────────────────

    /// Add what your hands just did to a take (a version of kind `Take` or
    /// `Gig`). Call it often: what has been added survives a crash on stage.
    pub fn add_to_take(&mut self, version_id: i64, events: &[TakeEvent]) -> Result<()> {
        let tx = self.write()?;
        version_of(&tx, version_id)?;
        let mut seq: i64 =
            tx.query_row("SELECT COALESCE(MAX(seq), 0) FROM take_events WHERE version_id = ?", [version_id], |r| {
                r.get(0)
            })?;
        for event in events {
            seq += 1;
            tx.execute(
                "INSERT INTO take_events (version_id, seq, body) VALUES (?, ?, ?)",
                params![version_id, seq, serde_json::to_string(event)?],
            )?;
        }
        tx.commit()?;
        Ok(())
    }

    pub fn take(&self, version_id: i64) -> Result<Vec<TakeEvent>> {
        let mut rows = self.con.prepare("SELECT body FROM take_events WHERE version_id = ? ORDER BY seq")?;
        let bodies = rows.query_map([version_id], |r| r.get::<_, String>(0))?;
        bodies.map(|body| Ok(serde_json::from_str(&body?)?)).collect()
    }
}

// ── Content by hash ──────────────────────────────────────────────────────

fn put<T: Serialize>(con: &Connection, value: &T) -> Result<String> {
    let body = serde_json::to_string(value)?;
    let hash: String = Sha256::digest(&body).iter().map(|b| format!("{b:02x}")).collect();
    con.execute("INSERT OR IGNORE INTO objects (hash, body) VALUES (?, ?)", [&hash, &body])?;
    Ok(hash)
}

fn get<T: DeserializeOwned>(con: &Connection, hash: &str) -> Result<T> {
    let body: String = con.query_row("SELECT body FROM objects WHERE hash = ?", [hash], |r| r.get(0))?;
    Ok(serde_json::from_str(&body)?)
}

fn put_set(con: &Connection, set: &Set) -> Result<String> {
    let places = set.places.iter().map(|p| put(con, p)).collect::<Result<_>>()?;
    let Set { name, note, tempo, places: _, layers, passed_over, next_id } = set.clone();
    put(con, &Outline { name, note, tempo, places, layers, passed_over, next_id })
}

fn get_set(con: &Connection, outline: &str) -> Result<Set> {
    let o: Outline = get(con, outline)?;
    let places = o.places.iter().map(|hash| get::<Place>(con, hash)).collect::<Result<_>>()?;
    Ok(Set {
        name: o.name,
        note: o.note,
        tempo: o.tempo,
        places,
        layers: o.layers,
        passed_over: o.passed_over,
        next_id: o.next_id,
    })
}

// ── History ──────────────────────────────────────────────────────────────

fn new_set(con: &Connection, outline: &str, copied_from: Option<i64>, code: &str) -> Result<i64> {
    con.execute("INSERT INTO sets (head, copied_from, saved_at) VALUES (0, ?, ?)", params![copied_from, now_ms()])?;
    let id = con.last_insert_rowid();
    con.execute("INSERT INTO history (set_id, step, outline, code) VALUES (?, 0, ?, ?)", params![id, outline, code])?;
    Ok(id)
}

/// The step a set is at, and its outline.
fn head(con: &Connection, set_id: i64) -> Result<(i64, String)> {
    con.query_row(
        "SELECT h.step, h.outline FROM sets s JOIN history h ON h.set_id = s.id AND h.step = s.head WHERE s.id = ?",
        [set_id],
        |r| Ok((r.get(0)?, r.get(1)?)),
    )
    .optional()?
    .ok_or(Error::NotFound("error.no_such_set"))
}

fn version_of(con: &Connection, version_id: i64) -> Result<(i64, String)> {
    con.query_row("SELECT set_id, outline FROM versions WHERE id = ?", [version_id], |r| Ok((r.get(0)?, r.get(1)?)))
        .optional()?
        .ok_or(Error::NotFound("error.no_such_version"))
}

fn save_step(con: &Connection, set_id: i64, step: i64, outline: &str, code: &str, gesture: Option<&str>) -> Result<()> {
    // A new edit after an undo starts from here; what was undone is gone.
    con.execute("DELETE FROM history WHERE set_id = ? AND step > ?", [set_id, step])?;
    let same_gesture = gesture.is_some()
        && con.query_row(
            "SELECT gesture IS ? FROM history WHERE set_id = ? AND step = ?",
            params![gesture, set_id, step],
            |r| r.get(0),
        )?;
    let step = if same_gesture { step } else { step + 1 };
    con.execute(
        "INSERT INTO history (set_id, step, outline, code, gesture) VALUES (?, ?, ?, ?, ?)
         ON CONFLICT DO UPDATE SET outline = excluded.outline",
        params![set_id, step, outline, code, gesture],
    )?;
    con.execute("UPDATE sets SET head = ?, saved_at = ? WHERE id = ?", [step, now_ms(), set_id])?;
    Ok(())
}

/// Copy the database before changing its shape. The final name only appears
/// once the copy is complete.
fn back_up(con: &Connection, path: &Path, version: i64) -> Result<()> {
    let last = path.with_extension(format!("v{version}-{}.backup.db", now_ms()));
    let partial = last.with_extension("partial");
    con.execute("VACUUM INTO ?", [partial.to_string_lossy()])?;
    std::fs::rename(&partial, &last).map_err(|e| rusqlite::Error::ToSqlConversionFailure(Box::new(e)))?;
    Ok(())
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_migration_keeps_everything_and_leaves_a_backup() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join(FILENAME);
        let id = Store::open(&path).unwrap().create(&Set::new("Friday")).unwrap();
        let next = [MIGRATIONS, &["ALTER TABLE sets ADD COLUMN extra TEXT"]].concat();
        let store = Store::open_with(&path, &next).unwrap();
        assert_eq!(store.load(id).unwrap().name, "Friday");
        drop(store);
        let backups: Vec<_> = std::fs::read_dir(dir.path())
            .unwrap()
            .map(|f| f.unwrap().path())
            .filter(|p| p.to_string_lossy().ends_with(".backup.db"))
            .collect();
        assert_eq!(backups.len(), 1);
        assert_eq!(Store::open(&backups[0]).unwrap().load(id).unwrap().name, "Friday");
        // The older app must not touch what it doesn't know.
        assert_eq!(Store::open(&path).err().unwrap().code(), "error.db_too_new");
    }

    #[test]
    fn a_failed_migration_changes_nothing() {
        let dir = tempfile::tempdir().unwrap();
        let path = dir.path().join(FILENAME);
        let id = Store::open(&path).unwrap().create(&Set::new("Friday")).unwrap();
        let broken = [MIGRATIONS, &["ALTER TABLE sets ADD COLUMN extra TEXT; not sql"]].concat();
        assert!(Store::open_with(&path, &broken).is_err());
        let store = Store::open(&path).unwrap();
        assert_eq!(store.load(id).unwrap().name, "Friday");
        assert!(store.con.prepare("SELECT extra FROM sets").is_err());
    }
}
