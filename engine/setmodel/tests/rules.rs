//! The four ripple rules, tempo and metres. No disk.
mod common;
use common::*;
use setmodel::*;

fn at(set: &Set, grids: &Grids) -> Vec<i64> {
    Timeline::new(set, grids).places.iter().map(|p| p.at / bars(1)).collect()
}

fn ids(set: &Set) -> Vec<&str> {
    set.places.iter().map(|p| p.track.as_ref().map_or("-", |t| t.uid.as_str())).collect()
}

fn refused(set: &mut Set, edit: Edit, code: &str) {
    let before = set.clone();
    assert_eq!(set.apply(&edit).unwrap_err().code(), code);
    assert_eq!(*set, before, "a refused edit changed the set");
}

// ── Rule 1 ───────────────────────────────────────────────────────────────

#[test]
fn a_loop_before_the_next_track_pushes_everything_after() {
    let (mut set, grids) = abc();
    assert_eq!(at(&set, &grids), [0, 96, 192]);
    close(Timeline::new(&set, &grids).length(), 304.0 * 2.0);
    let joins: Vec<_> = set.places.iter().map(|p| p.enter.clone()).collect();
    set.apply(&Edit::Repeat { place: 1, part: 0, from: bars(32), length: bars(4), times: 2 }).unwrap();
    assert_eq!(at(&set, &grids), [0, 100, 196]);
    set.apply(&Edit::Rounds { place: 1, part: 1, times: 4 }).unwrap();
    assert_eq!(at(&set, &grids), [0, 108, 204]);
    // Nothing else was corrected, because nothing else was stored.
    assert_eq!(joins, set.places.iter().map(|p| p.enter.clone()).collect::<Vec<_>>());
}

#[test]
fn a_loop_after_the_next_track_has_entered_only_grows_the_tail() {
    let (mut set, grids) = abc();
    let before = Timeline::new(&set, &grids);
    set.apply(&Edit::Repeat { place: 1, part: 0, from: bars(100), length: bars(4), times: 3 }).unwrap();
    let after = Timeline::new(&set, &grids);
    assert_eq!(at(&set, &grids), [0, 96, 192]);
    close(before.heard(0).1, 112.0 * 2.0);
    close(after.heard(0).1, 120.0 * 2.0);
    close(after.heard(1).0, before.heard(1).0);
    close(after.heard(2).0, before.heard(2).0);
}

#[test]
fn a_join_cuts_the_music_that_is_left() {
    let (mut set, grids) = abc();
    set.apply(&Edit::Join { place: 2, join: Some(join(64, 0, 8)) }).unwrap();
    let line = Timeline::new(&set, &grids);
    close(line.heard(0).1, 72.0 * 2.0);
    // No join: it starts when the one before has played everything.
    set.apply(&Edit::Join { place: 2, join: None }).unwrap();
    let line = Timeline::new(&set, &grids);
    close(line.heard(0).1, 112.0 * 2.0);
    close(line.heard(1).0, 112.0 * 2.0);
}

// ── Rule 2 ───────────────────────────────────────────────────────────────

#[test]
fn a_loop_that_contains_the_entry_brings_it_in_on_the_last_round() {
    let (mut set, grids) = abc();
    // B meets bar 96, in the middle of the loop 94 to 98.
    set.apply(&Edit::Repeat { place: 1, part: 0, from: bars(94), length: bars(4), times: 3 }).unwrap();
    assert_eq!(at(&set, &grids), [0, 104, 200]);
    let line = Timeline::new(&set, &grids);
    // And A still has its 16 bars after that, not 16 plus the rounds.
    close(line.heard(0).1 - line.heard(1).0, 32.0);
    let entered = line.played_at(0, line.heard(1).0);
    close(line.sound_ns(0, entered) / 1e9, 96.0 * 2.0);
}

