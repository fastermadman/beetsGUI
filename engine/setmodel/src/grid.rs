//! Where the music is in the sound: warp markers, and metres that group steps.

use std::collections::BTreeMap;

use serde::{Deserialize, Serialize};

use crate::{Error, Result, STEP, Ticks, steps};

/// The winning grid of each track, by track uid.
pub type Grids = BTreeMap<String, Grid>;

/// "This point in the sound is this step."
#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
pub struct Marker {
    /// Position in the decoded file, in nanoseconds.
    pub sound_ns: i64,
    pub at: Ticks,
}

/// A time signature from `from` on: 4/4 is `[2,2,2,2]`, 6/8 `[3,3]`, 7/8 `[2,2,3]`.
/// Each group is one beat. A group is counted in steps.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Metre {
    pub from: Ticks,
    pub groups: Vec<u8>,
}

/// The same shape as a row in `segue.db`'s `grids` table.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Grid {
    pub markers: Vec<Marker>,
    /// Tempo before the first and after the last marker, in quarter notes per
    /// minute. Stored rather than taken from the nearest stretch, so moving
    /// one marker never bends sound further away.
    pub bpm_before: f64,
    pub bpm_after: f64,
    /// Empty means 4/4 from step 0. The first metre also counts backwards.
    pub metres: Vec<Metre>,
}

fn ns_per_tick(bpm: f64) -> f64 {
    60e9 / (bpm * 2.0 * STEP as f64)
}

impl Grid {
    /// One marker and a tempo: an ordinary techno track.
    pub fn steady(bpm: f64, first_beat_ns: i64) -> Grid {
        Grid {
            markers: vec![Marker { sound_ns: first_beat_ns, at: 0 }],
            bpm_before: bpm,
            bpm_after: bpm,
            metres: vec![],
        }
    }

    pub fn check(&self) -> Result<()> {
        let rising = self.markers.windows(2).all(|m| m[0].at < m[1].at && m[0].sound_ns < m[1].sound_ns);
        let tempo = |bpm: f64| (1.0..=999.0).contains(&bpm);
        if self.markers.is_empty() || !rising || !tempo(self.bpm_before) || !tempo(self.bpm_after) {
            return Err(Error::Refused("grid.bad_markers"));
        }
        let groups = self.metres.iter().all(|m| !m.groups.is_empty() && m.groups.iter().all(|g| (1..=16).contains(g)));
        if !groups || !self.metres.windows(2).all(|m| m[0].from < m[1].from) {
            return Err(Error::Refused("grid.bad_metres"));
        }
        Ok(())
    }

    fn checked(self, change: impl FnOnce(&mut Grid)) -> Result<Grid> {
        let mut grid = self;
        change(&mut grid);
        grid.check()?;
        Ok(grid)
    }

    /// Slide the whole grid over the sound.
    pub fn nudged(self, by_ns: i64) -> Result<Grid> {
        self.checked(|g| g.markers.iter_mut().for_each(|m| m.sound_ns += by_ns))
    }

    /// Pin down a step where it already is. Nothing moves until it is dragged.
    pub fn with_marker(self, at: Ticks) -> Result<Grid> {
        let sound_ns = self.sound_ns(at as f64).round() as i64;
        self.checked(|g| {
            if let Err(i) = g.markers.binary_search_by_key(&at, |m| m.at) {
                g.markers.insert(i, Marker { sound_ns, at });
            }
        })
    }

    /// Drag one marker. Only the stretches on either side bend.
    pub fn marker_moved(self, at: Ticks, sound_ns: i64) -> Result<Grid> {
        self.checked(|g| g.markers.iter_mut().filter(|m| m.at == at).for_each(|m| m.sound_ns = sound_ns))
    }

    pub fn without_marker(self, at: Ticks) -> Result<Grid> {
        self.checked(|g| g.markers.retain(|m| m.at != at))
    }

    /// Regroup the steps from `from` to the next metre. Never moves sound.
    pub fn with_metre(self, from: Ticks, groups: &[u8]) -> Result<Grid> {
        self.checked(|g| {
            // The metre before the change was only implied, so write it down.
            if g.metres.is_empty() && from > 0 {
                g.metres.push(Metre { from: 0, groups: FOUR_FOUR.to_vec() });
            }
            g.metres.retain(|m| m.from != from);
            g.metres.push(Metre { from, groups: groups.to_vec() });
            g.metres.sort_by_key(|m| m.from);
        })
    }

