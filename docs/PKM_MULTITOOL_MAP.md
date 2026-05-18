# PKM Multitool Conceptual Hub & Adapter Map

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

### 1. Evernote Importer (`evernote.py`)
*   **Role**: XML Reader & Transformer.
*   **Job**: Parses tags, ENML content, and base64 attachments. Strips non-standard styling, isolates embedded inline SVGs, and maps notes to solopreneur lane prefixes.

### 2. Obsidian Exporter (`obsidian.py`)
*   **Role**: GFM Writer.
*   **Job**: Compiles YAML frontmatter metadata block, creates folders dynamically per note inside `attachments/notes/<note-id>/`, and downscales large raster graphics.

### 3. Airtable Mock Adapter (`airtable_poc.py`)
*   **Role**: Structured Database Adapter.
*   **Job**: Translates raw database row cells (excitement scores, niches, categories) directly into canonical notes to support instant syncing into our 3D Opportunity Scatter plot visualizer.
