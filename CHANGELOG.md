# Changelog

All notable changes to the **Marlinspike** project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [0.3.0] - 2026-07-28

### Added
- **ChatGPT Conversation Parser**: Import single-conversation JSON or full `.zip` export files from ChatGPT (`conversations.json` structure).
- **Claude Conversation Parser**: Import Claude chat history JSON (`conversations` and `chats` array structures).
- **Cursor Conversation Parser**: Import Cursor chat tabs exports (`tabs` JSON or single tab chat exports).
- **Ingest Adapters**: Added ENEX (Evernote) and Yummly recipe ingestion adapters.
- **Marlinspike CLI Commands**:
  - `sniff`: Detects likely PKM source formats of a file or directory with confidence metrics.
  - `parse`: Automates parsing detected PKM sources into canonical note JSON/Markdown.
- **CI/CD Pipeline**: Configured a cross-platform GitHub Actions testing matrix supporting Windows, macOS, and Linux.
- **Documentation**:
  - Wrote a foundational **Fitting Out Guide** and comprehensive **maintenance checklists**.
  - Documented systemd service administration and auto-restart scripting in the `README.md`.

### Changed
- **Rebranding / Core Migration**: Migrated the core parsing engine from `sws-multitool/fid` to `marlinspike` package structure, including updating import namespaces and the command-line entrypoint.
- **Enhanced Staging and OCR**: Integrated visual crop-OCR drag selection support directly in staging note attachments.

## [0.2.1] - 2026-07-08

### Added
- **DOM Density Web Clipper**: Implemented intelligent extraction for simplified page/article mode.
- **Visual Crop OCR**: Integrated crop-OCR capabilities for note attachments.
- **Resumable Sync State**: Added atomic checkpointing for syncing operations.

## [0.2.0] - 2026-07-08

### Added
- **Fid Library Rename**: Restructured codebase from legacy `puntr` components into the `fid` namespace.
- **Syncthing API Integration**: Programmatic REST API client to automate device pairing and folder sharing.
- **Secure Config Key Store**: Encrypted SQLite config registry using AES-256 Fernet keys for third-party tokens (Airtable, Notion, Plane).
- **Staging Review Queue**: Staging SQLite queue for inspecting and editing parsed notes before committing them.
- **Last-Write-Wins (LWW) CRDT**: Timestamp-based conflict resolution, automatically merging tags and archiving conflicts.
