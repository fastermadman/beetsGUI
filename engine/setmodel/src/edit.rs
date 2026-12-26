//! Everything you can do to a set. The timeline and the live screen send the
//! same edits, and a take records them.

use std::collections::HashMap;

use serde::{Deserialize, Serialize};

use crate::{Error, Join, JoinTempo, Layer, Match, Part, Place, PlaceId, Result, Set, SetTempo, Ticks, Track, WayOut};

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum Edit {
    /// Without a join, the places keep their own ways in and out.
    Insert {
        index: usize,
        track: Track,
        parts: Vec<Part>,
        enter: Option<Join>,
    },
    /// Silence on purpose.
    InsertGap {
        index: usize,
        length: Ticks,
    },
    Remove {
        place: PlaceId,
    },
    /// Moves the whole sequence the place is kept together with. `index` is
    /// counted after they have been taken out.
    Move {
        place: PlaceId,
        index: usize,
    },
    /// Another track in the same place. The pin, the note and the lanes stay.
    Swap {
        place: PlaceId,
        track: Track,
        parts: Vec<Part>,
        enter: Option<Join>,
        leave: Option<Join>,
    },
    /// Loop some of a part. If the part is already a loop, its last round.
    Repeat {
        place: PlaceId,
        part: usize,
        from: Ticks,
        length: Ticks,
        times: u32,
    },
    /// More or fewer rounds.
    Rounds {
        place: PlaceId,
        part: usize,
        times: u32,
    },
    /// All parts at once: trimming, jumping, or taking an offered loop.
    Parts {
        place: PlaceId,
        parts: Vec<Part>,
    },
    /// How a place meets the one before: also match, tempo and lanes.
    Join {
        place: PlaceId,
        join: Option<Join>,
    },
    /// Let the track come in this much further into itself.
    Slip {
        place: PlaceId,
        by: Ticks,
    },
    /// `at` is where the timeline shows the place. None takes the pin out.
    Pin {
        place: PlaceId,
        at: Option<Ticks>,
    },
    KeepWithNext {
        place: PlaceId,
        keep: bool,
    },
    WaysOut {
        place: PlaceId,
        ways_out: Vec<WayOut>,
    },
    Layers {
        layers: Vec<Layer>,
    },
    PassOver {
        track: Track,
    },
    TakeBack {
        uid: String,
    },
    Note {
        place: Option<PlaceId>,
        note: String,
    },
    Name {
        name: String,
    },
    Tempo {
        tempo: SetTempo,
    },
    /// Several edits that are one gesture. All or none.
    Together {
        edits: Vec<Edit>,
    },
}

/// Far beyond any track, and far from overflow.
const FAR: Ticks = 1 << 36;
pub(crate) const MOST_ROUNDS: u32 = 9999;

fn refuse<T>(code: &'static str) -> Result<T> {
    Err(Error::Refused(code))
}

impl Edit {
    /// Names the step in the undo list.
    pub fn code(&self) -> &'static str {
        match self {
            Edit::Insert { .. } => "set.insert",
            Edit::InsertGap { .. } => "set.insert_gap",
            Edit::Remove { .. } => "set.remove",
            Edit::Move { .. } => "set.move",
            Edit::Swap { .. } => "set.swap",
            Edit::Repeat { .. } => "set.repeat",
            Edit::Rounds { .. } => "set.rounds",
            Edit::Parts { .. } => "set.parts",
            Edit::Join { .. } => "set.join",
            Edit::Slip { .. } => "set.slip",
            Edit::Pin { at: Some(_), .. } => "set.pin",
            Edit::Pin { .. } => "set.unpin",
            Edit::KeepWithNext { .. } => "set.keep_together",
            Edit::WaysOut { .. } => "set.ways_out",
            Edit::Layers { .. } => "set.layers",
            Edit::PassOver { .. } => "set.pass_over",
            Edit::TakeBack { .. } => "set.take_back",
            Edit::Note { .. } => "set.note",
            Edit::Name { .. } => "set.name",
            Edit::Tempo { .. } => "set.tempo",
            Edit::Together { edits } => edits.first().map_or("set.nothing", Edit::code),
        }
    }
}

impl Place {
    /// Where its music ends, in its own steps.
    pub fn music_end(&self) -> Ticks {
        self.parts.last().map_or(0, Part::end)
    }

    /// The last `length` of the music: where to leave when nothing else is known.
    fn late_exit(&self, length: Ticks) -> Ticks {
        self.parts.last().map_or(0, |p| p.from.max(p.end() - length))
    }
}

impl Set {
    pub fn new(name: &str) -> Set {
        Set { name: name.into(), next_id: 1, ..Set::default() }
    }

    pub fn index_of(&self, id: PlaceId) -> Result<usize> {
        self.places.iter().position(|p| p.id == id).ok_or(Error::NotFound("edit.no_such_place"))
    }

    fn place(&mut self, id: PlaceId) -> Result<&mut Place> {
        let i = self.index_of(id)?;
        Ok(&mut self.places[i])
    }

