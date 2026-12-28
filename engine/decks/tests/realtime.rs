//! The sound card's thread never asks for memory or gives any back.

mod common;

use std::alloc::{GlobalAlloc, Layout, System};
use std::cell::Cell;

use common::*;
use decks::messages::Command::*;

struct Counting;

thread_local! {
    static WATCHED: Cell<bool> = const { Cell::new(false) };
    static COUNT: Cell<u32> = const { Cell::new(0) };
}

fn seen() {
    if WATCHED.get() {
        COUNT.set(COUNT.get() + 1);
    }
}

// SAFETY: hands everything on to the system's allocator unchanged.
unsafe impl GlobalAlloc for Counting {
    unsafe fn alloc(&self, layout: Layout) -> *mut u8 {
        seen();
        unsafe { System.alloc(layout) }
    }
    unsafe fn dealloc(&self, at: *mut u8, layout: Layout) {
        seen();
        unsafe { System.dealloc(at, layout) }
    }
}

#[global_allocator]
static MEMORY: Counting = Counting;

#[test]
fn no_memory_is_asked_for_while_playing() {
    let mut rig = Rig::new(track(20, noise));
    rig.load(1, track(20, noise));
    let mut buffer = [[0.0; 2]; BUFFER];
    let mut fill = |rig: &mut Rig| {
        for _ in 0..40 {
            WATCHED.set(true);
            rig.mixer.fill(&mut buffer, 0);
            WATCHED.set(false);
            rig.planner.tick();
        }
    };
    let script = [
        Play { deck: 0 },
        Play { deck: 1 },
        Tempo { deck: 0, tempo: 1.04 },
        Loop { deck: 0, beats: 0.125 },
        Jump { deck: 1, beats: 4.0 },
        Loop { deck: 0, beats: 0.0 },
        Nudge { deck: 1, ms: 5.0 },
        Tempo { deck: 0, tempo: 1.0 },
        Cue { deck: 1 },
    ];
    for command in script {
        rig.ask(command);
        fill(&mut rig);
    }
    // Another track: the old one's memory goes back on the helper.
    let next = track(5, noise);
    rig.ask(Load { deck: 0, path: "next".into(), bpm: 0.0 });
    rig.planner.ask(decks::planner::Ask::Loaded { deck: 0, path: "next".into(), result: Ok(next) });
    fill(&mut rig);
    assert!(rig.planner.deck_ready(0));
    assert_eq!(COUNT.get(), 0);
}
