//! Time zero is the same as ffmpeg's, sample for sample. Needs ffmpeg.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::Command;

use peaks::{Mp3Case, Waveform, analyse, decode};

const RATE: usize = 44100;

fn ffmpeg(args: &[&str], out: &Path) {
    let status = Command::new("ffmpeg").args(["-v", "error", "-y"]).args(args).arg(out).status().expect("ffmpeg");
    assert!(status.success(), "ffmpeg {args:?}");
}

/// A folder with `a.wav`: three seconds of stereo noise, which only lines up at the right place.
fn folder(name: &str) -> PathBuf {
    let dir = std::env::temp_dir().join(format!("peaks-{name}-{}", std::process::id()));
    fs::create_dir_all(&dir).unwrap();
    let noise = "anoisesrc=r=44100:d=3:a=0.3:seed=7";
    ffmpeg(&["-f", "lavfi", "-i", noise, "-ac", "2", "-c:a", "pcm_s16le"], &dir.join("a.wav"));
    dir
}

fn encode(dir: &Path, name: &str, args: &[&str]) -> PathBuf {
    let out = dir.join(name);
    let wav = dir.join("a.wav");
    let mut all = vec!["-i", wav.to_str().unwrap()];
    all.extend(args);
    ffmpeg(&all, &out);
    out
}

fn mono(samples: &[f32], channels: usize) -> Vec<f32> {
    samples.chunks_exact(channels).map(|f| f.iter().sum::<f32>() / channels as f32).collect()
}

fn ours(path: &Path) -> (Vec<f32>, Option<Mp3Case>) {
    let mut out = Vec::new();
    let case = decode(path, |_, s, c| out.extend(mono(s, c))).unwrap();
    (out, case)
}

fn theirs(path: &Path) -> Vec<f32> {
    let raw = path.with_extension("f32");
    ffmpeg(&["-i", path.to_str().unwrap(), "-f", "f32le", "-ac", "2"], &raw);
    let bytes = fs::read(raw).unwrap();
    let samples: Vec<f32> = bytes.as_chunks::<4>().0.iter().map(|b| f32::from_le_bytes(*b)).collect();
    mono(&samples, 2)
}

/// How many samples later the same sound comes in `b` than in `a`.
fn lag(a: &[f32], b: &[f32]) -> i64 {
    let (from, len) = (RATE, 4096);
    let error = |lag: i64| -> f32 { (from..from + len).map(|i| (a[i] - b[(i as i64 + lag) as usize]).powi(2)).sum() };
    (-3000..=3000).min_by(|x, y| error(*x).total_cmp(&error(*y))).unwrap()
}

#[track_caller]
fn same_start(path: &Path) -> Option<Mp3Case> {
    let (sound, case) = ours(path);
    let off = lag(&theirs(path), &sound);
    assert_eq!(off, 0, "{}: {off} samples from ffmpeg", path.display());
    case
}

#[test]
fn six_formats() {
    let dir = folder("formats");
    for (name, args) in [
        ("b.wav", &["-c:a", "pcm_s24le"][..]),
        ("b.aiff", &["-c:a", "pcm_s24be"]),
        ("b.flac", &[]),
        ("alac.m4a", &["-c:a", "alac"]),
        ("aac.m4a", &["-c:a", "aac", "-b:a", "256k"]),
        ("b.mp3", &["-b:a", "320k"]),
    ] {
        same_start(&encode(&dir, name, args));
    }
    fs::remove_dir_all(dir).unwrap();
}

fn find(data: &[u8], what: &[u8]) -> usize {
    data.windows(what.len()).position(|w| w == what).unwrap()
}

fn crc16(data: &[u8]) -> u16 {
    data.iter().fold(0u16, |crc, &b| {
        (0..8).fold(crc ^ u16::from(b), |c, _| if c & 1 != 0 { (c >> 1) ^ 0xa001 } else { c >> 1 })
    })
}

#[test]
fn mp3_cases() {
    let dir = folder("mp3");
    // A cover pushes the first frame far into the file, past a large ID3 tag.
    let plain = encode(&dir, "a.mp3", &["-b:a", "320k", "-write_xing", "0"]);
    assert_eq!(same_start(&plain), Some(Mp3Case::A));

    // ffmpeg writes "Lavc" where LAME writes its own name.
    let lavc = encode(&dir, "b.mp3", &["-b:a", "320k"]);
    assert_eq!(same_start(&lavc), Some(Mp3Case::B));

    // The same file, signed as LAME, with a right, a zero and a wrong checksum.
    let mut data = fs::read(&lavc).unwrap();
    let frame = find(&data, b"Info") - 36;
    let name = find(&data, b"Lavc");
    data[name..name + 4].copy_from_slice(b"LAME");
    let crc = name + 34;
    let right = crc16(&data[frame..crc]);
    for (file, value, case) in
        [("d.mp3", right, Mp3Case::D), ("zero.mp3", 0, Mp3Case::C), ("wrong.mp3", right ^ 0x55, Mp3Case::C)]
    {
        data[crc..crc + 2].copy_from_slice(&value.to_be_bytes());
        let path = dir.join(file);
        fs::write(&path, &data).unwrap();
        assert_eq!(same_start(&path), Some(case), "{file}");
    }
    fs::remove_dir_all(dir).unwrap();
}

