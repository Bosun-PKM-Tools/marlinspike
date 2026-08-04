import re
import zipfile
import tarfile
import hashlib
import logging
from pathlib import Path
from typing import List, Dict, Tuple, Any, Optional
from dateutil import parser as dateparser

from marlinspike.canonical.models import CanonicalNote, CanonicalAttachment, CanonicalProperty

logger = logging.getLogger("marlinspike.importers.joplin")

JOPLIN_KEYS = {
    "id", "parent_id", "created_time", "updated_time", "is_conflict",
    "latitude", "longitude", "altitude", "author", "source_url",
    "is_todo", "todo_due", "todo_completed", "source", "source_application",
    "application_data", "order", "user_created_time", "user_updated_time",
    "encryption_cipher_text", "encryption_applied", "markup_language",
    "is_shared", "share_id", "type_", "title", "file_extension",
    "mime", "size", "encryption_blob_encrypted", "note_id", "tag_id"
}

class ArchiveReader:
    def __init__(self, path: Path):
        self.path = path
        self.is_zip = zipfile.is_zipfile(path)
        self.is_tar = tarfile.is_tarfile(path)
        if not self.is_zip and not self.is_tar:
            raise ValueError(f"File {path} is not a valid JEX (ZIP or TAR) archive.")
        
    def get_file_list(self) -> List[str]:
        if self.is_zip:
            with zipfile.ZipFile(self.path, "r") as z:
                return z.namelist()
        else:
            with tarfile.open(self.path, "r") as t:
                return [m.name for m in t.getmembers() if m.isfile()]
                
    def read_text_file(self, name: str) -> str:
        if self.is_zip:
            with zipfile.ZipFile(self.path, "r") as z:
                return z.read(name).decode("utf-8", errors="ignore")
        else:
            with tarfile.open(self.path, "r") as t:
                f = t.extractfile(name)
                if f is not None:
                    return f.read().decode("utf-8", errors="ignore")
                return ""
                
    def read_binary_file(self, name: str) -> bytes:
        if self.is_zip:
            with zipfile.ZipFile(self.path, "r") as z:
                return z.read(name)
        else:
            with tarfile.open(self.path, "r") as t:
                f = t.extractfile(name)
                if f is not None:
                    return f.read()
                return b""

def parse_joplin_item(content: str) -> Tuple[str, Dict[str, str]]:
    lines = content.splitlines()
    metadata = {}
    body_lines = []
    in_metadata = True
    
    for line in reversed(lines):
        if in_metadata:
            if not line.strip():
                continue
            match = re.match(r'^([a-zA-Z0-9_]+):\s*(.*)$', line)
            if match:
                key, val = match.groups()
                if key in JOPLIN_KEYS:
                    metadata[key] = val.strip()
                    continue
            in_metadata = False
        body_lines.append(line)
        
    body = "\n".join(reversed(body_lines))
    return body, metadata

