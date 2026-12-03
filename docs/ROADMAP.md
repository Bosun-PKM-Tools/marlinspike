---
id: sws-multitool-roadmap
title: sws-multitool Project Roadmap
type: roadmap
status: active
project: sws-multitool
created_at: 2026-05-19T19:48:00Z
updated_at: 2026-05-20T00:53:00Z
tags:
  - roadmap
  - features
  - documentation
author: Alan Woodyard
---

# sws-multitool: Project Roadmap

This roadmap tracks the development progress of `sws-multitool`. Features are partitioned into shipped (completed), partial/in-progress, and future (planned) work.

## Shipped Features (Completed)

*   **Evernote ENEX Parser**: Imports `.enex` XML files, extracts note bodies, metadata (GUID, dates, tags, author, source URL), and resources.
*   **ENML to Markdown Converter**: Translates Evernote's restricted ENML dialect to standard CommonMark Markdown:
    *   Preserves bold, italic, and underline formatting.
    *   Faithfully converts checkbox items (`<en-todo>` to `- [x]` / `- [ ]`).
    *   Builds clean markdown tables and code blocks.
    *   Saves encrypted blocks as flagged callouts.
*   **Attachment Pipeline**: Extracts base64 attachments, maps them to asset types (`raster_image`, `svg`, `pdf`, `binary`), deduplicates them by MD5, respects GIF downscaling exemptions, and writes them to organized vault directories.
*   **SVG Extraction**: Parses inline `<svg>` blocks embedded directly inside note bodies and exports them into separate `.svg` files, replacing them with markdown references.
*   **Airtable POC**: A local, offline adapter mapping Airtable-shaped JSON exports to `CanonicalNote` objects and back.
*   **Cross-Adapter Validation & Verification**: CLI commands (`canonical-validate`) to verify integrity and compile reports.
*   **React Glassmorphic Dashboard**: A modern frontend UI built with Vite and React to monitor sync statuses and visualize note hierarchies and opportunity scatter plots.
*   **CLI Error-Hardening**: Captures common operator errors (file not found, XML parse failure, JSON decode failure) and exits cleanly with exit code 1 and a user-friendly error output, avoiding Python tracebacks.
*   **Obsidian Note-Title Collision Safeguards**: Writes unique note IDs to the frontmatter (`id:` property) and dynamically checks for note-title duplicates during export, appending the note ID to the output filename to ensure data isolation while remaining idempotent.
*   **Internal WikiLink & Path Resolution Hardening**: Resolves Evernote-origin internal note URLs (`evernote:///view/...` or `evernote.com/shard/...`) against batch ID maps during export, generating clean, collision-aware Obsidian Wikilinks (`[[filename|Text]]` or `[[filename]]`). Includes target-assisted resolution and safe non-destructive fallbacks with warning logs for unresolved targets.
*   **idea-system Intake Exporter**: Pushes `CanonicalNote` objects to the `idea-system` intake API (`POST /intake`) over HTTP. Dry-run by default; requires `--live` flag and `IDEA_SYSTEM_API` + `IDEA_SYSTEM_TOKEN` env vars to write live. Registered in the adapter registry as `idea_system`. See [IDEA_SYSTEM_INTEGRATION.md](IDEA_SYSTEM_INTEGRATION.md).
*   **Pip-Installable Package** (`pyproject.toml`): `sws-multitool` can now be installed as an editable package (`pip install -e .`) so downstream repos, principally `idea-system` on Sparky, can import `sws.*` modules without copy-pasting code.

## Partial / Live-Ready but Gated

*   **Decoupled Sync Daemon (Plane Integration)**: A background queue worker that runs independently of web interfaces to orchestrate sync pipelines. Defaults to a safe dry-run logging mode; requires the `--live` flag and validated environment credentials (`PLANE_API_TOKEN` & `PLANE_WORKSPACE_SLUG`) to write live. Equipped with workspace project list mapping and remote check-for-duplicate queries to prevent duplicate issue creation.
*   **Bidirectional Sync Design**: Feasibility analysis and design specs (`docs/EVR_OBS_BIDIRECTIONAL.md`) for round-tripping notes between Evernote and Obsidian.

## Planned / Next-Lane Work

> [!IMPORTANT]
> **Implementation Guardrails**: All future adapters and sync handlers must route data through the central `CanonicalNote` model (importer → canonical → transform → exporter) rather than mapping raw sources directly. Any live write integrations must implement dry-run logging mode by default, require explicit CLI/environment activation, and avoid adding heavy external dependencies.

*   **Live Airtable REST API Adapter (Recommended Next Lane)**: Transition from the local JSON POC to live REST endpoints using personal access tokens (PAT) for note ingestion and remote attachment retrieval.
*   **Git-backed Markdown Adapter**: Track vault modifications using Git commits, preserving commit history and author metadata as a first-class source system.
