//! The helper. It decides where each deck goes next, and makes the key-locked sound
//! ahead of time. It may be late; the mixer copes.
//!
//! Loops, jumps and cues are all the same thing here: a seam, planned a moment ahead.
//! What comes after a seam is made ready *before* the mixer hears about the seam, so
//! a jump is never half there.

use std::sync::Arc;
use std::sync::atomic::Ordering::Relaxed;
use std::sync::mpsc::Sender;

use crate::beat::Grid;
use crate::key::{CHUNK, Corrector};
use crate::messages::{Command, DeckState, State};
use crate::mixer::{DECKS, Lines, Msg, Report, Spot};
use crate::sinc::HALF;
use crate::sound::{Health, now};
use crate::track::Track;
use crate::{Frame, fade};

/// Corrected sound is made this far ahead: 46 ms, so the helper may be kept waiting
/// that long. Longer would make the pitch slower to follow a move of the tempo.
pub const LEAD: i64 = 2048;
/// Smaller moves leave the pitch alone. It is 5 cents, about the least people hear.
const UNHEARD: f64 = 0.003;
/// Corrected sound that must be there before a change of place is sent.
const ENOUGH: usize = 3;
/// Half of a 256-frame buffer at 44.1 kHz, in ms.
pub const HALF_BUFFER: f64 = 2.9;

pub enum Ask {
    /// With when it was asked for, on `sound::now`'s clock.
    Command(Command, u64),
    /// A track has been read, for the deck that asked for this path.
    Loaded {
        deck: usize,
        path: String,
        result: Result<Track, String>,
    },
    Page(Sender<Out>),
}

/// What goes out to a page.
#[derive(Clone)]
pub enum Out {
    State(String),
    /// The deck, then a waveform file.
    Wave(Arc<Vec<u8>>),
}

#[derive(Debug, Clone, Copy)]
struct Seam {
    at: i64,
    shift: i64,
    /// The corrector has heard the way through it, so it needs no fresh start.
    through: bool,
}

#[derive(Debug, Clone, Copy)]
struct Loop {
    start: i64,
    length: i64,
    beats: f64,
}

struct Making {
    /// The place this stream began.
    at: i64,
    /// The next frame to make.
    next: i64,
}

#[derive(Default)]
struct Deck {
    track: Option<Arc<Track>>,
    state: DeckState,
    /// Every change of place, oldest first. The first ones have been played.
    seams: Vec<Seam>,
    spot: Spot,
    looping: Option<Loop>,
    cue: i64,
    /// What to do once the deck stands still, not before this many reports.
    then: Option<(Then, u64)>,
    /// A jump on its way: at this tape frame, this far.
    waiting: Option<(i64, i64)>,
    making: Option<Making>,
    lock_sent: bool,
    /// When the tempo came back to the file's own, in tape frames.
    home: Option<i64>,
    /// Seams heard so far, to tell the page when it happens.
    passed: usize,
}

enum Then {
    Load(Track),
    Cue,
}

pub struct Planner {
    rate: u32,
    lines: Lines,
    health: Arc<Health>,
    device: String,
    decks: [Deck; DECKS],
    correctors: [Corrector; DECKS],
    report: Option<Report>,
    /// Reports so far.
    heard_of: u64,
    key_lock: bool,
    snap: bool,
    through: bool,
    pages: Vec<Sender<Out>>,
    waves: [Option<Arc<Vec<u8>>>; DECKS],
    changed: bool,
    told: u64,
    began: u64,
    ready: Ready,
    late_before: (u32, u32),
}

#[derive(Default, Clone, Copy)]
struct Ready {
    count: u64,
    slowest: f64,
    slow: u64,
}

impl Ready {
    fn add(&mut self, since: u64) {
        let ms = (now() - since) as f64 / 1e6;
        self.count += 1;
        self.slowest = self.slowest.max(ms);
        self.slow += u64::from(ms > HALF_BUFFER);
    }
}

impl Deck {
    fn shift_at(&self, tape: i64) -> i64 {
        self.seams.iter().rev().find(|s| s.at <= tape).or(self.seams.first()).map_or(0, |s| s.shift)
    }