#[test]
fn a_loop_that_ends_or_starts_at_the_entry() {
    for (from, expected) in [(92, 104), (96, 104)] {
        let (mut set, grids) = abc();
        set.apply(&Edit::Repeat { place: 1, part: 0, from: bars(from), length: bars(4), times: 3 }).unwrap();
        assert_eq!(at(&set, &grids)[1], expected, "loop from bar {from}");
    }
}

// ── Rule 3 ───────────────────────────────────────────────────────────────

fn pinned() -> (Set, Grids) {
    let (mut set, grids) = abc();
    set.apply(&Edit::Repeat { place: 1, part: 0, from: bars(32), length: bars(4), times: 2 }).unwrap();
    set.apply(&Edit::Pin { place: 2, at: Some(bars(100)) }).unwrap();
    (set, grids)
}

fn fit(set: &Set, grids: &Grids, i: usize) -> Fit {
    Timeline::new(set, grids).places[i].fit.clone().unwrap()
}

#[test]
fn loops_fill_up_to_a_pin() {
    let (mut set, grids) = pinned();
    assert_eq!(fit(&set, &grids, 1), Fit::Exact);
    // Leave A 8 bars earlier. B stays, and the loop takes two more rounds.
    set.apply(&Edit::Join { place: 2, join: Some(join(88, 0, 16)) }).unwrap();
    let line = Timeline::new(&set, &grids);
    assert_eq!(at(&set, &grids), [0, 100, 196]);
    assert_eq!(line.places[0].rounds, [1, 4, 1]);
    assert_eq!(line.places[1].fit, Some(Fit::Exact));
    // The set still says what was asked for.
    assert_eq!(set.places[0].parts[1].times, 2);
}

#[test]
fn a_pin_that_cannot_be_filled_says_so_and_offers_a_shorter_loop() {
    let (mut set, grids) = pinned();
    set.apply(&Edit::Pin { place: 2, at: Some(bars(102)) }).unwrap();
    let Fit::Short { bars: 2, rest: 0, offer: Some(offer) } = fit(&set, &grids, 1) else {
        panic!("{:?}", fit(&set, &grids, 1))
    };
    let line = Timeline::new(&set, &grids);
    assert_eq!(at(&set, &grids), [0, 102, 198]);
    // A plays on rather than leaving a hole, to the end of its 116 bars.
    close(line.heard(0).1, 116.0 * 2.0);
    // Bars 32 and 33, then 34 and 35 four times: ten bars where there were eight.
    assert_eq!(offer.parts[1..3], [part(32, 2, 1), part(34, 2, 4)]);
    set.apply(&Edit::Parts { place: offer.place, parts: offer.parts }).unwrap();
    assert_eq!(fit(&set, &grids, 1), Fit::Exact);
    assert_eq!(at(&set, &grids), [0, 102, 198]);
}

#[test]
fn a_pin_with_no_loop_before_it_or_too_much_music() {
    let (mut set, grids) = abc();
    set.apply(&Edit::Pin { place: 2, at: Some(bars(97) + steps(2)) }).unwrap();
    assert_eq!(fit(&set, &grids, 1), Fit::Short { bars: 1, rest: steps(2), offer: None });
    set.apply(&Edit::Pin { place: 2, at: Some(bars(90)) }).unwrap();
    assert_eq!(fit(&set, &grids, 1), Fit::Long { bars: 6, rest: 0 });
    assert_eq!(at(&set, &grids), [0, 90, 186]);
}

#[test]
fn a_loop_two_tracks_back_can_fill_a_pin() {
    let (mut set, grids) = pinned();
    set.apply(&Edit::Pin { place: 2, at: None }).unwrap();
    set.apply(&Edit::Pin { place: 3, at: Some(bars(208)) }).unwrap();
    assert_eq!(at(&set, &grids), [0, 112, 208]);
    // But not past another pin.
    set.apply(&Edit::Pin { place: 2, at: Some(bars(100)) }).unwrap();
    assert!(matches!(fit(&set, &grids, 2), Fit::Short { bars: 12, .. }));
}

