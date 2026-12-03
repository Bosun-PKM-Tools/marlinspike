---
id: sws-multitool-bidirectional-sync-feasibility
title: Evernote Obsidian Bidirectional Sync Feasibility
type: specification
status: active
project: sws-multitool
created_at: 2026-05-18T23:15:00Z
updated_at: 2026-05-19T14:29:00Z
tags:
  - sync
  - feasibility-spec
  - documentation
author: Alan Woodyard
---

# Bi-directional Evernote/Obsidian Feasibility Specification

> [!NOTE]
> This document originated in the legacy `projects/see-what-sticks/docs/` path and now serves as part of the core `sws-multitool` documentation set.

This document details the feasibility, mechanics, and design constraints of round-tripping notes bi-directionally between **Evernote** and **Obsidian** via our centralized intermediate **Canonical Model**.

---

## 1. Feasibility Mapping

| Element | Direct Round-Trip? | Description / Limitations |
|---|---|---|
| **Plain Text** | Yes | Decodes and recodes fully between ENML/HTML and standard GFM Markdown. |
| **Checkboxes** | Yes | Maps between `<en-todo>` and `- [ ]` / `- [x]`. |
| **Simple Tables** | Yes | Simple grid alignments translate cleanly to standard GFM Markdown pipe tables. |
| **Attachments** | Yes | Files stored inside Obsidian `attachments/` folder match resource XML metadata elements in Evernote exports. |
| **Tags** | Yes | Obsidian frontmatter `tags: List` map directly back to `<tag>` collections. |
| **Internal Links** | Yes | Evernote links (`evernote:///view/...` or `evernote.com/shard/...`) are resolved against batch ID maps during export, generating clean Obsidian Wikilinks `[[filename\|Text]]` (or collision-mitigated `[[Title_ID\|Text]]`). Unresolved internal links remain as standard non-destructive markdown links. |
| **Rich Styling** | No | Evernote inline styling (`font-size`, `color`, `background`) is stripped during Markdown conversion. Re-exporting would result in plain text without those styles. |
| **Obsidian Admonitions** | Partial | Admonitions/Callouts (`> [!info]`) translate back to styled quote blocks in Evernote since ENML does not natively support callout components. |

---

## 2. Round-Trip Architecture Map

```mermaid
sequenceDiagram
    participant E as Evernote (.enex)
    participant C as Canonical Note Model
    participant O as Obsidian (.md)
    
    Note over E,O: Import Flow
    E ->> C: Importer Parses ENML, metadata & attachments
    C ->> O: Exporter formats GFM markdown & saves attachments
    
    Note over E,O: Export Flow (Future Implementation)
    O ->> C: Parser reads GFM content, frontmatter & local attachments
    C ->> E: Exporter compiles ENML note schema & wraps attachments in XML Base64
```

---

## 3. Exporter Blueprint: Obsidian $\rightarrow$ Canonical $\rightarrow$ Evernote

An eventual `ObsidianExporter` script would achieve the following sequential phases:

### Phase 1: Ingestion & Parser
*   Reads individual `.md` files in the vault.
*   Parses frontmatter (YAML block) to extract the canonical note ID (the `id: <value>` property), system tags, created/updated timestamps, and dynamic properties.
*   Converts wikilinks `[[WikiLink]]` and image embeds `![[embed.png]]` back into standardized internal links and media references.

### Phase 2: Markdown $\rightarrow$ ENML Compiler
*   Translates Markdown elements back to basic XHTML tags:
    *   Lists $\rightarrow$ `<ul>` / `<li>`.
    *   Checkboxes $\rightarrow$ `<en-todo checked="true"/>` / `<en-todo checked="false"/>`.
    *   Fenced blocks $\rightarrow$ `<en-codeblock>` wrapped in style wrappers.
    *   Images $\rightarrow$ `<en-media>` with matching resource MD5 hashes.
*   Generates an XML element wrapper containing note titles, tags, and timestamps.

### Phase 3: Attachment Assembly
*   Finds all embedded file dependencies under the local note directory or root `attachments/` directory.
*   Loads raw binary data, computes MD5 hashes, base64 encodes the data, and outputs `<resource>` blocks inside the target ENEX XML document.
