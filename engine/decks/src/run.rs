//! Engine tests 4 and 6 without a page: two decks play off their own tempo with key
//! lock, and one of them loops, jumps or is nudged every second.

use std::path::Path;
use std::thread;
use std::time::Duration;

use crate::messages::{Command, SoundState};
use crate::planner::{Ask, Planner};
use crate::sound::{self, now};
use crate::track;

const EVERY: u64 = 1_000_000_000; // ns between two changes

/// Prints a line a minute, then the verdict. True when both tests passed.
pub fn run(files: [&Path; 2], minutes: f64, aloud: bool) -> Result<bool, String> {
    let (sound, lines) = sound::open()?;
    let mut planner = Planner::new(sound.rate, lines, sound.health.clone(), sound.device.clone());
    planner.quiet(!aloud);
    for (deck, file) in files.into_iter().enumerate() {
        let path = file.display().to_string();
        let (track, _) = track::load(file, sound.rate, 0.0).map_err(|e| format!("{path}: {e}"))?;
        planner.ask(Ask::Command(Command::Load { deck, path: path.clone(), bpm: 0.0 }, now()));
        planner.ask(Ask::Loaded { deck, path, result: Ok(track) });
    }
    sound::hurry(sound.rate);
    let wait = |planner: &mut Planner, until: &dyn Fn(&Planner) -> bool| {
        while !until(planner) {
            planner.tick();
            thread::sleep(Duration::from_millis(2));
        }
    };
    wait(&mut planner, &|p| p.deck_ready(0) && p.deck_ready(1));
    let state = planner.state();
    println!("{}, {} Hz, {} frames a buffer", state.sound.device, state.sound.rate, state.sound.buffer);
    for command in script_start() {
        planner.ask(Ask::Command(command, now()));
    }
    let warm = now() + 2_000_000_000;
    wait(&mut planner, &|_| now() > warm);
    planner.ask(Ask::Command(Command::Clear, now()));

    let (began, length) = (now(), (minutes * 60e9) as u64);
    let (mut step, mut minute) = (0, 1);
    while now() - began < length {
        if now() - began >= step * EVERY {
            for command in script(step, &planner) {
                planner.ask(Ask::Command(command, now()));
            }
            step += 1;
        }
        planner.tick();
        if now() - began >= minute * 60_000_000_000 {
            println!("{minute} min: {}", line(&planner.state().sound));
            minute += 1;
        }
        thread::sleep(Duration::from_millis(2));
    }
    let end = planner.state().sound;
    let half = f64::from(end.buffer) / f64::from(end.rate) * 500.0;
    let steady = end.dropouts == 0 && end.slowest < half;
    let ready = end.ready > 0 && end.ready_slow * 1000 <= end.ready && end.late == 0 && end.missing == 0;
    println!("\n{}", line(&end));
    println!("Test 6, no dropouts (none, slowest buffer under {half:.1} ms): {}", verdict(steady));
    println!("Test 4, ready in time (under 2.9 ms in 999 of 1,000, none late): {}", verdict(ready));
    println!("How loops and jumps sound is for your ears: the Two decks page.");
    Ok(steady && ready)
}

fn verdict(pass: bool) -> &'static str {
    if pass { "PASSED" } else { "FAILED" }
}

fn line(s: &SoundState) -> String {
    format!(
        "{} dropouts, slowest buffer {:.2} ms | {} changes, slowest ready in {:.2} ms, {} over 2.9 ms, {} late, {} without key lock",
        s.dropouts, s.slowest, s.ready, s.ready_slowest, s.ready_slow, s.late, s.missing
    )
}

fn script_start() -> Vec<Command> {
    vec![
        Command::Tempo { deck: 0, tempo: 1.04 },
        Command::Tempo { deck: 1, tempo: 0.96 },
        Command::Play { deck: 0 },
        Command::Play { deck: 1 },
    ]
}

/// The same every time, so that two runs can be compared.
fn script(step: u64, planner: &Planner) -> Vec<Command> {
    let deck = (step % 2) as usize;
    let state = &planner.state().decks[deck];
    if !state.playing {
        return vec![Command::Cue { deck }, Command::Play { deck }]; // it reached the end
    }
    let turn = step / 2;
    if state.length - state.at < 60.0 {
        // Back towards the start, a whole number of bars.
        let beats = (state.at * state.bpm.unwrap_or(120.0) / 60.0 / 4.0).floor() * 4.0 - 16.0;
        return vec![Command::Loop { deck, beats: 0.0 }, Command::Jump { deck, beats: -beats.max(0.0) }];
    }
    match turn % 8 {
        0 => vec![Command::Jump { deck, beats: 16.0 }],
        1 => vec![Command::Loop { deck, beats: 1.0 }],
        2 => vec![Command::Loop { deck, beats: 0.125 }],
        3 => vec![Command::Loop { deck, beats: 0.0 }],
        4 => vec![Command::Jump { deck, beats: -4.0 }],
        5 => vec![Command::Nudge { deck, ms: 5.0 }],
        6 => vec![Command::Tempo { deck, tempo: 1.0 + ((turn % 5) as f64 + 2.0) / 100.0 }],
        _ => vec![
            Command::Loop { deck, beats: 4.0 },
            Command::Jump { deck, beats: 4.0 },
            Command::Loop { deck, beats: 0.0 },
        ],
    }
}
