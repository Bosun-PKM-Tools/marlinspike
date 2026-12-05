---
id: sws-multitool-airtable-adapter-design
title: Airtable Adapter Design
type: design
status: active
project: sws-multitool
created_at: 2026-05-18T23:15:00Z
updated_at: 2026-05-20T00:53:00Z
tags:
  - airtable
  - adapter-design
  - documentation
author: Alan Woodyard
---

# Airtable Adapter Design Specification

> [!NOTE]
> This document originated in the legacy `projects/see-what-sticks/docs/` path and now serves as part of the core `sws-multitool` documentation set.

This document defines how the **Airtable adapter** integrates with the centralized **Canonical Model** to allow bi-directional note and item synchronization.

---

## 1. Row-to-Canonical Item Mapping

In Airtable, each row in a creative base represents a unified entity. Under this adapter, a single Airtable row parses directly into a `CanonicalNote` (or `CanonicalItem`) representation:

```mermaid
classDiagram
    class AirtableRow {
        +String ID (DES-000001)
        +String Title
        +String Concept (Markdown)
        +Date CreatedDate
        +Date LastUpdated
        +String NicheName
        +Number Rating (1-5)
    }
    class CanonicalNote {
        +String id (DES-000001)
        +String title
        +String body
        +ISO8601 created_at
        +ISO8601 updated_at
        +String source_system ("airtable")
        +String lane
        +Dictionary properties
    }
    AirtableRow --> CanonicalNote : Maps via Adapter
```

---

## 2. Field Synchronization Map

| Airtable Field | Canonical Field | Data Type | Notes |
|---|---|---|---|
| `Design ID` | `id` | String | Prefixed autonumber ID (e.g. `DES-000001`) |
| `Title` | `title` | String | Plain string title |
| `Concept` | `body` | String | Long text parsed as standard GFM markdown |
| `Created Date` | `created_at` | ISO-8601 | Standard creation timestamp |
| `Last Updated` | `updated_at` | ISO-8601 | Standard last updated timestamp |
| `Niche Name` | `lane` | String | Sanitized lane classification (e.g. `software`) |
| `Tags` | `tags` | List[String] | Array of linked tags |
| `Quality Rating` | `properties["rating"]` | Integer | Rating representation (1-5 scale) |
| `Owner / Creator` | `properties["author"]` | String | Plain text developer name |

---

## 3. Mock Adapter Interface

To facilitate rapid local testing without external API network calls, the Airtable adapter supports reading **normalized Airtable-style JSON/JSONL** exports containing direct key-value row columns:

```json
{
  "Design ID": "DES-000021",
  "Title": "SVG Vector Graphics Importer",
  "Concept": "# SVG Importer\n\nSupports offline extraction of embedded vectors.",
  "Created Date": "2026-05-17T20:19:29Z",
  "Last Updated": "2026-05-17T21:07:55Z",
  "Niche Name": "software",
  "Tags": ["svg", "ingest"],
  "Quality Rating": 5,
  "Owner / Creator": "Alan"
}
```

The adapter translates this record into standard `CanonicalNote` objects with the source system designated as `"airtable"`.

---

## 4. Live REST API Integration Specifications

When transitioning from the mock/JSON adapter to a live REST integration, the implementation must adhere to the following design boundaries:

### A. Environment Configuration & Authentication
The integration will read credentials from the system environment. The required variables are:
*   `AIRTABLE_API_TOKEN`: The Personal Access Token (PAT) with scopes: `data.records:read` (and optionally `data.records:write` if write-back is enabled).
*   `AIRTABLE_BASE_ID`: The unique alphanumeric ID of the target Airtable base (starts with `app`).
*   `AIRTABLE_TABLE_NAME`: The name of the table inside the base (e.g., `Notes` or `Creative Inbox`).

### B. Dry-Run Safety Gating
*   **Default Behavior**: Any CLI sync command executing Airtable retrieval/write operations must default to dry-run mode (read-only audit/dry-run logging).
*   **Activation Gate**: Live updates/ingestion require an explicit CLI flag (e.g., `--live`) and environment validation. If the environment variables are missing, the command must abort with a friendly user error (exit code 1).
*   **Networking**: Standard library `urllib.request` should be preferred for API requests to minimize external dependency footprints.

### C. Attachment Processing Policy
Airtable provides attachments as an array of objects under a field (typically `Attachments`):
```json
[
  {
    "id": "attXXXXXX",
    "url": "https://v5.airtableusercontent.com/.../photo.jpg",
    "filename": "photo.jpg",
    "size": 102400,
    "type": "image/jpeg"
  }
]
```
*   **Retrieval**: The adapter must retrieve each attachment file by sending an authenticated GET request to the provided `url`.
*   **Pipeline Hand-off**: Downloaded binary streams must be passed to the core `sws` attachment pipeline:
    1.  Calculate MD5 checksum for deduplication.
    2.  Check file type and handle appropriately (e.g., downscale raster images except GIFs, save inline SVGs, store binaries).
    3.  Save the physical file under `public/outputs/attachments/` or the designated vault paths.
    4.  Update the canonical note properties or body markdown link syntax with the correct local file path.

