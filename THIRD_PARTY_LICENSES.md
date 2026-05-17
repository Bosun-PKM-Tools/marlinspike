# Third-Party Licenses & Provenance Notice
> **Repository: see-what-sticks**

This repository is developed in accordance with the strict ethical, legal, and licensing standards of the **STAX Solopreneur Command Center**.

---

## 📜 1. Package Dependencies

The following external dependencies are utilized by the converter script. All dependencies carry commercially compatible, permissive open-source licenses:

*   **`markdownify`** (`v1.2.2`): MIT License (Permissive).
*   **`python-dateutil`** (`v2.9.0`): Dual Licensed (BSD-3-Clause or Apache-2.0) (Permissive).
*   **`lxml`** (`v6.1.0`): BSD-3-Clause (Permissive).
*   **`beautifulsoup4`** (`v4.13.5`): MIT License (Permissive, dependency of `markdownify`).

---

## 📂 2. Originality & Clean-Room Provenance

*   **Code Base**: The core conversion logic in `enex2obsidian.py` is an original implementation designed from first-principles to map Evernote ENML schema tags directly to Obsidian-compliant Markdown syntax. No proprietary, closed-source, or non-licensed competitor code has been referenced or immitated.
*   **Property Mapping**: Normalization of titles, tags, tasks, attachments, and internal links relies strictly on public standard formatting specifications.

---

## 🧪 3. Test Fixture Provenance

### Synthetic `Photography Notes.enex` Fixture
*   **Location**: `sample/Photography Notes.enex`
*   **Provenance**: 100% synthetically generated from scratch via `make_sample.py`.
*   **Content Audit**:
    *   Composed entirely of fictional rocket photography logs, checklists, tables, and stubs designed strictly to verify parsing boundary performance.
    *   Contains zero real personal data, private notes, or third-party copyrighted material.
    *   The embedded base64 assets (`sample-frame.png` and `nasa-press-site-map.pdf`) are minimal synthetic byte arrays generated dynamically by code.
*   **License**: Public Domain / CC0 Equivalent (Freely redistributable and reusable for testing).
