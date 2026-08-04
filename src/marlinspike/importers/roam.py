import re
import json
import hashlib
import zipfile
import logging
import datetime
from pathlib import Path
from typing import List, Dict, Tuple, Any, Optional
from dateutil import parser as dateparser

from marlinspike.canonical.models import CanonicalNote, CanonicalProperty

logger = logging.getLogger("marlinspike.importers.roam")

def ms_to_iso(ms: Optional[int]) -> str:
    if not ms:
        return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    try:
        return datetime.datetime.fromtimestamp(ms / 1000.0, datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    except Exception:
        return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")

def extract_tags_from_text(text: str) -> List[str]:
    tags = []
    # 1. Matches #[[tag with spaces]]
    spaced_tags = re.findall(r'#\[\[([^\]]+)\]\]', text)
    tags.extend(spaced_tags)
    # 2. Matches #tag (alphanumeric, underscores, hyphens)
    simple_tags = re.findall(r'#([a-zA-Z0-9_\-]+)', text)
    tags.extend(simple_tags)
    return tags

def parse_roam_json(json_path: Path) -> Tuple[List[CanonicalNote], List[str]]:
    warnings = []
    
    # 1. Read JSON content (support raw json or zip archive containing a json file)
    json_data = None
    if zipfile.is_zipfile(json_path):
        try:
            with zipfile.ZipFile(json_path, "r") as z:
                # Find first JSON file in zip
                json_files = [name for name in z.namelist() if name.endswith(".json")]
                if not json_files:
                    return [], [f"No JSON file found in ZIP archive: {json_path}"]
                content = z.read(json_files[0]).decode("utf-8", errors="ignore")
                json_data = json.loads(content)
        except Exception as e:
            return [], [f"Failed to read ZIP archive: {e}"]
    else:
        try:
            with open(json_path, "r", encoding="utf-8") as f:
                json_data = json.load(f)
        except Exception as e:
            return [], [f"Failed to read JSON file: {e}"]
            
    if not isinstance(json_data, list):
        return [], ["Invalid Roam Research JSON format: top-level element is not a list."]
        
    # 2. Build block map and scan block references
    block_map: Dict[str, Tuple[str, str]] = {} # block_uid -> (page_title, block_string)
    referenced_uids = set()
    
    def scan_blocks(blocks: List[Dict[str, Any]], page_title: str):
        if not blocks:
            return
        for block in blocks:
            string = block.get("string", "")
            uid = block.get("uid")
            if uid:
                block_map[uid] = (page_title, string)
            
            # Find block references: ((9-character-uid))
            refs = re.findall(r'\(\(([a-zA-Z0-9_\-]{9})\)\)', string)
            referenced_uids.update(refs)
            
            if "children" in block:
                scan_blocks(block["children"], page_title)
                
    for page in json_data:
        if not isinstance(page, dict):
            continue
        title = page.get("title") or "Untitled Page"
        children = page.get("children", [])
        scan_blocks(children, title)

    # 3. Render blocks recursively and build notes
    notes: List[CanonicalNote] = []
    
    def render_block_tree(blocks: List[Dict[str, Any]], level: int = 0) -> List[str]:
        lines = []
        for block in blocks:
            string = block.get("string", "")
            uid = block.get("uid")
            
            # Translate block references ((referenced_uid)) in string
            def replace_block_ref(match):
                ref_uid = match.group(1)
                if ref_uid in block_map:
                    ref_page_title, _ = block_map[ref_uid]
                    return f"[[{ref_page_title}#^{ref_uid}]]"
                return match.group(0)
                
            translated_string = re.sub(r'\(\(([a-zA-Z0-9_\-]{9})\)\)', replace_block_ref, string)
            
            anchor = f" ^{uid}" if (uid and uid in referenced_uids) else ""
            indent = "    " * level
            lines.append(f"{indent}- {translated_string}{anchor}")
            
            if "children" in block:
                lines.extend(render_block_tree(block["children"], level + 1))
        return lines

    seen_uids = set()
    for index, page in enumerate(json_data):
        if not isinstance(page, dict):
            warnings.append(f"Skipped malformed page entry at index {index}: not a JSON object")
            continue
        try:
            title = page.get("title") or "Untitled Page"
            uid = page.get("uid") or hashlib.md5(title.encode()).hexdigest()[:9]

            if uid in seen_uids:
                warnings.append(f"Duplicate page uid '{uid}' -- keeping first occurrence, dropping duplicate.")
                continue
            seen_uids.add(uid)

            created_at = ms_to_iso(page.get("create-time"))
            updated_at = ms_to_iso(page.get("edit-time"))

            children = page.get("children", [])
            rendered_lines = render_block_tree(children, level=0)
            body = "\n".join(rendered_lines)

            # Extract tags from all blocks of the page
            tags_set = set()
            def collect_tags(blocks: List[Dict[str, Any]]):
                for block in blocks:
                    string = block.get("string", "")
                    tags_set.update(extract_tags_from_text(string))
                    if "children" in block:
                        collect_tags(block["children"])
            collect_tags(children)
            tags_list = sorted(list(tags_set))

            # Map product lane from tags
            lane = None
            for tag in tags_list:
                tag_lower = tag.lower()
                if "[marlinspike]" in tag_lower or "marlinspike" in tag_lower:
                    lane = "marlinspike"
                elif "[ap]" in tag_lower or "access-paralegal" in tag_lower:
                    lane = "access-paralegal"
                elif "[pod]" in tag_lower or "print-on-demand" in tag_lower:
                    lane = "print-on-demand"
                elif "[software]" in tag_lower:
                    lane = "software"

            # Other metadata fields can be stored as properties
            properties = {}

            note = CanonicalNote(
                id=uid,
                title=title,
                body=body,
                created_at=created_at,
                updated_at=updated_at,
                source_system="roam",
                lane=lane,
                tags=tags_list,
                properties=properties,
                attachments=[]
            )
            notes.append(note)
        except Exception as e:
            warnings.append(f"Skipped malformed page entry at index {index}: {e}")

    return notes, warnings
