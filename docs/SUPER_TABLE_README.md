---
id: sws-multitool-super-table-readme
title: Super Table Field Mapping Reference
type: reference
status: active
project: sws-multitool
created_at: 2026-05-18T23:15:00Z
updated_at: 2026-05-19T14:29:00Z
tags:
  - mapping-reference
  - documentation
author: Alan Woodyard
---

# See What Sticks - Super-Table Spec Companion

> [!NOTE]
> This document originated in the legacy `projects/see-what-sticks/docs/` path and now serves as part of the core `sws-multitool` documentation set.

This companion document explains how the mappings inside [super_table_spec.json](super_table_spec.json) function to translate Evernote metadata and rich markup into standardized Obsidian Markdown formatting via the core **Canonical Model**.

---

## Mappings Overview

1.  **Strict Metadata Preservation**:
    *   Evernote `<title>`, `<created>`, and `<updated>` properties parse into `CanonicalNote` required attributes, outputting cleanly inside the frontmatter.
    *   The unique note `id` is written to the frontmatter (`id:` property) in Obsidian exports. The exporter references this ID dynamically to detect title collisions: if a file with the target title already exists and belongs to a different note ID, the exporter appends `_<note-id>` to the output filename to prevent data loss.
    *   Properties like `author` and `source-url` fall into dynamic `properties` maps, serialized as standard frontmatter attributes.
2.  **Taxonomy Integration**:
    *   Evernote `<tag>` elements translate to canonical `tags` after sanitizing spaces to hyphens (e.g. `rocket launches` $\rightarrow$ `rocket-launches`).
3.  **Evernote tag conversions**:
    *   `<en-todo>` maps to `- [ ]` (or `- [x]` if the tag has `checked="true"` attribute).
    *   `<en-codeblock>` maps to Obsidian code fences using configurable languages.
    *   `<en-crypt>` maps to standard Obsidian admonition/callout blocks containing the encrypted block hint and raw base64 cipher data.
    *   `<en-media>` parses inline attachments by checking Evernote's reference MD5 hash, matching the resource element, decoding the base64 data, and embedding an auto-resolving Obsidian Wikilink representation: `![[filename]]` for images and `[[filename]]` for non-image binaries.
4.  **Inline SVG vectors**:
    *   Recognizes raw XML/HTML SVG elements, extracts valid blocks into standalone `.svg` attachment files inside the isolated note directory, and embeds them via standard Obsidian wikilinks `![[vector_extract_N.svg]]` to minimize note bloat.
5.  **Internal Note Links**:
    *   Intercepts HTML anchors `<a>` targeting Evernote internal URLs (`evernote:///view/...` or `evernote.com/shard/...`).
    *   Resolves the destination GUID against the batch ID map.
    *   If found, compiles it as an Obsidian Wikilink `[[filename|Text]]` or `[[filename]]`.
    *   If the target note had a title collision, it successfully resolves to the ID-suffixed filename `[[Title_ID|Text]]` to ensure links remain unbroken.
    *   Unresolved internal links remain as non-destructive standard markdown links and log warnings.