    /// Where a step is in the sound.
    pub fn sound_ns(&self, at: f64) -> f64 {
        let next = self.markers.partition_point(|m| m.at as f64 <= at);
        let (near, slope) = match (next.checked_sub(1).map(|i| self.markers[i]), self.markers.get(next)) {
            (None, Some(b)) => (*b, ns_per_tick(self.bpm_before)),
            (Some(a), None) => (a, ns_per_tick(self.bpm_after)),
            (Some(a), Some(b)) => (a, (b.sound_ns - a.sound_ns) as f64 / (b.at - a.at) as f64),
            (None, None) => return at * ns_per_tick(120.0),
        };
        near.sound_ns as f64 + (at - near.at as f64) * slope
    }

    /// The bar around a step: where it starts, and how long it is.
    pub fn bar(&self, at: Ticks) -> (Ticks, Ticks) {
        let metric = Metric::new(self);
        let m = metric.metre_at(at as f64);
        let start = m.from + (at - m.from).div_euclid(m.bar) * m.bar;
        (start, m.bar.min(m.until - start))
    }
}

pub(crate) const FOUR_FOUR: [u8; 4] = [2, 2, 2, 2];

/// Counts beats: one per group, so a beat in 6/8 is three steps long.
#[derive(Clone, Debug)]
pub(crate) struct Metric(Vec<Counted>);

#[derive(Clone, Debug)]
struct Counted {
    from: Ticks,
    until: Ticks,
    bar: Ticks,
    /// Group borders inside the bar, from 0 to `bar`.
    borders: Vec<Ticks>,
    /// Beats counted before `from`.
    beats: f64,
}

impl Counted {
    /// A metre may change in the middle of a beat. The cut beat still counts
    /// as one, so the new metre starts on a beat.
    fn beat_span(&self, start: Ticks, group: usize) -> (f64, f64) {
        let end = (start + self.borders[group + 1]).min(self.until);
        ((start + self.borders[group]) as f64, end as f64)
    }

    fn beats_in_bar(&self) -> f64 {
        (self.borders.len() - 1) as f64
    }

    fn count(&self, at: f64) -> f64 {
        let bar = ((at - self.from as f64) / self.bar as f64).floor();
        let start = self.from + bar as Ticks * self.bar;
        let inside = at - start as f64;
        let group = self.borders[1..].partition_point(|b| *b as f64 <= inside).min(self.borders.len() - 2);
        let (a, b) = self.beat_span(start, group);
        self.beats + bar * self.beats_in_bar() + group as f64 + (at - a) / (b - a)
    }
}

impl Metric {
    pub fn new(grid: &Grid) -> Metric {
        let implied = [Metre { from: 0, groups: FOUR_FOUR.to_vec() }];
        let metres = if grid.metres.is_empty() { &implied[..] } else { &grid.metres[..] };
        let mut out: Vec<Counted> = Vec::new();
        for (i, metre) in metres.iter().enumerate() {
            let mut borders = vec![0];
            for g in &metre.groups {
                borders.push(borders[borders.len() - 1] + steps(*g as i64));
            }
            let until = metres.get(i + 1).map_or(Ticks::MAX, |m| m.from);
            // The last beat before the change ends exactly on it.
            let beats = out.last().map_or(0.0, |p| (p.count(metre.from as f64 - 0.5)).floor() + 1.0);
            out.push(Counted { from: metre.from, until, bar: borders[borders.len() - 1], borders, beats });
        }
        Metric(out)
    }

    fn metre_at(&self, at: f64) -> &Counted {
        &self.0[self.0.partition_point(|m| m.from as f64 <= at).saturating_sub(1)]
    }

    pub fn beat_at(&self, at: f64) -> f64 {
        self.metre_at(at).count(at)
    }

    /// The step where a beat is. The inverse of `beat_at`.
    pub fn at_beat(&self, beat: f64) -> f64 {
        let m = &self.0[self.0.partition_point(|m| m.beats <= beat).saturating_sub(1)];
        let into = beat - m.beats;
        let bar = (into / m.beats_in_bar()).floor();
        let rest = into - bar * m.beats_in_bar();
        let group = (rest as usize).min(m.borders.len() - 2);
        let (a, b) = m.beat_span(m.from + bar as Ticks * m.bar, group);
        a + (rest - group as f64) * (b - a)
    }

    /// The length of a bar, and of its first beat, at a step.
    pub fn bar_and_beat(&self, at: Ticks) -> (Ticks, Ticks) {
        let m = self.metre_at(at as f64);
        (m.bar, m.borders[1])
    }

    /// The groups in force at a step.
    pub fn groups_at(&self, at: f64) -> Vec<u8> {
        self.metre_at(at).borders.windows(2).map(|b| ((b[1] - b[0]) / STEP) as u8).collect()
    }
}