    /// What is played at a tape frame, with the 5 ms blends. A stream that began at
    /// `from` hears its own place before that, not what was really played.
    fn heard(&self, tape: i64, from: i64, fade: i64) -> Frame {
        let Some(track) = &self.track else { return [0.0; 2] };
        let tape_from = tape.max(from);
        let i = self.seams.iter().rposition(|s| s.at <= tape_from).unwrap_or(0);
        let Some(seam) = self.seams.get(i) else { return [0.0; 2] };
        let here = track.frame(tape + seam.shift);
        let since = tape - seam.at;
        if since >= fade || seam.at <= from || i == 0 {
            return here;
        }
        let old = track.frame(tape + self.seams[i - 1].shift);
        let gone = (0.5 - 0.5 * (std::f64::consts::PI * since as f64 / fade as f64).cos()) as f32;
        std::array::from_fn(|c| old[c] + (here[c] - old[c]) * gone)
    }

    fn beat(&self, rate: u32) -> Grid {
        let fallback = Grid { beat: f64::from(rate) / 2.0, first: 0.0 };
        self.track.as_ref().and_then(|t| t.grid).unwrap_or(fallback)
    }
}

impl Planner {
    pub fn new(rate: u32, lines: Lines, health: Arc<Health>, device: String) -> Planner {
        Planner {
            rate,
            lines,
            health,
            device,
            decks: std::array::from_fn(|_| Deck {
                state: DeckState { tempo: 1.0, loop_beats: 4.0, ..DeckState::default() },
                ..Deck::default()
            }),
            correctors: std::array::from_fn(|_| Corrector::new(rate)),
            report: None,
            heard_of: 0,
            key_lock: true,
            snap: false,
            through: true,
            pages: Vec::new(),
            waves: [None, None],
            changed: true,
            told: 0,
            began: now(),
            ready: Ready::default(),
            late_before: (0, 0),
        }
    }

    pub fn ask(&mut self, ask: Ask) {
        self.listen();
        match ask {
            Ask::Command(command, asked) => self.command(command, asked),
            Ask::Loaded { deck, path, result } => self.loaded(deck, &path, result),
            Ask::Page(page) => {
                for wave in self.waves.iter().flatten() {
                    let _ = page.send(Out::Wave(wave.clone()));
                }
                self.pages.push(page);
            }
        }
        self.changed = true;
    }

    /// Whether a page is listening. Pages that went away are noticed when told something.
    pub fn alone(&self) -> bool {
        self.pages.is_empty()
    }

    /// A waveform for the page, drawn before the track is ready to play.
    pub fn wave(&mut self, deck: usize, wave: Vec<u8>) {
        let mut out = vec![deck as u8];
        out.extend(wave);
        let out = Arc::new(out);
        self.waves[deck] = Some(out.clone());
        self.pages.retain(|p| p.send(Out::Wave(out.clone())).is_ok());
    }

    fn send(&mut self, deck: usize, mut message: Msg) {
        // The ring holds over a second, so it is only full when no sound is running.
        for _ in 0..1000 {
            match self.lines.messages[deck].push(message) {
                Ok(()) => return,
                Err(rtrb::PushError::Full(back)) => message = back,
            }
            std::thread::sleep(std::time::Duration::from_millis(1));
        }
    }

    fn listen(&mut self) {
        while let Ok(report) = self.lines.reports.pop() {
            self.report = Some(report);
            self.heard_of += 1;
        }
        if let Some(report) = self.report {
            for (deck, spot) in self.decks.iter_mut().zip(report.spots) {
                deck.spot = spot;
            }
        }
        for trash in &mut self.lines.garbage {
            while trash.pop().is_ok() {}
        }
    }

