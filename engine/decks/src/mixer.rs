//! Runs on the sound card's thread. It takes no lock, asks for no memory and reads
//! no file: `tests/realtime.rs` counts. Everything it plays is already made.

use std::sync::Arc;
use std::sync::atomic::{AtomicBool, Ordering::Relaxed};

use rtrb::{Consumer, Producer, RingBuffer};

use crate::key::CHUNK;
use crate::sinc::{self, HALF, Sinc, TAPS, Weights};
use crate::track::Track;
use crate::{Frame, fade};

pub const DECKS: usize = 2;
/// Corrected sound is kept this long. The helper stays `planner::LEAD` ahead.
const KEPT: usize = 8192;
/// One is heard, one may be fading out, and the rest are loop rounds made ready.
const STREAMS: usize = 6;
/// Seams that can be planned at once: a second of the shortest loop, twice over.
pub const SEAMS: usize = 64;
/// How much a nudge bends the tempo.
const BEND: f64 = 0.01;
/// Both decks at full level must fit. Halving is exact, so no detail is lost.
const HEADROOM: f32 = 0.5;

/// What the helper tells a deck. Read in order, so a jump arrives whole or not yet.
#[allow(clippy::large_enum_variant)] // the ring has room for the largest anyway
pub enum Msg {
    /// Only sent to a deck that stands still.
    Load(Arc<Track>),
    Play(bool),
    Tempo(f64),
    /// Key lock on or off. It fades over 20 ms.
    Lock(bool),
    /// Move this many frames, by playing a little faster or slower.
    Nudge(f64),
    /// From tape frame `at` on, `file = tape + shift`. Forgets seams planned later.
    Seam {
        at: i64,
        shift: i64,
    },
    /// From tape frame `at` on, corrected sound comes from a new stream, whose
    /// first frame is `from`. Forgets streams planned later.
    Stream {
        at: i64,
        from: i64,
    },
    /// The next frames of the newest stream.
    Wet([Frame; CHUNK]),
}

/// Where a deck is when a buffer has been filled.
#[derive(Debug, Clone, Copy, Default)]
pub struct Spot {
    /// The tape frame that comes next, and the part of a frame after it.
    pub tape: i64,
    pub part: f64,
    /// It plays, or is still fading out.
    pub moving: bool,
    /// How much of the sound is corrected, 0 to 1.
    pub wet: f32,
    /// Times a jump came after its moment, and times corrected sound was missing.
    pub late: u32,
    pub missing: u32,
}

#[derive(Debug, Clone, Copy)]
pub struct Report {
    pub spots: [Spot; DECKS],
    /// Frames in the buffer just filled.
    pub frames: usize,
    /// When the first frame after this buffer is heard, in ns on `sound::now`'s clock.
    pub heard: u64,
}

struct Stream {
    at: i64,
    from: i64,
    to: i64,
    /// Every frame is written twice, so that any stretch can be read in one piece.
    ring: Box<[Frame]>,
}

impl Stream {
    fn write(&mut self, chunk: &[Frame; CHUNK]) {
        let at = self.to.rem_euclid(KEPT as i64) as usize;
        for (i, frame) in chunk.iter().enumerate() {
            let slot = (at + i) % KEPT;
            self.ring[slot] = *frame;
            self.ring[slot + KEPT] = *frame;
        }
        self.to += CHUNK as i64;
    }

    fn around(&self, at: i64) -> &[Frame; TAPS] {
        let first = (at - (HALF as i64 - 1)).rem_euclid(KEPT as i64) as usize;
        self.ring[first..first + TAPS].try_into().expect("TAPS frames")
    }

    /// Whether frames can be read from `from` up to `to`.
    fn has(&self, from: i64, to: i64) -> bool {
        self.from <= from - HALF as i64 && to + HALF as i64 <= self.to
    }
}

