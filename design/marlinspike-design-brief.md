# Marlinspike — Design Brief
**Product:** Marlinspike (formerly Fid / sws-multitool)
**Version:** 1.0 Design Brief
**Primary surface:** Desktop app (macOS, Windows, Linux) · CLI · Local HTTP API
**Status:** Backend engine exists (sws-multitool) — needs web UI design

---

## Product Purpose

Marlinspike is the universal file parsing engine. It ingests anything — ENEX, Apple Notes databases, Kindle clippings, email archives, Notion exports, OneNote packages, PDFs, HEIC images, CSVs, OPML — and outputs clean, canonical Markdown + YAML frontmatter files that work with Bosun, Harbor, or any other tool.

It is the "garbage in, gold out" tool. After a migration, the user's data is clean and portable forever.

---

## Core Screens to Design

### 1. Drop Zone (Main Landing State)
- Large central drop target: "Drop files, folders, or archives here"
- Secondary input: paste a URL or file path
- "Browse" file picker
- Supported formats listed below the drop zone (or in a collapsible "What can I parse?" panel)
- Recent jobs listed below — last 5 sessions with file count, output location, timestamp

### 2. Job Queue (Active State)
- Ordered list of items queued for parsing
- Each item shows: filename, detected format, estimated output size, status (queued / parsing / done / error)
- Progress bar per item and global progress
- Pause / Resume / Cancel controls
- Bulk actions: pause all, cancel all, retry all errors
- Live log panel at bottom: streaming text of current parse operations (verbose mode toggle)

### 3. Connector Picker
- Grid of format tiles (with format name + brief description + file extensions)
- Groups: Free (Markdown, CSV, JSON, TXT, PDF, Images) / Professional (Apple Notes, Evernote, OneNote, Bear, DEVONthink, Craft, Capacities, Anytype) / Premium (Salesforce, Confluence, SharePoint, Jira, Legacy DB, Medical EMR, Legal DMS)
- Search/filter by format name or extension
- Locked connectors show lock icon + upgrade prompt — do not hide them
- "Installed premium connectors" section if user has purchased packs

### 4. Per-File Detail View
- Click any queued or completed file to open detail
- Shows:
  - Input: filename, format detected, file size, first 10 lines preview
  - Extraction results: field count, word count, attachment/resource count, confidence score
  - Warnings: per-field issues (low OCR confidence, malformed markup, encoding issues, missing fields)
  - Output preview: rendered Markdown on the right
  - Actions: re-parse with different settings, open output in Bosun, reveal in Finder/Explorer

### 5. Batch Job Summary (Post-Completion)
- "X files parsed. Y notes. Z attachments. N errors."
- Error list: file name + error type + suggested fix
- Quick links: "Open output folder", "Import to Bosun vault", "Set up Harbor rule to auto-parse future files"
- Export report as CSV or JSON (audit log of the parse run)

### 6. Settings
- **Default output:** format (Markdown, JSON, plain text), naming convention, output directory
- **OCR:** language, engine (local Tesseract / Apple Vision / cloud API with user key), confidence threshold
- **Attachments:** inline as base64 / save as files / reference by path / strip
- **Privacy:** local-only mode (no cloud API calls even if configured), telemetry opt-out
- **Performance:** parallel threads, memory limit, pause during system sleep
- **Connectors:** manage installed premium connector packs, license key entry, check for updates
- **API:** enable/disable local HTTP server (localhost:4823), auth token, allowed origins

### 7. CLI Reference Panel
- Shows equivalent CLI command for current settings
- Copyable: `marlinspike parse <file> --output <dir> --format markdown`

### 8. Local API Reference
- `POST /parse`, `GET /health`, `POST /extract-text`, `POST /detect-recipe`
- Auth token, test request button

---

## Format Connector Tiers

**Free:** plain text, CSV, JSON, YAML, PDF (text), images (OCR), OPML, HTML, ENEX basic

**Professional pack:** Apple Notes, Evernote (full), OneNote, Bear, DEVONthink, Craft,
Capacities, Anytype, Roam, Logseq, Obsidian, Kindle clippings, email, browser bookmarks, Notion

**Premium pack:** Salesforce, Confluence, SharePoint, Jira, custom SQL, legacy DBs,
Medical EMR, Legal DMS

---

## Key Design Principles

1. Drop zone is the product — no wizard, no setup required
2. Errors are loud and actionable — never show a generic message
3. Output is always previewed before commit
4. Local-first — nothing leaves the machine unless explicitly enabled
5. CLI parity — every GUI action has a CLI equivalent