#[test]
fn the_offer_keeps_the_way_out_in_the_loop() {
    let (mut set, grids) = abc();
    set.apply(&Edit::Repeat { place: 1, part: 0, from: bars(94), length: bars(4), times: 2 }).unwrap();
    set.apply(&Edit::Pin { place: 2, at: Some(bars(102)) }).unwrap();
    let Fit::Short { bars: 2, offer: Some(offer), .. } = fit(&set, &grids, 1) else { panic!() };
    set.apply(&Edit::Parts { place: 1, parts: offer.parts }).unwrap();
    assert_eq!(fit(&set, &grids, 1), Fit::Exact);
}

// ── Rule 4 ───────────────────────────────────────────────────────────────

#[test]
fn lanes_and_layers_move_with_the_music() {
    let (mut set, grids) = abc();
    let mut with_lane = join(96, 0, 16);
    with_lane.lanes = vec![Lane {
        control: Control { deck: Deck::A, knob: Knob::Low },
        drawn_by: DrawnBy::Hand,
        points: vec![Point { at: 0, value: 0.5 }, Point { at: bars(8), value: 0.0 }],
    }];
    set.apply(&Edit::Join { place: 2, join: Some(with_lane.clone()) }).unwrap();
    let sound = Sound { track: track("d"), from: 0, length: bars(1), band: Band::High };
    set.apply(&Edit::Layers { layers: vec![Layer { sound, place: 2, at: bars(4), times: 8 }] }).unwrap();
    close(Timeline::new(&set, &grids).second_of(&set, 2, bars(4)).unwrap(), 200.0);
    set.apply(&Edit::Repeat { place: 1, part: 0, from: bars(32), length: bars(4), times: 2 }).unwrap();
    assert_eq!(set.places[1].enter, Some(with_lane));
    close(Timeline::new(&set, &grids).second_of(&set, 2, bars(4)).unwrap(), 208.0);
}

// ── Tempo and metres ─────────────────────────────────────────────────────

#[test]
fn the_next_track_follows_then_finds_its_own_speed() {
    let (mut set, mut grids) = abc();
    grids.insert("b".into(), Grid::steady(125.0, 40_000_000));
    let line = Timeline::new(&set, &grids);
    // Together: a bar of B takes as long as a bar of A.
    for bar in 0..=16 {
        close(line.second_at(1, bars(bar) as f64), 192.0 + bar as f64 * 2.0);
    }
    // Eight bars later it is home, and the speed never jumped.
    let bar = |n: i64| line.second_at(1, bars(n + 1) as f64) - line.second_at(1, bars(n) as f64);
    assert!((16..24).all(|n| bar(n) < 2.0 && bar(n) > 1.92 && bar(n) > bar(n + 1) - 1e-9));
    close(bar(24), 1.92);
    // One tempo throughout moves neither the music nor the joins.
    set.apply(&Edit::Tempo { tempo: SetTempo::Fixed(150.0) }).unwrap();
    let fixed = Timeline::new(&set, &grids);
    close(fixed.length(), 304.0 * 1.6);
    assert_eq!(at(&set, &grids), [0, 96, 192]);
}

#[test]
fn a_track_that_changes_tempo_leads_untouched() {
    let (set, mut grids) = abc();
    // 120 BPM to bar 96, then the 16 bars of the join take 40 seconds, not 32.
    let marker = |bar: i64, second: i64| Marker { sound_ns: second * 1_000_000_000, at: bars(bar) };
    let bent = Grid {
        markers: vec![marker(0, 0), marker(96, 192), marker(112, 232)],
        bpm_before: 120.0,
        bpm_after: 120.0,
        metres: vec![],
    };
    grids.insert("a".into(), bent);
    let line = Timeline::new(&set, &grids);
    close(line.heard(0).1, 232.0);
    close(line.second_at(1, bars(16) as f64), 232.0);
    close(line.second_at(1, bars(8) as f64), 212.0);
}