    /// The first tape frame that can still be changed: one buffer after the next one.
    fn soon(&self, deck: usize) -> i64 {
        let d = &self.decks[deck];
        if !d.spot.moving {
            return d.spot.tape;
        }
        let frames = self.report.map_or(CHUNK, |r| r.frames.max(CHUNK)) as f64;
        let at = d.spot.tape + (frames * (d.state.tempo + 0.01)).ceil() as i64 + 32;
        // Not in the middle of another change: that one is finished first.
        let fade = fade(self.rate);
        d.seams.iter().find(|s| s.at < at && at < s.at + fade).map_or(at, |s| s.at + fade)
    }

    fn command(&mut self, command: Command, asked: u64) {
        let deck = match command {
            Command::Load { deck, .. } | Command::Play { deck } | Command::Cue { deck } => deck,
            Command::Loop { deck, .. } | Command::Jump { deck, .. } => deck,
            Command::Nudge { deck, .. } | Command::Tempo { deck, .. } => deck,
            Command::KeyLock { on } => return self.key_lock = on,
            Command::Snap { on } => return self.snap = on,
            Command::Through { on } => return self.through = on,
            Command::Clear => return self.clear(),
        };
        let Some(d) = self.decks.get_mut(deck) else { return };
        if let Command::Load { path, .. } = command {
            // The door reads the file and comes back with `Ask::Loaded`.
            d.state.path = Some(path);
            d.state.loading = true;
            d.state.failed = None;
            return;
        }
        if d.track.is_none() || d.then.is_some() {
            return;
        }
        match command {
            Command::Play { .. } => {
                d.state.playing = !d.state.playing;
                let on = d.state.playing;
                self.send(deck, Msg::Play(on));
            }
            Command::Cue { .. } if d.state.playing || d.spot.moving => {
                d.state.playing = false;
                d.then = Some((Then::Cue, self.heard_of + 2));
                self.send(deck, Msg::Play(false));
            }
            Command::Cue { .. } => d.cue = d.spot.tape + d.shift_at(d.spot.tape),
            Command::Loop { beats, .. } => self.set_loop(deck, beats, asked),
            Command::Jump { beats, .. } => self.jump(deck, beats, asked),
            Command::Nudge { ms, .. } => {
                let frames = (ms.clamp(-1000.0, 1000.0) / 1000.0 * f64::from(self.rate)).round();
                self.send(deck, Msg::Nudge(frames));
            }
            Command::Tempo { tempo, .. } => {
                d.state.tempo = tempo.clamp(0.5, 2.0);
                let tempo = d.state.tempo;
                self.send(deck, Msg::Tempo(tempo));
                self.mind_the_key(deck);
            }
            _ => {}
        }
    }

    fn loaded(&mut self, deck: usize, path: &str, result: Result<Track, String>) {
        let Some(d) = self.decks.get_mut(deck) else { return };
        if d.state.path.as_deref() != Some(path) {
            return; // another file was asked for since
        }
        match result {
            Ok(track) => {
                d.state.playing = false;
                d.then = Some((Then::Load(track), self.heard_of + 2));
                self.send(deck, Msg::Play(false));
            }
            Err(why) => (d.state.loading, d.state.failed) = (false, Some(why)),
        }
    }

    fn clear(&mut self) {
        self.health.clear();
        self.ready = Ready::default();
        self.began = now();
        self.late_before = self.late();
    }

    fn late(&self) -> (u32, u32) {
        (self.decks.iter().map(|d| d.spot.late).sum(), self.decks.iter().map(|d| d.spot.missing).sum())
    }

    /// From tape frame `at` on, the deck is `shift` away. Later plans are dropped, and
    /// the sound after the seam is made ready before anything is sent.
    fn go(&mut self, deck: usize, at: i64, shift: i64, asked: u64) {
        let d = &mut self.decks[deck];
        let before = d.shift_at(at);
        let dropped = d.seams.iter().any(|s| s.at >= at);
        d.seams.retain(|s| s.at < at);
        if before == shift && !dropped {
            return;
        }
        d.seams.push(Seam { at, shift, through: false });
        if d.making.is_some() {
            self.start_stream(deck, at);
            self.ready.add(asked);
        }
        self.send(deck, Msg::Seam { at, shift });
    }

