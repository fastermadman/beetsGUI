use std::path::Path;
use std::process::ExitCode;

const USAGE: &str = "decks serve
decks run TRACK TRACK [--minutes 30] [--aloud]";

fn main() -> ExitCode {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let args: Vec<&str> = args.iter().map(String::as_str).collect();
    let result = match args[..] {
        ["serve"] => decks::door::serve().map(|()| true),
        ["run", a, b, ref rest @ ..] => {
            let minutes = rest.iter().position(|r| *r == "--minutes").and_then(|i| rest.get(i + 1)?.parse().ok());
            decks::run::run([Path::new(a), Path::new(b)], minutes.unwrap_or(30.0), rest.contains(&"--aloud"))
        }
        _ => Err(USAGE.into()),
    };
    match result {
        Ok(true) => ExitCode::SUCCESS,
        Ok(false) => ExitCode::FAILURE,
        Err(why) => {
            eprintln!("{why}");
            ExitCode::from(2)
        }
    }
}
