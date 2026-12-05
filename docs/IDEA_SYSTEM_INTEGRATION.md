---
id: sws-multitool-idea-system-integration
title: idea-system Integration Guide
type: guide
status: active
project: sws-multitool
created_at: 2026-05-25T00:00:00Z
updated_at: 2026-05-25T00:00:00Z
tags:
  - integration
  - idea-system
  - intake-api
author: Alan Woodyard
---

# idea-system Integration Guide

This document explains how `sws-multitool` and `idea-system` share code without
redundant module development, and how to push parsed notes from this PKM pipeline
directly into the idea-system intake API.

## Architecture decision

`sws-multitool` is the canonical home for the PKM migration pipeline
(parsing, canonical modeling, attachment handling, Obsidian/Airtable export).
`idea-system` is the canonical home for the creative intelligence vault
(SQLite storage, Claude enrichment, multi-channel intake, dashboard).

The integration point is **the intake API, not shared Python modules**. Rather
than duplicating parsers inside `idea-system`, `sws-multitool` is installed as
an editable pip package on the machine running `idea-system` (Sparky). The
`idea_system` exporter converts `CanonicalNote` objects into HTTP POST payloads
and sends them to `POST /intake`, appearing to `idea-system` as a standard intake
channel alongside Gmail, Telegram, and the drop folder.

This means:
- `idea-system` stays completely standalone: it never imports `sws`.
- `sws-multitool` owns all parsing and transformation logic.
- Sharing new functionality = updating `sws-multitool`; no changes to
  `idea-system` are required.

## One-time setup on Sparky

```bash
# Inside the idea-system venv
cd ~/repos/idea-system
source .venv/bin/activate

# Install sws-multitool as an editable package
pip install -e ~/repos/sws-multitool
```

This makes the `sws` package importable from idea-system's Python environment
and adds the `sws-multitool` CLI command. When you update sws-multitool (git
pull + no reinstall needed), the changes are reflected immediately because of the
editable install.

Verify the install:

```bash
sws-multitool --help
python -c "from sws.canonical.models import CanonicalNote; print('OK')"
```

## Environment variables

Add these to `~/repos/idea-system/ops/.env` (never commit real values):

```env
# idea-system intake API: used by sws-multitool push-to-idea-system
IDEA_SYSTEM_API=http://192.168.0.176:8765
IDEA_SYSTEM_TOKEN=<your INTAKE_TOKEN from ops/.env>
```

`IDEA_SYSTEM_TOKEN` is the same `INTAKE_TOKEN` value already in `ops/.env`.
Copy it rather than creating a second credential.

## Usage

### CLI: push an Evernote export

```bash
# Dry run (default: safe, logs payloads, no network requests)
sws-multitool push-to-idea-system my_notes.enex

# Live push
sws-multitool push-to-idea-system my_notes.enex --live

# Live push with inline credentials (overrides env vars)
sws-multitool push-to-idea-system my_notes.enex \
  --live \
  --api http://192.168.0.176:8765 \
  --token <INTAKE_TOKEN>
```

### CLI: push from a triaged canonical JSON database

Run after `migrate` + `triage` to push notes that have been scored and labeled:

```bash
sws-multitool push-to-idea-system triaged.json --live
```

### Python API

```python
from pathlib import Path
from sws.importers.evernote import parse_evernote_enex
from sws.exporters.idea_system import push_notes_to_idea_system

notes, _ = parse_evernote_enex(Path("my_notes.enex"))

results = push_notes_to_idea_system(
    notes,
    live=True,
    # api_base and token fall back to env vars if omitted
)

for r in results:
    print(r.note_id, r.success, r.error)
```

### Via the adapter registry

```python
from sws.adapters import registry

results = registry.get_exporter("idea_system")(notes, {
    "live": True,
    "api_base": "http://192.168.0.176:8765",
    "token": "<INTAKE_TOKEN>",
})
```

## Payload format

Each note is POSTed as JSON to `POST /intake`:

```json
{
  "content": "<title>\n\n<body text>",
  "title": "Note title",
  "source": "sws-multitool/evernote",
  "content_type": "text",
  "tags": ["tag-one", "tag-two"],
  "lane": "software",
  "metadata": {
    "personal_excitement": 8,
    "potential_profit": 6,
    "readiness": 4,
    "risk_level": 2,
    "workflow_state": "Triage"
  }
}
```

The `metadata` block is omitted when none of the scored fields were set during
triage, so un-triaged notes land in the idea-system enrichment pipeline with a
clean slate.

## Recommended workflow for migrating Evernote notes into idea-system

```
1. sws-multitool migrate  my_notes.enex -o canonical.json   # assign IDs
2. sws-multitool triage   canonical.json -o triaged.json    # score + lane
3. sws-multitool push-to-idea-system triaged.json --live    # push
```

Steps 1 and 2 are optional: you can push directly from a raw `.enex` file.
Going through `triage` first means the enrichment pipeline on idea-system
receives pre-scored notes and can prioritize or skip re-scoring fields already
set.

## What lives where

| Concern | Repo |
|---|---|
| ENEX parsing, ENML→Markdown | `sws-multitool` |
| Attachment extraction + dedup | `sws-multitool` |
| Obsidian WikiLink resolution | `sws-multitool` |
| `CanonicalNote` schema | `sws-multitool` |
| Airtable JSON export | `sws-multitool` |
| Plane sync daemon | `sws-multitool` |
| idea-system intake exporter | `sws-multitool` |
| SQLite storage + Claude enrichment | `idea-system` |
| Intake API server | `idea-system` |
| Web dashboard | `idea-system` |
| Gmail / Telegram / drop folder daemons | `idea-system` |

## If the idea-system intake API schema changes

The payload is built in `src/sws/exporters/idea_system.py` in `_build_payload()`.
That is the only function to update if idea-system's `/intake` endpoint changes
its expected fields.
