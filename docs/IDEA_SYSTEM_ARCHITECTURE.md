# STAX Idea System: Canonical Architecture Spec v1.0

Author: Alan Woodyard

This document defines the high-level system architecture and data model flow for the **STAX Idea System**, a local-first idea intelligence platform designed for solo developers and solopreneurs operating under the STAX Command Center.

---

## 1. High-Level Architectural Flow

The STAX Idea System operates as a funnel designed to capture value rapidly, enrich it systematically, select high-potential targets, and promote them into active execution environments.

```mermaid
graph TD
    A[Raw Sources: Evernote, Slack, Quick-Capture] -->|Intake| B(Inbox: ID0000000)
    B -->|Metadata Triage & Enrichment| C{Triage / Review}
    C -->|Fails Filters| D[Archive]
    C -->|Graduates / Approved| E[Projects Table]
    E -->|Promotion Contract Trigger| F[Plane Sync Queue]
    F -->|Plane Sync Daemon| G[Plane Project Management Tool]
```

---

## 2. Why Every Idea Begins in the Inbox

Capturing raw thoughts is extremely time-sensitive. If a capture system requires complex frontmatter fields (such as pricing potential, target audience, execution risk, or state taxonomies) at the moment of intake, it creates cognitive friction. This friction leads to **intellectual leakage**: ideas are forgotten, abandoned, or never captured in the first place.

### The Universal Entry Point Rules:
1. **Zero Intake Friction**: The `Inbox` is the universal, low-barrier entry point. Capture systems (e.g. mobile notes, quick Slack messages, Evernote scrapers) require only a `title` and a `body`.
2. **Preservation of Raw State**: Raw imports are preserved in their original, un-enriched state until a deliberate triage session occurs. No automated process fakes metadata confidence.
3. **Intentional Enrichment**: A separate, focused triage session applies metadata, allowing the solopreneur to evaluate ideas with a clear, analytical mindset rather than in the heat of creative capture.

---

## 3. Structural Data Models

The system is defined by four core database/document models:

### 3.1 Inbox
The raw holding area. Every record represents a seed.
* **Storage Layer**: Local JSON files (`stax/data/airtable_sync_cache.json`) or temporary markdown files in an Obsidian `Inbox/` directory.
* **Lifecycle**: Short-lived. Items stay here until parsed and assigned a canonical `id` and migrated to `Triage` or `Archived` states.
* **Minimum Required Fields**: `title`, `body`, `created_at`, `source`.

### 3.2 Projects
The enriched, structured idea database. This corresponds to the traditional Airtable creative base or the high-fidelity local cache.
* **Storage Layer**: Main SQLite properties database, local JSONL, or primary Obsidian `Projects/` folder.
* **Lifecycle**: Long-lived. Ideas are enriched here, rated on DFI (Distance-to-Fidelity Index) metrics, and tracked over time.
* **Minimum Required Fields**: Canonical Schema Fields (detailed in `IDEA_SYSTEM_SCHEMA.md`).

### 3.3 Assets
Normalized binary attachments and graphic files referenced by ideas.
* **Storage Layer**: Written to `attachments/notes/<note-id>/` under the output vault or local storage paths.
* **Downscaling Policy**: Large raster graphics exceeding 1500px on the longest dimension are dynamically compressed via Pillow LANCZOS at 85% quality. Valid inline XML `<svg>` vectors are extracted as discrete `.svg` files to avoid markdown bloat.

### 3.4 Plane Sync Queue
A light, highly reliable SQLite table or JSON array (`stax/data/plane_sync_queue.json`) that holds promoted ideas awaiting synchronization to the Plane system.
* **Queue Record Structure**:
  ```json
  {
    "queue_id": "Q000001",
    "idea_id": "ID0000021",
    "promotion_timestamp": "2026-05-18T05:00:00Z",
    "sync_status": "PENDING", // PENDING, SYNCED, FAILED
    "plane_issue_id": null,
    "retry_count": 0
  }
  ```

---

## 4. Supporting Vocabularies

### 4.1 Product Lanes (`lane`)
STAX operates across discrete, dedicated product lanes representing different branches of the solopreneur stack. All ideas must fall into one of these lanes:
* `software`: Standalone desktop utilities, SaaS products, and script tools.
* `see-what-sticks`: The PKM, note migration, and personal dashboard multitool.
* `access-paralegal`: Legal document automation, PDF mergers, and case binders.
* `podcasting`: Assayer telemetry tools, audio-visual overlays, and V4V integrations.
* `branding`: General marketing assets, domain lists, and copywriting guidelines.

### 4.2 Concept Types (`type`)
Represents the structural form or business deliverable format of the idea:
* `micro-utility`: Standard one-time purchase utilities (no subscriptions!).
* `saas`: Micro-SaaS hosted platforms.
* `info-product`: Guides, ebooks, checklists, or databases.
* `newsletter`: Editorial or content distribution channels.
* `sandbox`: Experimental code testbeds, scripts, and playgrounds.
