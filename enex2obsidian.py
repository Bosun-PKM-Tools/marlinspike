#!/usr/bin/env python3
"""
enex2obsidian.py — Convert Evernote .enex exports to an Obsidian vault.

Usage:
    python enex2obsidian.py <input.enex> [<input2.enex> ...] -o <output_vault>

Customize behavior via the CONFIG block at the top of the file.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import html
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional
from xml.etree import ElementTree as ET

from dateutil import parser as dateparser
from markdownify import MarkdownConverter

# Override default print with a Unicode-safe wrapper for Windows consoles
_original_print = print
def print(*args, **kwargs):
    file = kwargs.get("file", sys.stdout)
    sep = kwargs.get("sep", " ")
    end = kwargs.get("end", "\n")
    msg = sep.join(str(a) for a in args) + end
    try:
        file.write(msg)
        file.flush()
    except UnicodeEncodeError:
        encoding = getattr(file, "encoding", "utf-8") or "utf-8"
        encoded = msg.encode(encoding, errors="replace").decode(encoding)
        file.write(encoded)
        file.flush()

# Add src to path to import local package modules
sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))
from fid.canonical.sync_state import SyncRegistry

# ─────────────────────────────────────────────────────────────────────────────
# CONFIG — change these to customize the conversion
# ─────────────────────────────────────────────────────────────────────────────
CONFIG = {
    # Folder layout
    "notebook_as_folder": True,         # create a folder per .enex file
    "attachments_dir": "attachments",   # where files/images go (relative to vault root)
    "dedupe_attachments_by_hash": True, # identical files share one copy

    # Frontmatter
    "frontmatter_fields": [
        "created", "updated", "source", "author",
        "notebook", "tags", "evernote_guid",
    ],
    "tags_in_frontmatter": True,        # if False, tags become #inline at top of note
    "date_format": "%Y-%m-%dT%H:%M:%S", # ISO-ish; Obsidian's Dataview-friendly

    # Content conversion
    "resolve_internal_links": True,     # evernote:/// → [[wikilink]] when target is in scope
    "checkbox_style": "- [ ]",          # Obsidian standard
    "image_embed_style": "wikilink",    # "wikilink" → ![[file.png]], "markdown" → ![](path)
    "code_block_lang": "",              # default fence language for <en-codeblock>; "" = none

    # Filenames
    "max_filename_length": 80,
    "filename_invalid_chars": r'[<>:"/\\|?*\x00-\x1f]',
    "fallback_title": "Untitled Note",
}
# ─────────────────────────────────────────────────────────────────────────────


# ─────────────────────────────────────────────────────────────────────────────
# Data structures
# ─────────────────────────────────────────────────────────────────────────────
@dataclass
class Resource:
    """An attachment: image, PDF, audio, etc."""
    data: bytes
    mime: str
    filename: Optional[str]
    md5: str  # Evernote references resources by MD5 hash inside <en-media>

    @property
    def extension(self) -> str:
        if self.filename and "." in self.filename:
            return self.filename.rsplit(".", 1)[-1].lower()
        return MIME_EXT.get(self.mime, "bin")


@dataclass
class Note:
    title: str
    content_xml: str  # raw ENML body
    created: Optional[str] = None
    updated: Optional[str] = None
    source_url: Optional[str] = None
    author: Optional[str] = None
    tags: list[str] = field(default_factory=list)
    guid: Optional[str] = None
    notebook: Optional[str] = None
    resources: dict[str, Resource] = field(default_factory=dict)  # md5 → Resource


MIME_EXT = {
    "image/png": "png", "image/jpeg": "jpg", "image/jpg": "jpg",
    "image/gif": "gif", "image/webp": "webp", "image/svg+xml": "svg",
    "application/pdf": "pdf", "audio/mpeg": "mp3", "audio/wav": "wav",
    "video/mp4": "mp4", "application/zip": "zip",
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet": "xlsx",
}


# ─────────────────────────────────────────────────────────────────────────────
# .enex parsing
# ─────────────────────────────────────────────────────────────────────────────
def parse_enex(enex_path: Path) -> list[Note]:
    """Parse an .enex file into a list of Note objects."""
    tree = ET.parse(enex_path)
    root = tree.getroot()
    notebook_name = enex_path.stem

    notes: list[Note] = []
    for note_el in root.findall("note"):
        note = Note(
            title=_text(note_el, "title") or CONFIG["fallback_title"],
            content_xml=_text(note_el, "content") or "",
            created=_normalize_date(_text(note_el, "created")),
            updated=_normalize_date(_text(note_el, "updated")),
            notebook=notebook_name,
            tags=[t.text for t in note_el.findall("tag") if t.text],
        )

        # Note attributes (source URL, author, GUID, etc.)
        attrs = note_el.find("note-attributes")
        if attrs is not None:
            note.source_url = _text(attrs, "source-url")
            note.author = _text(attrs, "author")
        # GUID lives at top level in some exports
        note.guid = _text(note_el, "guid")

        # Resources (attachments)
        for res_el in note_el.findall("resource"):
            resource = _parse_resource(res_el)
            if resource:
                note.resources[resource.md5] = resource

        notes.append(note)

    return notes


def _text(el, tag: str) -> Optional[str]:
    child = el.find(tag)
    return child.text if child is not None else None


def _normalize_date(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    try:
        return dateparser.parse(raw).strftime(CONFIG["date_format"])
    except (ValueError, TypeError):
        return raw


def _parse_resource(res_el) -> Optional[Resource]:
    data_el = res_el.find("data")
    if data_el is None or not data_el.text:
        return None
    try:
        data = base64.b64decode(data_el.text)
    except Exception:
        return None

    mime = _text(res_el, "mime") or "application/octet-stream"
    md5 = hashlib.md5(data).hexdigest()

    filename = None
    res_attrs = res_el.find("resource-attributes")
    if res_attrs is not None:
        filename = _text(res_attrs, "file-name")

    return Resource(data=data, mime=mime, filename=filename, md5=md5)


# ─────────────────────────────────────────────────────────────────────────────
# ENML → Markdown
# ─────────────────────────────────────────────────────────────────────────────
class ENMLConverter(MarkdownConverter):
    """markdownify subclass that handles Evernote-specific tags."""

    def __init__(self, note: Note, attachment_paths: dict[str, str], **opts):
        super().__init__(**opts)
        self.note = note
        self.attachment_paths = attachment_paths  # md5 → vault-relative path

    def convert_en_todo(self, el, text, parent_tags):
        checked = (el.get("checked", "false").lower() == "true")
        box = "- [x]" if checked else CONFIG["checkbox_style"]
        return f"{box} "

    def convert_en_media(self, el, text, parent_tags):
        md5 = el.get("hash")
        if not md5 or md5 not in self.attachment_paths:
            return ""
        path = self.attachment_paths[md5]
        is_image = (el.get("type", "").startswith("image/"))
        if CONFIG["image_embed_style"] == "wikilink":
            filename = Path(path).name
            embed = f"![[{filename}]]" if is_image else f"[[{filename}]]"
        else:
            embed = f"![]({path})" if is_image else f"[{Path(path).name}]({path})"
        # Wrap block-level embeds so they don't glue to surrounding text
        return f"\n\n{embed}\n\n"

    def convert_en_codeblock(self, el, text, parent_tags):
        lang = CONFIG["code_block_lang"]
        return f"\n```{lang}\n{text.strip()}\n```\n"

    def convert_en_crypt(self, el, text, parent_tags):
        return "\n> [!warning] Encrypted Evernote text — could not decrypt\n\n"

    def convert_div(self, el, text, parent_tags):
        # Evernote uses <div> for line breaks; preserve them as paragraphs
        text = text.strip()
        return f"{text}\n\n" if text else "\n"


def render_markdown(note: Note, attachment_paths: dict[str, str],
                    note_index: dict[str, str]) -> str:
    """Render a note's body as Markdown, plus YAML frontmatter."""
    content = note.content_xml or ""
    # Strip the en-note wrapper and DOCTYPE
    content = re.sub(r"<\?xml[^?]*\?>", "", content)
    content = re.sub(r"<!DOCTYPE[^>]*>", "", content)
    content = re.sub(r"</?en-note[^>]*>", "", content)

    # Resolve internal evernote:/// links to wikilinks where possible
    if CONFIG["resolve_internal_links"]:
        content = _resolve_internal_links(content, note_index)

    converter = ENMLConverter(
        note=note,
        attachment_paths=attachment_paths,
        heading_style="ATX",
        bullets="-",
        code_language=CONFIG["code_block_lang"],
    )
    body_md = converter.convert(content)

    # Collapse blank lines between consecutive checkbox items
    body_md = re.sub(
        r"(- \[[ x]\] [^\n]*)\n\s*\n(?=- \[[ x]\])",
        r"\1\n",
        body_md,
    )

    # Collapse excessive blank lines
    body_md = re.sub(r"\n{3,}", "\n\n", body_md).strip()

    return _frontmatter(note) + "\n" + body_md + "\n"