fn with_metre(bpm: f64, groups: &[u8]) -> Grid {
    Grid::steady(bpm, 0).with_metre(0, groups).unwrap()
}

#[test]
fn two_time_signatures_meet_beat_to_beat_or_step_to_step() {
    // 6/8 over 4/4: three of its steps for each beat of A (0.5 s).
    let (mut set, mut grids) = abc();
    grids.insert("b".into(), with_metre(180.0, &[3, 3]));
    let line = Timeline::new(&set, &grids);
    close(line.second_at(1, steps(3) as f64), 192.5);
    close(line.second_at(1, steps(6) as f64), 193.0);
    close(line.second_at(1, steps(1) as f64), 192.0 + 0.5 / 3.0);
    let mut stepwise = join(96, 0, 16);
    stepwise.matching = Match::Step;
    set.apply(&Edit::Join { place: 2, join: Some(stepwise) }).unwrap();
    close(Timeline::new(&set, &grids).second_at(1, steps(6) as f64), 193.5);
    // 3/4 over 4/4 needs no choice: kicks are together either way.
    grids.insert("b".into(), with_metre(120.0, &[2, 2, 2]));
    close(Timeline::new(&set, &grids).second_at(1, steps(6) as f64), 193.5);
    // 7/8 has one long beat.
    let mut kicks = join(96, 0, 16);
    kicks.tempo.pace = Pace::Double;
    grids.insert("b".into(), with_metre(120.0, &[2, 2, 3]));
    set.apply(&Edit::Join { place: 2, join: Some(kicks) }).unwrap();
    close(Timeline::new(&set, &grids).second_at(1, steps(7) as f64), 192.75);
}

#[test]
fn half_and_double_time() {
    for (pace, bar) in [(Pace::Half, 4.0), (Pace::Double, 1.0)] {
        for matching in [Match::Beat, Match::Step] {
            let (mut set, grids) = abc();
            let mut j = join(96, 0, 16);
            (j.tempo.pace, j.matching) = (pace, matching);
            set.apply(&Edit::Join { place: 2, join: Some(j) }).unwrap();
            close(Timeline::new(&set, &grids).second_at(1, bars(1) as f64), 192.0 + bar);
        }
    }
}

#[test]
fn a_pin_can_mean_midnight() {
    let (mut set, mut grids) = abc();
    grids.insert("b".into(), Grid::steady(125.0, 0));
    set.apply(&Edit::Repeat { place: 2, part: 0, from: bars(40), length: bars(1), times: 2 }).unwrap();
    let line = Timeline::new(&set, &grids);
    close(line.position_at(line.heard(2).0) as f64, line.places[2].at as f64);
    let wish = line.heard(2).0 + 20.0;
    let bar = line.position_at(wish) / bars(1) * bars(1);
    set.apply(&Edit::Pin { place: 3, at: Some(bar) }).unwrap();
    let line = Timeline::new(&set, &grids);
    assert_eq!(line.places[2].fit, Some(Fit::Exact));
    assert!((line.heard(2).0 - wish).abs() < 2.0);
}

// ── Grids ────────────────────────────────────────────────────────────────

#[test]
fn nudging_moves_all_and_a_marker_bends_only_its_neighbours() {
    let grid = Grid::steady(120.0, 0);
    let pinned = [0, 8, 16, 24].iter().try_fold(grid.clone(), |g, b| g.with_marker(bars(*b))).unwrap();
    for bar in [-4, 0, 5, 16, 30] {
        close(pinned.sound_ns(bars(bar) as f64), grid.sound_ns(bars(bar) as f64));
    }
    let bent = pinned.clone().marker_moved(bars(16), 32_500_000_000).unwrap();
    for bar in 0..40 {
        let moved = bent.sound_ns(bars(bar) as f64) - grid.sound_ns(bars(bar) as f64);
        assert_eq!(moved.abs() > 1.0, bar > 8 && bar < 24, "bar {bar}");
    }
    let nudged = pinned.clone().nudged(7_000_000).unwrap();
    close(nudged.sound_ns(bars(12) as f64) - pinned.sound_ns(bars(12) as f64), 7e6);
    assert_eq!(pinned.clone().marker_moved(bars(16), 0).unwrap_err().code(), "grid.bad_markers");
    assert_eq!(grid.without_marker(0).unwrap_err().code(), "grid.bad_markers");
}

