---
id: marlinspike-data-contract
title: Shared data and CST contract
type: specification
status: active
author: Alan Woodyard
---

# Shared data and CST contract

Author: Alan Woodyard

This is the data contract shared by marlinspike, charthouse, harbor-pocket, and bosun-pkm. Marlinspike is the rewriter. The other three keep the same ground truth and the same transport.

## Canonical bytes

The vault note is a UTF-8 CommonMark file with YAML frontmatter. Those bytes are the canonical ground truth. A fact that cannot be read back from the Markdown file is not in the vault.

- Encode the file as UTF-8. A leading BOM is trivia. A CST rewrite keeps it.
- Newlines may be LF or CRLF. Untouched lines keep their newline style.
- Frontmatter is a leading `---` fence, then YAML, then a closing `---` fence. Dual-scope keys such as `$pkm`, `$realm`, `$lore`, `$recipe`, and `$nutrition` live in that fence.
- The body is CommonMark. Wikilinks, task markers, and transclusion fences are extensions the Rowan CST parses.
- Plaintext YAML frontmatter stays readable. Age encryption, when used, covers the body only. See `crates/marlinspike-core/src/vault/crypto.rs`.

## Disposable caches

SQLite and DuckDB are caches. Delete them and rebuild them from the Markdown files. Do not commit them, do not copy them between devices, and do not use them to settle a conflict.

Verified in this repository:

- The Rust workspace does not depend on `rusqlite`, `sqlx`, `duckdb`, or `regex`. `Cargo.toml` lists the workspace dependencies. The graph index in `crates/marlinspike-core/src/fs/graph_index.rs` is an in-memory adjacency list.
- `.bosun/state.json` is a derived manifest. `marlinspike vault scan` rebuilds it from the files on disk. A successful CST patch rewrites it after the note bytes are updated. It is not a second copy of the note.
- Python SQLite files checkpoint import progress, staging, or search. `SyncRegistry`, `StagingQueue`, and `LocalSearchEngine` read and write those files. After the note exists as Markdown, the database can be deleted and built again. Do not delete a database that still holds notes you have not exported to Markdown.
- `~/.marlinspike_config.db` stores local settings on that machine. It is not a vault file and must not be copied into the Git remote.
- `.gitignore` ignores `*.db`, `*.sqlite`, `*.sqlite3`, `.env`, `*.pem`, and `*.key`.

Sibling behavior checked against the local checkouts:

- charthouse keeps a SQLite index and documents it as disposable. Its KPP process uses the same line-delimited JSON-RPC 2.0 framing. DuckDB, where a sibling uses it for analytics, is the same class of cache.
- harbor-pocket states in `src-tauri/src/cache.rs` that the Markdown file is the source of truth and that `search-cache.sqlite` is a disposable index rebuilt by `index_note`.
- bosun-pkm does not get a second rewriter. Notes stay Markdown. A database file in that vault is a cache.

## Markdown mutation

In-vault Markdown edits go through Rowan CST rewriters. Do not change an existing note with a regular expression or a parse-and-print round trip.

Entry points:

- `marlinspike_ast::apply_frontmatter_patch` splices YAML values on the green tree. Body bytes stay put.
- `toggle_task_state` replaces the task marker at a byte offset and leaves the surrounding trivia in place.
- Recipe, nutrition, and step rewriters in `marlinspike-syntax` call that patcher or splice CST ranges.
- Transclusion replace and `cst batch` apply offset-addressed edits in one parse.
- `marlinspike-kpp` calls those functions. It does not carry a second editor.

Python modules under `src/marlinspike/importers/` and `src/marlinspike/parsers/` convert foreign formats into new Markdown. Regular expressions there run on source XML, HTML, or an intermediate string while a new note is built. They are not the editor for a note that is already in the vault. Once the file is on disk, later edits use the CST.

## Knowledge Provider Protocol

KPP traffic is line-delimited JSON-RPC 2.0 on stdin and stdout.

- One UTF-8 JSON object per line. The process writes one response line per request.
- The `jsonrpc` field must be `"2.0"`.
- A missing `id` is a notification and produces no response line.
- A JSON array is rejected. Batch requests are not supported.
- `marlinspike-kpp` opens no socket, HTTP listener, or background port.
- Method names are `marlinspike.*`, as listed in the README.

The framing lives in `crates/marlinspike-kpp/src/server.rs` and `crates/marlinspike-kpp/src/protocol.rs`. `crates/marlinspike-kpp/tests/test_kpp_dispatch.rs` drives the stdio loop.

## What this repository does not claim

Marlinspike does not open DuckDB. Charthouse and harbor-pocket own their SQLite index files. This document records the shared rule and the checks that hold in the marlinspike tree.
