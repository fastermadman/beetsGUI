//! At 0 % the sound is the file, bit for bit, also in loops and after jumps.

mod common;

use common::*;
use decks::messages::Command::*;

const FADE: i64 = 220;

/// Where in the file the frames from `from` on are, given that they all are there.
#[track_caller]
fn place(out: &[decks::Frame], near: impl Iterator<Item = i64>) -> i64 {
    let mut near = near;
    near.find(|&at| out.iter().zip(at..).all(|(f, i)| f[0] == noise(i))).expect("not the file, bit for bit")
}

#[test]
fn plays_the_file() {
    let mut rig = Rig::new(track(4, noise));
    rig.ask(Play { deck: 0 });
    let out = rig.play(3 * 44_100);
    // The first 1.25 ms fade in.
    assert_eq!(place(&out[60..], 0..100), 60);
    assert!(out[60..].iter().zip(60..).all(|(f, i)| f[1] == -noise(i) / 2.0));
}

#[test]
fn every_round_is_the_file_but_for_5_ms() {
    for (beats, rounds) in [(0.125, 40), (0.25, 20), (1.0, 8), (4.0, 3), (128.0, 2)] {
        let length = (beats * BEAT as f64).round() as i64;
        let seconds = (length * 2 / 44_100 + 8) as usize;
        let mut rig = Rig::new(track(seconds, noise));
        rig.ask(Play { deck: 0 });
        rig.play(10_000);
        rig.ask(Loop { deck: 0, beats });
        let out = rig.play((length * rounds + 2048) as usize);
        let begin = place(&out[..64], 9_000..12_000);
        let start = (rig.planner.state().decks[0].loop_from.unwrap() * 44_100.0).round() as i64;
        let mut whole = 0;
        for (i, frame) in out.iter().enumerate() {
            let on = begin + i as i64 - start;
            let into = if on < 0 { on } else { on.rem_euclid(length) };
            if into < length - FADE {
                assert_eq!(frame[0], noise(start + into), "{beats} beats, {i}: {into} into the loop");
                whole += 1;
            }
        }
        assert!(whole as i64 >= rounds * (length - FADE), "{beats}");
        rig.all_in_time();
    }
}

#[test]
fn leaving_a_loop_goes_straight_on() {
    let mut rig = Rig::new(track(20, noise));
    rig.ask(Play { deck: 0 });
    rig.play(5_000);
    rig.ask(Loop { deck: 0, beats: 1.0 });
    let out = rig.play(3 * BEAT as usize + 5_000);
    let last = place(&out[out.len() - 64..], 5_000..30_000);
    rig.ask(Loop { deck: 0, beats: 0.0 });
    let out = rig.play(3 * BEAT as usize);
    assert_eq!(place(&out, [last + 64].into_iter()), last + 64);
}

#[test]
fn a_shorter_loop_and_a_moved_loop_stay_on_the_beat() {
    let mut rig = Rig::new(track(30, noise));
    rig.ask(Play { deck: 0 });
    rig.play(5_000);
    rig.ask(Loop { deck: 0, beats: 4.0 });
    let out = rig.play(3 * BEAT as usize);
    let before = place(&out[out.len() - 64..], 0..200_000) + 64;
    rig.ask(Loop { deck: 0, beats: 0.5 });
    rig.ask(Jump { deck: 0, beats: 8.0 });
    let out = rig.play(BUFFER * 5);
    let after = place(&out[out.len() - 64..], 8 * BEAT..13 * BEAT) + 64;
    // Whole half beats away, apart from the time that passed.
    assert_eq!((after - before - out.len() as i64).rem_euclid(BEAT / 2), 0);
    let deck = &rig.planner.state().decks[0];
    let (from, to) = (deck.loop_from.unwrap(), deck.loop_to.unwrap());
    let after = after as f64 / 44_100.0;
    assert!(from <= after && after < to, "{after} is outside {from} to {to}");
}

#[test]
fn a_jump_on_the_beat_lands_on_the_beat() {
    let mut rig = Rig::new(track(30, noise));
    rig.ask(Snap { on: true });
    rig.ask(Play { deck: 0 });
    rig.play(5_000);
    rig.ask(Jump { deck: 0, beats: 4.0 });
    let out = rig.play(2 * BEAT as usize);
    let begin = place(&out[..64], 4_000..6_000);
    let beat = (BEAT - begin) as usize;
    assert_eq!(out[beat - FADE as usize - 1][0], noise(BEAT - FADE - 1));
    assert_eq!(place(&out[beat..], [5 * BEAT].into_iter()), 5 * BEAT);
}

#[test]
fn the_file_comes_back_after_a_tempo_change_and_a_nudge() {
    let mut rig = Rig::new(track(30, noise));
    rig.ask(Play { deck: 0 });
    for upset in [Tempo { deck: 0, tempo: 1.04 }, Nudge { deck: 0, ms: 5.0 }] {
        rig.ask(upset);
        rig.play(44_100);
        rig.ask(Tempo { deck: 0, tempo: 1.0 });
        rig.play(44_100);
        let out = rig.play(4096);
        place(&out, 0..30 * 44_100);
    }
}

#[test]
fn cue_goes_back_and_waits_there() {
    let mut rig = Rig::new(track(30, noise));
    rig.ask(Jump { deck: 0, beats: 2.0 });
    rig.play(BUFFER * 4);
    rig.ask(Cue { deck: 0 });
    rig.ask(Play { deck: 0 });
    rig.play(20_000);
    rig.ask(Cue { deck: 0 });
    let out = rig.play(BUFFER * 8);
    assert_eq!(out.last(), Some(&[0.0; 2]));
    rig.ask(Play { deck: 0 });
    let out = rig.play(20_000);
    assert_eq!(place(&out[60..], 0..2 * BEAT + 100), 2 * BEAT + 60);
}