#[test]
fn metres_regroup_and_never_move_sound() {
    let plain = Grid::steady(120.0, 0);
    let grid = plain.clone().with_metre(bars(4), &[2, 2, 3]).unwrap();
    assert_eq!(grid.metres.len(), 2);
    assert_eq!(grid.bar(bars(3) + 1), (bars(3), steps(8)));
    assert_eq!(grid.bar(bars(4) + steps(8)), (bars(4) + steps(7), steps(7)));
    assert_eq!(grid.bar(-1), (-steps(8), steps(8)));
    close(grid.sound_ns(bars(9) as f64), plain.sound_ns(bars(9) as f64));
}

// ── Editing ──────────────────────────────────────────────────────────────

#[test]
fn repeat_inside_a_loop_plays_the_other_rounds_first() {
    let (mut set, grids) = pinned();
    set.apply(&Edit::Repeat { place: 1, part: 1, from: bars(34), length: bars(1), times: 5 }).unwrap();
    assert_eq!(
        set.places[0].parts,
        [part(0, 32, 1), part(32, 4, 1), part(32, 2, 1), part(34, 1, 5), part(35, 1, 1), part(36, 76, 1)]
    );
    set.apply(&Edit::Pin { place: 2, at: None }).unwrap();
    assert_eq!(at(&set, &grids)[1], 104);
    refused(
        &mut set,
        Edit::Repeat { place: 1, part: 0, from: bars(30), length: bars(4), times: 2 },
        "edit.outside_part",
    );
}

#[test]
fn removing_and_moving_keep_each_tracks_own_ways() {
    let whole = [part(0, 112, 1)];
    let (mut set, _) = abc();
    set.apply(&Edit::Join { place: 2, join: Some(join(80, 8, 16)) }).unwrap();
    set.apply(&Edit::Join { place: 3, join: Some(join(64, 4, 32)) }).unwrap();
    let mut removed = set.clone();
    removed.apply(&Edit::Remove { place: 2 }).unwrap();
    // Leave A where A was left, enter C where C was entered.
    assert_eq!(removed.places[1].enter, Some(join(80, 4, 16)));
    set.apply(&insert(1, "d", &whole, None)).unwrap();
    assert_eq!(ids(&set), ["a", "d", "b", "c"]);
    assert_eq!(set.places[1].enter, Some(join(80, 0, 16)));
    assert_eq!(set.places[2].enter, Some(join(96, 8, 16)));
    assert_eq!(set.places[3].enter, Some(join(64, 4, 32)));
}

#[test]
fn swapping_keeps_the_place_and_takes_a_new_track() {
    let (mut set, grids) = abc();
    set.apply(&Edit::Note { place: Some(2), note: "hands up".into() }).unwrap();
    set.apply(&Edit::Pin { place: 2, at: Some(bars(96)) }).unwrap();
    let swap = Edit::Swap { place: 2, track: track("d"), parts: vec![part(8, 40, 1)], enter: None, leave: None };
    set.apply(&swap).unwrap();
    assert_eq!(ids(&set), ["a", "d", "c"]);
    assert_eq!((set.places[1].id, set.places[1].note.as_str()), (2, "hands up"));
    assert_eq!(set.places[1].enter, Some(join(96, 8, 16)));
    assert_eq!(set.places[2].enter, Some(join(32, 0, 16)));
    assert_eq!(at(&set, &grids), [0, 96, 120]);
}

