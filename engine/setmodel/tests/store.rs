//! `sets.db`, always in a throwaway folder.
mod common;
use common::*;
use setmodel::store::{FILENAME, Kind, Store};
use setmodel::*;

struct Disk(tempfile::TempDir);
impl Disk {
    fn new() -> Disk {
        Disk(tempfile::tempdir().unwrap())
    }
    /// A new process, as far as the file can tell.
    fn open(&self) -> Store {
        Store::open(&self.0.path().join(FILENAME)).unwrap()
    }
    fn raw(&self) -> rusqlite::Connection {
        rusqlite::Connection::open(self.0.path().join(FILENAME)).unwrap()
    }
}

fn rounds(times: u32) -> Edit {
    Edit::Rounds { place: 1, part: 0, times }
}

#[test]
fn undo_and_redo_survive_a_restart() {
    let disk = Disk::new();
    let (set, _) = abc();
    let id = disk.open().create(&set).unwrap();
    let mut states = vec![set];
    for times in 2..6 {
        states.push(disk.open().edit(id, &rounds(times), None).unwrap());
    }
    for expected in states.iter().rev().skip(1) {
        assert_eq!(disk.open().undo(id).unwrap().as_ref(), Some(expected));
        assert_eq!(disk.open().load(id).unwrap(), *expected);
    }
    assert_eq!(disk.open().undo(id).unwrap(), None);
    assert_eq!(disk.open().next_steps(id).unwrap(), (None, Some("set.rounds".into())));
    for expected in &states[1..] {
        assert_eq!(disk.open().redo(id).unwrap().as_ref(), Some(expected));
    }
    assert_eq!(disk.open().redo(id).unwrap(), None);
    // A new edit after an undo closes the way forward.
    let mut store = disk.open();
    store.undo(id).unwrap();
    store.edit(id, &Edit::Remove { place: 3 }, None).unwrap();
    assert_eq!(store.next_steps(id).unwrap(), (Some("set.remove".into()), None));
    assert_eq!(store.undo(id).unwrap().as_ref(), Some(&states[3]));
}

#[test]
fn a_drag_is_one_step_and_nothing_is_no_step() {
    let disk = Disk::new();
    let mut store = disk.open();
    let id = store.create(&abc().0).unwrap();
    for times in 2..30 {
        store.edit(id, &rounds(times), Some("drag 1")).unwrap();
    }
    store.edit(id, &rounds(30), Some("drag 2")).unwrap();
    store.edit(id, &rounds(30), None).unwrap();
    assert_eq!(store.undo(id).unwrap().unwrap().places[0].parts[0].times, 29);
    assert_eq!(store.undo(id).unwrap().unwrap().places[0].parts[0].times, 1);
    assert!(store.undo(id).unwrap().is_none());
    assert_eq!(store.edit(id, &rounds(0), None).unwrap_err().code(), "edit.bad_parts");
    assert_eq!(store.edit(99, &rounds(2), None).unwrap_err().code(), "error.no_such_set");
}

#[test]
fn a_version_keeps_the_grid_it_was_made_with() {
    let disk = Disk::new();
    let (set, mut grids) = abc();
    let id = disk.open().create(&set).unwrap();
    let version = disk.open().save_version(id, Kind::Named, "Before I got bold", &grids).unwrap();
    let was = Timeline::new(&set, &grids).length();

    grids.insert("a".into(), Grid::steady(120.1, 3_000_000));
    disk.open().edit(id, &Edit::Remove { place: 2 }, None).unwrap();
    disk.open().save_version(id, Kind::Bounce, "", &grids).unwrap();

    let (old, old_grids) = disk.open().version(version).unwrap();
    assert_eq!(old, set);
    assert_eq!(old_grids["a"], Grid::steady(120.0, 0));
    assert_eq!(Timeline::new(&old, &old_grids).length(), was);
    let kinds: Vec<_> = disk.open().versions(id).unwrap().into_iter().map(|v| v.kind).collect();
    assert_eq!(kinds, ["bounce", "named"]);

    // Going back is a step of its own, so nothing is lost.
    assert_eq!(disk.open().restore(version).unwrap(), set);
    assert_eq!(disk.open().undo(id).unwrap().unwrap().places.len(), 2);
    // A version still opens when its step is no longer in the history.
    disk.open().undo(id).unwrap();
    disk.open().edit(id, &rounds(7), None).unwrap();
    assert_eq!(disk.open().version(version).unwrap().0, set);
}

#[test]
fn a_copy_is_its_own_set() {
    let disk = Disk::new();
    let mut store = disk.open();
    let id = store.create(&abc().0).unwrap();
    let gig = store.copy(id, "Friday, live").unwrap();
    store.edit(gig, &Edit::Remove { place: 1 }, None).unwrap();
    assert_eq!(store.load(id).unwrap(), abc().0);
    let list = store.list().unwrap();
    assert_eq!((list[0].name.as_str(), list[0].copied_from), ("Friday, live", Some(id)));
    assert_eq!(list.len(), 2);
}

#[test]
fn a_take_is_saved_as_it_is_played() {
    let disk = Disk::new();
    let id = disk.open().create(&abc().0).unwrap();
    let take = disk.open().save_version(id, Kind::Take, "", &abc().1).unwrap();
    let control = Control { deck: Deck::B, knob: Knob::Filter };
    let events = [
        TakeEvent { place: 1, played: steps(5) + 7, did: Did::Moved { control, value: 0.1 + 0.2 } },
        TakeEvent { place: 1, played: bars(2), did: Did::Edited(Box::new(rounds(4))) },
        TakeEvent { place: 2, played: bars(3), did: Did::Jumped { to: 0 } },
    ];
    disk.open().add_to_take(take, &events[..1]).unwrap();
    disk.open().add_to_take(take, &events[1..]).unwrap();
    assert_eq!(disk.open().take(take).unwrap(), events);
}

