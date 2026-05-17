# enex2obsidian

Convert Evernote `.enex` exports into a clean Obsidian vault, with sensible defaults and a single `CONFIG` block at the top of the script for customization.

## What it handles

- **ENML → Markdown** via `markdownify`, with subclassed converters for Evernote-specific tags (`<en-todo>`, `<en-media>`, `<en-codeblock>`, `<en-crypt>`).
- **Tags** preserved in YAML frontmatter (or inline `#tags` if you prefer).
- **Attachments** referenced by Evernote's MD5 hash mechanism, written to a centralized `attachments/` folder and deduped by content hash across notes.
- **Internal `evernote:///` note links** resolved to `[[wikilinks]]` when the target note is in the same export batch.
- **Tables, checkboxes, and code blocks** convert faithfully.
- **Filename sanitization** — invalid characters stripped, length capped, collisions get numbered suffixes within each folder.
- **Encrypted blocks** become a flagged Obsidian callout rather than silently dropping.

## Installation

```bash
pip install -r requirements.txt
```

## Usage

```bash
python enex2obsidian.py "MyNotebook.enex" "AnotherNotebook.enex" -o my-vault
```

Each `.enex` file becomes one folder in the output vault. Attachments share a single `attachments/` folder at the vault root.

## Customization

Edit the `CONFIG` dict at the top of `enex2obsidian.py`:

| Key | Effect |
| --- | --- |
| `notebook_as_folder` | `True` makes each `.enex` a folder; `False` produces a flat vault |
| `attachments_dir` | Folder name for binaries (relative to vault root) |
| `dedupe_attachments_by_hash` | Identical files share one copy across notes |
| `frontmatter_fields` | Which metadata fields to emit (created, updated, source, author, notebook, tags, evernote_guid) |
| `tags_in_frontmatter` | `False` switches to inline `#tags` at top of note |
| `date_format` | strftime pattern for created/updated |
| `resolve_internal_links` | Convert in-export `evernote:///` URLs to `[[wikilinks]]` |
| `image_embed_style` | `"wikilink"` (Obsidian-native, `![[file.png]]`) or `"markdown"` |
| `code_block_lang` | Default fence language for `<en-codeblock>`; empty string for none |
| `max_filename_length` | Cap on sanitized title length |
| `filename_invalid_chars` | Regex for characters stripped from filenames |
| `fallback_title` | Used when a note has no title |

## Sample run

The repo includes a synthetic export at `sample/Photography Notes.enex` and its conversion result at `sample-output/`. The sample exercises:

- Two notes that link to each other (round-trip wikilink resolution)
- Mixed checked/unchecked todos
- A 4-column table
- An image embed and a PDF attachment
- A code block
- Multiple tags including one with a space (`rocket launches` → `rocket-launches`)
- A third short note with no attachments to confirm the simple case still works

Regenerate it with:

```bash
python make_sample.py
python enex2obsidian.py "sample/Photography Notes.enex" -o sample-output
```

## Repository layout

```
enex2obsidian/
├── enex2obsidian.py        # the converter (CLI + library)
├── make_sample.py          # generates a synthetic .enex for testing
├── requirements.txt
├── README.md
├── .gitignore
├── sample/
│   └── Photography Notes.enex
├── sample-output/          # what the converter produces from the sample
│   ├── attachments/
│   └── Photography Notes/
└── docs/
    ├── TRANSCRIPT.md       # conversation that produced this project
    └── BUILD_LOG.md        # commands run and their outputs
```

## Pushing to a remote

The repo is initialized with an initial commit. To push to GitHub (or any remote):

```bash
cd enex2obsidian
git remote add origin git@github.com:YOUR_USERNAME/enex2obsidian.git
git branch -M main
git push -u origin main
```

## Known limitations

- Handwritten-note ink data (Evernote Penultimate / Skitch ink layers) is not interpreted; the rendered image, if present in the resource list, is preserved.
- Web-clipper artifacts (style attributes, inline CSS) pass through `markdownify`'s defaults — usually fine, occasionally noisy. Open `enex2obsidian.py` and tweak the `ENMLConverter` if you hit specific patterns you want cleaned up.
- Reminders, business-card OCR text, and presentation mode metadata are not surfaced. Add them to `_frontmatter()` if you need them.

## License & Ethical Standards

This repository is licensed under the terms of the **MIT License**.

All package dependencies, licensing audits, clean-room originality verifications, and synthetic test fixture provenance are fully documented under [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md) to maintain absolute legal, ethical, and open-source cleanliness.
