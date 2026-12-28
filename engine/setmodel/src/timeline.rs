//! Where everything in a set lands. Worked out from the set and the grids,
//! never stored.
//!
//! First the music, in whole ticks, so it is exact: how many rounds each loop
//! gets and where each place enters. Then the clock, in seconds, worked out
//! from the music each time and never added up along the way.
//!
//! The ripple rules:
//! 1. A track pushes only itself and what is joined to it later.
//! 2. If a loop contains the point where the next track enters, it enters on
//!    the last round.
//! 3. A pinned place does not move. Loops before it get the rounds that fill
//!    up to it, and what is missing or too much is reported.
//! 4. Lanes count from the start of their join, so they move with it.

use serde::Serialize;

use crate::grid::Metric;
use crate::{Grid, Grids, Join, JoinTempo, Match, Part, Place, PlaceId, STEP, Set, SetTempo, Ticks, steps};

/// How the music before a pinned place fits.
#[derive(Clone, Debug, PartialEq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Fit {
    Exact,
    /// "2 bars short". The track before plays on past its way out.
    Short {
        bars: i64,
        rest: Ticks,
        offer: Option<Offer>,
    },
    /// Too much music, even with every loop played once. The track before is
    /// left early.
    Long {
        bars: i64,
        rest: Ticks,
    },
}

/// A shorter loop that fits. Take it with `Edit::Parts`.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct Offer {
    pub place: PlaceId,
    pub parts: Vec<Part>,
}

/// The set still plays, but not as it was meant to.
#[derive(Clone, Copy, Debug, PartialEq, Serialize)]
#[serde(rename_all = "snake_case")]
pub enum Problem {
    /// Not on the beat, at its own speed: steps are counted at 120 BPM.
    NoGrid,
    /// The join leaves the track before at a point it never plays. It plays
    /// to its end instead.
    ExitNotPlayed,
    /// The join starts this track at a point it never plays. It starts at its
    /// beginning instead.
    EntryNotPlayed,
}

/// One place as it is played. `played` counts from the start of its first
/// part, rounds included.
#[derive(Clone, Debug)]
pub struct Placed {
    pub id: PlaceId,
    /// Where it enters the mix, in steps of the leading tracks.
    pub at: Ticks,
    /// `played` when it is first and last heard.
    pub enters: Ticks,
    pub leaves: Ticks,
    /// Rounds of each part, after loops have filled up to a pin.
    pub rounds: Vec<u32>,
    /// None if it is not pinned.
    pub fit: Option<Fit>,
    pub problems: Vec<Problem>,
    roll: Roll,
    follow: Option<Follow>,
    /// Second and `played` where it goes on by itself, and how.
    free: Free,
}

/// Follows the place before while that one still sounds.
#[derive(Clone, Debug)]
struct Follow {
    /// `played` in the track before when this one enters.
    from: Ticks,
    matching: Match,
    b_per_a: f64,
}

#[derive(Clone, Copy, Debug)]
struct Free {
    played: f64,
    second: f64,
    /// Seconds per own second when it is let go. Moves to 1 over `glide`
    /// own seconds.
    rate: f64,
    glide: f64,
}

/// The parts of a place laid end to end.
#[derive(Clone, Debug)]
struct Roll {
    parts: Vec<Rolled>,
    grid: Grid,
    metric: Metric,
    /// Seconds per tick when the set has one tempo.
    fixed: Option<f64>,
}

#[derive(Clone, Copy, Debug)]
struct Rolled {
    from: Ticks,
    length: Ticks,
    rounds: i64,
    start: Ticks,
    beat_start: f64,
    beats: f64,
    own_start: f64,
    own: f64,
}

// ── The music: whole ticks ───────────────────────────────────────────────

fn starts(parts: &[Part], rounds: &[u32]) -> Vec<Ticks> {
    let mut at = 0;
    let mut out = vec![0];
    for (part, n) in parts.iter().zip(rounds) {
        at += part.length * *n as i64;
        out.push(at);
    }
    out
}

/// Where a point in the music is first played: the part, and `played`.
fn first_played(parts: &[Part], rounds: &[u32], at: Ticks) -> Option<(usize, Ticks)> {
    let i = parts.iter().position(|p| p.from <= at && at < p.end())?;
    Some((i, starts(parts, rounds)[i] + at - parts[i].from))
}

