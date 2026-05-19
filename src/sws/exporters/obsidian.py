import re
import os
import logging
from pathlib import Path
from typing import Dict, List
from markdownify import MarkdownConverter

from sws.canonical.models import CanonicalNote
from sws.attachments import process_attachment

logger = logging.getLogger("sws.exporters.obsidian")

class ENMLConverter(MarkdownConverter):
    """Subclass of MarkdownConverter to parse Evernote/ENML tags."""
    
    def __init__(self, note: CanonicalNote, **opts):
        super().__init__(**opts)
        self.note = note
        self.note_attachments = {a.md5: a for a in note.attachments}
        
    def convert_en_todo(self, el, text, parent_tags):
        checked = (el.get("checked", "false").lower() == "true")
        box = "- [x]" if checked else "- [ ]"
        return f"{box} "
        
    def convert_en_media(self, el, text, parent_tags):
        md5 = el.get("hash")
        if not md5 or md5 not in self.note_attachments:
            return ""
        attachment = self.note_attachments[md5]
        is_image = (el.get("type", "").startswith("image/") or 
                    attachment.mime_type.startswith("image/"))
                    
        # Always use standard Obsidian wikilink style
        filename = attachment.filename
        embed = f"![[{filename}]]" if is_image else f"[[{filename}]]"
        return f"\n\n{embed}\n\n"
        
    def convert_en_codeblock(self, el, text, parent_tags):
        return f"\n```\n{text.strip()}\n```\n"
        
    def convert_en_crypt(self, el, text, parent_tags):
        cipher = el.get("cipher", "")
        hint = el.get("hint", "")
        return f"\n> [!warning] Encrypted Evernote Block\n> **Hint**: {hint}\n> **Cipher**: {cipher[:40]}...\n\n"
        
    def convert_div(self, el, text, parent_tags):
        text = text.strip()
        return f"{text}\n\n" if text else "\n"

def sanitize_filename(title: str) -> str:
    # Strip invalid filesystem characters
    invalid = r'[<>:"/\\|?*\x00-\x1f]'
    sanitized = re.sub(invalid, "", title).strip()
    return sanitized[:80] if sanitized else "Untitled Note"

def export_note_to_obsidian(vault_root: str, note: CanonicalNote, compress_images: bool = False) -> Path:
    """
    Renders CanonicalNote body and metadata into an Obsidian vault file.
    Writes all attachments to their relative folder.
    """
    os.makedirs(vault_root, exist_ok=True)
    
    # 1. Process attachments
    for attachment in note.attachments:
        process_attachment(vault_root, note.id, attachment, compress_images=compress_images)
        
    # 2. Convert ENML body to Markdown
    content = note.body or ""
    # Strip DOCTYPE and wrappers
    content = re.sub(r"<\?xml[^?]*\?>", "", content)
    content = re.sub(r"<!DOCTYPE[^>]*>", "", content)
    content = re.sub(r"</?en-note[^>]*>", "", content)
    
    converter = ENMLConverter(note=note, heading_style="ATX", bullets="-")
    body_md = converter.convert(content)
    
    # Collapse blank lines in checklists
    body_md = re.sub(r"(- \[[ x]\] [^\n]*)\n\s*\n(?=- \[[ x]\])", r"\1\n", body_md)
    body_md = re.sub(r"\n{3,}", "\n\n", body_md).strip()
    
    # 3. Build Frontmatter
    frontmatter = [
        "---",
        f"id: {note.id}",
        f"title: {note.title}",
        f"created: {note.created_at}",
        f"updated: {note.updated_at}",
        f"source_system: {note.source_system}",
    ]
    if note.lane:
        frontmatter.append(f"lane: {note.lane}")
    if note.tags:
        # Sanitize spaces in tags to hyphens
        sanitized_tags = [t.replace(" ", "-") for t in note.tags]
        frontmatter.append(f"tags: {sanitized_tags}")
        
    for k, prop in note.properties.items():
        frontmatter.append(f"{k}: {prop.value}")
    frontmatter.append("---\n")
    
    final_content = "\n".join(frontmatter) + body_md + "\n"
    
    # 4. Write note file
    note_filename = f"{sanitize_filename(note.title)}.md"
    note_path = Path(vault_root) / note_filename
    
    # Mitigate note-title collisions
    if note_path.exists():
        try:
            with open(note_path, "r", encoding="utf-8") as f:
                existing_content = f.read()
            match = re.search(r"^id:\s*(.+)$", existing_content, re.MULTILINE)
            if match:
                existing_id = match.group(1).strip()
                if existing_id != note.id:
                    note_filename = f"{sanitize_filename(note.title)}_{note.id}.md"
                    note_path = Path(vault_root) / note_filename
            else:
                note_filename = f"{sanitize_filename(note.title)}_{note.id}.md"
                note_path = Path(vault_root) / note_filename
        except Exception:
            note_filename = f"{sanitize_filename(note.title)}_{note.id}.md"
            note_path = Path(vault_root) / note_filename
            
    with open(note_path, "w", encoding="utf-8") as f:
        f.write(final_content)
        
    return note_path