struct Deck {
    messages: Consumer<Msg>,
    garbage: Producer<Arc<Track>>,
    track: Option<Arc<Track>>,
    tape: i64,
    part: f64,
    tempo: f64,
    nudge: f64,
    playing: bool,
    level: f32,
    lock: bool,
    wet: f32,
    shift: i64,
    /// Planned seams, the first one next.
    seams: [(i64, i64); SEAMS],
    planned: usize,
    /// While going from one place to another: the old shift, and when it began.
    leaving: Option<(i64, i64)>,
    /// `streams[now]` is heard, and `ready` more are planned after it.
    streams: [Stream; STREAMS],
    now: usize,
    ready: usize,
    has_stream: bool,
    changing: Option<i64>,
    late: u32,
    missing: u32,
    was_missing: bool,
}

/// Seen by the sound card's thread and set by the helper.
#[derive(Default)]
pub struct Switches {
    /// Do all the work, but send silence to the speakers.
    pub quiet: AtomicBool,
}

pub struct Mixer {
    rate: u32,
    sinc: Sinc,
    decks: [Deck; DECKS],
    reports: Producer<Report>,
    switches: Arc<Switches>,
}

/// The helper's ends of the rings.
pub struct Lines {
    pub messages: [Producer<Msg>; DECKS],
    pub garbage: [Consumer<Arc<Track>>; DECKS],
    pub reports: Consumer<Report>,
    pub switches: Arc<Switches>,
}

pub fn pair(rate: u32) -> (Mixer, Lines) {
    let switches = Arc::new(Switches::default());
    let (reports, read_reports) = RingBuffer::new(64);
    let [(a, write_a, trash_a), (b, write_b, trash_b)] = std::array::from_fn(|_| {
        let (write, messages) = RingBuffer::new(256);
        let (garbage, trash) = RingBuffer::new(8);
        (Deck::new(messages, garbage), write, trash)
    });
    let mixer = Mixer { rate, sinc: Sinc::default(), decks: [a, b], reports, switches: switches.clone() };
    (mixer, Lines { messages: [write_a, write_b], garbage: [trash_a, trash_b], reports: read_reports, switches })
}

impl Mixer {
    /// Fills one buffer. `heard` is when its first frame reaches the speakers.
    pub fn fill(&mut self, out: &mut [Frame], heard: u64) {
        out.fill([0.0; 2]);
        // Decided once per part, so a very large buffer is taken in parts.
        for part in out.chunks_mut(CHUNK) {
            for deck in &mut self.decks {
                deck.fill(part, &self.sinc, self.rate);
            }
        }
        let gain = if self.switches.quiet.load(Relaxed) { 0.0 } else { HEADROOM };
        for sample in out.as_flattened_mut() {
            *sample *= gain;
        }
        let after = out.len() as u64 * 1_000_000_000 / u64::from(self.rate);
        let spots = std::array::from_fn(|i| self.decks[i].spot());
        // When the helper is behind it reads the newest ones later.
        let _ = self.reports.push(Report { spots, frames: out.len(), heard: heard + after });
    }
}

impl Deck {
    fn new(messages: Consumer<Msg>, garbage: Producer<Arc<Track>>) -> Deck {
        let stream = |_| Stream { at: 0, from: 0, to: 0, ring: vec![[0.0; 2]; KEPT * 2].into() };
        Deck {
            messages,
            garbage,
            track: None,
            tape: 0,
            part: 0.0,
            tempo: 1.0,
            nudge: 0.0,
            playing: false,
            level: 0.0,
            lock: false,
            wet: 0.0,
            shift: 0,
            seams: [(0, 0); SEAMS],
            planned: 0,
            leaving: None,
            streams: std::array::from_fn(stream),
            now: 0,
            ready: 0,
            has_stream: false,
            changing: None,
            late: 0,
            missing: 0,
            was_missing: false,
        }
    }

    fn spot(&self) -> Spot {
        Spot {
            tape: self.tape,
            part: self.part,
            moving: self.playing || self.level > 0.0,
            wet: self.wet,
            late: self.late,
            missing: self.missing,
        }
    }

