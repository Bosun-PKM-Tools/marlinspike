# Checkpoint — Version 0.2.0

*   **Release Version:** `0.2.0`
*   **Codename:** `Topsail / Skylark`
*   **Date:** July 8, 2026
*   **Repository:** `fid-multitool` (namespace: `fid`)

---

## ⚓ Summary of Release Milestones

This checkpoint marks the official launch of the **Fid** brand namespace and core library, replacing all legacy `puntr` components. It establishes the foundations for secure bi-directional note synchronization and automated network pairing.

### 🛠️ Key Additions

1.  **Fid Library Rename:** Complete refactoring of module folder structures (`src/puntr/` ➔ `src/fid/`), CLI entrypoints, and test cases (`test_fid.py`).
2.  **Syncthing API Integration (`fid.utils.syncthing`):** Built a programmatic REST API client to automate device pairing and folder sharing, bypassing manual Web UI Node ID swaps.
3.  **Secure Config Key Store (`fid.utils.config_store`):** Implemented an encrypted SQLite config registry. Third-party tokens (Airtable, Notion, Plane) are encrypted with AES-256 Fernet keys before local DB storage.
4.  **Evernote Ingestion Review Queue (`fid.staging`):** Created a staging review queue in SQLite. Parsed notes are staged in a pending state, allowing users to inspect and edit notes before committing.
5.  **Last-Write-Wins (LWW) CRDT Merging (`fid.triage`):** Implemented timestamp-based conflict resolution, automatically merging note tags and properties, and archiving old conflicting bodies to a local folder to protect user data.
6.  **Green Test Suite:** Added 4 new test suites, bringing coverage to **77 unit and integration tests** passing green on Python 3.14.4.
