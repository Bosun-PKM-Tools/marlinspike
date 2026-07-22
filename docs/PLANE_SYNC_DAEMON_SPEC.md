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
*   **Exponential Backoff Retry**: If the Plane REST API returns an HTTP error, the sync daemon retries the payload with a backoff delay: `delay = 2^retry_count seconds` for up to 3 attempts.
*   **Duplicate / Collision Safeguards**: Before posting a new issue, the daemon queries Plane's issue list for the active project, searching for existing issues starting with `[<note_id>]` (e.g. `[ID0000021]`). If a matching issue is found:
    - It performs a `PATCH` update to synchronize the content.
    - It updates the local queue's `plane_issue_id` and marks it `SYNCED`.
*   **Live-Write Safety Gate**: By default, the daemon runs in dry-run mode. Live synchronization requires the explicit `--live` CLI flag. If `--live` is set but the required environment variables are missing, the sync daemon logs a critical error and aborts the sync.
*   **Logging Behavior**: Logs are printed to stdout and written to a dedicated log file:
    - Dry-run mode writes to [plane_sync_dry_run.log](file:///C:/Users/aewoo/Desktop/Repos/fid-multitool/logs/plane_sync_dry_run.log).
    - Live mode writes to [plane_sync.log](file:///C:/Users/aewoo/Desktop/Repos/fid-multitool/logs/plane_sync.log).

---

## 4. Configuration & Setup

Live synchronization requires environment variables which must be configured in your shell environment or a `.env` loader:

| Environment Variable | Description | Default |
| :--- | :--- | :--- |
| `PLANE_API_HOST` | API host base URL. | `https://api.plane.so` |
| `PLANE_API_TOKEN` | Plane User API Key or Service Account Token. | *Required for live* |
| `PLANE_WORKSPACE_SLUG` | URL slug of your Plane workspace. | *Required for live* |

A template config is provided at [config.env.example](file:///C:/Users/aewoo/Desktop/Repos/fid-multitool/docs/config.env.example).