def _resolve_internal_links(html_str: str, note_index: dict[str, str]) -> str:
    """Replace <a href="evernote:///view/...GUID/..."> with [[Title]] wikilinks."""
    pattern = re.compile(
        r'<a[^>]+href="evernote:///[^"]*?/([0-9a-f-]{36})/[^"]*?"[^>]*>(.*?)</a>',
        re.IGNORECASE | re.DOTALL,
    )

    def replace(match):
        guid = match.group(1)
        link_text = re.sub(r"<[^>]+>", "", match.group(2)).strip()
        if guid in note_index:
            target_title = note_index[guid]
            if link_text and link_text != target_title:
                return f"[[{target_title}|{link_text}]]"
            return f"[[{target_title}]]"
        return match.group(0)  # leave unresolved links alone

    return pattern.sub(replace, html_str)


def _frontmatter(note: Note) -> str:
    fields = CONFIG["frontmatter_fields"]
    lines = ["---"]
    if "created" in fields and note.created:
        lines.append(f"created: {note.created}")
    if "updated" in fields and note.updated:
        lines.append(f"updated: {note.updated}")
    if "source" in fields and note.source_url:
        lines.append(f"source: {note.source_url}")
    if "author" in fields and note.author:
        lines.append(f"author: {note.author}")
    if "notebook" in fields and note.notebook:
        lines.append(f"notebook: {note.notebook}")
    if "evernote_guid" in fields and note.guid:
        lines.append(f"evernote_guid: {note.guid}")
    if "tags" in fields and note.tags and CONFIG["tags_in_frontmatter"]:
        lines.append("tags:")
        for tag in note.tags:
            safe = tag.replace(" ", "-")
            lines.append(f"  - {safe}")
    lines.append("---")

    if note.tags and not CONFIG["tags_in_frontmatter"]:
        inline_tags = " ".join(f"#{t.replace(' ', '-')}" for t in note.tags)
        lines.append("")
        lines.append(inline_tags)

    return "\n".join(lines)


