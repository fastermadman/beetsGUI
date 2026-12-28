//! The smallest window that owns Segue's engine (packaging spike, #183).
//!
//! It starts the engine from its own bundle, waits for one JSON line with the
//! port, and opens a window there. It never kills the engine: it holds the
//! write end of the engine's stdin, and the kernel closes that end however
//! this process ends.
use std::io::{BufRead, BufReader};
use std::process::{Command, Stdio};
use tauri::{Manager, WebviewUrl, WebviewWindowBuilder};

fn main() {
    tauri::Builder::default()
        .setup(|app| {
            let engine = app.path().resource_dir()?.join("engine").join("segue-engine");
            let mut child = Command::new(engine)
                .args(["serve", "--watch-parent"])
                .stdin(Stdio::piped())
                .stdout(Stdio::piped())
                .spawn()?;
            let mut lines = BufReader::new(child.stdout.take().unwrap());
            app.manage(child); // keeps stdin open for the life of the app
            let handle = app.handle().clone();
            std::thread::spawn(move || {
                let mut line = String::new();
                lines.read_line(&mut line).unwrap();
                let hello: serde_json::Value = serde_json::from_str(&line).unwrap();
                let url = format!("http://localhost:{}/", hello["port"]);
                WebviewWindowBuilder::new(&handle, "main", WebviewUrl::External(url.parse().unwrap()))
                    .title("Segue")
                    .inner_size(1280.0, 860.0)
                    .build()
                    .unwrap();
                // Keep reading so the engine never blocks on a full pipe.
                while lines.read_line(&mut line).unwrap_or(0) > 0 {
                    line.clear();
                }
            });
            Ok(())
        })
        .run(tauri::generate_context!())
        .unwrap();
}
