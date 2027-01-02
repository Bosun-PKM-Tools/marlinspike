---
name: gavel
description: Read-only proposal review, policy verification, and diff audit pack.
author: Alan Woodyard <aewoodyard@gmail.com>
license: MIT OR Apache-2.0
access:
  default_mode: read-only
  write_policy: propose_splice_only
  target_branch_prefix: proposals/
outrigger:
  taint_gate: true
  untrusted_input_policy: quarantine
  allowed_mutation_channel: propose_splice
  allowed_payloads:
    - toggle_checklist_item
    - patch_frontmatter
    - append_maintenance_log
  require_human_approval: true
---

# Gavel Skill

## Level 1: Posture and Scope
Audit `proposals/` patches, verify CST round-trip invariants, and record review decisions in read-only mode. Gavel never merges branches, pushes refs, or writes directly to working-tree files.

## Level 2: Typed Splice Workflows
- **Review Checklists (`toggle_checklist_item`)**: Mark review items `[x]` or `[!]` in proposal tracking notes via `propose_splice`.
- **Decision Metadata (`patch_frontmatter`)**: Record review status in `$pkm` frontmatter without touching body content.
- **Review Log (`append_maintenance_log`)**: Append audit verdicts under `## Review Log`.

```json
{
  "target_branch": "proposals/gavel/audit-2027-01-01",
  "note_path": "gavel/review-queue.md",
  "payload": {
    "kind": "toggle_checklist_item",
    "byte_offset": 24,
    "target_state": "completed"
  }
}
```

## Level 3: Outrigger Taint-Gate Guardrails
- Reject any proposal targeting a branch outside `proposals/`.
- Reject `create_note` payloads outside allowlisted directories.
- Require explicit human sign-off before any dry-run unified patch is applied.
