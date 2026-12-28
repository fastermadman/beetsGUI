//! Where the sound starts, for the files Symphonia 0.6.1 gets differently from `ffmpeg`.
//!
//! - M4A: Symphonia ignores how many samples the encoder put in front (1,024 or
//!   2,112 for AAC). That is written in the edit list, or by iTunes in `iTunSMPB`.
//! - MP3: Symphonia drops the whole LAME tag when its checksum is wrong, and with
//!   it the encoder delay.

use std::fs::File;
use std::io::{self, Read, Seek, SeekFrom};
use std::path::Path;

/// The four kinds of MP3 that DJ programs start at different places, from
/// <https://dj-kb.readthedocs.io/dj_collection_converters/>. Traktor and
/// Rekordbox are 26 ms apart on B and C. Segue records the case and shifts
/// nothing; importing grids from another program is where it is needed.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Mp3Case {
    /// No Xing or Info header.
    A = 1,
    /// A Xing or Info header with no LAME tag (or one written by `ffmpeg`'s libavcodec).
    B = 2,
    /// A LAME tag whose checksum is zero or wrong.
    C = 3,
    /// A LAME tag with a right checksum.
    D = 4,
}

impl Mp3Case {
    pub(crate) fn from_byte(b: u8) -> Option<Mp3Case> {
        [Mp3Case::A, Mp3Case::B, Mp3Case::C, Mp3Case::D].into_iter().find(|c| *c as u8 == b)
    }
}

#[derive(Default)]
pub(crate) struct Start {
    pub(crate) mp3_case: Option<Mp3Case>,
    /// Encoder delay in an MP3's LAME tag, with the decoder's own 529 samples.
    mp3_delay: Option<u64>,
    /// Samples in front of an M4A, counted in its own time scale.
    mp4_priming: u64,
}

impl Start {
    /// Samples to leave out of what Symphonia gives, which has `trimmed` gone already.
    pub(crate) fn skip(&self, rate: u32, timescale: u32, trimmed: u64) -> u64 {
        match self.mp3_delay {
            Some(delay) => delay.saturating_sub(trimmed),
            None => self.mp4_priming * u64::from(rate) / u64::from(timescale.max(1)),
        }
    }
}

pub(crate) fn read(path: &Path) -> io::Result<Start> {
    let mut file = File::open(path)?;
    let mut head = [0u8; 12];
    if file.read(&mut head)? < 12 {
        return Ok(Start::default());
    }
    if &head[4..8] == b"ftyp" {
        let priming = mp4_priming(&mut file)?;
        return Ok(Start { mp4_priming: priming, ..Start::default() });
    }
    let mp3 = path.extension().is_some_and(|e| e.eq_ignore_ascii_case("mp3"));
    if mp3 || &head[..3] == b"ID3" {
        return mp3_start(&mut file);
    }
    Ok(Start::default())
}

fn mp3_start(file: &mut File) -> io::Result<Start> {
    // Step over the ID3v2 tags; covers make them large.
    let mut at = 0u64;
    loop {
        let mut id3 = [0u8; 10];
        file.seek(SeekFrom::Start(at))?;
        if file.read_exact(&mut id3).is_err() || &id3[..3] != b"ID3" {
            break;
        }
        let size = id3[6..10].iter().fold(0u64, |n, b| n << 7 | u64::from(b & 0x7f));
        at += 10 + size + if id3[5] & 0x10 != 0 { 10 } else { 0 };
    }
    file.seek(SeekFrom::Start(at))?;
    let mut data = Vec::new();
    file.take(64 * 1024).read_to_end(&mut data)?;
    // The first Layer III frame header.
    let Some(frame) = data.windows(4).position(|h| {
        h[0] == 0xff && h[1] & 0xe0 == 0xe0 && h[1] & 0x06 == 0x02 && h[2] >> 4 != 0x0f && h[2] & 0x0c != 0x0c
    }) else {
        return Ok(Start::default());
    };
    let data = &data[frame..];
    let mpeg1 = data[1] & 0x18 == 0x18;
    let mono = data[3] >> 6 == 3;
    let side = match (mpeg1, mono) {
        (true, false) => 32,
        (true, true) | (false, false) => 17,
        (false, true) => 9,
    };
    let case = |c| Start { mp3_case: Some(c), ..Start::default() };
    let tag = 4 + side;
    if !matches!(data.get(tag..tag + 4), Some(b"Xing" | b"Info")) {
        return Ok(case(Mp3Case::A));
    }
    // Skip the optional fields named by the flags: frames, bytes, seek table, quality.
    let flags = data.get(tag + 7).copied().unwrap_or(0);
    let mut lame = tag + 8;
    for (bit, size) in [(1, 4), (2, 4), (4, 100), (8, 4)] {
        if flags & bit != 0 {
            lame += size;
        }
    }
    let Some(ext) = data.get(lame..lame + 36) else {
        return Ok(case(Mp3Case::B));
    };
    if !matches!(&ext[..4], b"LAME" | b"Lavf" | b"Lavc") {
        return Ok(case(Mp3Case::B));
    }
    let delay = (u64::from(ext[21]) << 4 | u64::from(ext[22]) >> 4) + 528 + 1;
    let written = u16::from_be_bytes([ext[34], ext[35]]);
    let kind = if &ext[..4] == b"Lavc" {
        Mp3Case::B
    } else if written != 0 && written == crc16(&data[..lame + 34]) {
        Mp3Case::D
    } else {
        Mp3Case::C
    };
    Ok(Start { mp3_case: Some(kind), mp3_delay: Some(delay), mp4_priming: 0 })
}

