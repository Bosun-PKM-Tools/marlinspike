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
---

# PKM Multitool Canonical Model Specification v1.0

> [!NOTE]
> This document originated in the legacy `projects/see-what-sticks/docs/` path and now serves as part of the core `sws-multitool` documentation set.

This document defines the **Canonical Model** at the core of the PKM Multitool (`see-what-sticks`). By defining a unified, intermediate representation, we decouple input adapters (Evernote importer, Airtable row ingestion) from output adapters (Obsidian Markdown export, Airtable API sync).

---

## 1. Core Entities

The canonical model consists of seven primary entities:

### 1.1 CanonicalNote
Represents the container/page level of an entry (e.g. an Evernote note, a Markdown note, or an Airtable record row).
*   **Properties**:
    *   `id` (String, Required): A unique identifier (UUIDv4 or source GUID).
    *   `title` (String, Required): The note title/header.
    *   `body` (String, Required): The text content/payload (represented as standard GFM markdown blocks).
    *   `created_at` (ISO-8601 String, Required): Date-time of creation.
    *   `updated_at` (ISO-8601 String, Required): Date-time of last edit.
    *   `source_system` (String, Required): The system that generated this note (e.g., `"evernote"`, `"airtable"`, `"obsidian"`).
    *   `lane` (String, Optional): The solopreneur product lane categorization (e.g., `"software"`, `"see-what-sticks"`, `"pod"`, `"branding"`).
    *   `tags` (List of Strings, Optional): List of linked `CanonicalTag` names.
    *   `properties` (Dictionary of Strings to CanonicalProperty, Optional): Dynamic key-value metadata fields (e.g. author, ratings).
    *   `attachments` (List of CanonicalAttachment, Optional): Linked files, images, or assets.

### 1.2 CanonicalBlock
Represents structural components of a note's body (e.g. lists, code fences, headers, checkboxes, tables).
*   **Properties**:
    *   `block_type` (Enum: `text`, `header`, `list_item`, `code_fence`, `table`, `callout`)
    *   `content` (String): Raw markdown content of the block.
    *   `metadata` (Dictionary): Optional attributes (e.g., checkbox state, code block language).

### 1.3 CanonicalProperty (Field)
Metadata attributes associated with a Note, crucial for schema/commercial synchronization.
*   **Properties**:
    *   `name` (String, Required): Key name (e.g., `"author"`, `"personal_excitement_score"`, `"source_url"`).
    *   `value` (Any, Required): Raw typed payload (string, integer, float, or boolean).
    *   `field_type` (Enum: `text`, `number`, `url`, `rating`, `checkbox`).

### 1.4 CanonicalTag
Taxonomy tags used for indexing and categorizing notes.
*   **Properties**:
    *   `name` (String, Required): Sanitized tag string (spaces replaced with hyphens).

### 1.5 CanonicalLink
Internal or external hyperlinks pointing to assets or other notes.
*   **Properties**:
    *   `target` (String, Required): Target URI (e.g. `evernote:///view...`, `https://...`, `[[wikilink]]`).
    *   `link_text` (String, Optional): Label displayed to the user.
    *   `is_internal` (Boolean, Required): True if linking to another canonical note ID inside the same scope.

### 1.6 CanonicalAttachment
Embedded binary files referenced by note elements.
*   **Properties**:
    *   `md5` (String, Required): Hexadecimal MD5 hash of the raw payload.
    *   `mime_type` (String, Required): Internet media type (e.g. `image/png`, `application/pdf`, `image/svg+xml`).
    *   `filename` (String, Required): Sanitized reference filename.
    *   `data` (Bytes, Required): Raw binary content.

### 1.7 AssetRef
A pointer to a normalized file written in the output vault.
*   **Properties**:
    *   `vault_relative_path` (String, Required): Vault-relative directory target (e.g. `attachments/notes/<note-id>/file.png`).

---

## 2. Field Map: Evernote vs Airtable Population

| Canonical Field | Required? | Evernote Source | Airtable Source |
|---|---|---|---|
| `id` | Yes | `<guid>` tag | Autonumber field (`DES-######`) |
| `title` | Yes | `<title>` tag | `{Title}` column |
| `body` | Yes | `<content>` body conversion | `{Concept}` / `{Notes}` columns |
| `created_at` | Yes | `<created>` tag | `{Created Date}` column |
| `updated_at` | Yes | `<updated>` tag | `{Last Updated}` column |
| `source_system` | Yes | Hardcoded `"evernote"` | Hardcoded `"airtable"` |
| `lane` | No | Extracted from `<tag>` tags (e.g. `[SwS]`) | `{Niche}` lookup column |
| `properties["rating"]` | No | *N/A* | `{Quality Rating}` column |
| `properties["price"]` | No | *N/A* | `{Price}` column |
| `properties["author"]`| No | `<note-attributes><author>` | `{Owner / Creator}` column |

---

## 3. Serialization Protocol

Canonical items are serializable to structured JSON:
```json
{
  "id": "c35b8692-0b1a-4d22-b5e1-8fd3e120aa22",
  "title": "Universal PDF Merger App",
  "body": "# Universal PDF Merger App\n\nA simple electron utility to merge legal contracts.",
  "created_at": "2026-05-17T20:19:29",
  "updated_at": "2026-05-17T21:07:55",
  "source_system": "evernote",
  "lane": "software",
  "tags": ["legal-vault", "solopreneur"],
  "properties": {
    "author": "Alan",
    "personal_excitement_score": 8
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
