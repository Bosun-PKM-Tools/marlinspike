# See What Sticks - Super-Table Spec Companion

This companion document explains how the mappings inside [`super_table_spec.json`](file:///c:/Users/aewoo/Desktop/Antigravity%20Workspace/stax/projects/see-what-sticks/docs/super_table_spec.json) function to translate Evernote metadata and rich markup into standardized Obsidian Markdown formatting via the core **Canonical Model**.

---

## Mappings Overview

1.  **Strict Metadata Preservation**:
    *   Evernote `<title>`, `<created>`, and `<updated>` properties parse into `CanonicalNote` required attributes, outputting cleanly inside the frontmatter.
    *   Properties like `author` and `source-url` fall into dynamic `properties` maps, serialized as standard frontmatter attributes.
2.  **Taxonomy Integration**:
    *   Evernote `<tag>` elements translate to canonical `tags` after sanitizing spaces to hyphens (e.g. `rocket launches` $\rightarrow$ `rocket-launches`).
3.  **Evernote tag conversions**:
    *   `<en-todo>` maps to `- [ ]` (or `- [x]` if the tag has `checked="true"` attribute).
    *   `<en-codeblock>` maps to Obsidian code fences using configurable languages.
    *   `<en-crypt>` maps to standard Obsidian admonition/callout blocks containing the encrypted block hint and raw base64 cipher data.
    *   `<en-media>` parses inline attachments by checking Evernote's reference MD5 hash, finding the resource element, hashing the base64 data, and embedding a Wikilink representation (`![[filename.png]]` or `[[filename.pdf]]`).
4.  **Inline SVG vectors**:
    *   Recognizes raw XML/HTML SVG elements, extracts them to discrete attachments, and embeds standard Markdown image references to minimize note bloat.