    /// Makes the first corrected sound from `at` on, then sends it all at once.
    fn start_stream(&mut self, deck: usize, at: i64) {
        let from = at - HALF as i64;
        let fade = fade(self.rate);
        let d = &self.decks[deck];
        let pitch = 1.0 / d.state.tempo;
        let corrector = &mut self.correctors[deck];
        let source = |i: i64| d.heard(i, at, fade);
        corrector.start(from, pitch, &source);
        let chunks: [_; ENOUGH] = std::array::from_fn(|_| corrector.next(pitch, &source));
        self.send(deck, Msg::Stream { at, from });
        for chunk in chunks {
            self.send(deck, Msg::Wet(chunk));
        }
        self.decks[deck].making = Some(Making { at, next: from + (ENOUGH * CHUNK) as i64 });
    }

    fn set_loop(&mut self, deck: usize, beats: f64, asked: u64) {
        let soon = self.soon(deck);
        let grid = self.decks[deck].beat(self.rate);
        let d = &mut self.decks[deck];
        let here = soon + d.shift_at(soon);
        if beats <= 0.0 {
            if d.looping.take().is_some() {
                let shift = d.shift_at(soon);
                self.go(deck, soon, shift, asked);
            }
            return;
        }
        let beats = beats.clamp(0.125, 128.0);
        d.state.loop_beats = beats;
        let start = match d.looping {
            Some(old) => old.start,
            None if self.snap => nearest(here, grid),
            None => here,
        };
        let length = (beats * grid.beat).round() as i64;
        d.looping = Some(Loop { start, length, beats });
        // Already past the new end: go back a whole number of rounds. This change and
        // the one at the end must both fit before it, so just before counts as past.
        let past = here + 2 * fade(self.rate) - start;
        let rounds = if past >= length { past.div_euclid(length) } else { 0 };
        let shift = d.shift_at(soon) - rounds * length;
        self.go(deck, soon, shift, asked);
        // The end of a short loop can be very near.
        self.plan_rounds(deck);
        self.make(deck);
    }

    fn jump(&mut self, deck: usize, beats: f64, asked: u64) {
        let soon = self.soon(deck);
        let grid = self.decks[deck].beat(self.rate);
        let d = &mut self.decks[deck];
        let far = (beats * grid.beat).round() as i64;
        let shift = d.shift_at(soon);
        let mut at = soon;
        if self.snap && d.spot.moving {
            // The change is over just as the beat comes, so the beat keeps its attack.
            let fade = fade(self.rate);
            let next = ((soon + fade + shift) as f64 - grid.first) / grid.beat;
            at = (grid.first + next.ceil() * grid.beat).round() as i64 - shift - fade;
        }
        let (to, end) = (at + shift + far, d.track.as_ref().map_or(0, |t| t.frames.len() as i64));
        if !(0..end).contains(&to) {
            return;
        }
        if at == soon {
            self.land(deck, at, far, asked);
        } else {
            d.waiting = Some((at, far));
        }
    }

    /// A jump, and the loop moves with it.
    fn land(&mut self, deck: usize, at: i64, far: i64, asked: u64) {
        let fade = fade(self.rate);
        let d = &mut self.decks[deck];
        let mut shift = d.shift_at(at);
        if let Some(looping) = &mut d.looping {
            // Too near the end for both changes: this one takes the end's place.
            if at + shift + 2 * fade >= looping.start + looping.length {
                shift -= looping.length;
            }
            looping.start += far;
        }
        self.go(deck, at, shift + far, asked);
    }

    /// Carries out a jump that waited for its beat, once that is near.
    fn jump_on_the_beat(&mut self, deck: usize) {
        let d = &mut self.decks[deck];
        // Not earlier, or the sound before the jump would not be made any more.
        if let Some((at, far)) = d.waiting.take_if(|(at, _)| *at < d.spot.tape + LEAD * 3 / 4) {
            self.land(deck, at, far, now());
        }
    }

