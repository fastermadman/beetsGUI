use setmodel::*;

/// Bars of 4/4.
pub const fn bars(n: i64) -> Ticks {
    steps(8 * n)
}

pub fn track(uid: &str) -> Track {
    Track { uid: uid.into(), artist: "Søren".into(), title: uid.into(), audio_sig: None }
}

pub fn part(from: i64, length: i64, times: u32) -> Part {
    Part { from: bars(from), length: bars(length), times }
}

/// Bars, like everything a DJ would say.
pub fn join(a_at: i64, b_at: i64, length: i64) -> Join {
    Join {
        a_at: bars(a_at),
        b_at: bars(b_at),
        length: bars(length),
        matching: Match::Beat,
        tempo: JoinTempo::default(),
        lanes: vec![],
    }
}

pub fn insert(index: usize, uid: &str, parts: &[Part], enter: Option<Join>) -> Edit {
    Edit::Insert { index, track: track(uid), parts: parts.to_vec(), enter }
}

pub fn build(edits: &[Edit]) -> Set {
    let mut set = Set::new("Friday");
    for edit in edits {
        set.apply(edit).unwrap();
    }
    set
}

/// Three tracks of 112 bars at 120 BPM (a bar is two seconds). B meets bar 96
/// of A, C meets bar 96 of B, each with 16 bars together.
pub fn abc() -> (Set, Grids) {
    let whole = [part(0, 112, 1)];
    let set = build(&[
        insert(0, "a", &whole, None),
        insert(1, "b", &whole, Some(join(96, 0, 16))),
        insert(2, "c", &whole, Some(join(96, 0, 16))),
    ]);
    let grids = ["a", "b", "c", "d"].map(|uid| (uid.to_string(), Grid::steady(120.0, 0)));
    (set, grids.into())
}

pub fn close(a: f64, b: f64) {
    assert!((a - b).abs() < 1e-6, "{a} is not {b}");
}
