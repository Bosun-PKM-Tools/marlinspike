---
id: sws-multitool-roadmap
title: sws-multitool Project Roadmap
type: roadmap
status: active
project: sws-multitool
created_at: 2026-05-19T19:48:00Z
updated_at: 2026-05-19T19:48:00Z
tags:
  - roadmap
  - features
  - documentation
---

# sws-multitool — Project Roadmap

This roadmap tracks the development progress of `sws-multitool`. Features are partitioned into shipped (completed), partial/in-progress, and future (planned) work.

## Shipped Features (Completed)

*   **Evernote ENEX Parser**: Imports `.enex` XML files, extracts note bodies, metadata (GUID, dates, tags, author, source URL), and resources.
*   **ENML to Markdown Converter**: Translates Evernote's restricted ENML dialect to standard CommonMark Markdown:
    *   Preserves bold, italic, and underline formatting.
    *   Faithfully converts checkbox items (`<en-todo>` to `- [x]` / `- [ ]`).
    *   Builds clean markdown tables and code blocks.
    *   Saves encrypted blocks as flagged callouts.
*   **Attachment Pipeline**: Extracts base64 attachments, maps them to asset types (`raster_image`, `svg`, `pdf`, `binary`), deduplicates them by MD5, and writes them to organized vault directories.
*   **SVG Extraction**: Parses inline `<svg>` blocks embedded directly inside note bodies and exports them into separate `.svg` files, replacing them with markdown references.
*   **Airtable POC**: A local, offline adapter mapping Airtable-shaped JSON exports to `CanonicalNote` objects and back.
*   **Cross-Adapter Validation & Verification**: CLI commands (`canonical-validate`) to verify integrity and compile reports.
*   **React Glassmorphic Dashboard**: A modern frontend UI built with Vite and React to monitor sync statuses and visualize note hierarchies and opportunity scatter plots.
*   **Decoupled Sync Daemon (Plane Integration)**: A background service that runs independently of web interfaces to orchestrate sync pipelines. Equipped with live-ready Plane API endpoints, environment gating, and remote duplicate check safeguards.
*   **CLI Error-Hardening**: Captures common operator errors (file not found, XML parse failure, JSON decode failure) and exits cleanly with exit code 1 and a user-friendly error output, avoiding Python tracebacks.
*   **Obsidian Note-Title Collision Safeguards**: Writes unique note IDs to the frontmatter (`id:` property) and dynamically checks for note-title duplicates during export, appending the note ID to the output filename to ensure data isolation while remaining idempotent.
*   **Internal WikiLink & Path Resolution Hardening**: Resolves Evernote-origin internal note URLs (`evernote:///view/...` or `evernote.com/shard/...`) against batch ID maps during export, generating clean, collision-aware Obsidian Wikilinks (`[[filename|Text]]` or `[[filename]]`). Includes target-assisted resolution and safe non-destructive fallbacks with warning logs for unresolved targets.

## In-Progress & Partial Features

*   **Bidirectional Sync Design**: Feasibility analysis and design specs for round-tripping notes between Evernote and Obsidian.

## Planned Features (Future)

*   **Live Airtable REST API Adapter**: Integrate personal access tokens (PAT) and call live Airtable endpoints for synchronization, complete with remote attachment retrieval.
*   **Git-backed Markdown Adapter**: Track vault modifications using Git commits, preserving commit history and author metadata as a first-class source system.
