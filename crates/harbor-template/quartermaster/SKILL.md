---
name: quartermaster
description: Read-only inventory, supply manifest, and recipe frontmatter proposal pack.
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
    - patch_frontmatter
    - create_note
  allowlisted_create_dirs:
    - quartermaster/
    - inbox/
  require_human_approval: true
---

# Quartermaster Skill

## Level 1: Posture and Scope
Inspect inventory, gear manifests, and `$recipe` or `$nutrition` notes in read-only mode. Direct disk mutations are disabled. Every change must be proposed as a dry-run unified patch targeting a `proposals/` branch.

## Level 2: Typed Splice Workflows
- **Metadata Updates (`patch_frontmatter`)**: Patch YAML frontmatter keys (including `$pkm`, `$realm`, `$recipe`, and `$nutrition`) via Rowan green-token splicing while keeping body bytes untouched.
- **New Supply Notes (`create_note`)**: Create notes only inside allowlisted directories (`quartermaster/`, `inbox/`). Reject any path outside the allowlist or targeting an existing note.

```json
{
  "target_branch": "proposals/quartermaster/stock-check",
  "note_path": "quartermaster/provisioning-2027.md",
  "payload": {
    "kind": "patch_frontmatter",
    "patch": {
      "$pkm": {
        "status": "stocked"
      }
    }
  }
}
```

## Level 3: Outrigger Taint-Gate Guardrails
- Quarantine untrusted vendor lists and external order text before extracting frontmatter values.
- Reject path traversal (`..`), `.git/`, and `.bosun/` targets.
- Require human approval before merging any `proposals/` patch.