/// Where it is last played, which is where a join leaves (rule 2). The very
/// end of a part counts if nothing plays that point itself.
fn last_played(parts: &[Part], rounds: &[u32], at: Ticks) -> Option<(usize, Ticks)> {
    let i = parts
        .iter()
        .rposition(|p| p.from <= at && at < p.end())
        .or_else(|| parts.iter().rposition(|p| p.end() == at))?;
    let last_round = starts(parts, rounds)[i + 1] - parts[i].length;
    Some((i, last_round + at - parts[i].from))
}

/// Where A falls silent: `length` of its music after B entered, with the
/// rounds of any loop on the way on top (rule 1).
fn tail_end(parts: &[Part], rounds: &[u32], entered: Ticks, length: Ticks) -> Ticks {
    let starts = starts(parts, rounds);
    let end = starts[parts.len()];
    if length == 0 || entered >= end {
        return entered.min(end);
    }
    let mut left = length;
    for (i, part) in parts.iter().enumerate() {
        let part_end = starts[i + 1];
        if part_end <= entered {
            continue;
        }
        let begin = entered.max(part_end - part.length);
        if left <= part_end - begin {
            return begin + left;
        }
        left -= part_end - begin;
    }
    end
}

/// A place while the rounds are still being decided.
struct Draft<'a> {
    place: &'a Place,
    rounds: Vec<u32>,
    metric: Metric,
}

impl Draft<'_> {
    fn parts(&self) -> &[Part] {
        &self.place.parts
    }

    fn end(&self) -> Ticks {
        starts(self.parts(), &self.rounds)[self.rounds.len()]
    }

    /// The part and `played` where the place is first heard.
    fn entry(&self, first: bool) -> Option<(usize, Ticks)> {
        match &self.place.enter {
            Some(join) if !first => first_played(self.parts(), &self.rounds, join.b_at),
            _ => Some((0, 0)),
        }
    }

    /// The part and `played` where the next place enters.
    fn exit(&self, next: Option<&Join>, entry: Ticks) -> Option<(usize, Ticks)> {
        match next {
            Some(join) => last_played(self.parts(), &self.rounds, join.a_at).filter(|(_, at)| *at >= entry),
            None => Some((self.rounds.len() - 1, self.end())),
        }
    }

    /// How much of the mix this place leads.
    fn leads(&self, first: bool, next: Option<&Join>) -> Ticks {
        let entry = self.entry(first).map_or(0, |e| e.1);
        self.exit(next, entry).map_or(self.end(), |e| e.1) - entry
    }

    /// Loops that push the next place along, the one nearest to it first.
    fn loops(&self, first: bool, next: Option<&Join>) -> Vec<usize> {
        let (from, entry) = self.entry(first).unwrap_or((0, 0));
        let (to, _) = self.exit(next, entry).unwrap_or((self.rounds.len() - 1, 0));
        (from..=to).rev().filter(|i| self.parts()[*i].times > 1).collect()
    }
}

/// Give loops the rounds that fill `gap`. The nearest loop that fits alone is
/// used alone; otherwise each gives what it can. Returns what is left.
fn fill(drafts: &mut [Draft], loops: &[(usize, usize)], mut gap: Ticks) -> Ticks {
    let possible = |drafts: &[Draft], (d, p): (usize, usize), gap: Ticks| {
        let part = drafts[d].parts()[p];
        let most = crate::edit::MOST_ROUNDS as i64 - part.times as i64;
        gap.div_euclid(part.length).clamp(1 - part.times as i64, most)
    };
    let alone = loops.iter().find(|l| possible(drafts, **l, gap) * drafts[l.0].parts()[l.1].length == gap);
    for l in alone.map_or(loops, std::slice::from_ref) {
        let more = possible(drafts, *l, gap);
        let part = drafts[l.0].parts()[l.1];
        drafts[l.0].rounds[l.1] = (part.times as i64 + more) as u32;
        gap -= more * part.length;
    }
    gap
}

/// Loop only the end of a loop, so that whole rounds fit: half of it, a
/// quarter, or whatever even share of bars does, else of beats. Three bars out
/// of four would fit more often, but nobody loops three bars.
fn offer(draft: &Draft, part: usize, exit: Option<Ticks>, gap: Ticks) -> Option<Offer> {
    let old = draft.parts()[part];
    let after_first = (old.times as i64 - 1) * old.length + gap;
    let (bar, beat) = draft.metric.bar_and_beat(old.from);
    // The way out must be in what is looped, or it would come too early.
    let least = exit.filter(|at| old.from <= *at && *at < old.end()).map_or(0, |at| old.end() - at);
    if after_first < 0 {
        return None;
    }
    let length = [bar, beat].into_iter().find_map(|unit| {
        let most = (old.length - 1) / unit;
        (1..=most).rev().map(|n| n * unit).find(|l| *l >= least && old.length % l == 0 && after_first % l == 0)
    })?;
    let times = u32::try_from(after_first / length + 1).ok().filter(|n| *n <= crate::edit::MOST_ROUNDS)?;
    let mut parts = draft.parts().to_vec();
    parts.splice(
        part..=part,
        [
            Part { from: old.from, length: old.length - length, times: 1 },
            Part { from: old.end() - length, length, times },
        ],
    );
    Some(Offer { place: draft.place.id, parts })
}

