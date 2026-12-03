---
id: sws-multitool-canonical-model
title: PKM Multitool Canonical Model Specification
type: specification
status: active
project: sws-multitool
created_at: 2026-05-18T23:15:00Z
updated_at: 2026-05-19T14:29:00Z
tags:
  - canonical-model
  - specification
  - documentation
author: Alan Woodyard
---

# PKM Multitool Canonical Model Specification v1.0

> [!NOTE]
> This document originated in the legacy `projects/see-what-sticks/docs/` path and now serves as part of the core `sws-multitool` documentation set.

This document defines the **Canonical Model** at the core of the PKM Multitool (`see-what-sticks`). By defining a unified, intermediate representation, we decouple input adapters (Evernote importer, Airtable row ingestion) from output adapters (Obsidian Markdown export, Airtable API sync).

---

## 1. Core Entities

The canonical model implementation consists of four primary active data classes. While the original theoretical design spec detailed separate classes for blocks, links, and asset references, the active Python codebase simplifies these: blocks and links are embedded inline inside the GFM `body` string (utilizing markdown syntax rather than discrete objects), and attachment paths are handled programmatically by file utility modules.

### 1.1 CanonicalNote
Represents the container/page level of an entry (e.g., an Evernote note, an Obsidian Markdown file, or a row in Airtable).
*   **Properties**:
    *   `id` (String, Required): A unique identifier (legacy source GUID or sequential ID of the format `ID#######`). In Obsidian exports, this is written as `id: <value>` in the YAML frontmatter and is utilized to resolve note-title collisions dynamically.
    *   `title` (String, Required): The note title/header.
    *   `body` (String, Required): The text content/payload (represented as CommonMark/GFM markdown). During Obsidian export, internal note-to-note links (Evernote URLs/URIs) are parsed and resolved into collision-aware wikilinks `[[filename|Text]]` or `[[filename]]` using pre-computed batch ID maps. Unresolved internal links remain as standard non-destructive markdown links.
    *   `created_at` (ISO-8601 String, Required): Date-time of creation.
    *   `updated_at` (ISO-8601 String, Required): Date-time of last edit.
    *   `source_system` (String, Required): The system that generated this note (e.g., `"evernote"`, `"airtable"`, `"obsidian"`).
    *   `lane` (String, Optional): The solopreneur product lane categorization. Allowed values: `"software"`, `"see-what-sticks"`, `"access-paralegal"`, `"podcasting"`, `"branding"`.
    *   `type` (String, Optional): Type of solopreneur product. Allowed values: `"micro-utility"`, `"saas"`, `"info-product"`, `"newsletter"`, `"sandbox"`.
    *   `tags` (List of Strings, Optional): List of tags associated with the note.
    *   `blurb` (String, Optional): A short, one-sentence plain text summary extracted from the note body.
    *   `workflow_state` (String, Required): The current lifecycle state of the note. Allowed values: `"Inbox"`, `"Triage"`, `"Enriched"`, `"Reviewed"`, `"Promoted"`, `"Archived"`. Defaults to `"Inbox"`.
    *   `tree_stage` (String, Required): Creative development stage. Allowed values: `"Seedling"`, `"Sapling"`, `"Young Tree"`, `"Mature Tree"`, `"Old Growth"`. Defaults to `"Seedling"`.
    *   `star_stage` (String, Required): Market preparedness stage. Allowed values: `"Nebula"`, `"Protostar"`, `"Main Sequence"`, `"Red Giant"`, `"Supernova"`. Defaults to `"Nebula"`.
    *   `personal_excitement` (Integer, Optional): Personal excitement score (scale 1-10).
    *   `potential_profit` (Integer, Optional): Potential profit score (scale 1-10).
    *   `readiness` (Integer, Optional): Technical execution readiness score (scale 1-10, where 10 is easiest).
    *   `risk_level` (Integer, Optional): Risk factor score (scale 1-10, where 10 is most risky).
    *   `plane_sync_status` (String, Required): Synchronization status for external backlogs. Allowed values: `"NOT_ELIGIBLE"`, `"QUEUED"`, `"SYNCED"`. Defaults to `"NOT_ELIGIBLE"`.
    *   `plane_issue_id` (String, Optional): The external synced ID in Plane (e.g., `"PLN-####"`).
    *   `properties` (Dictionary of Strings to `CanonicalProperty`, Optional): Dynamic key-value metadata fields.
    *   `attachments` (List of `CanonicalAttachment`, Optional): Binary file dependencies.