    /// Key lock works only while the tempo is off the file's own.
    fn mind_the_key(&mut self, deck: usize) {
        let settle = i64::from(self.rate) / 4;
        let d = &mut self.decks[deck];
        let away = (d.state.tempo - 1.0).abs() > UNHEARD;
        if away {
            d.home = None;
        } else if d.home.is_none() {
            d.home = Some(d.spot.tape);
        }
        // It runs on for a moment at 0 %, in case the tempo is only passing by.
        let want = self.key_lock
            && d.track.is_some()
            && (away || (d.lock_sent && d.home.is_some_and(|h| d.spot.moving && d.spot.tape - h < settle)));
        if want && d.making.is_none() {
            let at = self.soon(deck);
            self.start_stream(deck, at);
        }
        let d = &mut self.decks[deck];
        if want != d.lock_sent {
            d.lock_sent = want;
            self.send(deck, Msg::Lock(want));
        } else if !want && d.spot.wet == 0.0 {
            d.making = None;
        }
    }

    /// Call this every few milliseconds.
    pub fn tick(&mut self) {
        self.listen();
        for deck in 0..DECKS {
            self.stood_still(deck);
            self.jump_on_the_beat(deck);
            self.mind_the_key(deck);
            self.plan_rounds(deck);
        }
        // In turns, so that one deck cannot keep the other waiting.
        for _ in 0..4 {
            for deck in 0..DECKS {
                self.make(deck);
            }
        }
        self.tell();
    }

    fn stood_still(&mut self, deck: usize) {
        let d = &mut self.decks[deck];
        if d.spot.moving {
            // The end of the track.
            let end = d.track.as_ref().map_or(0, |t| t.frames.len() as i64);
            if d.state.playing && d.spot.tape + d.shift_at(d.spot.tape) >= end {
                d.state.playing = false;
                self.changed = true;
                self.send(deck, Msg::Play(false));
            }
            return;
        }
        let place = match d.then.take_if(|(_, from)| self.heard_of >= *from) {
            None => return,
            Some((Then::Cue, _)) => d.cue,
            Some((Then::Load(track), _)) => {
                let track = Arc::new(track);
                let rate = f64::from(self.rate);
                d.state.loading = false;
                d.state.length = track.frames.len() as f64 / rate;
                d.state.bpm = track.grid.map(|g| 60.0 * rate / g.beat);
                d.cue = track.grid.map_or(0, |g| g.first.round() as i64);
                d.track = Some(track.clone());
                self.send(deck, Msg::Load(track));
                self.decks[deck].cue
            }
        };
        let d = &mut self.decks[deck];
        d.looping = None;
        d.waiting = None;
        let tape = d.spot.tape;
        d.seams.clear();
        d.seams.push(Seam { at: tape, shift: place - tape, through: false });
        d.passed = 0;
        if d.making.is_some() {
            self.start_stream(deck, tape);
        }
        self.send(deck, Msg::Seam { at: tape, shift: place - tape });
        self.changed = true;
    }

    /// Plans loop rounds a second ahead.
    fn plan_rounds(&mut self, deck: usize) {
        let fade = fade(self.rate);
        let latency = self.correctors[deck].latency();
        let fed = self.correctors[deck].fed();
        let through = self.through;
        loop {
            let d = &mut self.decks[deck];
            let (Some(looping), Some(last)) = (d.looping, d.seams.last().copied()) else { break };
            let at = looping.start + looping.length - last.shift - fade;
            if at > d.spot.tape + i64::from(self.rate) + latency {
                break;
            }
            let shift = last.shift - looping.length;
            let through = through && d.making.is_some() && at > fed;
            d.seams.push(Seam { at, shift, through });
            self.send(deck, Msg::Seam { at, shift });
        }
        // What was heard a second ago is not needed again.
        let d = &mut self.decks[deck];
        let old = d.spot.tape - i64::from(self.rate);
        while d.seams.len() > 1 && d.seams[1].at < old {
            d.seams.remove(0);
            d.passed = d.passed.saturating_sub(1);
        }
    }