# ─────────────────────────────────────────────────────────────────────────────
# File system writing
# ─────────────────────────────────────────────────────────────────────────────
def safe_filename(title: str, used: set[str]) -> str:
    """Sanitize and dedupe filenames within a folder."""
    name = re.sub(CONFIG["filename_invalid_chars"], "", title).strip()
    name = re.sub(r"\s+", " ", name)
    if not name:
        name = CONFIG["fallback_title"]
    if len(name) > CONFIG["max_filename_length"]:
        name = name[: CONFIG["max_filename_length"]].rstrip()

    candidate = name
    counter = 2
    while candidate.lower() in used:
        candidate = f"{name} ({counter})"
        counter += 1
    used.add(candidate.lower())
    return candidate


def sha256_of_file(path: Path) -> str:
    """Helper to calculate SHA256 of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def write_attachments(notes: list[Note], vault_root: Path) -> dict[str, str]:
    """Write all unique resources to the attachments folder. Returns md5 → path."""
    att_dir = vault_root / CONFIG["attachments_dir"]
    att_dir.mkdir(parents=True, exist_ok=True)
    md5_to_path: dict[str, str] = {}

    for note in notes:
        for md5, res in note.resources.items():
            if md5 in md5_to_path and CONFIG["dedupe_attachments_by_hash"]:
                continue
            base = res.filename or f"{md5}.{res.extension}"
            base = re.sub(CONFIG["filename_invalid_chars"], "_", base)
            target = att_dir / base
            # Avoid clobbering different files with the same name
            if target.exists() and target.stat().st_size != len(res.data):
                stem, ext = os.path.splitext(base)
                target = att_dir / f"{stem}-{md5[:8]}{ext}"
            
            # Atomic Write: Write to temp file then replace target
            temp_target = target.with_suffix(target.suffix + ".tmp")
            temp_target.write_bytes(res.data)
            if target.exists():
                os.replace(str(temp_target), str(target))
            else:
                temp_target.rename(target)

            md5_to_path[md5] = f"{CONFIG['attachments_dir']}/{target.name}"

    return md5_to_path


def write_vault(notes: list[Note], output_dir: Path) -> dict[str, int]:
    """Write all notes and attachments. Returns stats."""
    output_dir.mkdir(parents=True, exist_ok=True)

    md5_to_path = write_attachments(notes, output_dir)
    note_index = {n.guid: n.title for n in notes if n.guid}

    stats = {"notes": 0, "attachments": len(md5_to_path), "notebooks": 0}
    used_per_folder: dict[Path, set[str]] = {}

    for note in notes:
        folder = output_dir
        if CONFIG["notebook_as_folder"] and note.notebook:
            folder = output_dir / note.notebook
            folder.mkdir(parents=True, exist_ok=True)

        used = used_per_folder.setdefault(folder, set())
        filename = safe_filename(note.title, used) + ".md"
        path = folder / filename

        markdown = render_markdown(note, md5_to_path, note_index)
        
        # Atomic Write: Write to temp file then replace path
        temp_path = path.with_suffix(path.suffix + ".tmp")
        temp_path.write_text(markdown, encoding="utf-8")
        if path.exists():
            os.replace(str(temp_path), str(path))
        else:
            temp_path.rename(path)

        stats["notes"] += 1

    stats["notebooks"] = len(used_per_folder)
    return stats


# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────
def main():
    ap = argparse.ArgumentParser(description="Convert Evernote .enex to Obsidian vault")
    ap.add_argument("inputs", nargs="+", type=Path, help=".enex files")
    ap.add_argument("-o", "--output", type=Path, required=True, help="output vault dir")
    ap.add_argument("--db", type=Path, default=None, help="path to SQLite database for sync state")
    args = ap.parse_args()

    db_path = args.db
    registry = None
    if db_path:
        registry = SyncRegistry(str(db_path))

    all_notes: list[Note] = []
    skipped_files = []
    
    for enex in args.inputs:
        if not enex.exists():
            print(f"⚠️  skipping missing: {enex}", file=sys.stderr)
            continue
            
        enex_hash = sha256_of_file(enex)
        
        # Check if already processed
        if registry and registry.is_processed(enex, enex_hash):
            print(f"⏭️  {enex.name} is already fully synced. Skipping.")
            skipped_files.append(enex)
            continue
            
        # Check last processed note guid checkpoint
        last_processed = None
        if registry:
            last_processed = registry.get_last_processed(enex)
            
        notes = parse_enex(enex)
        
        if last_processed:
            print(f"🔄 Resuming {enex.name} from checkpoint node: {last_processed}")
            filtered_notes = []
            found_checkpoint = False
            for note in notes:
                if found_checkpoint:
                    filtered_notes.append(note)
                elif note.guid == last_processed:
                    found_checkpoint = True
            
            if found_checkpoint:
                notes = filtered_notes
            else:
                print(f"⚠️ Checkpoint node {last_processed} not found in ENEX. Reprocessing entire file.")
                
        print(f"📓 {enex.name}: parsed {len(notes)} notes")
        all_notes.extend(notes)

    if not all_notes:
        if skipped_files:
            print("All input files are already fully synced. Exiting.")
            sys.exit(0)
        print("No notes found. Exiting.", file=sys.stderr)
        sys.exit(1)

    stats = write_vault(all_notes, args.output)
    print(f"✅ Wrote {stats['notes']} notes across {stats['notebooks']} notebooks "
          f"+ {stats['attachments']} attachments → {args.output}")

    # Commit checkpoints to registry upon successful write
    if registry:
        for enex in args.inputs:
            if enex.exists() and enex not in skipped_files:
                enex_hash = sha256_of_file(enex)
                notes = parse_enex(enex)
                last_guid = notes[-1].guid if notes else None
                registry.update_state(enex, enex_hash, last_guid, "completed")
                print(f"💾 Checkpointed sync status for {enex.name} as completed.")


if __name__ == "__main__":
    main()