// ── The clock: seconds ───────────────────────────────────────────────────

impl Roll {
    fn new(parts: &[Part], rounds: &[u32], grid: Grid, fixed: Option<f64>) -> Roll {
        let metric = Metric::new(&grid);
        let mut roll = Roll { parts: vec![], grid, metric, fixed };
        let (mut start, mut beat_start, mut own_start) = (0, 0.0, 0.0);
        for (part, rounds) in parts.iter().zip(rounds) {
            let (a, b) = (part.from as f64, part.end() as f64);
            let beats = roll.metric.beat_at(b) - roll.metric.beat_at(a);
            let own = roll.own_between(a, b);
            let rounds = *rounds as i64;
            let (from, length) = (part.from, part.length);
            roll.parts.push(Rolled { from, length, rounds, start, beat_start, beats, own_start, own });
            start += length * rounds;
            beat_start += beats * rounds as f64;
            own_start += own * rounds as f64;
        }
        roll
    }

    /// Seconds between two points in the music at the track's own speed.
    fn own_between(&self, a: f64, b: f64) -> f64 {
        match self.fixed {
            Some(tick) => (b - a) * tick,
            None => (self.grid.sound_ns(b) - self.grid.sound_ns(a)) / 1e9,
        }
    }

    /// The part, the round, and the point in the music. Past either end the
    /// music goes on as if there were more of it.
    fn locate(&self, played: f64) -> (&Rolled, f64, f64) {
        let i = self.parts.partition_point(|p| p.start as f64 <= played).saturating_sub(1);
        let p = &self.parts[i];
        let into = played - p.start as f64;
        let round = (into / p.length as f64).floor().clamp(0.0, (p.rounds - 1) as f64);
        (p, round, p.from as f64 + into - round * p.length as f64)
    }

    fn beat(&self, played: f64) -> f64 {
        let (p, round, at) = self.locate(played);
        p.beat_start + round * p.beats + self.metric.beat_at(at) - self.metric.beat_at(p.from as f64)
    }

    /// `played` at a beat. The inverse of `beat`.
    fn at_beat(&self, beat: f64) -> f64 {
        let i = self.parts.partition_point(|p| p.beat_start <= beat).saturating_sub(1);
        let p = &self.parts[i];
        let into = beat - p.beat_start;
        let round = (into / p.beats).floor().clamp(0.0, (p.rounds - 1) as f64);
        let at = self.metric.at_beat(self.metric.beat_at(p.from as f64) + into - round * p.beats);
        p.start as f64 + round * p.length as f64 + at - p.from as f64
    }

    /// Seconds from the start of the first part, at the track's own speed.
    fn own(&self, played: f64) -> f64 {
        let (p, round, at) = self.locate(played);
        p.own_start + round * p.own + self.own_between(p.from as f64, at)
    }
}

impl Follow {
    /// `played` in the track before, when this one is at `played`.
    fn in_a(&self, a: &Placed, b_enters: Ticks, b: &Roll, played: f64) -> f64 {
        match self.matching {
            Match::Step => self.from as f64 + (played - b_enters as f64) / self.b_per_a,
            Match::Beat => a
                .roll
                .at_beat(a.roll.beat(self.from as f64) + (b.beat(played) - b.beat(b_enters as f64)) / self.b_per_a),
        }
    }

    /// The other way round.
    fn in_b(&self, a: &Placed, b_enters: Ticks, b: &Roll, played: f64) -> f64 {
        match self.matching {
            Match::Step => b_enters as f64 + (played - self.from as f64) * self.b_per_a,
            Match::Beat => b.at_beat(
                b.beat(b_enters as f64) + (a.roll.beat(played) - a.roll.beat(self.from as f64)) * self.b_per_a,
            ),
        }
    }
}

#[derive(Clone, Debug)]
pub struct Timeline {
    pub places: Vec<Placed>,
}

