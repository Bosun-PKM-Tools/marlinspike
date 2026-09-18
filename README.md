# marlinspike

CST surgery engine for Bosun vault notes. Rowan green/red trees keep whitespace, indentation, and comments. Mutations are lossless: `Parse::to_source()` reconstructs the original buffer when the lexer covered it.

Cargo workspace (`Cargo.toml`): `marlinspike-ast`, `marlinspike-syntax`, `marlinspike-core`, `marlinspike-kpp`, `marlinspike-cli`. License field: `MIT OR Apache-2.0`. Authors: The Bosun PKM Project.

A legacy Python importer package (`src/marlinspike`, `pyproject.toml`, console script `marlinspike`) still exists for ENEX/Joplin/etc. The **current** CST + KPP surface is the Rust crates below.

## What this is

| Crate | Binary | Role |
|-------|--------|------|
| `marlinspike-ast` | — | Rowan CST, trivia-preserving frontmatter patches |
| `marlinspike-syntax` | — | Recipe dialect views (scale, nutrition, steps, units) |
| `marlinspike-core` | — | Vault scan, task toggle, transclusion, batch CST ops, SIMD wikilink/URN scan |
| `marlinspike-cli` | `marlinspike` | Subprocess CLI; JSON on stdout, JSON errors on stderr |
| `marlinspike-kpp` | `marlinspike-kpp` | Stdio JSON-RPC 2.0 adapter; **no sockets** |

Harbormaster spawns `marlinspike-kpp` (env `MARLINSPIKE_KPP_COMMAND`). Specs: [bosun-spec](https://github.com/Bosun-PKM-Tools/bosun-spec). Router: [harbormaster](https://github.com/Bosun-PKM-Tools/harbormaster).

## Prerequisites

- Rust stable (`cargo`)
- Optional legacy Python path: Python 3.10+ (`pip install -e .` from this repo)

## Build

```bash
cargo build --release -p marlinspike-cli -p marlinspike-kpp
```

Binaries:

- `target/release/marlinspike` (`.exe` on Windows)
- `target/release/marlinspike-kpp`

### Pre-built binaries

`.github/workflows/release.yml` builds `marlinspike` and `marlinspike-kpp` for `x86_64-pc-windows-msvc`, `x86_64-unknown-linux-gnu`, `x86_64-apple-darwin`, and `aarch64-apple-darwin` on `v*` tags (and `workflow_dispatch`). There is no `cargo install` publish on crates.io in this tree. Until a tag is cut **after** that workflow landed, build from source as above.

## CLI (`marlinspike`)

JSON on stdout. Failures are JSON objects on stderr (`{"error":{"code":"...","message":"..."}}`).

```bash
marlinspike task toggle --vault <vault> --file <relpath> --offset <byte> --state done
marlinspike transclusion replace --file <path> --offset <byte> --content "<block>"
marlinspike vault scan --vault <vault>
marlinspike cst batch --vault <vault> --file <relpath> --edits '[{"op":"toggle_task","offset":0,"state":"done"}]'
```

`--state` values: `todo`, `done`, `in-progress`, `canceled`, `blocked`. `cst batch` also reads the JSON array from stdin if `--edits` is omitted. Vault scan rewrites `.bosun/state.json`.

## `marlinspike-kpp` (stdio JSON-RPC)

One JSON-RPC 2.0 object per line on stdin; one response per line on stdout. Notifications (no `id`) produce no response. Batches are rejected.

```bash
marlinspike-kpp
```

Methods (`crates/marlinspike-kpp/src/server.rs`):

| Method | Params | Effect |
|--------|--------|--------|
| `marlinspike.ping` | — | `{pong, adapter, version}` (`adapter` = `marlinspike-kpp`, version `0.1.0`) |
| `marlinspike.parse_ast` | `path` | Parse file; JSON syntax tree + errors |
| `marlinspike.parse_cst` | `path` | Alias of `parse_ast` |
| `marlinspike.patch_frontmatter` | `path`, `patch` | Write trivia-preserving frontmatter patch |
| `marlinspike.scale_recipe` | `path`, `factor` | Scale recipe yield in place |
| `marlinspike.scale_nutrition` | `path`, `factor` | Scale nutrition macros in place |
| `marlinspike.convert_units` | `path`, `target_system` | `"metric"` or `"imperial"` |
| `marlinspike.reorder_steps` | `path`, `order` | Reorder step indices |
| `marlinspike.insert_step` | `path`, `index`, `content` | Insert a step |

Example frame:

```json
{"jsonrpc":"2.0","id":1,"method":"marlinspike.ping"}
```

## Tests

```bash
cargo test --workspace
```

Legacy Python tests (`.github/workflows/test.yml`):

```bash
python -m pip install pytest beautifulsoup4 markdownify Pillow pymupdf pytesseract python-dateutil chonkie
python -m pytest -s
```

(`PYTHONPATH=src` as in the workflow.)

## License

Dual-licensed **MIT OR Apache-2.0**. See [LICENSE](LICENSE), [LICENSE-MIT](LICENSE-MIT), and [LICENSE-APACHE](LICENSE-APACHE).

How to contribute: [CONTRIBUTING.md](CONTRIBUTING.md).