    fn listen(&mut self) {
        while let Ok(message) = self.messages.pop() {
            match message {
                Msg::Load(track) => {
                    if let Some(old) = self.track.replace(track) {
                        // Giving memory back can take long, so the helper does it.
                        if let Err(rtrb::PushError::Full(old)) = self.garbage.push(old) {
                            std::mem::forget(old);
                        }
                    }
                }
                Msg::Play(on) => self.playing = on,
                Msg::Tempo(tempo) => self.tempo = tempo,
                Msg::Lock(on) => self.lock = on,
                Msg::Nudge(frames) => self.nudge += frames,
                Msg::Seam { at, shift } => {
                    while self.planned > 0 && self.seams[self.planned - 1].0 >= at {
                        self.planned -= 1;
                    }
                    if self.planned < SEAMS {
                        self.seams[self.planned] = (at, shift);
                        self.planned += 1;
                    }
                }
                Msg::Stream { at, from } => {
                    while self.ready > 0 && self.stream(self.ready).at >= at {
                        self.ready -= 1;
                    }
                    if self.ready < STREAMS - 2 {
                        self.ready += 1;
                    }
                    let stream = self.stream(self.ready);
                    (stream.at, stream.from, stream.to) = (at, from, from);
                }
                Msg::Wet(chunk) => self.stream(self.ready).write(&chunk),
            }
        }
    }

    /// The stream heard now (0) or a planned one.
    fn stream(&mut self, after: usize) -> &mut Stream {
        &mut self.streams[(self.now + after) % STREAMS]
    }

    fn next_stream(&mut self) {
        self.now = (self.now + 1) % STREAMS;
        self.ready -= 1;
        self.has_stream = true;
    }

    fn take_seam(&mut self) -> i64 {
        let (_, shift) = self.seams[0];
        self.seams.copy_within(1..self.planned, 0);
        self.planned -= 1;
        std::mem::replace(&mut self.shift, shift)
    }

    /// A deck that stands still changes place at once: there is nothing to fade.
    fn settle(&mut self) {
        self.leaving = None;
        self.changing = None;
        self.nudge = 0.0;
        while self.planned > 0 && self.seams[0].0 <= self.tape {
            self.take_seam();
            self.part = 0.0;
        }
        while self.ready > 0 && self.stream(1).at <= self.tape {
            self.next_stream();
        }
        self.has_stream &= self.lock;
        self.wet = if self.has_stream { 1.0 } else { 0.0 };
    }

    fn fill(&mut self, out: &mut [Frame], sinc: &Sinc, rate: u32) {
        self.listen();
        if !self.playing && self.level == 0.0 {
            self.settle();
            return;
        }
        let Some(track) = self.track.take() else { return };
        self.play(out, &track, sinc, rate);
        self.track = Some(track);
    }