#[test]
fn what_is_kept_together_moves_together() {
    let whole = [part(0, 112, 1)];
    let (mut set, _) = abc();
    set.apply(&insert(3, "d", &whole, None)).unwrap();
    set.apply(&Edit::KeepWithNext { place: 2, keep: true }).unwrap();
    refused(&mut set, insert(2, "x", &whole, None), "edit.kept_together");
    refused(&mut set, Edit::Move { place: 1, index: 1 }, "edit.kept_together");
    set.apply(&Edit::Move { place: 3, index: 0 }).unwrap();
    assert_eq!(ids(&set), ["b", "c", "a", "d"]);
    // Without its end, the sequence must not take in the next stranger.
    set.apply(&Edit::Remove { place: 3 }).unwrap();
    assert!(!set.places[0].keep_with_next);
    set.apply(&Edit::Pin { place: 1, at: Some(bars(96)) }).unwrap();
    refused(&mut set, Edit::Move { place: 1, index: 0 }, "edit.pinned");
    refused(&mut set, Edit::Pin { place: 2, at: Some(0) }, "edit.first_place");
}

#[test]
fn a_gap_on_purpose_is_silence_in_the_beat_before_it() {
    let (mut set, mut grids) = abc();
    grids.insert("a".into(), Grid::steady(100.0, 0));
    set.apply(&Edit::Join { place: 2, join: None }).unwrap();
    set.apply(&Edit::InsertGap { index: 1, length: bars(2) }).unwrap();
    assert_eq!(ids(&set), ["a", "-", "b", "c"]);
    assert_eq!(set.track_list().len(), 3);
    let line = Timeline::new(&set, &grids);
    close(line.heard(1).0, 112.0 * 2.4);
    close(line.heard(2).0, 114.0 * 2.4);
    assert!(line.places.iter().all(|p| p.problems.is_empty()));
}

#[test]
fn rejected_tracks_and_bad_numbers() {
    let (mut set, _) = abc();
    for _ in 0..2 {
        set.apply(&Edit::PassOver { track: track("x") }).unwrap();
    }
    assert_eq!(set.passed_over.len(), 1);
    set.apply(&Edit::TakeBack { uid: "x".into() }).unwrap();
    assert!(set.passed_over.is_empty());
    refused(&mut set, Edit::Rounds { place: 1, part: 0, times: 0 }, "edit.bad_parts");
    refused(&mut set, Edit::Parts { place: 1, parts: vec![] }, "edit.bad_parts");
    refused(&mut set, Edit::Slip { place: 2, by: i64::MAX }, "edit.bad_join");
    refused(&mut set, Edit::Tempo { tempo: SetTempo::Fixed(f64::NAN) }, "edit.bad_tempo");
    refused(&mut set, Edit::Remove { place: 99 }, "edit.no_such_place");
    // One gesture of several edits: all or none.
    let edits = vec![Edit::Remove { place: 1 }, Edit::Remove { place: 1 }];
    refused(&mut set, Edit::Together { edits }, "edit.no_such_place");
}

#[test]
fn a_set_plays_on_when_something_is_missing() {
    let (mut set, mut grids) = abc();
    grids.remove("b");
    set.apply(&Edit::Parts { place: 1, parts: vec![part(0, 50, 1)] }).unwrap();
    set.apply(&Edit::Slip { place: 3, by: bars(500) }).unwrap();
    let line = Timeline::new(&set, &grids);
    assert_eq!(line.places[1].problems, [Problem::ExitNotPlayed, Problem::NoGrid]);
    assert_eq!(line.places[2].problems, [Problem::EntryNotPlayed]);
    close(line.heard(1).0, 100.0);
    assert!(Timeline::new(&Set::new("empty"), &grids).length() == 0.0);
}

// ── Anything goes ────────────────────────────────────────────────────────

struct Dice(u64);
impl Dice {
    fn roll(&mut self, sides: i64) -> i64 {
        self.0 = self.0.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
        ((self.0 >> 33) % sides as u64) as i64
    }
}