impl Timeline {
    pub fn new(set: &Set, grids: &Grids) -> Timeline {
        let grid_of = |p: &Place| p.track.as_ref().and_then(|t| grids.get(&t.uid)).filter(|g| g.check().is_ok());
        let plain = Grid::steady(120.0, 0);
        let mut drafts: Vec<Draft> = set
            .places
            .iter()
            .map(|place| Draft {
                place,
                rounds: place.parts.iter().map(|p| p.times).collect(),
                metric: Metric::new(grid_of(place).unwrap_or(&plain)),
            })
            .collect();

        // The music.
        let next = |i: usize| set.places.get(i + 1).and_then(|p| p.enter.as_ref());
        let mut at = vec![0; drafts.len()];
        let mut fits = vec![None; drafts.len()];
        let mut anchor = 0; // the last place that can't move
        for i in 0..drafts.len() {
            if i > 0 {
                at[i] = at[i - 1] + drafts[i - 1].leads(i == 1, next(i - 1));
            }
            let Some(pin) = set.places[i].pinned else { continue };
            let gap = pin - at[i];
            let mut fit = Fit::Exact;
            if gap != 0 {
                let loops: Vec<(usize, usize)> = (anchor..i)
                    .rev()
                    .flat_map(|d| drafts[d].loops(d == 0, next(d)).into_iter().map(move |p| (d, p)))
                    .collect();
                let left = fill(&mut drafts, &loops, gap);
                for j in anchor + 1..i {
                    at[j] = at[j - 1] + drafts[j - 1].leads(j == 1, next(j - 1));
                }
                // Counted in the bars of the track that leads up to the pin.
                let bar = match i.checked_sub(1) {
                    Some(a) => {
                        let exit = next(a).map_or(set.places[a].music_end() - 1, |j| j.a_at);
                        drafts[a].metric.bar_and_beat(exit).0
                    }
                    None => steps(8),
                };
                let (bars, rest) = (left.abs() / bar, left.abs() % bar);
                if left > 0 {
                    let offer = loops.first().and_then(|(d, p)| offer(&drafts[*d], *p, next(*d).map(|j| j.a_at), gap));
                    fit = Fit::Short { bars, rest, offer };
                } else if left < 0 {
                    fit = Fit::Long { bars, rest };
                }
            }
            if i > 0 {
                // Never before the track it follows.
                at[i] = pin.max(at[i - 1]);
            }
            fits[i] = Some(fit);
            anchor = i;
        }

        // The clock.
        let fixed = match set.tempo {
            SetTempo::Own => None,
            SetTempo::Fixed(bpm) => Some(60.0 / (bpm * steps(2) as f64)),
        };
        let mut line = Timeline { places: Vec::with_capacity(drafts.len()) };
        for (i, draft) in drafts.iter().enumerate() {
            let place = draft.place;
            let mut problems = vec![];
            let entry = draft.entry(i == 0);
            if entry.is_none() {
                problems.push(Problem::EntryNotPlayed);
            }
            let enters = entry.map_or(0, |e| e.1);
            if i > 0 && drafts[i - 1].exit(place.enter.as_ref(), line.places[i - 1].enters).is_none() {
                problems.push(Problem::ExitNotPlayed);
            }
            // Where the place before is when this one enters. A pin decides
            // that by itself, so it is taken from the mix, not from the join.
            let left_at = (i > 0).then(|| line.places[i - 1].enters + at[i] - at[i - 1]);
            let grid = match (grid_of(place), left_at) {
                (Some(grid), _) => grid.clone(),
                // Silence is counted in the beat that led up to it.
                (None, Some(from)) if place.track.is_none() => line.beat_at(i - 1, from),
                _ => plain.clone(),
            };
            if place.track.is_some() && grid_of(place).is_none() {
                problems.push(Problem::NoGrid);
            }
            let roll = Roll::new(&place.parts, &draft.rounds, grid, fixed);
            let mut free = Free { played: enters as f64, second: 0.0, rate: 1.0, glide: 0.0 };
            let mut follow = None;
            if let Some(from) = left_at {
                let join = place.enter.as_ref();
                let a = &mut line.places[i - 1];
                a.leaves = tail_end(&drafts[i - 1].place.parts, &a.rounds, from, join.map_or(0, |j| j.length));
                free.second = line.second_at(i - 1, from as f64);
                let a = &line.places[i - 1];
                let on_beat = !problems.contains(&Problem::NoGrid) && !a.problems.contains(&Problem::NoGrid);
                if let Some(join) = join.filter(|_| on_beat && a.leaves > from) {
                    let JoinTempo { pace, glide } = join.tempo;
                    let f = Follow { from, matching: join.matching, b_per_a: pace.b_per_a() };
                    let second = |played: f64| line.second_at(i - 1, f.in_a(a, enters, &roll, played));
                    let let_go = f.in_b(a, enters, &roll, a.leaves as f64);
                    // The speed it was held at, over the last bar or so.
                    let back = (let_go - steps(8) as f64).max(enters as f64);
                    let own = roll.own(let_go);
                    free = Free {
                        played: let_go,
                        second: second(let_go),
                        rate: (second(let_go) - second(back)) / (own - roll.own(back)),
                        glide: roll.own(let_go + glide as f64) - own,
                    };
                    follow = Some(f);
                }
            }
            line.places.push(Placed {
                id: place.id,
                at: at[i],
                enters,
                leaves: draft.end(),
                rounds: draft.rounds.clone(),
                fit: fits[i].take(),
                problems,
                roll,
                follow,
                free,
            });
        }
        line
    }

