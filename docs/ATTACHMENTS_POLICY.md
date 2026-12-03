---
id: sws-multitool-attachments-policy
title: Attachment Storage & Downscaling Policy
type: policy
status: active
project: sws-multitool
created_at: 2026-05-18T23:15:00Z
updated_at: 2026-05-19T20:10:00Z
tags:
  - attachments
  - policy
  - documentation
author: Alan Woodyard
---

# sws-multitool Attachment Storage & Downscaling Policy v1.1

> [!NOTE]
> This document defines the active architectural policy, file normalization structures, and transformation workflows for binary assets processed by the PKM Multitool (`sws-multitool`).

---

## 1. Vault Directory Structure

All binary note dependencies (images, vectors, PDFs) are isolated inside a sub-directory hierarchy within the Obsidian vault:

```
[Vault Root]/
└── attachments/
    └── notes/
        └── [Sanitized Note ID]/
            ├── image.png
            ├── diagram.svg
            └── paper.pdf
```

*   **Design Decision**: Prevents a flat global attachments directory, avoiding global naming collisions in the filesystem and simplifying the deletion/cleanup of orphaned assets.

---

## 2. Media Categorization Matrix

| MIME Type | Canonical Class | Output File Extension | Downscaling Eligible? |
|---|---|---|---|
| `image/png` | `raster` | `.png` | Yes (when enabled) |
| `image/jpeg` | `raster` | `.jpg` / `.jpeg` | Yes (when enabled) |
| `image/gif` | `raster` | `.gif` | No (returned unmodified) |
| `image/webp` | `raster` | `.webp` | Yes (when enabled) |
| `image/svg+xml` | `svg` | `.svg` | No (Vector format) |
| `application/pdf` | `pdf` | `.pdf` | No |
| `*` | `binary` | `.bin` / fallback | No |

---

## 3. Downscaling & Compression Policy

To optimize disk storage and note rendering performance within Obsidian, the multitool implements an optional image downscaling step:

*   **Downscaling Trigger**: If the `compress_images` flag is enabled (via configuration or CLI `--compress`), any raster image with a dimension larger than **1500px** on its longest side is scaled down.
*   **Scale Method**: Utilizes high-quality **LANCZOS** interpolation via Pillow.
*   **Compression Quality**: Saves downscaled JPG/PNG copies using a target quality index of **85%**.
*   **GIF & Animation Immunity**: GIFs are excluded from compression. Even if the `--compress` flag is toggled, GIF format files are written completely unmodified to avoid flattening multi-frame animations.
*   **Default Behavior**: Original full-fidelity raw bytes are written intact unless compression is explicitly toggled by user configuration.

---

## 4. Extraction & Processing Logic

### 4.1 SVG Vector Graphics
*   **Inline SVG Extraction**: During Evernote ENEX import, raw `<svg>` tags in note content are matched. If they form valid XML, they are extracted from the note body, saved as discrete files (`vector_extract_N.svg`), and replaced with an Obsidian wikilink embed `![[vector_extract_N.svg]]`.
*   **Malformed SVGs**: If an inline `<svg>` tag fails XML parsing, it is not extracted; it remains inline in the markdown body as raw HTML to prevent data loss.

### 4.2 Non-Image Binaries & PDFs
*   **Preservation**: PDF files and other binary assets are imported from base64, registered under the `CanonicalAttachment` class, and exported to the note directory.
*   **Wikilinks**: Rendered as non-embed wikilinks `[[filename.pdf]]` in the note markdown body.

---

## 5. Fidelity, Round-tripping & Limitations

*   **No Cross-Note Deduplication**: Identical attachments across different notes are written to their respective `<note-id>` directories. Global cross-note deduplication of storage is not supported.
*   **Wikilink Resolution Warning**: Generated markdown files reference attachments using Obsidian wikilinks (`![[filename]]` / `[[filename]]`). Because these do not include the full subfolder path, Obsidian globally resolves them. If two notes contain attachments with the identical base filename (e.g. `vector_extract_1.svg`), resolving display ambiguity depends on Obsidian's internal link settings.
*   **Note-Title Collision Protection**: If two notes share the exact same title, the first note is exported to `[Sanitized Title].md` and subsequent notes are written to `[Sanitized Title]_[Note ID].md`. This prevents notes from overwriting each other, while preserving idempotency during re-exports.
*   **Encrypted Blocks**: Encrypted Evernote blocks (`<en-crypt>`) are converted to standard warning callouts displaying the cipher metadata. Decryption of contents is not supported.
*   **Non-Previewable Binaries**: Non-image binaries are saved but cannot be previewed within the note body (they are linked for download/open-external behavior).