    /// The searchable copy for `segue.db`: tracks in order, gaps left out.
    pub fn track_list(&self) -> Vec<&Track> {
        self.places.iter().filter_map(|p| p.track.as_ref()).collect()
    }

    /// All or nothing: a refused edit leaves the set as it was.
    pub fn apply(&mut self, edit: &Edit) -> Result<()> {
        let mut next = self.clone();
        next.change(edit)?;
        next.check()?;
        *self = next;
        Ok(())
    }

    fn change(&mut self, edit: &Edit) -> Result<()> {
        match edit {
            Edit::Insert { index, track, parts, enter } => {
                self.insert(*index, Some(track.clone()), parts.clone(), enter.clone())?
            }
            Edit::InsertGap { index, length } => {
                self.insert(*index, None, vec![Part { from: 0, length: *length, times: 1 }], None)?
            }
            Edit::Remove { place } => {
                let i = self.index_of(*place)?;
                let seams = self.seams();
                // The end of a kept sequence must not grab the next stranger.
                if i > 0 && !self.places[i].keep_with_next {
                    self.places[i - 1].keep_with_next = false;
                }
                self.places.remove(i);
                self.layers.retain(|l| l.place != *place);
                self.mend(&seams, None);
            }
            Edit::Move { place, index } => {
                let i = self.index_of(*place)?;
                let mut first = i;
                while first > 0 && self.places[first - 1].keep_with_next {
                    first -= 1;
                }
                let mut last = i;
                while last + 1 < self.places.len() && self.places[last].keep_with_next {
                    last += 1;
                }
                if self.places[first..=last].iter().any(|p| p.pinned.is_some()) {
                    return refuse("edit.pinned");
                }
                let seams = self.seams();
                let run: Vec<Place> = self.places.drain(first..=last).collect();
                self.open_at(*index)?;
                self.places.splice(*index..*index, run);
                self.mend(&seams, None);
            }
            Edit::Swap { place, track, parts, enter, leave } => {
                let i = self.index_of(*place)?;
                let Some(first) = parts.first() else { return refuse("edit.bad_parts") };
                let p = &mut self.places[i];
                let shift = first.from - p.parts[0].from;
                p.track = Some(track.clone());
                p.parts = parts.clone();
                match enter {
                    Some(join) => p.enter = Some(join.clone()),
                    None => p.enter.iter_mut().for_each(|j| j.b_at = first.from),
                }
                let p = p.clone();
                for way in &mut self.places[i].ways_out {
                    way.join.a_at = p.late_exit(way.join.length);
                }
                for layer in self.layers.iter_mut().filter(|l| l.place == *place) {
                    layer.at += shift;
                }
                if let Some(next) = self.places.get_mut(i + 1) {
                    match leave {
                        Some(join) => next.enter = Some(join.clone()),
                        None => next.enter.iter_mut().for_each(|j| j.a_at = p.late_exit(j.length)),
                    }
                }
            }
            Edit::Repeat { place, part, from, length, times } => {
                let parts = &mut self.place(*place)?.parts;
                let Some(old) = parts.get(*part).copied() else { return refuse("edit.no_such_part") };
                let end = from.saturating_add(*length);
                if *from < old.from || end > old.end() || *length <= 0 {
                    return refuse("edit.outside_part");
                }
                let pieces = [
                    // Selecting a whole loop changes its rounds.
                    Part { times: if *length == old.length { 0 } else { old.times - 1 }, ..old },
                    Part { from: old.from, length: from - old.from, times: 1 },
                    Part { from: *from, length: *length, times: *times },
                    Part { from: end, length: old.end() - end, times: 1 },
                ];
                if *times == 0 {
                    return refuse("edit.bad_parts");
                }
                parts.splice(*part..=*part, pieces.into_iter().filter(|p| p.length > 0 && p.times > 0));
            }
            Edit::Rounds { place, part, times } => match self.place(*place)?.parts.get_mut(*part) {
                Some(part) => part.times = *times,
                None => return refuse("edit.no_such_part"),
            },
            Edit::Parts { place, parts } => self.place(*place)?.parts = parts.clone(),
            Edit::Join { place, join } => self.place(*place)?.enter = join.clone(),
            Edit::Slip { place, by } => match &mut self.place(*place)?.enter {
                Some(join) => join.b_at = join.b_at.saturating_add(*by),
                None => return refuse("edit.no_join"),
            },
            Edit::Pin { place, at } => {
                if at.is_some() && self.index_of(*place)? == 0 {
                    return refuse("edit.first_place");
                }
                self.place(*place)?.pinned = *at;
            }
            Edit::KeepWithNext { place, keep } => {
                if self.index_of(*place)? + 1 == self.places.len() && *keep {
                    return refuse("edit.last_place");
                }
                self.place(*place)?.keep_with_next = *keep;
            }
            Edit::WaysOut { place, ways_out } => self.place(*place)?.ways_out = ways_out.clone(),
            Edit::Layers { layers } => self.layers = layers.clone(),
            Edit::PassOver { track } => {
                if !self.passed_over.iter().any(|t| t.uid == track.uid) {
                    self.passed_over.push(track.clone());
                }
            }
            Edit::TakeBack { uid } => self.passed_over.retain(|t| t.uid != *uid),
            Edit::Note { place: Some(place), note } => self.place(*place)?.note = note.clone(),
            Edit::Note { place: None, note } => self.note = note.clone(),
            Edit::Name { name } => self.name = name.clone(),
            Edit::Tempo { tempo } => self.tempo = *tempo,
            Edit::Together { edits } => {
                for edit in edits {
                    self.change(edit)?;
                }
            }
        }
        Ok(())
    }