#[test]
fn two_windows_do_not_lose_each_others_edits() {
    let disk = Disk::new();
    let id = disk.open().create(&Set::new("Friday")).unwrap();
    std::thread::scope(|s| {
        for window in ["x", "y"] {
            let mut store = disk.open();
            s.spawn(move || {
                for i in 0..20 {
                    store.edit(id, &Edit::PassOver { track: track(&format!("{window}{i}")) }, None).unwrap();
                }
            });
        }
    });
    assert_eq!(disk.open().load(id).unwrap().passed_over.len(), 40);
}

/// Killed while it writes: everything it said was saved is there.
#[test]
#[cfg(unix)]
fn a_killed_process_loses_nothing_it_reported() {
    use std::io::{BufRead, BufReader};
    use std::process::{Command, Stdio};
    let path = |dir: &std::path::Path| dir.join(FILENAME);
    if let Ok(dir) = std::env::var("SETMODEL_KILL_ME") {
        let mut store = Store::open(&path(dir.as_ref())).unwrap();
        for i in 0..=i32::MAX {
            store.edit(1, &Edit::PassOver { track: track(&i.to_string()) }, None).unwrap();
            println!("\nsaved {}", i + 1);
        }
    }
    let disk = Disk::new();
    disk.open().create(&Set::new("Friday")).unwrap();
    let mut child = Command::new(std::env::current_exe().unwrap())
        .args(["--exact", "a_killed_process_loses_nothing_it_reported", "--nocapture"])
        .env("SETMODEL_KILL_ME", disk.0.path())
        .stdout(Stdio::piped())
        .spawn()
        .unwrap();
    let mut lines = BufReader::new(child.stdout.take().unwrap()).lines().map_while(|l| l.ok());
    assert!(lines.by_ref().any(|l| l == "saved 25"));
    child.kill().unwrap();
    child.wait().unwrap();
    let saved = lines.filter_map(|l| l.strip_prefix("saved ")?.parse().ok()).last().unwrap_or(25);
    let found = disk.open().load(1).unwrap().passed_over.len();
    assert!(found == saved || found == saved + 1, "{found} found, {saved} reported");
    disk.open().undo(1).unwrap().unwrap();
}

/// Times are worked out, never stored. A corrected grid moves everything in
/// the mix without a byte of the set changing, and no name in the database
/// says when something is heard.
#[test]
fn no_clock_time_is_stored() {
    let disk = Disk::new();
    let (mut set, grids) = abc();
    set.apply(&Edit::Pin { place: 2, at: Some(bars(96)) }).unwrap();
    let sound = Sound { track: track("d"), from: 0, length: bars(1), band: Band::Low };
    set.apply(&Edit::Layers { layers: vec![Layer { sound, place: 2, at: 0, times: 2 }] }).unwrap();
    let mut j = join(96, 0, 16);
    let control = Control { deck: Deck::A, knob: Knob::Volume };
    j.lanes = vec![Lane { control, drawn_by: DrawnBy::Plan, points: vec![Point { at: 0, value: 1.0 }] }];
    set.apply(&Edit::Join { place: 2, join: Some(j.clone()) }).unwrap();
    let way_out = WayOut { track: track("d"), parts: vec![part(0, 8, 1)], join: j };
    set.apply(&Edit::WaysOut { place: 1, ways_out: vec![way_out] }).unwrap();
    let mut store = disk.open();
    let id = store.create(&set).unwrap();
    store.save_version(id, Kind::Named, "v", &grids).unwrap();

    let slower = grids.keys().map(|uid| (uid.clone(), Grid::steady(60.0, 0))).collect();
    close(Timeline::new(&set, &slower).length(), 2.0 * Timeline::new(&set, &grids).length());

    let con = disk.raw();
    let all = |sql: &str| -> Vec<String> {
        con.prepare(sql).unwrap().query_map([], |r| r.get(0)).unwrap().map(|r| r.unwrap()).collect()
    };
    let columns =
        all("SELECT DISTINCT c.name FROM sqlite_schema s, pragma_table_info(s.name) c WHERE s.type = 'table'");
    let keys = all("SELECT DISTINCT t.key FROM objects, json_tree(objects.body) t WHERE typeof(t.key) = 'text'");
    assert!(keys.iter().any(|k| k == "pinned") && keys.iter().any(|k| k == "points"));
    // The date something was saved, and places in a sound file, not in the mix.
    let allowed = ["saved_at", "sound_ns", "times"];
    for name in columns.iter().chain(&keys).filter(|n| !allowed.contains(&n.as_str())) {
        for word in ["time", "clock", "second", "sec", "minute", "duration", "_ms", "_ns", "_us", "start", "offset"] {
            assert!(!name.contains(word), "{name} looks like a clock time");
        }
    }
}

/// The same file is read by test_seguedb.py: `segue.db` hands over the grid
/// it stores, and this must understand it.
#[test]
fn reads_a_grid_from_segue_db() {
    let text = include_str!("grid.json");
    let grid: Grid = serde_json::from_str(text).unwrap();
    grid.check().unwrap();
    assert_eq!(grid.bar(bars(48)).1, steps(7));
    assert_eq!(serde_json::to_value(&grid).unwrap(), serde_json::from_str::<serde_json::Value>(text).unwrap());
}
