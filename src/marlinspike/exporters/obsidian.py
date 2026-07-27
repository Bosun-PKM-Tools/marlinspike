import re
import os
import logging
from pathlib import Path
from typing import Dict, List, Optional
from markdownify import MarkdownConverter

from marlinspike.canonical.models import CanonicalNote
from marlinspike.attachments import process_attachment

logger = logging.getLogger("marlinspike.exporters.obsidian")

def extract_evernote_guid(href: str) -> Optional[str]:
    if not href:
        return None
    # 1. evernote:///view/[userId]/[shardId]/[noteGuid]/[noteGuid]/
    m1 = re.search(r'evernote:///view/[^/]+/[^/]+/([a-zA-Z0-9\-]+)', href)
    if m1:
        return m1.group(1)
    # 2. https://www.evernote.com/shard/[shardId]/nl/[userId]/[noteGuid]/
    m2 = re.search(r'evernote\.com/shard/[^/]+/nl/[^/]+/([a-zA-Z0-9\-]+)', href)
    if m2:
        return m2.group(1)
    return None

class ENMLConverter(MarkdownConverter):
    """Subclass of MarkdownConverter to parse Evernote/ENML tags."""
    
    def __init__(self, note: CanonicalNote, id_map: Dict[str, str] = None, **opts):
        super().__init__(**opts)
        self.note = note
        self.note_attachments = {a.md5: a for a in note.attachments}
        self.id_map = id_map or {}
        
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

    def convert_a(self, el, text, parent_tags):
        href = el.get("href", "")
        guid = extract_evernote_guid(href)
        if guid:
            if guid in self.id_map:
                target_filename = self.id_map[guid]
                # Format as Wikilink
                if text and text.strip():
                    if text.strip() == target_filename:
                        return f"[[{target_filename}]]"
                    return f"[[{target_filename}|{text}]]"
                return f"[[{target_filename}]]"
            else:
                logger.warning(f"Unresolved internal link in note {self.note.id}: {href} (GUID: {guid})")
                
        return super().convert_a(el, text, parent_tags)

def sanitize_filename(title: str) -> str:
    # Strip invalid filesystem characters
    invalid = r'[<>:"/\\|?*\x00-\x1f]'
    sanitized = re.sub(invalid, "", title).strip()
    return sanitized[:80] if sanitized else "Untitled Note"

def build_id_to_filename_map(vault_root: str, notes: List[CanonicalNote]) -> Dict[str, str]:
    """
    Pre-computes the target filename (without .md extension) for all notes in the batch,
    taking into account title-collision mitigation (both within the batch and on disk).
    """
    id_map = {}
    used_filenames = set()
    
    # Pre-populate disk-based notes to respect existing notes in vault
    existing_notes_on_disk = {}
    vault_path = Path(vault_root)
    if vault_path.exists():
        for file in vault_path.glob("*.md"):
            try:
                with open(file, "r", encoding="utf-8") as f:
                    content = f.read()
                match = re.search(r"^id:\s*(.+)$", content, re.MULTILINE)
                if match:
                    note_id = match.group(1).strip()
                    existing_notes_on_disk[file.name] = note_id
            except Exception:
                pass

    for note in notes:
        sanitized = sanitize_filename(note.title)
        filename = f"{sanitized}.md"
        
        # Check collision with existing disk files
        collision = False
        if filename in existing_notes_on_disk:
            if existing_notes_on_disk[filename] != note.id:
                collision = True
        
        # Check collision with already processed notes in this batch
        if filename in used_filenames:
            collision = True
            
        if collision:
            filename = f"{sanitized}_{note.id}.md"
            
        used_filenames.add(filename)
        id_map[note.id] = filename[:-3] # Remove '.md'
        
    return id_map

def export_note_to_obsidian(vault_root: str, note: CanonicalNote, compress_images: bool = False, id_map: Dict[str, str] = None) -> Path:
    """
    Renders CanonicalNote body and metadata into an Obsidian vault file.
    Writes all attachments to their relative folder.
    """
    os.makedirs(vault_root, exist_ok=True)
    
    # 1. Process attachments
    for attachment in note.attachments:
        process_attachment(vault_root, note.id, attachment, compress_images=compress_images)
        
    # 2. Convert ENML body to Markdown (only for evernote source)
    content = note.body or ""
    if note.source_system == "evernote":
        # Strip DOCTYPE and wrappers
        content = re.sub(r"<\?xml[^?]*\?>", "", content)
        content = re.sub(r"<!DOCTYPE[^>]*>", "", content)
        content = re.sub(r"</?en-note[^>]*>", "", content)
        
        converter = ENMLConverter(note=note, id_map=id_map, heading_style="ATX", bullets="-")
        body_md = converter.convert(content)
    else:
        body_md = content
    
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
    if id_map and note.id in id_map:
        note_filename = f"{id_map[note.id]}.md"
        note_path = Path(vault_root) / note_filename
    else:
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
