//! With key lock on: the key stays, the changes come in time, and there is no click.

mod common;

use common::*;
use decks::Frame;
use decks::messages::Command::*;

fn tone(hz: f64) -> impl Fn(i64) -> f32 {
    move |i| (std::f64::consts::TAU * hz * i as f64 / f64::from(RATE)).sin() as f32 * 0.5
}

/// How much of the left channel is at `hz`.
fn amount(out: &[Frame], hz: f64) -> f64 {
    let (mut re, mut im) = (0.0, 0.0);
    for (i, frame) in out.iter().enumerate() {
        let (sin, cos) = (std::f64::consts::TAU * hz * i as f64 / f64::from(RATE)).sin_cos();
        let window = 0.5 - 0.5 * (std::f64::consts::TAU * i as f64 / out.len() as f64).cos();
        re += f64::from(frame[0]) * cos * window;
        im += f64::from(frame[0]) * sin * window;
    }
    re.hypot(im) * 4.0 / out.len() as f64
}

#[test]
fn the_key_stays_when_the_tempo_moves() {
    for on in [true, false] {
        let mut rig = Rig::new(track(20, tone(440.0)));
        rig.ask(KeyLock { on });
        rig.ask(Play { deck: 0 });
        rig.ask(Tempo { deck: 0, tempo: 1.06 });
        rig.play(20_000);
        let out = rig.play(44_100);
        let (own, moved) = (amount(&out, 440.0), amount(&out, 440.0 * 1.06));
        let (loud, quiet) = if on { (own, moved) } else { (moved, own) };
        assert!(loud > 0.45 && quiet < 0.02, "key lock {on}: {own} at the key, {moved} beside it");
        rig.all_in_time();
    }
}

#[test]
fn a_thousand_changes_come_in_time_and_none_clicks() {
    // Two slow tones: any step in them is a click, and nothing else is.
    let sound = |i: i64| tone(55.0)(i) + 0.4 * tone(220.0)(i);
    let steepest = |out: &[Frame]| out.windows(2).map(|w| (w[1][0] - w[0][0]).abs()).fold(0.0, f32::max);
    for through in [false, true] {
        let mut rig = Rig::new(track(120, sound));
        rig.ask(Through { on: through });
        rig.ask(Tempo { deck: 0, tempo: 1.06 });
        rig.ask(Play { deck: 0 });
        rig.play(20_000);
        let normal = steepest(&rig.play(44_100));
        for round in 0..100 {
            for beats in [0.125, 0.25, 4.0, 0.0] {
                rig.ask(Loop { deck: 0, beats });
                rig.ask(Jump { deck: 0, beats: if round % 2 == 0 { 4.0 } else { -4.0 } });
                let out = rig.play(3_000 + 37 * round);
                let steep = steepest(&out);
                // 5 ms from the top of the wave to the bottom is steeper than the tones are.
                assert!(steep < normal + 1.2 / 140.0, "{beats} beats, round {round}: {steep}, usually {normal}");
            }
        }
        rig.all_in_time();
        assert!(rig.planner.state().sound.ready > 700, "{:?}", rig.planner.state().sound);
    }
}

#[test]
fn the_helper_can_be_away_for_a_moment() {
    let mut rig = Rig::new(track(20, tone(440.0)));
    rig.ask(Tempo { deck: 0, tempo: 1.06 });
    rig.ask(Play { deck: 0 });
    rig.play(20_000);
    // 100 ms without it: the pitch follows the tempo, and the sound goes on.
    let mut out = vec![[0.0; 2]; BUFFER * 17];
    for buffer in out.chunks_mut(BUFFER) {
        rig.mixer.fill(buffer, 0);
    }
    for quarter in out.chunks(441) {
        assert!(quarter.iter().any(|f| f[0].abs() > 0.1), "a hole in the sound");
    }
    rig.play(4096);
    assert_eq!(rig.planner.state().sound.missing, 1);
    assert!(amount(&rig.play(44_100), 440.0) > 0.45);
}
