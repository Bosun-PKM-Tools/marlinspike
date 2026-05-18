# STAX PKM Multitool: Plane Sync Daemon Spec

This document details the background service, WebSocket communication structures, and REST API mapping rules for the **Plane Promotion Sync Daemon** (`sync_daemon.py`).

---

## 1. Sync Trigger Event & Listening Loop

The sync daemon operates as an offline background process watching for note graduation actions:
*   **Websocket Subscription**: Listens on `ws://localhost:8080/events`.
*   **Graduation Trigger**: Whenever the dashboard triggers a "Graduate to Plane" command:
    - The note is updated to `workflow_state = "Promoted"` and `plane_sync_status = "QUEUED"`.
    - A websocket event payload `note-graduate` containing the note ID is broadcast.
*   **File Monitor Fallback**: In the absence of an active WebSocket connection, the daemon scans `stax/data/plane_sync_queue.json` every 5 seconds for `PENDING` states.

---

## 2. Field Mapping Translation Rules

The daemon maps SWS Canonical Notes into Plane issues according to the following mapping:

| SWS Canonical Model | Plane Issue Entity | Transformation |
| :--- | :--- | :--- |
| `id` | Title Prefix | Prefixed in brackets: `[ID0000001] Idea Title` |
| `title` | Title | Maps to issue title text. |
| `blurb` | Description Prefix | Prepended as summary at top of description. |
| `body` | Description | Parsed as GFM description body. |
| `lane` | Project Key | access-paralegal $\rightarrow$ AP, see-what-sticks $\rightarrow$ SWS, etc. |
| `type` | Label | Small label pill matching type (e.g. `micro-utility`). |
| `tags` | Labels | Applied as issue tags. |
| `personal_excitement` | Priority / Rating | exc >= 8 $\rightarrow$ Urgent, exc >= 5 $\rightarrow$ High, else Normal. |

---

## 3. Resilience, Conflicts, & Retry Mechanics

To ensure stable synchronization and clean data transfers:
*   **Exponential Backoff Retry**: If the Plane REST API returns an HTTP 500 error, the sync daemon retries the payload with a backoff delay: `delay = min(2^retry_count * 2, 60) seconds`. Cap retries at `5`. If all retries fail, status is marked `FAILED` with the exact HTTP error code logged.
*   **Conflict Resolution**: If the note is already synced (`plane_issue_id` is present), the daemon performs a PATCH update rather than posting a duplicate ticket, preserving comments and task sub-trees in Plane.
*   **Pragmatic "Dry-Run" Mode**: Deploys a safe `--dry-run` console switch, writing all generated JSON payloads to `stax/logs/plane_sync_dry_run.log` instead of hitting external endpoints, enabling easy auditing.
