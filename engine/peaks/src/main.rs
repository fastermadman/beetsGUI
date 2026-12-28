//! `peaks <audio file> <overview file> [<detail file>]`
//!
//! The audio file is only read. Output files appear whole or not at all.

use std::fs;
use std::path::{Path, PathBuf};
use std::process::ExitCode;

fn main() -> ExitCode {
    let args: Vec<PathBuf> = std::env::args_os().skip(1).map(PathBuf::from).collect();
    if !(2..=3).contains(&args.len()) {
        eprintln!("usage: peaks <audio file> <overview file> [<detail file>]");
        return ExitCode::from(2);
    }
    match run(&args[0], &args[1], args.get(2).map(PathBuf::as_path)) {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("peaks: {}: {e}", args[0].display());
            ExitCode::FAILURE
        }
    }
}

fn run(audio: &Path, overview: &Path, detail: Option<&Path>) -> Result<(), String> {
    // Never over an existing file that is not ours: a swapped argument must not cost a track.
    for out in [Some(overview), detail].into_iter().flatten() {
        if out.exists() && !fs::read(out).is_ok_and(|b| b.starts_with(b"SGWV")) {
            return Err(format!("will not overwrite {}", out.display()));
        }
    }
    let analysis = peaks::analyse(audio)?;
    write(overview, &analysis.overview.to_bytes())?;
    if let Some(detail) = detail {
        write(detail, &analysis.detail.to_bytes())?;
    }
    Ok(())
}

fn write(out: &Path, bytes: &[u8]) -> Result<(), String> {
    let mut part = out.as_os_str().to_owned();
    part.push(format!(".{}.part", std::process::id()));
    let part = PathBuf::from(part);
    fs::write(&part, bytes).and_then(|()| fs::rename(&part, out)).map_err(|e| {
        let _ = fs::remove_file(&part);
        format!("could not write {}: {e}", out.display())
    })
}
