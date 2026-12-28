//! The engine's own door: a socket on this computer only, for the page.
//!
//! Any website can try to reach a local socket. So the page must come from this
//! computer (Host and Origin, as server.py checks) and know a secret that is made
//! at start and given to the server alone.

use std::fs::File;
use std::io::{self, Read};
use std::net::{TcpListener, TcpStream};
use std::path::Path;
use std::sync::mpsc::{Receiver, RecvTimeoutError, Sender, channel};
use std::thread;
use std::time::{Duration, Instant};

use tungstenite::handshake::server::{ErrorResponse, Request, Response};
use tungstenite::http::StatusCode;
use tungstenite::protocol::Role;
use tungstenite::{Message, WebSocket};

use crate::messages::Command;
use crate::planner::{Ask, Out, Planner};
use crate::sound::{self, now};
use crate::track;

/// The engine ends when no page has been there for this long.
const ALONE: Duration = Duration::from_secs(10);
/// How often the helper looks after the decks.
const TICK: Duration = Duration::from_millis(2);

/// Prints one line, `{"port": …, "secret": …}`, and serves until left alone.
pub fn serve() -> Result<(), String> {
    let (sound, lines) = sound::open()?;
    let listener = TcpListener::bind(("127.0.0.1", 0)).map_err(|e| e.to_string())?;
    let port = listener.local_addr().map_err(|e| e.to_string())?.port();
    let secret = secret().map_err(|e| e.to_string())?;
    println!("{}", serde_json::json!({ "port": port, "secret": secret }));

    let (asks, inbox) = channel();
    let mut planner = Planner::new(sound.rate, lines, sound.health.clone(), sound.device.clone());
    let to_helper = asks.clone();
    thread::spawn(move || {
        for stream in listener.incoming().flatten() {
            let (asks, secret) = (to_helper.clone(), secret.clone());
            thread::spawn(move || page(stream, &secret, port, &asks));
        }
    });
    sound::hurry(sound.rate);
    look_after(&mut planner, &inbox, &asks, sound.rate);
    Ok(())
}

fn look_after(planner: &mut Planner, inbox: &Receiver<Ask>, asks: &Sender<Ask>, rate: u32) {
    let (waves, new_waves) = channel::<(usize, Vec<u8>)>();
    let mut seen = Instant::now();
    loop {
        match inbox.recv_timeout(TICK) {
            Ok(ask) => {
                if let Ask::Command(Command::Load { deck, path, bpm }, _) = &ask {
                    let (deck, path, bpm) = (*deck, path.clone(), *bpm);
                    let (asks, waves) = (asks.clone(), waves.clone());
                    thread::spawn(move || {
                        let result = track::load(Path::new(&path), rate, bpm).map(|(track, wave)| {
                            let _ = waves.send((deck, wave));
                            track
                        });
                        let _ = asks.send(Ask::Loaded { deck, path, result });
                    });
                }
                planner.ask(ask);
            }
            Err(RecvTimeoutError::Timeout) => {}
            Err(RecvTimeoutError::Disconnected) => return,
        }
        for (deck, wave) in new_waves.try_iter() {
            planner.wave(deck, wave);
        }
        planner.tick();
        if !planner.alone() {
            seen = Instant::now();
        } else if seen.elapsed() > ALONE {
            return;
        }
    }
}

fn page(stream: TcpStream, secret: &str, port: u16, asks: &Sender<Ask>) {
    let _ = stream.set_nodelay(true);
    let Ok(write) = stream.try_clone() else { return };
    let Ok(mut read) = tungstenite::accept_hdr(stream, |request: &Request, response: Response| {
        if welcome(request, secret, port) {
            return Ok(response);
        }
        let mut no = ErrorResponse::new(None);
        *no.status_mut() = StatusCode::FORBIDDEN;
        Err(no)
    }) else {
        return;
    };
    // One thread writes and this one reads, so that neither waits for the other.
    let mut write = WebSocket::from_raw_socket(write, Role::Server, None);
    let (out, outbox) = channel::<Out>();
    let _ = asks.send(Ask::Page(out));
    thread::spawn(move || {
        for message in outbox {
            let message = match message {
                Out::State(text) => Message::text(text),
                Out::Wave(bytes) => Message::binary(bytes.to_vec()),
            };
            if write.send(message).is_err() {
                return;
            }
        }
    });
    while let Ok(message) = read.read() {
        let asked = now();
        if let Message::Text(text) = message {
            match serde_json::from_str(&text) {
                Ok(command) => drop(asks.send(Ask::Command(command, asked))),
                Err(e) => eprintln!("not a command: {e}"),
            }
        }
    }
}

fn welcome(request: &Request, secret: &str, port: u16) -> bool {
    let header = |name: &str| request.headers().get(name).and_then(|v| v.to_str().ok()).unwrap_or("");
    let local = |host: &str| host == "localhost" || host == "127.0.0.1";
    let from = header("origin").strip_prefix("http://").map(|h| h.rsplit_once(':').map_or(h, |(name, _)| name));
    header("host") == format!("127.0.0.1:{port}")
        && from.is_some_and(local)
        && request.uri().path().strip_prefix('/').is_some_and(|given| same(given, secret))
}

/// Takes as long for a wrong guess whatever part of it is right.
fn same(a: &str, b: &str) -> bool {
    a.len() == b.len() && a.bytes().zip(b.bytes()).fold(0, |d, (x, y)| d | (x ^ y)) == 0
}

fn secret() -> io::Result<String> {
    let mut bytes = [0u8; 16];
    File::open("/dev/urandom")?.read_exact(&mut bytes)?;
    Ok(bytes.iter().map(|b| format!("{b:02x}")).collect())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn asks(host: &str, origin: Option<&str>, path: &str) -> bool {
        let mut request = Request::builder().uri(path).header("host", host);
        if let Some(origin) = origin {
            request = request.header("origin", origin);
        }
        welcome(&request.body(()).unwrap(), "5ec7e7", 4000)
    }

    #[test]
    fn only_our_page_gets_in() {
        let (host, page) = ("127.0.0.1:4000", Some("http://localhost:1612"));
        assert!(asks(host, page, "/5ec7e7"));
        assert!(asks(host, Some("http://127.0.0.1:1612"), "/5ec7e7"));
        assert!(!asks(host, page, "/5ec7e8"));
        assert!(!asks(host, page, "/"));
        assert!(!asks(host, None, "/5ec7e7"));
        assert!(!asks(host, Some("https://evil.example"), "/5ec7e7"));
        assert!(!asks(host, Some("http://localhost.evil.example"), "/5ec7e7"));
        assert!(!asks("evil.example:4000", page, "/5ec7e7"));
    }
}
