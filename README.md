# DEPRECATED

> [!WARNING]
> ### ⚠️ REPOSITORY CONSOLIDATED & DEPRECATED
> This repository has been consolidated into the unified [**`bosun-pkm`**](https://github.com/Bosun-PKM-Tools/harbormaster) monorepo under `apps/marlinspike`.
> All active development, issues, and PRs now occur in **`bosun-pkm`**. This standalone repository is archived and read-only.

# Marlinspike

> **Marlinspike Format** • Lifecycle: `Active & Improving` • Security: `Internal` • [Governance](.orchestration/agent-instructions.md)

**An offline-first parsing engine and CLI for liberating notes out of legacy PKM (Personal Knowledge Management) tools.**

Marlinspike reads raw exports from apps like Evernote, Joplin, and Apple Notes, translates them into a single canonical note schema, and writes them back out to clean Markdown (Obsidian vaults), JSON, or external APIs (Airtable, idea-system). It ships as an installable Python package with a real `marlinspike` CLI — point it at a file, and it tells you what it is and turns it into structured data.

## Release intro draft (public-facing)

Marlinspike now parses Claude, ChatGPT, and Cursor conversations into canonical Markdown + YAML, preserving source-native speaker roles while adding normalized role metadata for consistent downstream search. It stays local-first by design: parse and enrich transcripts directly on your machine without shipping chat history to hosted processing pipelines.

This lane also advances FreENEXt-aligned transcript intelligence through metadata hardening (timestamps, repo/product/file detection hints, and source-scoped output paths). Core parser functionality remains free.

---

## Supported inputs

| Source | Format on disk | Notes |
| :--- | :--- | :--- |
| Evernote | `.enex` | Full ENML → Markdown conversion, inline SVG extraction, attachments |
| Joplin | `.jex` | Export archive |
| Apple Notes | `NoteStore.sqlite` | Reads the CoreData `ZICCLOUDSYNCINGOBJECT` schema directly |
| Day One | `.zip` (with `Journal.json`) or plain `.json` | |
| Roam Research | `.json` or `.zip` | Page/block export with block-reference resolution |
| Logseq | vault directory or `.zip` of `.md` files | |
| SimpleNote | `.zip` (`notes.json`/`source.json` or `.txt` export) | |
| Claude | `.json` (nested list or flat messages) | Custom conversation exporter |
| ChatGPT | `.zip` (containing `conversations.json`) or `.json` | Full export with node mapping resolution |
| Cursor | `.json` (SQLite workspaceStorage extract) | Bubble chat tab export |
| Airtable (POC adapter) | `.json` | Mock/offline Airtable row export |
| Marlinspike canonical DB | `.json` | Output of a previous `migrate`/`canonical-export` run |

Anything else (images, PDFs, `.docx`, `.html`, generic `.zip`) is still identified by magic bytes, but routed to Marlinspike's attachment tooling (`ocr`, `pdf-*`) instead of the note pipeline.

---

## Install

Requires Python 3.10+.

```bash
git clone https://github.com/Bosun-PKM-Tools/marlinspike.git
cd marlinspike
pip install -e .
```

This registers the `marlinspike` command in your active virtual environment. OCR features additionally need the Tesseract binary:

```bash
# Linux (Ubuntu/Debian)
sudo apt-get update && sudo apt-get install -y tesseract-ocr tesseract-ocr-eng

# macOS
brew install tesseract

# Windows
# Install from https://github.com/UB-Mannheim/tesseract/wiki
# Default path C:\Program Files\Tesseract-OCR\tesseract.exe is auto-detected.
```

---

## CLI usage

### Identify a file before touching it

`sniff` inspects a path and reports the detected format, a confidence level, and the parser Marlinspike would use — without parsing anything:

```bash
marlinspike sniff ~/Downloads/evernote-export.enex
```
```
🔎 Sniffing /home/alan/Downloads/evernote-export.enex...
   Detected type:  evernote
   Confidence:     high
   Likely parser:  marlinspike.importers.evernote.parse_evernote_enex
   Reason:         File extension '.enex' is the Evernote export format.
```

Add `--json` for scriptable output:

```bash
marlinspike sniff ~/Downloads/roam-export.zip --json
```

### Parse a file into canonical notes

`parse` detects the format and runs the matching importer, printing a human summary by default or the full canonical note list with `--json`:

```bash
marlinspike parse ~/Downloads/evernote-export.enex
```
```
📄 Parsed /home/alan/Downloads/evernote-export.enex as 'evernote' (high confidence)
✅ 42 note(s) extracted:

  [8f3a1c2e-...] Weekly Planning Notes  (source: evernote, lane: marlinspike)
  [b91d7e40-...] Recipe: Sourdough      (source: evernote, lane: unassigned)
  ...
```

Note IDs shown here are the raw source GUIDs; run `marlinspike migrate` afterward to assign sequential canonical IDs (`ID0000001`, ...).

```bash
marlinspike parse ~/Downloads/evernote-export.enex --json > notes.json
```

### Full pipeline: import straight to an Obsidian vault

```bash
marlinspike import /path/to/backup.enex -o /path/to/obsidian/vault --compress
```

### Migrate + validate against the canonical schema

```bash
marlinspike migrate /path/to/backup.enex -o migrated.json
marlinspike canonical-validate migrated.json
```

Run `marlinspike --help` for the complete command list, including `pdf-merge`/`pdf-split`/`pdf-extract`/`pdf-compress`, `ocr`, `triage`, `push-to-idea-system`, `search`, and `stats`.

---

## Library usage

Marlinspike's detection and importer layers are plain Python and safe to call directly:

```python
from pathlib import Path
from marlinspike.detect import detect_source
from marlinspike.adapters import registry

result = detect_source("export.enex")
print(result.kind, result.confidence)          # "evernote" "high"

if result.registry_key:
    importer = registry.get_importer(result.registry_key)
    notes = importer({"path": "export.enex"})   # List[CanonicalNote]
    for note in notes:
        print(note.id, note.title)
```

See [docs/CANONICAL_MODEL.md](docs/CANONICAL_MODEL.md) for the full `CanonicalNote` schema.

---

## Relation to the Bosun-PKM-Tools ecosystem

Marlinspike is the current name in an ongoing lineage of PKM tooling under the `Bosun-PKM-Tools` organization (previously `puntr`, then `fid`/`sws-multitool`). It focuses specifically on the **parsing/liberation** layer — reading proprietary exports and producing the canonical note format that the rest of the ecosystem (Obsidian vault export, the `idea-system` intake API, Plane sync) builds on. Sibling repositories in the org cover other domains on top of the same canonical schema.

---

## Maintenance & Documentation Checklist

To prevent documentation rot, whenever changes are made to the codebase, update the corresponding files:

| Triggering Change | Documentation Files to Update |
| :--- | :--- |
| **New CLI commands, options, or environment variables** | Update the CLI usage section above |
| **Modifications to note metadata, tags, or JSON structure** | Update [docs/CANONICAL_MODEL.md](docs/CANONICAL_MODEL.md) and `docs/super_table_spec.json` |
| **Updates to image downscaling, PDF compression, or asset paths** | Update [docs/ATTACHMENTS_POLICY.md](docs/ATTACHMENTS_POLICY.md) |
| **New features completed or new milestone goals established** | Mark items as completed/add new items in [docs/ROADMAP.md](docs/ROADMAP.md) |

---

## Running the test suite

```powershell
# Set PYTHONPATH to find the src module and run pytest
$env:PYTHONPATH="src"; python -m pytest -s
```
*(Using `-s` is recommended to bypass Python 3.14 console capture warnings.)*