    fn insert(&mut self, index: usize, track: Option<Track>, parts: Vec<Part>, enter: Option<Join>) -> Result<()> {
        self.open_at(index)?;
        let seams = self.seams();
        let id = self.next_id;
        self.next_id += 1;
        let given = enter.is_some();
        self.places.insert(
            index,
            Place {
                id,
                track,
                parts,
                enter,
                ways_out: vec![],
                note: String::new(),
                pinned: None,
                keep_with_next: false,
            },
        );
        self.mend(&seams, given.then_some(id));
        Ok(())
    }

    /// Can something be put here without splitting what is kept together?
    fn open_at(&self, index: usize) -> Result<()> {
        if index > self.places.len() {
            return refuse("edit.no_such_place");
        }
        if index > 0 && index < self.places.len() && self.places[index - 1].keep_with_next {
            return refuse("edit.kept_together");
        }
        Ok(())
    }

    /// Who followed whom, and how each place was left.
    fn seams(&self) -> HashMap<PlaceId, (PlaceId, Option<Join>)> {
        self.places.windows(2).map(|p| (p[0].id, (p[1].id, p[1].enter.clone()))).collect()
    }

    /// Where neighbours changed, make a join of what each track already had:
    /// the way out belongs to the track before, the way in to the one after.
    fn mend(&mut self, before: &HashMap<PlaceId, (PlaceId, Option<Join>)>, given: Option<PlaceId>) {
        for i in 1..self.places.len() {
            let (a, b) = (&self.places[i - 1], &self.places[i]);
            let was = before.get(&a.id);
            if was.is_some_and(|(next, _)| *next == b.id) || given == Some(b.id) {
                continue;
            }
            let way_out = was.and_then(|(_, join)| join.as_ref());
            // The first place starts with its first part, so an old join on it
            // is only a memory. It still says how the track likes to come in.
            let join = match (way_out, &b.enter) {
                (Some(out), Some(own)) => Some(Join { a_at: out.a_at, length: out.length, ..own.clone() }),
                (Some(out), None) => Some(Join {
                    a_at: out.a_at,
                    b_at: b.parts.first().map_or(0, |p| p.from),
                    length: out.length,
                    matching: Match::default(),
                    tempo: JoinTempo::default(),
                    lanes: vec![],
                }),
                (None, Some(own)) => Some(Join { a_at: a.late_exit(own.length), ..own.clone() }),
                (None, None) => None,
            };
            self.places[i].enter = join;
        }
        if let Some(last) = self.places.last_mut() {
            last.keep_with_next = false;
        }
    }

    fn check(&self) -> Result<()> {
        let near = |t: Ticks| (-FAR..=FAR).contains(&t);
        let parts_ok = |parts: &[Part]| {
            !parts.is_empty()
                && parts
                    .iter()
                    .all(|p| near(p.from) && p.length > 0 && near(p.length) && (1..=MOST_ROUNDS).contains(&p.times))
        };
        let join_ok = |j: &Join| {
            near(j.a_at)
                && near(j.b_at)
                && (0..=FAR).contains(&j.length)
                && (0..=FAR).contains(&j.tempo.glide)
                && j.lanes.iter().all(|l| {
                    l.points.iter().all(|p| near(p.at) && (0.0..=1.0).contains(&p.value))
                        && l.points.windows(2).all(|p| p[0].at <= p[1].at)
                })
        };
        for p in &self.places {
            if !parts_ok(&p.parts) || !p.ways_out.iter().all(|w| parts_ok(&w.parts)) {
                return refuse("edit.bad_parts");
            }
            if !p.enter.iter().chain(p.ways_out.iter().map(|w| &w.join)).all(join_ok) {
                return refuse("edit.bad_join");
            }
            if p.pinned.is_some_and(|at| !(0..=FAR * 16).contains(&at)) {
                return refuse("edit.bad_pin");
            }
        }
        for l in &self.layers {
            self.index_of(l.place)?;
            if !near(l.at) || !near(l.sound.from) || l.sound.length <= 0 || !near(l.sound.length) || l.times == 0 {
                return refuse("edit.bad_layer");
            }
        }
        match self.tempo {
            SetTempo::Fixed(bpm) if !(20.0..=999.0).contains(&bpm) => refuse("edit.bad_tempo"),
            _ => Ok(()),
        }
    }
}
