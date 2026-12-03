# STAX Idea System: Plane Promotion Contract

Author: Alan Woodyard

This document standardizes the schema validations, state transitions, and sync queue protocols that govern the promotion of ideas from the STAX Idea System into the **Plane Project Management Tool**.

---

## 1. Core Validation Rules for Promotion

Before an idea is eligible to be promoted from the local `Inbox` database into an active, downstream Plane issue/task, it must fulfill the following promotion contract:

| Required Field | Acceptable Value | Verification Check |
| :--- | :--- | :--- |
| `id` | Must match `ID\d{7}` format. | Ensures the idea has been assigned a sequential counter ID. |
| `title` | Non-empty string. | Ensures the task has a clear primary name in Plane. |
| `blurb` | Non-empty string. | Provides the core summary/description in Plane. |
| `lane` | One of `software`, `see-what-sticks`, `access-paralegal`, `podcasting`, `branding`. | Maps to the correct product workspace/project inside Plane. |
| `type` | One of `micro-utility`, `saas`, `info-product`, `newsletter`, `sandbox`. | Maps to the Plane ticket type label (e.g. `feature`, `deliverable`). |
| `personal_excitement` | Integer value `[1-10]`. | Validates that excitement score is present. |
| `potential_profit` | Integer value `[1-10]`. | Validates that profit potential is present. |

If any of these fields are missing or invalid, `plane_sync_status` remains `NOT_ELIGIBLE` and promotion is blocked, logging an validation error to the local console.

---

## 2. The Graduation Workflow

Once all validation constraints are satisfied, clicking the **Graduate** button in the dashboard (or executing the `graduate` CLI action) triggers the following state transitions:

```mermaid
sequenceDiagram
    participant User as Solopreneur UI
    participant DB as Local Database (JSON/Obsidian)
    participant Queue as Plane Sync Queue JSON
    participant Daemon as Plane Sync Daemon

    User->>DB: Triggers Graduation for ID0000021
    Note over DB: Runs Validation Checks...
    DB-->>User: Validation Successful!
    DB->>DB: Set workflow_state = 'Promoted'
    DB->>DB: Set plane_sync_status = 'QUEUED'
    DB->>Queue: Appends promotion payload
    Queue-->>Daemon: Detects PENDING entry in queue
    Daemon->>Daemon: POST requests to Plane REST API
    Daemon->>DB: Updates plane_sync_status = 'SYNCED', stores plane_issue_id
```

---

## 3. Plane Sync Queue Schema

Promoted items are recorded in `stax/data/plane_sync_queue.json` as a flat array of payload entries:

```json
{
  "queue_id": "PQ0000001",
  "idea_id": "ID0000021",
  "promotion_timestamp": "2026-05-18T05:00:00Z",
  "sync_status": "PENDING", // PENDING, SYNCED, FAILED
  "retry_count": 0,
  "payload": {
    "title": "[ID0000021] Bates Pagination Engine",
    "description": "Blurb: A standard Bates-stamper.\n\nOriginal Concept:\n...",
    "project_key": "AP", // Maps from lane 'access-paralegal'
    "labels": ["micro-utility", "stax-idea"]
  }
}
```
* **Project Mapping**:
  - `access-paralegal` $\rightarrow$ Plane Project: `AP`
  - `see-what-sticks` $\rightarrow$ Plane Project: `SWS`
  - `podcasting` $\rightarrow$ Plane Project: `POD`
  - `software` $\rightarrow$ Plane Project: `SW`
  - `branding` $\rightarrow$ Plane Project: `BR`
* **Labels**: Includes the `type` tag and `stax-idea` for easy multi-workspace sorting.
