# Marlinspike

[![Namespace](https://img.shields.io/badge/namespace-Bosun--PKM--Tools-1B4F72)](https://alanwoodyard.com)
[![Stack](https://img.shields.io/badge/stack-Rust_Rowan_CST_%2B_Python-1A5276)](https://alanwoodyard.com)
[![IP](https://img.shields.io/badge/IP-open__core_%7C_MIT_OR_Apache--2.0-196F3D)](https://alanwoodyard.com)

[Alan Woodyard](https://alanwoodyard.com)

## System Role

Marlinspike is the lossless Markdown concrete-syntax engine for the Bosun substrate. It solves the operational problem of mutating vault notes without destroying whitespace, comments, or byte offsets: checkboxes, transclusions, and frontmatter are patched in place, and the vault state manifest stays consistent with the bytes on disk.

Registered tagline: lossless Markdown CST parser and byte-range editor. Harvest maturity: working core (19,178 implementation LOC, 10,123 test LOC).

## Audited Architecture & Runtime

The 2026-09-28 codebase audit records a Cargo workspace plus a Python packaging surface.

Workspace crates:

| Crate | Role |
| --- | --- |
| `marlinspike-syntax` | Rowan syntax kinds and lossless token stream |
| `marlinspike-ast` | Typed AST projected from the CST (`rowan`) |
| `marlinspike-core` | Vault scan, task toggle, transclusion replace, atomic batch mutation |
| `marlinspike-kpp` | Knowledge Processing Protocol adapter (`marlinspike-kpp` binary) |
| `marlinspike-cli` | `marlinspike` binary; JSON on stdout, JSON errors on stderr |

The Rowan CST parser keeps full whitespace and comment fidelity. Edits are offset-addressed surgery on the green tree, not a lossy remark/stringify round trip. `marlinspike-core` rewrites `.bosun/state.json` atomically after a successful patch.

Python package `marlinspike` 0.3.0 (`marlinspike = marlinspike.cli:main`) carries importers and parsers: Evernote ENEX, Joplin JEX, Roam, Logseq, Apple Notes, Day One, Simplenote, Bear, Keep, ChatGPT, Claude, Cursor, Airtable, plus attachment and office-document readers (`markdownify`, `python-dateutil`, Pillow, PyMuPDF, `python-docx`, `openpyxl`, `pytesseract`, `cryptography`). A React/Vite surface lives under `web/` and is not the mutation core.

Marlinspike enforces Harbor Spec document and realm contracts in process (`enforces_spec` → `harbor-spec`).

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

Python JSON-RPC methods bound as `marlinspike.*` (stdio/KPP, as harvested):

- `marlinspike.ping`
- `marlinspike.parse_ast`
- `marlinspike.parse_cst`
- `marlinspike.toggle_task`
- `marlinspike.patch_frontmatter`
- `marlinspike.extract_tokens` (present on the Harbormaster router surface that speaks this crate)
- `marlinspike.scale_recipe`
- `marlinspike.scale_nutrition`
- `marlinspike.convert_units`
- `marlinspike.reorder_steps`
- `marlinspike.insert_step`
- `marlinspike.attachments`
- Importer methods under `marlinspike.importers.*` and `marlinspike.parsers.*` (Evernote, Joplin, Roam, Logseq, Apple Notes, Day One, Simplenote, Bear, Keep, Claude, ChatGPT, Cursor, Airtable)

## Operational Boundaries

Local-first POSIX authority: the CLI reads and writes the vault on the operator's filesystem. There is no network client in the Rust workspace. JSON-RPC is a stdio binding for Harbormaster, not a public HTTP API.

Open-core boundary: visibility `public`, IP status `open_core`, license posture MIT OR Apache-2.0. The CST, CLI, and KPP adapter are the published engine. Downstream private products (Bosun Studio, Galley) link `marlinspike-core` in process rather than reimplementing the parser.