    fn play(&mut self, out: &mut [Frame], track: &Track, sinc: &Sinc, rate: u32) {
        let fade = fade(rate);
        // A note that starts right at the cue must keep its attack, so in is quick.
        let level_step = [-1.0 / fade as f32, 4.0 / fade as f32][usize::from(self.playing)];

        // Is there corrected sound for this buffer, and for fading it out after?
        let reach = self.tape + (out.len() as f64 * (self.tempo + BEND)) as i64 + fade + 2;
        let (now, planned) = (self.tape, self.ready > 0 && self.stream(1).at <= reach - fade);
        let next_ok = !planned || {
            let next = self.stream(1);
            next.has(next.at.max(now), reach)
        };
        let old_ok = self.has_stream && {
            let until = if planned { self.stream(1).at.max(now) + fade } else { reach };
            self.stream(0).has(now, until.min(reach))
        };
        // A first stream needs no old one: its sound fades in from the plain track.
        let first = !self.has_stream && planned;
        let enough = next_ok && (old_ok || first);
        let missing = self.lock && !enough && (self.has_stream || planned);
        if missing && !self.was_missing {
            self.missing += 1;
        }
        self.was_missing = missing;
        if missing && self.has_stream && !self.stream(0).has(now, reach - fade) {
            self.wet = 0.0; // not even for this buffer
        }
        let wet_step = match (self.lock && enough, missing) {
            (true, _) => 1.0 / (4 * fade) as f32,
            (_, true) => -1.0 / fade as f32,
            _ => -1.0 / (4 * fade) as f32,
        };

        for slot in out {
            self.level = (self.level + level_step).clamp(0.0, 1.0);
            if self.level == 0.0 {
                break;
            }
            // A change waits for the one before it to finish. That is 5 ms at most.
            if self.leaving.is_none() && self.planned > 0 && self.seams[0].0 <= self.tape {
                // With key lock on, the corrected sound below is what can be late.
                self.late += u32::from(self.wet == 0.0 && self.tape - self.seams[0].0 > 2);
                let old = self.take_seam();
                self.leaving = (old != self.shift).then_some((old, self.tape));
            }
            if self.changing.is_none() && self.ready > 0 && self.stream(1).at <= self.tape {
                let had = self.has_stream;
                self.late += u32::from(had && self.wet > 0.0 && self.tape - self.stream(1).at > 2);
                self.next_stream();
                self.changing = had.then_some(self.tape);
            }
            if self.has_stream {
                self.wet = (self.wet + wet_step).clamp(0.0, 1.0);
            }

            let weights = (self.part != 0.0).then(|| sinc.weights(self.part));
            let mut sound = [0.0; 2];
            if self.wet < 1.0 {
                let mut dry = plain(track, self.tape + self.shift, weights.as_ref());
                if let Some((old, since)) = self.leaving {
                    dry = blend(plain(track, self.tape + old, weights.as_ref()), dry, self.gone(since, fade));
                }
                sound = blend(sound, dry, 1.0 - self.wet);
                if self.wet == 0.0 {
                    sound = dry; // the file, bit for bit
                }
            }
            if self.wet > 0.0 {
                let mut wet = corrected(&self.streams[self.now], self.tape, weights.as_ref());
                if let Some(since) = self.changing {
                    let old = &self.streams[(self.now + STREAMS - 1) % STREAMS];
                    wet = blend(corrected(old, self.tape, weights.as_ref()), wet, self.gone(since, fade));
                }
                sound = [sound[0] + wet[0] * self.wet, sound[1] + wet[1] * self.wet];
            }
            slot[0] += sound[0] * self.level;
            slot[1] += sound[1] * self.level;

            self.step(rate);
            if self.leaving.is_some_and(|(_, since)| self.tape - since >= fade) {
                self.leaving = None;
            }
            if self.changing.is_some_and(|since| self.tape - since >= fade) {
                self.changing = None;
            }
        }
        if !self.lock && self.wet == 0.0 {
            self.has_stream = false;
        }
    }

    /// How far a change that began at `since` has come, 0 to 1.
    fn gone(&self, since: i64, fade: i64) -> f32 {
        let x = ((self.tape - since) as f64 + self.part) / fade as f64;
        (0.5 - 0.5 * (std::f64::consts::PI * x.min(1.0)).cos()) as f32
    }

    fn step(&mut self, rate: u32) {
        let bend = self.nudge.clamp(-BEND, BEND);
        self.nudge -= bend;
        let mut step = self.tempo + bend;
        if self.tempo == 1.0 && bend == 0.0 && self.part > 0.0 {
            // Back onto whole frames over 0.2 s, where the sound is the file again.
            let glide = 5.0 / f64::from(rate);
            if 1.0 - self.part <= glide {
                self.tape += 2;
                self.part = 0.0;
                return;
            }
            step += glide;
        }
        let at = self.part + step;
        self.tape += at.floor() as i64;
        self.part = at - at.floor();
    }
}

fn plain(track: &Track, at: i64, weights: Option<&Weights>) -> Frame {
    match weights {
        None => track.frame(at),
        Some(weights) => sinc::read(weights, &track.around(at)),
    }
}

fn corrected(stream: &Stream, at: i64, weights: Option<&Weights>) -> Frame {
    let around = stream.around(at);
    match weights {
        None => around[HALF - 1],
        Some(weights) => sinc::read(weights, around),
    }
}

fn blend(from: Frame, to: Frame, gone: f32) -> Frame {
    [from[0] + (to[0] - from[0]) * gone, from[1] + (to[1] - from[1]) * gone]
}