/// Adds the tag iTunes writes, at the end of `moov`, which ffmpeg puts last.
fn add_itunsmpb(data: &mut Vec<u8>, priming: u32) {
    let boxed = |name: &[u8], body: Vec<u8>| [&(body.len() as u32 + 8).to_be_bytes()[..], name, &body].concat();
    let text = format!(" 00000000 {priming:08X} 00000000 0000000000000000");
    let entry = boxed(
        b"----",
        [
            boxed(b"mean", b"\0\0\0\0com.apple.iTunes".to_vec()),
            boxed(b"name", b"\0\0\0\0iTunSMPB".to_vec()),
            boxed(b"data", [&[0, 0, 0, 1, 0, 0, 0, 0][..], text.as_bytes()].concat()),
        ]
        .concat(),
    );
    let hdlr = boxed(b"hdlr", [&[0; 8][..], b"mdirappl", &[0; 9]].concat());
    let udta = boxed(b"udta", boxed(b"meta", [&[0; 4][..], &hdlr, &boxed(b"ilst", entry)].concat()));
    let moov = find(data, b"moov") - 4;
    let size = u32::from_be_bytes(data[moov..moov + 4].try_into().unwrap());
    assert_eq!(moov + size as usize, data.len(), "moov is last");
    data[moov..moov + 4].copy_from_slice(&(size + udta.len() as u32).to_be_bytes());
    data.extend(udta);
}

#[test]
fn m4a_without_an_edit_list() {
    let dir = folder("itunes");
    let path =
        encode(&dir, "a.m4a", &["-c:a", "aac", "-use_editlist", "0", "-map_metadata", "-1", "-fflags", "+bitexact"]);
    let mut data = fs::read(&path).unwrap();
    // Without the muxer's own udta there is only the one added here.
    if let Some(at) = data.windows(4).position(|w| w == b"udta") {
        data[at..at + 4].copy_from_slice(b"free");
    }
    add_itunsmpb(&mut data, 1024);
    fs::write(&path, data).unwrap();
    let mut wav = Vec::new();
    decode(&dir.join("a.wav"), |_, s, c| wav.extend(mono(s, c))).unwrap();
    // Against the source: what an iTunes file means, whatever this ffmpeg does with the tag.
    assert_eq!(lag(&wav, &ours(&path).0), 0);
    fs::remove_dir_all(dir).unwrap();
}

#[test]
fn files_and_their_bytes() {
    let dir = folder("bytes");
    let wav = dir.join("a.wav");
    let before = fs::read(&wav).unwrap();
    let a = analyse(&wav).unwrap();
    assert_eq!((a.detail.frames, a.detail.columns.len(), a.overview.columns.len()), (3 * RATE as u64, 450, 450));
    assert_eq!(Waveform::from_bytes(&a.detail.to_bytes()), Some(a.detail));
    assert!(a.overview.columns.iter().all(|c| c.peak > 0 && c.high > 0));

    let peaks = env!("CARGO_BIN_EXE_peaks");
    let run = |audio: &Path, out: &Path| Command::new(peaks).args([audio, out]).status().unwrap().success();
    assert!(run(&wav, &dir.join("a.peaks")));
    // A swapped or doubled argument must not write over a track.
    assert!(!run(&wav, &wav));
    assert!(!run(&dir.join("a.peaks"), &dir.join("out")));
    assert_eq!(fs::read(&wav).unwrap(), before);
    fs::remove_dir_all(dir).unwrap();
}

#[test]
fn a_long_file_has_a_thousand_columns_and_tells_low_from_high() {
    let dir = folder("bands");
    let path = dir.join("tones.wav");
    let tones = "sine=f=60:r=44100:d=5[a];sine=f=8000:r=44100:d=5[b];[a][b]concat=v=0:a=1";
    ffmpeg(&["-filter_complex", tones, "-c:a", "pcm_s16le"], &path);
    let o = analyse(&path).unwrap().overview;
    assert_eq!(o.columns.len(), 1000);
    let (bass, treble) = (o.columns[250], o.columns[750]);
    assert!(bass.low > 4 * bass.high.max(1) && treble.high > 4 * treble.low.max(1), "{bass:?} {treble:?}");
    fs::remove_dir_all(dir).unwrap();
}

/// Every reader of the format reads this one file.
#[test]
fn the_shared_example() {
    let bytes = include_bytes!("../../../contracts/examples/waveform.sgwv");
    let w = Waveform::from_bytes(bytes).expect("contracts/examples/waveform.sgwv");
    assert_eq!((w.sample_rate, w.frames, w.mp3_case, w.columns.len()), (44100, 1176, Some(Mp3Case::D), 4));
    let c = w.columns[0];
    assert_eq!((c.low, c.mid, c.high, c.peak), (200, 60, 20, 230));
    assert_eq!(w.to_bytes(), bytes);
}
