//! What a waveform is drawn from. The file format is in contracts/waveform.md.
//!
//! Time zero is where `ffmpeg` says the sound starts. Symphonia agrees for WAV,
//! AIFF, FLAC, ALAC and most MP3s; `start.rs` covers the files where it doesn't.

mod start;
mod wave;

use std::fs::File;
use std::io::ErrorKind;
use std::path::Path;

use symphonia::core::audio::sample::Sample;
use symphonia::core::codecs::audio::AudioDecoderOptions;
use symphonia::core::errors::Error;
use symphonia::core::formats::probe::Hint;
use symphonia::core::formats::{FormatOptions, TrackType};
use symphonia::core::io::MediaSourceStream;
use symphonia::core::meta::MetadataOptions;

pub use start::Mp3Case;
pub use wave::{Builder, Column, DETAIL_PER_SECOND, OVERVIEW_COLUMNS, VERSION, Waveform};

pub struct Analysis {
    pub overview: Waveform,
    pub detail: Waveform,
}

pub fn analyse(path: &Path) -> Result<Analysis, String> {
    let mut builder: Option<wave::Builder> = None;
    let mp3_case = decode(path, |rate, samples, channels| {
        builder.get_or_insert_with(|| wave::Builder::new(rate)).push(samples, channels);
    })?;
    builder.and_then(|b| b.finish(mp3_case)).ok_or_else(|| "no sound in the file".into())
}

/// Decodes one file from time zero and hands the interleaved samples to `sink`.
pub fn decode(path: &Path, mut sink: impl FnMut(u32, &[f32], usize)) -> Result<Option<Mp3Case>, String> {
    let start = start::read(path).map_err(|e| e.to_string())?;
    let file = File::open(path).map_err(|e| e.to_string())?;
    let stream = MediaSourceStream::new(Box::new(file), Default::default());
    let mut hint = Hint::new();
    if let Some(ext) = path.extension().and_then(|e| e.to_str()) {
        hint.with_extension(ext);
    }
    let mut format = symphonia::default::get_probe()
        .probe(&hint, stream, FormatOptions::default(), MetadataOptions::default())
        .map_err(|e| format!("not a readable audio file: {e}"))?;
    let track = format.default_track(TrackType::Audio).ok_or("no audio in the file")?;
    let id = track.id;
    let params = track.codec_params.as_ref().and_then(|p| p.audio()).ok_or("no audio in the file")?;
    let mut decoder = symphonia::default::get_codecs()
        .make_audio_decoder(params, &AudioDecoderOptions::default())
        .map_err(|e| format!("unsupported audio: {e}"))?;
    // How much Symphonia already leaves out at the start by itself.
    let trimmed = u64::from(track.delay.unwrap_or(0));
    let timescale = params.sample_rate;

    let mut samples: Vec<f32> = Vec::new();
    let mut rate = 0;
    let mut channels = 0;
    // Samples still to leave out; unknown until the first packet tells the rate.
    let mut skip: Option<u64> = None;
    loop {
        let packet = match format.next_packet() {
            Ok(Some(packet)) => packet,
            Ok(None) => break,
            // A file cut short is drawn as far as it goes.
            Err(Error::IoError(e)) if e.kind() == ErrorKind::UnexpectedEof => break,
            Err(e) => return Err(format!("could not be read: {e}")),
        };
        if packet.track_id != id {
            continue;
        }
        match decoder.decode(&packet) {
            Ok(buffer) => {
                rate = buffer.spec().rate();
                channels = buffer.spec().channels().count();
                samples.resize(buffer.samples_interleaved(), f32::MID);
                buffer.copy_to_slice_interleaved(&mut samples);
            }
            // A broken packet becomes silence, so that what follows stays in place.
            Err(Error::DecodeError(_)) => {
                samples.clear();
                samples.resize(packet.dur.get() as usize * channels, 0.0);
            }
            Err(e) => return Err(format!("could not be decoded: {e}")),
        }
        if channels == 0 {
            continue;
        }
        let left = skip.get_or_insert_with(|| start.skip(rate, timescale.unwrap_or(rate), trimmed));
        let out = (*left).min((samples.len() / channels) as u64);
        *left -= out;
        let kept = &samples[out as usize * channels..];
        if !kept.is_empty() {
            sink(rate, kept, channels);
        }
    }
    Ok(start.mp3_case)
}
