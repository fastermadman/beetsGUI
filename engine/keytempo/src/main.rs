//! `keytempo <audio file>` prints one line of JSON:
//! `{"key":"8A","key_confidence":0.71,"bpm":124.00,"bpm_confidence":0.83}`
//!
//! `key` is a Camelot code or null, `bpm` is null when no tempo was found.
//! The audio file is only read.

use std::path::{Path, PathBuf};
use std::process::ExitCode;

use stratum_dsp::{AnalysisConfig, Key, analyze_audio};

/// A recorded mix can be hours long; its first minutes decide, and memory stays bounded.
const MAX_SECONDS: usize = 600;

fn main() -> ExitCode {
    let args: Vec<PathBuf> = std::env::args_os().skip(1).map(PathBuf::from).collect();
    let [audio] = args.as_slice() else {
        eprintln!("usage: keytempo <audio file>");
        return ExitCode::from(2);
    };
    match run(audio) {
        Ok(line) => {
            println!("{line}");
            ExitCode::SUCCESS
        }
        Err(e) => {
            eprintln!("keytempo: {}: {e}", audio.display());
            ExitCode::FAILURE
        }
    }
}

fn run(audio: &Path) -> Result<String, String> {
    let mut mono: Vec<f32> = Vec::new();
    let mut rate = 0;
    peaks::decode(audio, |r, samples, channels| {
        rate = r;
        let room = (r as usize * MAX_SECONDS).saturating_sub(mono.len());
        mono.extend(samples.chunks_exact(channels).take(room).map(|f| f.iter().sum::<f32>() / channels as f32));
    })?;
    if mono.is_empty() {
        return Err("no sound in the file".into());
    }
    let found = analyze_audio(&mono, rate, &AnalysisConfig::default()).map_err(|e| e.to_string())?;
    let key = found.key.map_or("null".into(), |k| format!("\"{}\"", camelot(k)));
    let bpm = if found.bpm > 0.0 { format!("{:.2}", found.bpm) } else { "null".into() };
    Ok(format!(
        r#"{{"key":{key},"key_confidence":{:.3},"bpm":{bpm},"bpm_confidence":{:.3}}}"#,
        found.key_confidence, found.bpm_confidence
    ))
}

/// Camelot is what the app stores (contracts/, ui/src/keys.ts). B is major.
fn camelot(key: Key) -> String {
    let (pitch, letter) = match key {
        Key::Major(p) => (p, 'B'),
        // A minor key shares its number with the major three semitones up.
        Key::Minor(p) => (p + 3, 'A'),
    };
    // C major is 8B; each fifth up (7 semitones) adds one.
    format!("{}{letter}", (pitch % 12 * 7 + 7) % 12 + 1)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn camelot_codes() {
        let got =
            [Key::Major(0), Key::Minor(9), Key::Major(7), Key::Major(11), Key::Minor(8), Key::Minor(0)].map(camelot);
        assert_eq!(got, ["8B", "8A", "9B", "1B", "1A", "5A"]);
    }
}
