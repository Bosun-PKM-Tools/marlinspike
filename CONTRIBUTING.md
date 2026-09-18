# Contributing

Marlinspike is the Rowan CST surgery engine. Trivia preservation is an invariant: whitespace, comments, and indentation must round-trip unless a test explicitly mutates them.

## Prerequisites

- Rust stable (`rustc`, `cargo`)
- Optional: Python 3.10+ for the legacy importer package under `src/marlinspike`

## Tests

```bash
cargo test --workspace
```

If you touch the Python importers:

```bash
python -m pytest -s
```

(`PYTHONPATH=src` on Windows PowerShell: `$env:PYTHONPATH="src"`.)

KPP stays stdio-only. Do not add sockets, HTTP listeners, or background ports to `marlinspike-kpp`.

## Branch and pull requests

- Use conventional commits (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
- New JSON-RPC methods belong in `crates/marlinspike-kpp/src/server.rs` with a dispatch test in `crates/marlinspike-kpp/tests/`.
- Keep CLI flags in `crates/marlinspike-cli` aligned with this README.
- Do not invent a CLA; none exists.

## Reporting issues

Use [GitHub Issues](https://github.com/Bosun-PKM-Tools/marlinspike/issues). Include OS, `rustc -V`, and the exact `marlinspike` / `marlinspike-kpp` invocation.

## License

Contributions are accepted under **MIT OR Apache-2.0**. See [LICENSE](LICENSE). Workspace crates already declare `license = "MIT OR Apache-2.0"`.
