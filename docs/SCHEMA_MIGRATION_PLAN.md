# STAX Idea System: Schema Migration & Backfill Plan

Author: Alan Woodyard

This document details the strategy for migrating and backfilling existing, legacy, and raw-intake ideas that are missing the newly introduced STAX canonical fields.

---

## 1. Safety Principles: Never Fake Certainty

When migrating ideas, data integrity is our highest priority:
1. **No Made-Up Scores**: Quantitative values such as `personal_excitement`, `potential_profit`, `readiness`, and `risk_level` represent active human evaluation. Automatically fabricating these scores (e.g. assigning a default of 5/10) is **unacceptable** because it clutters filters and distorts priorities.
2. **Explicit Review Markers**: For fields that require human judgment, we assign a standard `null` value in JSON (or empty/blank in frontmatter) and automatically tag the record with `needs-review`.
3. **Deterministic Defaults**: Fields with logical structural fallbacks (e.g. setting `workflow_state` to `Inbox` or `tree_stage` to `Seedling`) are assigned deterministically.

---

## 2. Legacy Field Mapping Specification

| Canonical Field | Legacy / Raw State | Migration Backfill Action |
| :--- | :--- | :--- |
| `id` | UUIDv4, Evernote GUID, or missing | Generates next sequential `ID0000001` via `IdGenerator`. Saves the mapping to `stax/data/legacy_id_map.json`. |
| `blurb` | Missing | Automatically parses the first 120 characters of the idea body as a fallback summary. |
| `lane` | Missing, or tag-based | If the tags contain lane identifiers (e.g. `[SwS]`, `see-what-sticks`), maps to `see-what-sticks`. Defaults to `software`. |
| `type` | Missing | Defaults to `micro-utility` (aligning with the STAX subscription-free utility philosophy). |
| `workflow_state`| Missing | Defaults to `Inbox`. |
| `tree_stage` | Missing | Defaults to `Seedling`. |
| `star_stage` | Missing | Defaults to `Nebula`. |
| `personal_excitement` | Missing | Set to `null`. Appends `needs-review` tag. |
| `potential_profit` | Missing | Set to `null`. Appends `needs-review` tag. |
| `readiness` | Missing | Set to `null`. Appends `needs-review` tag. |
| `risk_level` | Missing | Set to `null`. Appends `needs-review` tag. |
| `plane_sync_status` | Missing | Defaults to `NOT_ELIGIBLE`. |
| `plane_issue_id` | Missing | Set to `null`. |

---

## 3. The Programmatic Migration Pipeline

The programmatic migration is implemented inside `migration.py` and run via the SWS CLI command `migrate`.

### Pipeline Execution Steps:
1. **Load Current JSON/JSONL Database**: Scans the input files containing raw or legacy notes.
2. **Instantiate `IdGenerator`**: Resolves the lock-secured sequential counter.
3. **Process Each Record**:
   - Maps the legacy ID or generates a new sequential ID.
   - Extracts a punchy fallback `blurb` from the body.
   - Assigns default states: `Inbox`, `Seedling`, `Nebula`, and `NOT_ELIGIBLE`.
   - Leaves quantitative scores blank and appends the `needs-review` tag to `tags` if any core metric is missing.
4. **Persist the Migrated Dataset**: Exports the clean, updated canonical records into the target workspace cache.
