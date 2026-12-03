---
id: marlinspike-vault-sync
title: Git-backed vault sync
type: procedure
status: active
author: Alan Woodyard
---

# Git-backed vault sync

Author: Alan Woodyard

Desktop and mobile share one Git remote. The Markdown files are the vault. Each device keeps its own disposable index. Follow these steps in order.

## 1. Clean working tree before pull or rebase

Do this on the device you are about to update.

1. Quit editors that write the vault, including Obsidian, Harbor Pocket, Charthouse, and any `marlinspike` command still running.
2. If Syncthing is also watching that folder, pause it until the rebase or merge finishes. A file copy in the middle of a rebase dirty the tree you just cleaned.
3. Inspect the tree:

```bash
git status --short
```

4. An empty listing means the tree is clean. If any path is listed, stop. Commit the Markdown and frontmatter you intend to keep, or stash them. Do not pull or rebase onto a dirty tree.
5. Confirm you are on the branch the other device pushes to:

```bash
git branch --show-current
git status -sb
```

6. Update that branch with rebase:

```bash
git fetch origin
git pull --rebase origin HEAD
```

Use a merge pull only when this branch already has a merge history you must keep. The working tree still has to be clean before that pull. Do not mix merge and rebase on the same branch.

On a phone, use the same gate in the Git client: status must show no local edits, then pull with rebase. If that client cannot rebase, pull only while the tree is clean, then resolve conflicts as below.

## 2. Resolve conflicts in the Markdown and the frontmatter

Git will stop with conflict markers when both devices changed the same lines.

1. List the conflicted paths:

```bash
git status --short
```

2. Open each conflicted `.md` file. Resolve the frontmatter fence first.
   - Keep one opening `---` and one closing `---`.
   - Remove every conflict marker inside the fence.
   - Keep `$pkm` and any dual-scope keys from both sides when both are still true. If the same key changed on both devices, keep the value you want.
3. Resolve the body next. Keep both edits when they do not overlap. A task line keeps a single checkbox marker.
4. Delete every marker: `<<<<<<<`, `=======`, `>>>>>>>`.
5. Read the note again. The fence must be valid YAML. The body must still be CommonMark.
6. Stage the resolved files and continue:

```bash
git add path/to/note.md
git rebase --continue
```

If this update was a merge, commit the merge instead of continuing a rebase.

Conflict resolution is a hand edit of the two sides. Do not run a regular expression over the note. After the markers are gone, any further structural edit goes through Marlinspike:

```bash
marlinspike task toggle --vault <PATH> --file <PATH> --offset <N> --state <todo|done|in-progress|canceled|blocked>
```

Frontmatter field changes go through `marlinspike.patch_frontmatter` on the KPP stdio interface, which calls the Rowan patcher.

If `.bosun/state.json` conflicts, do not hand-merge it. Accept either side, finish the Git operation, then rebuild it in the next section.

## 3. Rebuild disposable local indexes after sync

Run this after the working tree matches the synced Markdown.

1. Do not copy a SQLite or DuckDB file from the other device. Do not commit one. This repository ignores `*.db`, `*.sqlite`, `*.sqlite3`, and `/data/`.
2. Rebuild the Marlinspike manifest from disk:

```bash
marlinspike vault scan --vault <PATH>
```

That rewrites `.bosun/state.json` from the notes.

3. On Harbor Pocket, delete `search-cache.sqlite` and reopen the vault so `index_note` rebuilds it.
4. On Charthouse, rebuild the local SQLite index from the notes. Leave any DuckDB analytics file local and rebuild it from the Markdown. Do not treat it as the note.
5. Python import checkpoints (`ideas.db`, staging rows, `sync_registry`) may be deleted after the corresponding notes are already Markdown. The next import reads the source files again. Leave `~/.marlinspike_config.db` on that machine. It holds local settings, not the vault.

## 4. Keep secrets out of tracked files

1. Before every commit:

```bash
git status --short
```

The list should be Markdown, attachments you mean to publish, and engine files. If a database, `.env`, key, or certificate appears, unstage it and confirm the ignore rule.

2. Do not commit `.env`, `.env.*`, `*.pem`, `*.key`, age identity files, or API tokens. `.gitignore` already lists those patterns.
3. Do not put tokens, passwords, or private keys in YAML frontmatter. Frontmatter stays plaintext so an index can read `$pkm` without decrypting the body.
4. A private note body uses the age envelope in `marlinspike-core`. The identity file stays outside the repository.
5. On mobile, use the same ignore rules. If the phone app creates a database inside the vault, add that path to `.gitignore` on a clean commit before the next sync.
