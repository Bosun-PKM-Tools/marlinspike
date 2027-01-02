# Marlinspike

[![Namespace](https://img.shields.io/badge/namespace-Bosun--PKM--Tools-1B4F72)](https://alanwoodyard.com)
[![Stack](https://img.shields.io/badge/stack-Rust_Rowan_CST_%2B_Python-1A5276)](https://alanwoodyard.com)
[![IP](https://img.shields.io/badge/IP-open__core_%7C_MIT_OR_Apache--2.0-196F3D)](https://alanwoodyard.com)

[Alan Woodyard](https://alanwoodyard.com)

## System Role

Marlinspike is the lossless Markdown concrete syntax engine for vault notes. It mutates notes without destroying whitespace, comments, or byte offsets. Checkboxes, transclusions, and frontmatter are patched in place, and the vault state manifest stays consistent with the bytes on disk.

The editor is pure Rust. It uses the Rowan concrete syntax tree. A patch is offset-addressed surgery on the green tree and leaves surrounding trivia in place.

## Audited Architecture & Runtime

The 2026-09-28 codebase audit records a Cargo workspace plus a Python packaging surface.

Workspace crates:

| Crate | Role |
| --- | --- |
| `bosun-core` | 64 KiB streaming SHA-256 with a second-pass byte count, and offline Ed25519 public-key verification |
| `marlinspike-syntax` | Rowan syntax kinds and lossless token stream |
| `marlinspike-ast` | Typed AST projected from the CST (`rowan`) |
| `marlinspike-core` | Vault scan, task toggle, transclusion replace, atomic batch mutation |
| `marlinspike-kpp` | Knowledge Provider Protocol adapter (`marlinspike-kpp` binary) |
| `marlinspike-cli` | `marlinspike` binary; JSON on stdout, JSON errors on stderr |

The Rowan CST parser keeps full whitespace and comment fidelity. Edits are offset-addressed surgery on the green tree. `marlinspike-core` rewrites `.bosun/state.json` atomically after a successful patch.

Python package `marlinspike` 0.3.0 (`marlinspike = marlinspike.cli:main`) carries importers and parsers: Evernote ENEX, Joplin JEX, Roam, Logseq, Apple Notes, Day One, Simplenote, Bear, Keep, ChatGPT, Claude, Cursor, and Airtable. Attachment and office-document readers use `markdownify`, `python-dateutil`, Pillow, `pypdf`, `pypdfium2`, `pdfplumber`, `python-docx`, `openpyxl`, `pytesseract`, and `cryptography`. The React/Vite app under `web/` is a local dashboard. It is not the mutation core, and it is not the public site.

## CLI / API Surface

Rust CLI (`clap`, color disabled). Every mutation command takes explicit paths and byte offsets.

```text
marlinspike task toggle --vault <PATH> --file <PATH> --offset <N> --state <todo|done|in-progress|canceled|blocked>
marlinspike transclusion replace --file <PATH> --offset <N> --content <TEXT>
marlinspike vault scan --vault <PATH>
marlinspike cst batch --vault <PATH> --file <PATH> [--edits <JSON>]
```

`cst batch` applies a JSON array of task-toggle and transclusion-replace operations in one parse pass. If `--edits` is omitted, the array is read from stdin. `vault scan` rewrites `.bosun/state.json`. Task toggle and transclusion replace patch that manifest after the CST edit. `canceled` accepts the alias `cancelled`.

Python console script `marlinspike` subcommands harvested from the importer CLI: `import`, `canonical-export`, `canonical-validate`, `reports-adapters`, `migrate`, `triage`, `push-to-idea-system`, `crawl`, `pdf-merge`, `pdf-split`, `pdf-extract`, `pdf-compress`, `ocr`, `sniff`, `parse`, `search`, `stats`, `clean`.

Rust KPP methods implemented in `crates/marlinspike-kpp/src/server.rs`:

- `marlinspike.ping`
- `marlinspike.parse_ast`
- `marlinspike.parse_cst`
- `marlinspike.toggle_task`
- `marlinspike.patch_frontmatter`
- `marlinspike.scale_recipe`
- `marlinspike.scale_nutrition`
- `marlinspike.convert_units`
- `marlinspike.reorder_steps`
- `marlinspike.insert_step`

## Operational Boundaries

The CLI reads and writes the vault on the local filesystem. The Rust workspace has no network client. JSON-RPC is a stdio binding.

License posture is MIT OR Apache-2.0. `Cargo.toml` and `pyproject.toml` record that expression. The terms are in `LICENSE-MIT` and `LICENSE-APACHE`. `LICENSE` names Alan Woodyard and records the choice. The CST, CLI, and KPP adapter in this repository are the published engine. `bosun-core` uses the same MIT OR Apache-2.0 license. Alan Woodyard is the author.

## Shared contract

Three rules bind marlinspike, charthouse, harbor-pocket, and bosun-pkm. The file-level checks are in [docs/DATA_CONTRACT.md](docs/DATA_CONTRACT.md).

- The note on disk is UTF-8 CommonMark with YAML frontmatter. That file is the canonical ground truth.
- SQLite and DuckDB are disposable caches. This Rust workspace does not link either library. `.bosun/state.json` is a derived manifest rebuilt by `vault scan`.
- In-vault Markdown edits go through Rowan CST rewriters. `marlinspike-kpp` speaks the Knowledge Provider Protocol as one JSON-RPC 2.0 object per line on stdin and stdout.

## Vault sync

Desktop and mobile share the Git history of the Markdown files. Start from a clean working tree, resolve conflicts in the note and its frontmatter, rebuild local caches after sync, and keep secrets out of tracked files. The steps are in [docs/VAULT_SYNC.md](docs/VAULT_SYNC.md).

## Public site

Static files live in `site/`. `netlify.toml` publishes that directory and does not run a build. The page links to the [GitHub repository](https://github.com/Bosun-PKM-Tools/marlinspike) and to [Alan Woodyard](https://alanwoodyard.com). The share image is `site/og-image.png` at 1200 by 630 pixels, referenced by the `og:image` and `twitter:image` tags.

## Existing assets

Image files currently in the tree:

- `assets/tokens/marlinspike__universal-rowan-cst-engine.svg`, also copied to `site/favicon.svg` and `web/public/favicon.svg`
- `site/og-image.png`, a 1200 by 630 Open Graph and Twitter card for Alan Woodyard
- `assets/tokens/rowan__concrete-syntax-tree-mutation-engine.svg`
- `assets/tokens/trice__5-state-task-mutator.svg`
- `assets/tokens/charthouse__graph-visualizer.svg`
- `assets/tokens/charthouse__codex-and-vault-boundary-guard.svg`
- `assets/tokens/harbormaster__api-broker-and-router.svg`
- `web/public/icons.svg`

## Canonical vectors

`fixtures/canonical-vectors.json` is the reference file for streaming SHA-256 and Ed25519 public-key checks. The schema name is `marlinspike.canonical-vectors.v1`. `bosun-core` embeds that file. The SHA-256 helper reads a payload in 64 KiB chunks, reads the payload again, and requires the two byte counts to match. A different count returns `Sha256Error::ByteCountMismatch`. The SHA-256 cases are the empty input, `abc`, the NIST 448-bit input, and 65537 bytes of `0x61`. The Ed25519 helper verifies a public key, given as hex or as an SPKI PEM block, over the payload bytes. The Ed25519 cases are the three public verification records in RFC 8032 section 7.1. The file stores no secret keys. Attribution in that file is Alan Woodyard. `bosun-core` is licensed under MIT OR Apache-2.0. Alan Woodyard is the author.

## Tests

From the repository root:

```text
cargo test --workspace --offline
```

`cargo test --workspace --offline` runs the Cargo workspace tests, including the Rowan CST preservation tests. `crates/marlinspike-core/tests/test_canonical_vectors.rs` checks a note that starts with a UTF-8 BOM, contains a YAML frontmatter comment, and ends with body bytes. The Rowan CST must reproduce that note. The same test calls `bosun-core` to verify `fixtures/canonical-vectors.json`. `crates/bosun-core/tests/canonical_vectors.rs` checks the streaming SHA-256 digests and the Ed25519 signatures. These tests do not use the network.

## Deploy and DNS

Publishing and DNS stay outside this working tree.

1. Link a host to https://github.com/Bosun-PKM-Tools/marlinspike. `netlify.toml` sets the publish directory to `site` and sets no build command.
2. In the host, add the domain you want for this site.
3. At the DNS provider, create the records the host displays. This repository has no CNAME file.
4. After the records resolve, open the site and check the GitHub repository link and https://alanwoodyard.com.
