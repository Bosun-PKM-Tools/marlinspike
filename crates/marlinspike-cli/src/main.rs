//! `marlinspike` subprocess binary. JSON errors on stderr; no panics.

fn main() {
    std::process::exit(marlinspike_cli::main_entry());
}