    pub fn index_of(&self, id: PlaceId) -> Option<usize> {
        self.places.iter().position(|p| p.id == id)
    }

    /// The second in the mix when a place (by index) has played this much.
    pub fn second_at(&self, place: usize, played: f64) -> f64 {
        let p = &self.places[place];
        match &p.follow {
            Some(f) if played < p.free.played => {
                self.second_at(place - 1, f.in_a(&self.places[place - 1], p.enters, &p.roll, played))
            }
            _ => {
                let own = p.roll.own(played) - p.roll.own(p.free.played);
                let Free { second, rate, glide, .. } = p.free;
                if own <= 0.0 || glide <= 0.0 {
                    second + own * if own <= 0.0 { rate } else { 1.0 }
                } else if own < glide {
                    second + rate * own + (1.0 - rate) * own * own / (2.0 * glide)
                } else {
                    second + (rate + 1.0) / 2.0 * glide + own - glide
                }
            }
        }
    }

    /// How much a place has played at a second in the mix.
    pub fn played_at(&self, place: usize, second: f64) -> f64 {
        let p = &self.places[place];
        let (mut low, mut high) = (p.enters as f64, p.leaves as f64);
        while self.second_at(place, high) < second && high < 1e15 {
            high += (high - low).max(STEP as f64);
        }
        // Time only runs forward, so halving always finds it.
        while high - low > 1e-3 {
            let middle = (low + high) / 2.0;
            if self.second_at(place, middle) < second { low = middle } else { high = middle }
        }
        (low + high) / 2.0
    }

    /// The point in the file, in nanoseconds, when this much has been played.
    pub fn sound_ns(&self, place: usize, played: f64) -> f64 {
        let roll = &self.places[place].roll;
        roll.grid.sound_ns(roll.locate(played).2)
    }

    /// When a place is first and last heard, in seconds.
    pub fn heard(&self, place: usize) -> (f64, f64) {
        let p = &self.places[place];
        (self.second_at(place, p.enters as f64), self.second_at(place, p.leaves as f64))
    }

    /// The exact length of the mix in seconds.
    pub fn length(&self) -> f64 {
        (0..self.places.len()).map(|i| self.heard(i).1).fold(0.0, f64::max)
    }

    /// When a point in a place's music is heard for the last time: where a
    /// layer hangs. None if it is never played.
    pub fn second_of(&self, set: &Set, id: PlaceId, at: Ticks) -> Option<f64> {
        let i = self.index_of(id)?;
        let place = set.places.iter().find(|p| p.id == id)?;
        let p = &self.places[i];
        let (_, played) = last_played(&place.parts, &p.rounds, at)?;
        (p.enters <= played && played < p.leaves).then(|| self.second_at(i, played as f64))
    }

    /// The step in the mix at a second. Pin a place there to say "this one
    /// at midnight": the pin itself is then a place in the music.
    pub fn position_at(&self, second: f64) -> Ticks {
        let Some(i) = (0..self.places.len()).rev().find(|i| self.heard(*i).0 <= second) else { return 0 };
        let p = &self.places[i];
        p.at + self.played_at(i, second).round() as Ticks - p.enters
    }

    /// A grid that goes on in the tempo and metre heard at a point.
    fn beat_at(&self, place: usize, played: Ticks) -> Grid {
        let p = &self.places[place];
        let bar = steps(8) as f64;
        let seconds = self.second_at(place, played as f64) - self.second_at(place, played as f64 - bar);
        let mut grid = Grid::steady((4.0 * 60.0 / seconds).clamp(1.0, 999.0), 0);
        let (_, _, at) = p.roll.locate(played as f64 - 1.0);
        grid.metres = vec![crate::Metre { from: 0, groups: p.roll.metric.groups_at(at) }];
        grid
    }
}
