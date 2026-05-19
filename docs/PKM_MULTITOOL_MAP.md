---
id: sws-multitool-conceptual-hub-map
title: PKM Multitool Conceptual Hub and Adapter Map
type: documentation
status: active
project: sws-multitool
created_at: 2026-05-18T23:15:00Z
updated_at: 2026-05-19T14:29:00Z
tags:
  - hub
  - map
  - documentation
---

# PKM Multitool Conceptual Hub & Adapter Map

> [!NOTE]
> This document originated in the legacy `projects/see-what-sticks/docs/` path and now serves as part of the core `sws-multitool` documentation set.

```
                  +-----------------------+
                  |  Evernote (.enex XML) |
                  +-----------------------+
                              |
                              |  (evernote.py Importer)
                              v
   +-----------------------------------------------------+
   |                 CANONICAL DATA HUB                  |
   |                                                     |
   |  * note_id, title, GFM body, created/updated dates  |
   |  * attachments list (filename, mime, base64 data)   |
   |  * dynamic properties & solopreneur lane category   |
   +-----------------------------------------------------+
          /                   |                   \
         /                    |                    \
        / (obsidian.py)       | (airtable_poc.py)   \ (Future Adapter)
       v                      v                      v
+--------------+     +------------------+     +---------------+
|   Obsidian   |     |  Airtable Mock   |     |  Git-Backed   |
|  Markdown    |     |    JSON Rows     |     |   Markdown    |
+--------------+     +------------------+     +---------------+
```

---

## 🛠️ Operational Adapter Roles

### 1. Evernote Importer ([evernote.py](file:///C:/Users/aewoo/Desktop/Repos/sws-multitool/src/sws/importers/evernote.py))
*   **Role**: XML Reader & Transformer.
*   **Job**: Parses tags, ENML content, and base64 attachments. Strips non-standard styling, isolates embedded inline SVGs, and maps notes to solopreneur lane prefixes.

### 2. Obsidian Exporter ([obsidian.py](file:///C:/Users/aewoo/Desktop/Repos/sws-multitool/src/sws/exporters/obsidian.py))
*   **Role**: GFM Writer.
*   **Job**: Compiles YAML frontmatter metadata block, creates folders dynamically per note inside `attachments/notes/<note-id>/`, and downscales large raster graphics.

### 3. Airtable Mock Adapter ([airtable_poc.py](file:///C:/Users/aewoo/Desktop/Repos/sws-multitool/src/sws/adapters/airtable_poc.py))
*   **Role**: Structured Database Adapter.
*   **Job**: Translates raw database row cells (excitement scores, niches, categories) directly into canonical notes to support instant syncing into our 3D Opportunity Scatter plot visualizer.
