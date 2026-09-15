//! Stdio JSON-RPC 2.0 loop for Harbormaster. One frame per line; no sockets.

use std::io::{self, BufReader};

use marlinspike_kpp::run_stdio_loop;

fn main() {
    let stdin = io::stdin();
    let stdout = io::stdout();
    if let Err(err) = run_stdio_loop(BufReader::new(stdin.lock()), stdout.lock()) {
        eprintln!("{err}");
        std::process::exit(1);
    }
}
