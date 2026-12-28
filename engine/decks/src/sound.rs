//! The sound card, and the figures that tell whether it was ever kept waiting.

use std::sync::Arc;
use std::sync::OnceLock;
use std::sync::atomic::{AtomicU32, AtomicU64, Ordering::Relaxed};
use std::time::Instant;

use cpal::traits::{DeviceTrait, HostTrait, StreamTrait};
use cpal::{BufferSize, ErrorKind, SampleFormat, StreamConfig, SupportedBufferSize};

use crate::Frame;
use crate::messages::SoundState;
use crate::mixer::{Lines, pair};

const BUFFER: u32 = 256;
/// Most music, and what the file must run at to be played bit for bit.
const RATE: u32 = 44_100;
/// ms at the start, while the sound card gets going, that say nothing.
const WARM_UP: u64 = 1_000_000_000;

/// ns on one clock for the whole program.
pub fn now() -> u64 {
    static START: OnceLock<Instant> = OnceLock::new();
    START.get_or_init(Instant::now).elapsed().as_nanos() as u64
}

#[derive(Default)]
pub struct Health {
    pub buffer: AtomicU32,
    slowest: AtomicU64,
    slow: AtomicU64,
    dropouts: AtomicU64,
    /// Measure from here on.
    from: AtomicU64,
}

impl Health {
    pub fn clear(&self) {
        for figure in [&self.slowest, &self.slow, &self.dropouts] {
            figure.store(0, Relaxed);
        }
    }

    pub fn read(&self) -> SoundState {
        SoundState {
            buffer: self.buffer.load(Relaxed),
            slowest: self.slowest.load(Relaxed) as f64 / 1e6,
            slow: self.slow.load(Relaxed),
            dropouts: self.dropouts.load(Relaxed),
            ..SoundState::default()
        }
    }

    /// One buffer took `took` ns of the `time` ns that its sound lasts.
    pub fn buffer_done(&self, took: u64, time: u64) {
        if now() > self.from.load(Relaxed) {
            self.slowest.fetch_max(took, Relaxed);
            self.slow.fetch_add(u64::from(took > time / 2), Relaxed);
        }
    }

    pub fn dropout(&self) {
        if now() > self.from.load(Relaxed) {
            self.dropouts.fetch_add(1, Relaxed);
        }
    }
}

/// Playing for as long as it is kept.
pub struct Sound {
    _stream: Option<cpal::Stream>,
    pub device: String,
    pub rate: u32,
    pub health: Arc<Health>,
}

/// Opens the default output and starts playing silence.
pub fn open() -> Result<(Sound, Lines), String> {
    if std::env::var_os("DECKS_NO_CARD").is_some() {
        return Ok(pretend());
    }
    let device = cpal::default_host().default_output_device().ok_or("no sound card")?;
    let name = device.description().map(|d| d.name().to_string()).unwrap_or_default();
    let usual = device.default_output_config().map_err(|e| e.to_string())?;
    // Two channels of floats is what every Mac output takes.
    let fits = |rate: u32| {
        device.supported_output_configs().is_ok_and(|mut all| {
            all.any(|c| {
                c.channels() == usual.channels()
                    && c.sample_format() == SampleFormat::F32
                    && (c.min_sample_rate()..=c.max_sample_rate()).contains(&rate)
            })
        })
    };
    let rate = if fits(RATE) { RATE } else { usual.sample_rate() };
    let buffer_size = match usual.buffer_size() {
        SupportedBufferSize::Range { min, max } => BufferSize::Fixed(BUFFER.clamp(*min, *max)),
        SupportedBufferSize::Unknown => BufferSize::Default,
    };
    let channels = usize::from(usual.channels());
    let config = StreamConfig { channels: usual.channels(), sample_rate: rate, buffer_size };

    let health = Arc::new(Health::default());
    let (mut mixer, lines) = pair(rate);
    let (counted, erred) = (health.clone(), health.clone());
    let mut frames: Vec<Frame> = vec![[0.0; 2]; 8192];
    let mut expected: Option<cpal::StreamInstant> = None;
    let mut told = false;
    let stream = device
        .build_output_stream::<f32, _, _>(
            config,
            move |out, info| {
                let began = now();
                let count = (out.len() / channels).min(frames.len());
                let stamp = info.timestamp();
                // The card's own clock says when this buffer is due. If that is later
                // than where the last one ended, something in between was never played.
                let time = std::time::Duration::from_nanos(count as u64 * 1_000_000_000 / u64::from(rate));
                if expected.is_some_and(|due| stamp.callback.saturating_duration_since(due) > time / 2) {
                    counted.dropout();
                }
                expected = stamp.callback.checked_add(time);
                counted.buffer.store(count as u32, Relaxed);

                let wait = stamp.playback.saturating_duration_since(stamp.callback).as_nanos() as u64;
                mixer.fill(&mut frames[..count], began + wait);
                out.fill(0.0);
                for (slot, frame) in out.chunks_exact_mut(channels).zip(&frames[..count]) {
                    match slot {
                        [mono] => *mono = (frame[0] + frame[1]) / 2.0,
                        [left, right, ..] => (*left, *right) = (frame[0], frame[1]),
                        [] => {}
                    }
                }
                counted.buffer_done(now() - began, time.as_nanos() as u64);
            },
            move |error| match error.kind() {
                ErrorKind::Xrun => erred.dropout(),
                ErrorKind::RealtimeDenied => {}
                // Some cards say the same thing at every buffer.
                _ if !std::mem::replace(&mut told, true) => eprintln!("sound card: {error}"),
                _ => {}
            },
            None,
        )
        .map_err(|e| format!("{name}: {e}"))?;
    health.from.store(now() + WARM_UP, Relaxed);
    stream.play().map_err(|e| e.to_string())?;
    Ok((Sound { _stream: Some(stream), device: name, rate, health }, lines))
}

/// A clock instead of a sound card, for computers without one. It asks for each
/// buffer when a card would, and nobody hears it.
pub fn pretend() -> (Sound, Lines) {
    let health = Arc::new(Health::default());
    let (mut mixer, lines) = pair(RATE);
    let counted = health.clone();
    counted.buffer.store(BUFFER, Relaxed);
    std::thread::spawn(move || {
        let time = u64::from(BUFFER) * 1_000_000_000 / u64::from(RATE);
        let mut frames = [[0.0; 2]; BUFFER as usize];
        let mut due = now() + time;
        // Until the helper is gone, and with it the other end of the rings.
        while Arc::strong_count(&counted) > 1 {
            std::thread::sleep(std::time::Duration::from_nanos(due.saturating_sub(now())));
            let began = now();
            mixer.fill(&mut frames, due + time);
            counted.buffer_done(now() - began, time);
            due += time;
            if now() > due {
                counted.dropout();
                due = now();
            }
        }
    });
    let sound = Sound { _stream: None, device: "No sound card".into(), rate: RATE, health };
    (sound, lines)
}

/// Asks macOS to run this thread like the sound card's own.
pub fn hurry(rate: u32) {
    #[cfg(target_os = "macos")]
    if let Err(e) = audio_thread_priority::promote_current_thread_to_real_time(BUFFER, rate) {
        eprintln!("the helper runs at normal priority: {e}");
    }
    #[cfg(not(target_os = "macos"))]
    let _ = rate;
}