    /// Makes the next corrected sound, if the deck has less than `LEAD`.
    fn make(&mut self, deck: usize) {
        let fade = fade(self.rate);
        let d = &self.decks[deck];
        let Some(making) = &d.making else { return };
        if making.next >= d.spot.tape + LEAD {
            return;
        }
        let turn = d.seams.iter().find(|s| s.at > making.at && !s.through).copied();
        if let Some(seam) = turn
            && making.next >= seam.at + fade + HALF as i64 + 8
        {
            let asked = now();
            self.start_stream(deck, seam.at);
            self.ready.add(asked);
            return;
        }
        let from = making.at;
        let pitch = 1.0 / d.state.tempo;
        // Until the next fresh start this stream goes straight on, through it too.
        let limit = turn.map_or(i64::MAX, |s| s.at);
        let straight = |i: i64| {
            if i < limit { d.heard(i, from, fade) } else { d.heard_past(i, limit) }
        };
        let chunk = self.correctors[deck].next(pitch, &straight);
        self.send(deck, Msg::Wet(chunk));
        self.decks[deck].making.as_mut().expect("seen above").next += CHUNK as i64;
    }

    /// Seconds into the track that is heard now, and how many seams have been.
    fn at(&self, deck: usize) -> (f64, usize) {
        let d = &self.decks[deck];
        let rate = f64::from(self.rate);
        let ago = match self.report {
            Some(r) if d.spot.moving => (r.heard as f64 - now() as f64) / 1e9 * rate * d.state.tempo,
            _ => 0.0,
        };
        // A stopped sound card must not make the place run on by itself.
        let tape = d.spot.tape as f64 + d.spot.part - ago.clamp(-rate, rate);
        let whole = tape as i64;
        ((tape + d.shift_at(whole) as f64) / rate, d.seams.iter().filter(|s| s.at <= whole).count())
    }

    pub fn state(&self) -> State {
        let rate = f64::from(self.rate);
        let decks = (0..DECKS).map(|i| {
            let d = &self.decks[i];
            DeckState {
                at: self.at(i).0,
                cue: d.cue as f64 / rate,
                loop_from: d.looping.map(|l| l.start as f64 / rate),
                loop_to: d.looping.map(|l| (l.start + l.length) as f64 / rate),
                loop_beats: d.looping.map_or(d.state.loop_beats, |l| l.beats),
                ..d.state.clone()
            }
        });
        let (late, missing) = self.late();
        let mut sound = self.health.read();
        sound.device = self.device.clone();
        sound.rate = self.rate;
        sound.seconds = (now() - self.began) as f64 / 1e9;
        (sound.ready, sound.ready_slowest, sound.ready_slow) = (self.ready.count, self.ready.slowest, self.ready.slow);
        (sound.late, sound.missing) = (late - self.late_before.0, missing - self.late_before.1);
        State { decks: decks.collect(), sound, key_lock: self.key_lock, snap: self.snap, through: self.through }
    }

    /// Tells the pages when something changed, and once a second as a check.
    fn tell(&mut self) {
        for deck in 0..DECKS {
            let passed = self.at(deck).1;
            self.changed |= passed != self.decks[deck].passed;
            self.decks[deck].passed = passed;
        }
        if self.pages.is_empty() || (!self.changed && now() - self.told < 1_000_000_000) {
            return;
        }
        self.changed = false;
        self.told = now();
        let state = serde_json::to_string(&self.state()).expect("plain values");
        self.pages.retain(|p| p.send(Out::State(state.clone())).is_ok());
    }

    /// Do everything, but keep the speakers silent.
    pub fn quiet(&self, on: bool) {
        self.lines.switches.quiet.store(on, Relaxed);
    }

    pub fn deck_ready(&self, deck: usize) -> bool {
        self.decks[deck].track.is_some() && self.decks[deck].then.is_none()
    }
}

impl Deck {
    /// The sound on past a seam, as if it were not there.
    fn heard_past(&self, tape: i64, seam: i64) -> Frame {
        self.track.as_ref().map_or([0.0; 2], |t| t.frame(tape + self.shift_at(seam - 1)))
    }
}

fn nearest(at: i64, grid: Grid) -> i64 {
    (grid.first + ((at as f64 - grid.first) / grid.beat).round() * grid.beat).round() as i64
}