def parse_joplin_jex(jex_path: Path) -> Tuple[List[CanonicalNote], List[str]]:
    warnings = []
    notes: List[CanonicalNote] = []
    
    try:
        reader = ArchiveReader(jex_path)
    except Exception as e:
        return [], [f"Failed to open archive: {e}"]
        
    all_files = reader.get_file_list()
    
    # Group items by type
    folders: Dict[str, Dict[str, Any]] = {}
    tags: Dict[str, str] = {} # id -> name
    note_tags: Dict[str, List[str]] = {} # note_id -> list of tag_ids
    resources_metadata: Dict[str, Dict[str, Any]] = {}
    raw_notes: List[Tuple[str, Dict[str, str]]] = [] # (body, metadata)
    
    for name in all_files:
        if not name.endswith(".md"):
            continue
        try:
            content = reader.read_text_file(name)
            body, metadata = parse_joplin_item(content)
            item_type = int(metadata.get("type_", 0))
            
            if item_type == 1: # Note
                raw_notes.append((body, metadata))
            elif item_type == 2: # Folder (Notebook)
                title = metadata.get("title") or "Untitled Folder"
                folders[metadata.get("id")] = {
                    "title": title,
                    "parent_id": metadata.get("parent_id")
                }
            elif item_type == 4: # Resource (Attachment)
                resources_metadata[metadata.get("id")] = {
                    "filename": metadata.get("title") or "unnamed",
                    "file_extension": metadata.get("file_extension") or "",
                    "mime": metadata.get("mime") or "application/octet-stream",
                    "id": metadata.get("id")
                }
            elif item_type == 5: # Tag
                title = metadata.get("title") or ""
                if title:
                    tags[metadata.get("id")] = title
            elif item_type == 6: # NoteTag
                note_id = metadata.get("note_id")
                tag_id = metadata.get("tag_id")
                if note_id and tag_id:
                    note_tags.setdefault(note_id, []).append(tag_id)
        except Exception as e:
            warnings.append(f"Failed to parse item {name}: {e}")
            
    # Process raw notes
    seen_note_ids = set()
    for body, metadata in raw_notes:
        note_id = metadata.get("id")
        if not note_id:
            continue
        if note_id in seen_note_ids:
            warnings.append(f"Duplicate note id '{note_id}' -- keeping first occurrence, dropping duplicate.")
            continue
        seen_note_ids.add(note_id)

        # Parse title
        body_lines = body.splitlines()
        extracted_title = None
        if len(body_lines) >= 2 and body_lines[1].strip() == "":
            extracted_title = body_lines[0].strip()
            body = "\n".join(body_lines[2:])
        title = metadata.get("title") or extracted_title or "Untitled Note"
        
        # Date parsing
        import datetime
        created_raw = metadata.get("user_created_time") or metadata.get("created_time")
        updated_raw = metadata.get("user_updated_time") or metadata.get("updated_time")
        
        created_at = ""
        if created_raw:
            try:
                created_at = dateparser.parse(created_raw).isoformat().replace("+00:00", "Z")
            except Exception:
                created_at = created_raw
        if not created_at:
            created_at = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
            
        updated_at = ""
        if updated_raw:
            try:
                updated_at = dateparser.parse(updated_raw).isoformat().replace("+00:00", "Z")
            except Exception:
                updated_at = updated_raw
        if not updated_at:
            updated_at = created_at
            
        # Map notebook name as property
        properties = {}
        parent_id = metadata.get("parent_id")
        if parent_id and parent_id in folders:
            notebook_name = folders[parent_id]["title"]
            properties["notebook"] = CanonicalProperty("notebook", notebook_name, "text")
            
        # Other standard properties
        for key in ["author", "source_url", "latitude", "longitude"]:
            if metadata.get(key):
                properties[key] = CanonicalProperty(key, metadata.get(key), "text")
                
        # Attach tags
        tag_ids = note_tags.get(note_id, [])
        note_tags_list = [tags[tid] for tid in tag_ids if tid in tags]
        
        # Map product lane from tags
        lane = None
        for tag in note_tags_list:
            tag_lower = tag.lower()
            if "[marlinspike]" in tag_lower or "marlinspike" in tag_lower:
                lane = "marlinspike"
            elif "[ap]" in tag_lower or "access-paralegal" in tag_lower:
                lane = "access-paralegal"
            elif "[pod]" in tag_lower or "print-on-demand" in tag_lower:
                lane = "print-on-demand"
            elif "[software]" in tag_lower:
                lane = "software"
                
        # Attachments
        attachments: List[CanonicalAttachment] = []
        # Find resources referenced in body (:/32charhex)
        referenced_resource_ids = re.findall(r':/([a-zA-Z0-9]{32})', body)
        referenced_resource_ids = list(set(referenced_resource_ids))
        
        for res_id in referenced_resource_ids:
            if res_id in resources_metadata:
                res_meta = resources_metadata[res_id]
                filename = res_meta["filename"]
                ext = res_meta["file_extension"]
                if ext and not filename.endswith(f".{ext}"):
                    filename = f"{filename}.{ext}"
                    
                data = b""
                resource_path = None
                for name in all_files:
                    if res_id in name and ("resources/" in name or "_resources/" in name):
                        resource_path = name
                        break
                
                if resource_path:
                    try:
                        data = reader.read_binary_file(resource_path)
                    except Exception as e:
                        warnings.append(f"Failed to read resource data for {res_id}: {e}")
                else:
                    warnings.append(f"Resource file not found in archive for ID {res_id}")
                    
                md5_hash = hashlib.md5(data).hexdigest() if data else hashlib.md5(res_id.encode()).hexdigest()
                
                attachments.append(CanonicalAttachment(
                    md5=md5_hash,
                    mime_type=res_meta["mime"],
                    filename=filename,
                    data=data
                ))
                
        # Replace Joplin resource links in body to Obsidian wikilinks
        def replace_joplin_link(match):
            is_embed = (match.group(1) == '!')
            link_text = match.group(2)
            res_id = match.group(3)
            if res_id in resources_metadata:
                res_meta = resources_metadata[res_id]
                filename = res_meta["filename"]
                ext = res_meta["file_extension"]
                if ext and not filename.endswith(f".{ext}"):
                    filename = f"{filename}.{ext}"
                if is_embed:
                    return f"![[{filename}]]"
                else:
                    if link_text and link_text.strip():
                        return f"[[{filename}|{link_text}]]"
                    return f"[[{filename}]]"
            return match.group(0)
            
        body = re.sub(r'(!?)\[([^\]]*)\]\(:/([a-zA-Z0-9]{32})\)', replace_joplin_link, body)
        
        note = CanonicalNote(
            id=note_id,
            title=title,
            body=body,
            created_at=created_at,
            updated_at=updated_at,
            source_system="joplin",
            lane=lane,
            tags=note_tags_list,
            properties=properties,
            attachments=attachments
        )
        notes.append(note)
        
    return notes, warnings
