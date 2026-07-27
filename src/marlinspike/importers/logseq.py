import re
import zipfile
import logging
import datetime
import hashlib
from pathlib import Path
from typing import List, Dict, Tuple, Any, Optional
from dateutil import parser as dateparser

from marlinspike.canonical.models import CanonicalNote, CanonicalProperty

logger = logging.getLogger("marlinspike.importers.logseq")

def parse_logseq_content(content: str, default_title: str) -> Tuple[str, str, List[str], Dict[str, Any]]:
    lines = content.splitlines()
    properties = {}
    body_lines = []
    in_properties = True
    
    for line in lines:
        stripped = line.strip()
        if in_properties:
            if not stripped:
                continue
            if stripped == "-":
                continue
                
            # Check key:: value (can be indented or started with bullet `- `)
            match = re.match(r'^(?:\s*-\s+)?\s*([a-zA-Z0-9_\-]+)::\s*(.*)$', line)
            if match:
                key, val = match.groups()
                properties[key.lower()] = val.strip()
                continue
                
            in_properties = False
        
        body_lines.append(line)
        
    body = "\n".join(body_lines)
    
    title = properties.get("title") or default_title
    
    tags_str = properties.get("tags") or ""
    tags = []
    if tags_str:
        if "," in tags_str:
            raw_tags = tags_str.split(",")
        else:
            raw_tags = tags_str.split()
        tags = [t.strip().replace("[[", "").replace("]]", "") for t in raw_tags if t.strip()]
        
    return body, title, tags, properties

def unbullet_outline(body: str) -> str:
    lines = body.splitlines()
    new_lines = []
    for line in lines:
        if not line.strip():
            new_lines.append("")
            continue
            
        leading_spaces = len(line) - len(line.lstrip(' '))
        
        if line.lstrip(' ').startswith("- "):
            # Bullet point line
            if leading_spaces == 0:
                # Top level: remove "- "
                new_lines.append(line[2:])
            elif leading_spaces >= 2:
                # Shift left
                new_lines.append(line[2:])
            else:
                new_lines.append(line)
        else:
            # Normal or indented text line
            if leading_spaces >= 2:
                new_lines.append(line[2:])
            else:
                new_lines.append(line)
    return "\n".join(new_lines)

def parse_logseq_markdown(content: str, default_title: str, file_ref: str) -> CanonicalNote:
    body, title, tags, properties_dict = parse_logseq_content(content, default_title)
    
    # Remove block property lines
    cleaned_lines = []
    for line in body.splitlines():
        if re.match(r'^\s*[a-zA-Z0-9_\-]+::', line):
            continue
        cleaned_lines.append(line)
    body = "\n".join(cleaned_lines)
    
    # Remove bullets from headings
    body = re.sub(r'^\s*-\s+(#+ .*)$', r'\1', body, flags=re.MULTILINE)
    
    # Unbullet outline
    body = unbullet_outline(body)
    
    created_raw = properties_dict.get("created-at") or properties_dict.get("created_time") or properties_dict.get("create-time")
    updated_raw = properties_dict.get("updated-at") or properties_dict.get("updated_time") or properties_dict.get("edit-time")
    
    created_at = ""
    if created_raw:
        try:
            created_at = dateparser.parse(created_raw).isoformat()
        except Exception:
            created_at = created_raw
    if not created_at:
        created_at = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
        
    updated_at = ""
    if updated_raw:
        try:
            updated_at = dateparser.parse(updated_raw).isoformat()
        except Exception:
            updated_at = updated_raw
    if not updated_at:
        updated_at = created_at
        
    properties = {}
    for k, v in properties_dict.items():
        if k not in ["title", "tags"]:
            properties[k] = CanonicalProperty(k, v, "text")
            
    note_id = properties_dict.get("id") or hashlib.md5(file_ref.encode("utf-8")).hexdigest()[:12]
    
    # Map lane cleanly from tags
    lane = None
    for tag in tags:
        tag_lower = tag.lower()
        tag_clean = tag_lower.replace("[[", "").replace("]]", "").strip()
        if tag_clean in ["marlinspike"] or "[marlinspike]" in tag_clean or "marlinspike" in tag_clean:
            lane = "marlinspike"
            break
        elif tag_clean in ["ap", "access-paralegal"] or "[ap]" in tag_clean or "access-paralegal" in tag_clean:
            lane = "access-paralegal"
            break
        elif tag_clean in ["pod", "print-on-demand"] or "[pod]" in tag_clean or "print-on-demand" in tag_clean:
            lane = "print-on-demand"
            break
        elif tag_clean in ["software"] or "[software]" in tag_clean or "software" in tag_clean:
            lane = "software"
            break
        elif tag_clean in ["podcasting", "branding"]:
            lane = tag_clean
            break
            
    return CanonicalNote(
        id=note_id,
        title=title,
        body=body.strip(),
        created_at=created_at,
        updated_at=updated_at,
        source_system="logseq",
        lane=lane,
        tags=tags,
        properties=properties,
        attachments=[]
    )

def parse_logseq_vault(vault_path: Path) -> Tuple[List[CanonicalNote], List[str]]:
    notes = []
    warnings = []
    
    if zipfile.is_zipfile(vault_path):
        try:
            with zipfile.ZipFile(vault_path, "r") as z:
                for name in z.namelist():
                    if not name.endswith(".md"):
                        continue
                    try:
                        content = z.read(name).decode("utf-8", errors="ignore")
                        p = Path(name)
                        default_title = p.stem
                        if "_" in default_title:
                            default_title = default_title.replace("_", "-")
                        note = parse_logseq_markdown(content, default_title, name)
                        notes.append(note)
                    except Exception as e:
                        warnings.append(f"Failed to parse zip member {name}: {e}")
        except Exception as e:
            warnings.append(f"Failed to open zip archive: {e}")
            
    elif vault_path.is_dir():
        try:
            for file_path in vault_path.glob("**/*.md"):
                try:
                    with open(file_path, "r", encoding="utf-8") as f:
                        content = f.read()
                    default_title = file_path.stem
                    if "_" in default_title:
                        default_title = default_title.replace("_", "-")
                    note = parse_logseq_markdown(content, default_title, str(file_path))
                    notes.append(note)
                except Exception as e:
                    warnings.append(f"Failed to parse file {file_path}: {e}")
        except Exception as e:
            warnings.append(f"Failed to scan directory {vault_path}: {e}")
            
    elif vault_path.is_file():
        try:
            with open(vault_path, "r", encoding="utf-8") as f:
                content = f.read()
            default_title = vault_path.stem
            if "_" in default_title:
                default_title = default_title.replace("_", "-")
            note = parse_logseq_markdown(content, default_title, str(vault_path))
            notes.append(note)
        except Exception as e:
            warnings.append(f"Failed to parse single file {vault_path}: {e}")
            
    return notes, warnings