### 1.2 CanonicalProperty
Metadata attributes associated with a Note, crucial for schema/commercial synchronization.
*   **Properties**:
    *   `name` (String, Required): Key name (e.g., `"author"`, `"source_url"`).
    *   `value` (Any, Required): Raw typed payload (string, integer, float, or boolean).
    *   `field_type` (Enum: `"text"`, `"number"`, `"url"`, `"rating"`, `"checkbox"`).

### 1.3 CanonicalTag
Taxonomy tags used for indexing and categorizing notes.
*   **Properties**:
    *   `name` (String, Required): Sanitized tag string (spaces replaced with hyphens).

### 1.4 CanonicalAttachment
Embedded binary files referenced by note elements.
*   **Properties**:
    *   `md5` (String, Required): Hexadecimal MD5 hash of the raw payload.
    *   `mime_type` (String, Required): Internet media type (e.g., `image/png`, `application/pdf`, `image/svg+xml`).
    *   `filename` (String, Required): Sanitized reference filename.
    *   `data` (Bytes, Required): Raw binary content.
*   **Storage & Reference Mapping**:
    *   Assets are written dynamically into an isolated folder at `attachments/notes/<note-id>/<filename>`.
    *   Referenced inside the note body markdown using auto-resolving Obsidian Wikilinks: `![[filename]]` for images/embeds and `[[filename]]` for other file downloads.
    *   Internal note links are converted into standard Obsidian Wikilinks `[[filename|Link Text]]` pointing to the destination filename (excluding the `.md` extension). If a destination note title has collided, it points to the ID-suffixed filename `[[Title_ID|Link Text]]`. Unresolved internal links remain as standard markdown links.



---

## 2. Field Map: Evernote vs Airtable Population

| Canonical Field | Required? | Evernote Source | Airtable Source |
|---|---|---|---|
| `id` | Yes | `<guid>` tag | `{Design ID}` column |
| `title` | Yes | `<title>` tag | `{Title}` column |
| `body` | Yes | `<content>` body conversion (ENML to GFM) | `{Concept}` column |
| `created_at` | Yes | `<created>` tag | `{Created Date}` column |
| `updated_at` | Yes | `<updated>` tag | `{Last Updated}` column |
| `source_system` | Yes | Hardcoded `"evernote"` | Hardcoded `"airtable"` |
| `lane` | No | Extracted from `<tag>` tags (e.g. `[SwS]`, `[AP]`) | `{Niche Name}` column |
| `properties["rating"]` | No | *N/A* | `{Quality Rating}` column |
| `properties["author"]` | No | `<note-attributes><author>` | `{Owner / Creator}` column |
| `tags` | No | `<tag>` elements | `{Tags}` JSON list column |


---

## 3. Serialization Protocol

Canonical items are serializable to structured JSON conforming to the following payload format:
```json
{
  "id": "ID0000021",
  "title": "Universal PDF Merger App",
  "body": "# Universal PDF Merger App\n\nA simple electron utility to merge legal contracts.",
  "created_at": "2026-05-17T20:19:29",
  "updated_at": "2026-05-17T21:07:55",
  "source_system": "evernote",
  "lane": "access-paralegal",
  "type": "micro-utility",
  "tags": ["legal-vault", "solopreneur"],
  "blurb": "A simple electron utility to merge legal contracts.",
  "workflow_state": "Inbox",
  "tree_stage": "Seedling",
  "star_stage": "Nebula",
  "personal_excitement": 8,
  "potential_profit": 7,
  "readiness": 9,
  "risk_level": 2,
  "plane_sync_status": "NOT_ELIGIBLE",
  "plane_issue_id": null,
  "properties": {
    "author": {
      "name": "author",
      "value": "Alan",
      "field_type": "text"
    }
  },
  "attachments": [
    {
      "md5": "d41d8cd98f00b204e9800998ecf8427e",
      "mime_type": "image/png",
      "filename": "screenshot.png"
    }
  ]
}
```

