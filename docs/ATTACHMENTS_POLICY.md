---
id: sws-multitool-attachments-policy
title: Attachment Storage & Downscaling Policy
type: policy
status: active
project: sws-multitool
created_at: 2026-05-18T23:15:00Z
updated_at: 2026-05-19T14:29:00Z
tags:
  - attachments
  - policy
  - documentation
---

# See What Sticks Attachment Storage & Downscaling Policy

> [!NOTE]
> This document originated in the legacy `projects/see-what-sticks/docs/` path and now serves as part of the core `sws-multitool` documentation set.

This document defines the architectural policy, structures, and optimization workflows for binary assets processed by the PKM Multitool (`see-what-sticks`).

---

## 1. Vault Directory Structure

All binary note dependencies (images, vectors, PDFs) are normalized inside a strict sub-directory hierarchy within the Obsidian vault:

```
[Vault Root]/
└── attachments/
    └── notes/
        └── [Sanitized Note ID]/
            ├── image.png
            ├── diagram.svg
            └── paper.pdf
```

*   **Rationale**: Prevents a flat global attachments directory which causes naming collisions, files clogging the workspace, and orphaned asset cleanup issues.

---

## 2. Media Categorization Matrix

| MIME Type | Canonical Class | Output File Extension | Downscaling eligible? |
|---|---|---|---|
| `image/png` | `raster` | `.png` | Yes (when enabled) |
| `image/jpeg` | `raster` | `.jpg` / `.jpeg` | Yes (when enabled) |
| `image/gif` | `raster` | `.gif` | No |
| `image/webp` | `raster` | `.webp` | Yes (when enabled) |
| `image/svg+xml` | `svg` | `.svg` | No (Vector format) |
| `application/pdf` | `pdf` | `.pdf` | No |
| `*` | `binary` | `.bin` / fallback | No |

---

## 3. Downscaling & Compression Policy

To optimize disk storage and note rendering performance within Obsidian, the multitool implements an optional image downscaling step:

*   **Downscaling Target**: If `compress_images` configuration setting (or CLI flag `--compress-images`) is enabled, any raster image with a dimension larger than **1500px** on its longest side is scaled down.
*   **Scale Method**: Utilizes high-quality **LANCZOS** interpolation via Pillow.
*   **Compression Quality**: Saves downscaled JPG/PNG copies using a target quality index of **85%** to achieve a massive file size reduction with zero perceptible degradation.
*   **Default Behavior**: Original full-fidelity raw bytes are written intact unless compression is explicitly toggled by user configuration.