/// Random sets: time only runs forward, never jumps, reads both ways, and a
/// pin never moves.
#[test]
fn random_sets_hold_together() {
    let mut dice = Dice(211);
    for _ in 0..400 {
        let mut set = Set::new("random");
        let mut grids = Grids::new();
        for i in 0..6 {
            let uid = i.to_string();
            let mut grid = Grid::steady(90.0 + dice.roll(900) as f64 / 10.0, dice.roll(1_000_000_000));
            grid = grid
                .with_metre(0, [&[2, 2, 2, 2][..], &[3, 3], &[2, 2, 3], &[2, 2, 2]][dice.roll(4) as usize])
                .unwrap();
            // Change metre at any step, also in the middle of a beat.
            grid = grid.with_metre(steps(20 + dice.roll(400)), &[2, 2, 2]).unwrap();
            let marker = steps(100 + dice.roll(200));
            grid = grid.with_marker(marker).unwrap();
            let there = grid.markers[1].sound_ns;
            grids.insert(uid.clone(), grid.marker_moved(marker, there + dice.roll(400_000_000) - 200_000_000).unwrap());
            let parts = [part(0, 20, 1), part(20, 1 + dice.roll(8), 1 + dice.roll(4) as u32), part(40, 20, 1)];
            let mut j = join(38 + dice.roll(20), dice.roll(4), dice.roll(20));
            j.a_at += steps(dice.roll(16));
            j.matching = [Match::Beat, Match::Step][dice.roll(2) as usize];
            j.tempo.pace = [Pace::Same, Pace::Half, Pace::Double][dice.roll(3) as usize];
            set.apply(&insert(i, &uid, &parts, Some(j))).unwrap();
        }
        let free = Timeline::new(&set, &grids);
        let pin = free.places[4].at + bars(dice.roll(20) - 4);
        set.apply(&Edit::Pin { place: 5, at: Some(pin) }).unwrap();
        let line = Timeline::new(&set, &grids);
        assert_eq!(line.places[4].at, pin);
        if let Some(Fit::Short { offer: Some(offer), .. }) = line.places[4].fit.clone() {
            let mut taken = set.clone();
            taken.apply(&Edit::Parts { place: offer.place, parts: offer.parts }).unwrap();
            assert_eq!(Timeline::new(&taken, &grids).places[4].fit, Some(Fit::Exact));
        }
        for i in 0..6 {
            let p = &line.places[i];
            let mut last = line.second_at(i, p.enters as f64);
            if i > 0 {
                let a = &line.places[i - 1];
                close(last, line.second_at(i - 1, (a.enters + p.at - a.at) as f64));
            }
            for played in (p.enters..p.leaves).step_by(STEP as usize / 2).skip(1) {
                let now = line.second_at(i, played as f64);
                // Half a step is never under 10 ms or over 2 s here.
                assert!(now > last + 0.005 && now < last + 2.0, "place {i}: {last} to {now}");
                last = now;
            }
            let middle = (p.enters + p.leaves) as f64 / 2.0;
            assert!((line.played_at(i, line.second_at(i, middle)) - middle).abs() < 0.01);
        }
    }
}

/// Six hours in, a beat is still exactly where a calculator puts it.
#[test]
fn nothing_drifts_over_hours() {
    let mut set = build(&[insert(0, "a", &[part(0, 1, 9999)], None)]);
    set.apply(&insert(1, "b", &[part(0, 8, 1)], None)).unwrap();
    let grids = Grids::from([("a".into(), Grid::steady(111.0, 0)), ("b".into(), Grid::steady(111.0, 0))]);
    let line = Timeline::new(&set, &grids);
    let exact = 9999.0 * 4.0 * 60.0 / 111.0;
    assert!(exact > 6.0 * 3600.0 - 10.0);
    assert!((line.heard(1).0 - exact).abs() < 1e-8);
}