/// CRC-16/ARC, the checksum of the LAME tag.
fn crc16(data: &[u8]) -> u16 {
    data.iter().fold(0u16, |crc, &b| {
        (0..8).fold(crc ^ u16::from(b), |c, _| if c & 1 != 0 { (c >> 1) ^ 0xa001 } else { c >> 1 })
    })
}

/// The boxes directly inside `from..to`: name, start of content, end.
fn boxes(file: &mut File, from: u64, to: u64) -> io::Result<Vec<([u8; 4], u64, u64)>> {
    let mut found = Vec::new();
    let mut at = from;
    while at + 8 <= to {
        let mut head = [0u8; 8];
        file.seek(SeekFrom::Start(at))?;
        file.read_exact(&mut head)?;
        let mut size = u64::from(u32::from_be_bytes(head[..4].try_into().expect("4 bytes")));
        let mut header = 8;
        if size == 1 {
            let mut large = [0u8; 8];
            file.read_exact(&mut large)?;
            size = u64::from_be_bytes(large);
            header = 16;
        } else if size == 0 {
            size = to - at;
        }
        if size < header || size > to - at {
            break;
        }
        found.push((head[4..8].try_into().expect("4 bytes"), at + header, at + size));
        at += size;
    }
    Ok(found)
}

fn child(file: &mut File, from: u64, to: u64, name: &[u8; 4]) -> io::Result<Option<(u64, u64)>> {
    Ok(boxes(file, from, to)?.into_iter().find(|b| &b.0 == name).map(|b| (b.1, b.2)))
}

fn path_to(file: &mut File, mut within: (u64, u64), names: &[&[u8; 4]]) -> io::Result<Option<(u64, u64)>> {
    for name in names {
        match child(file, within.0, within.1, name)? {
            Some(found) => within = found,
            None => return Ok(None),
        }
    }
    Ok(Some(within))
}

fn content(file: &mut File, (from, to): (u64, u64)) -> io::Result<Vec<u8>> {
    let mut data = Vec::new();
    file.seek(SeekFrom::Start(from))?;
    file.take((to - from).min(4096)).read_to_end(&mut data)?;
    Ok(data)
}

fn mp4_priming(file: &mut File) -> io::Result<u64> {
    let len = file.metadata()?.len();
    let Some(moov) = child(file, 0, len, b"moov")? else {
        return Ok(0);
    };
    for (name, from, to) in boxes(file, moov.0, moov.1)? {
        if &name != b"trak" {
            continue;
        }
        let Some(handler) = path_to(file, (from, to), &[b"mdia", b"hdlr"])? else { continue };
        if content(file, handler)?.get(8..12) != Some(b"soun") {
            continue;
        }
        if let Some(list) = path_to(file, (from, to), &[b"edts", b"elst"])?
            && let Some(start) = first_media_time(&content(file, list)?)
            && start > 0
        {
            return Ok(start);
        }
    }
    itunes_priming(file, moov)
}

/// Where the first edit that plays something starts.
fn first_media_time(elst: &[u8]) -> Option<u64> {
    let long = *elst.first()? == 1;
    let count = u32::from_be_bytes(elst.get(4..8)?.try_into().ok()?);
    let size = if long { 20 } else { 12 };
    elst[8..].chunks_exact(size).take(count as usize).find_map(|e| {
        let time = if long {
            i64::from_be_bytes(e[8..16].try_into().ok()?)
        } else {
            i64::from(i32::from_be_bytes(e[4..8].try_into().ok()?))
        };
        u64::try_from(time).ok() // -1 is an empty edit
    })
}

fn itunes_priming(file: &mut File, moov: (u64, u64)) -> io::Result<u64> {
    let Some((from, to)) = path_to(file, moov, &[b"udta", b"meta"])? else { return Ok(0) };
    // `meta` has four bytes of version and flags before its boxes.
    let Some(ilst) = child(file, from + 4, to, b"ilst")? else { return Ok(0) };
    for (name, from, to) in boxes(file, ilst.0, ilst.1)? {
        if &name != b"----" {
            continue;
        }
        let (Some(key), Some(data)) = (child(file, from, to, b"name")?, child(file, from, to, b"data")?) else {
            continue;
        };
        if content(file, key)?.get(4..) != Some(b"iTunSMPB") {
            continue;
        }
        // " 00000000 00000840 000001C0 ...": the second number is what comes first.
        let text = content(file, data)?;
        let text = String::from_utf8_lossy(text.get(8..).unwrap_or_default()).into_owned();
        let priming = text.split_whitespace().nth(1).and_then(|n| u64::from_str_radix(n, 16).ok());
        return Ok(priming.filter(|p| *p < 16384).unwrap_or(0));
    }
    Ok(0)
}
