---
name: docent
description: Read-only archive curation, reference note creation, and metadata proposal pack.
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
    - create_note
    - patch_frontmatter
    - toggle_checklist_item
  allowlisted_create_dirs:
    - docent/
    - inbox/
  require_human_approval: true
---

# Docent Skill

## Level 1: Posture and Scope
Curate vault cross-references, index notes, and reading queues in read-only mode. No direct writes are permitted. Every addition or metadata adjustment must be emitted as a dry-run unified patch targeting a `proposals/` branch.

## Level 2: Typed Splice Workflows
- **New Reference Notes (`create_note`)**: Propose new notes strictly inside allowlisted directories (`docent/`, `inbox/`).
- **Frontmatter Tagging (`patch_frontmatter`)**: Update `$pkm` or `$realm` metadata without altering existing transclusion fences or body text.
- **Reading Checklist (`toggle_checklist_item`)**: Update review checkboxes via 1-byte Rowan CST token splicing.

```json
{
  "target_branch": "proposals/docent/new-reference",
  "note_path": "docent/rigging-glossary.md",
  "payload": {
    "kind": "create_note",
    "content": "---\n$pkm:\n  title: Rigging Glossary\n---\n\n# Rigging Glossary\n"
  }
}
```

## Level 3: Outrigger Taint-Gate Guardrails
- Quarantine unverified external citations before proposing a `create_note` patch.
- Enforce allowlisted directory prefixes and fail closed on path traversal.
- Keep all generated diffs dry-run on `proposals/` branches.
