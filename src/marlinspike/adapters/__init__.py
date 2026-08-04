import logging
from typing import Callable, Any, Dict, List
from marlinspike.canonical.models import CanonicalNote, CanonicalAttachment
from marlinspike.importers.evernote import parse_evernote_enex
from marlinspike.importers.joplin import parse_joplin_jex
from marlinspike.importers.roam import parse_roam_json
from marlinspike.importers.logseq import parse_logseq_vault
from marlinspike.exporters.obsidian import export_note_to_obsidian
from marlinspike.adapters.airtable_poc import parse_airtable_json
from marlinspike.exporters.idea_system import push_notes_to_idea_system
from marlinspike.adapters.enex_adapter import parse_enex_bytes, parse_enex_file
from marlinspike.adapters.yummly_adapter import parse_yummly_export, parse_yummly_file

logger = logging.getLogger("marlinspike.adapters")

class AdapterRegistry:
    """
    Standardized PKM Multitool Adapter Registry.
    Standard Signatures:
      - import_to_canonical(source_config: dict) -> List[CanonicalNote]
      - export_from_canonical(notes: List[CanonicalNote], target_config: dict)
    """
    def __init__(self):
        self._importers: Dict[str, Callable[[Dict[str, Any]], List[CanonicalNote]]] = {}
        self._exporters: Dict[str, Callable[[List[CanonicalNote], Dict[str, Any]], Any]] = {}
        
    def register_importer(self, name: str, func: Callable[[Dict[str, Any]], List[CanonicalNote]]):
        self._importers[name] = func
        logger.info(f"Registered importer: {name}")
        
    def register_exporter(self, name: str, func: Callable[[List[CanonicalNote], Dict[str, Any]], Any]):
        self._exporters[name] = func
        logger.info(f"Registered exporter: {name}")
        
    def get_importer(self, name: str) -> Callable[[Dict[str, Any]], List[CanonicalNote]]:
        if name not in self._importers:
            raise KeyError(f"No importer registered for: {name}")
        return self._importers[name]
        
    def get_exporter(self, name: str) -> Callable[[List[CanonicalNote], Dict[str, Any]], Any]:
        if name not in self._exporters:
            raise KeyError(f"No exporter registered for: {name}")
        return self._exporters[name]

# Global Registry Instance
registry = AdapterRegistry()

# 1. Evernote Importer Adapter wrapper
def evernote_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    enex_path = source_config.get("path")
    if not enex_path:
        raise ValueError("Evernote importer requires 'path' setting.")
    from pathlib import Path
    notes, warnings = parse_evernote_enex(Path(enex_path))
    return notes

# 2. Obsidian Exporter Adapter wrapper
def obsidian_export_adapter(notes: List[CanonicalNote], target_config: Dict[str, Any]) -> List[str]:
    vault_root = target_config.get("vault_root")
    if not vault_root:
        raise ValueError("Obsidian exporter requires 'vault_root' setting.")
    compress = target_config.get("compress_images", False)
    
    from marlinspike.exporters.obsidian import build_id_to_filename_map
    id_map = build_id_to_filename_map(vault_root, notes)
    
    paths = []
    for note in notes:
        path = export_note_to_obsidian(vault_root, note, compress_images=compress, id_map=id_map)
        paths.append(str(path))
    return paths

# 3. Airtable Mock Importer Adapter wrapper
def airtable_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    json_path = source_config.get("path")
    if not json_path:
        raise ValueError("Airtable importer requires 'path' setting.")
    with open(json_path, "r", encoding="utf-8") as f:
        content = f.read()
    return parse_airtable_json(content)

# 4. idea-system Exporter Adapter wrapper
def idea_system_export_adapter(notes: List[CanonicalNote], target_config: Dict[str, Any]) -> List[Any]:
    return push_notes_to_idea_system(
        notes,
        live=target_config.get("live", False),
        api_base=target_config.get("api_base"),
        token=target_config.get("token"),
    )

# Register default adapters
registry.register_importer("evernote", evernote_import_adapter)
registry.register_importer("airtable_poc", airtable_import_adapter)
registry.register_exporter("obsidian", obsidian_export_adapter)
registry.register_exporter("idea_system", idea_system_export_adapter)

# Joplin Importer Adapter wrapper
def joplin_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    jex_path = source_config.get("path")
    if not jex_path:
        raise ValueError("Joplin importer requires 'path' setting.")
    from pathlib import Path
    notes, warnings = parse_joplin_jex(Path(jex_path))
    return notes

# Roam Importer Adapter wrapper
def roam_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    json_path = source_config.get("path")
    if not json_path:
        raise ValueError("Roam importer requires 'path' setting.")
    from pathlib import Path
    notes, warnings = parse_roam_json(Path(json_path))
    return notes

# Logseq Importer Adapter wrapper
def logseq_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    vault_path = source_config.get("path")
    if not vault_path:
        raise ValueError("Logseq importer requires 'path' setting.")
    from pathlib import Path
    notes, warnings = parse_logseq_vault(Path(vault_path))
    return notes

# Apple Notes Importer Adapter wrapper
def apple_notes_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    db_path = source_config.get("path")
    if not db_path:
        raise ValueError("Apple Notes importer requires 'path' setting.")
    from pathlib import Path
    from marlinspike.importers.apple_notes import parse_apple_notes_db
    return parse_apple_notes_db(Path(db_path))

# Day One Importer Adapter wrapper
def dayone_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    archive_path = source_config.get("path")
    if not archive_path:
        raise ValueError("Day One importer requires 'path' setting.")
    from pathlib import Path
    from marlinspike.importers.dayone import parse_dayone_archive
    return parse_dayone_archive(Path(archive_path))

# SimpleNote Importer Adapter wrapper
def simplenote_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    archive_path = source_config.get("path")
    if not archive_path:
        raise ValueError("SimpleNote importer requires 'path' setting.")
    from pathlib import Path
    from marlinspike.importers.simplenote import parse_simplenote_archive
    return parse_simplenote_archive(Path(archive_path))

# Claude Importer Adapter wrapper
def claude_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    path = source_config.get("path")
    if not path:
        raise ValueError("Claude importer requires 'path' setting.")
    from pathlib import Path
    import json as _json
    import hashlib
    from marlinspike.parsers.claude_conversation import parse_claude_conversations, extract_claude_artifacts

    content = Path(path).read_text(encoding="utf-8")
    parsed_convos = parse_claude_conversations(content)

    attachments_by_cid: Dict[str, List[CanonicalAttachment]] = {}
    try:
        raw_data = _json.loads(content)
    except _json.JSONDecodeError:
        raw_data = None
    if isinstance(raw_data, list):
        for convo in raw_data:
            if not isinstance(convo, dict):
                continue
            cid = str(convo.get("uuid") or convo.get("id") or "unknown").strip()
            artifacts = extract_claude_artifacts(convo)
            attachments_by_cid[cid] = [
                CanonicalAttachment(
                    md5=hashlib.md5(a["data"]).hexdigest(),
                    mime_type=a["mime_type"],
                    filename=a["filename"],
                    data=a["data"],
                )
                for a in artifacts
            ]

    notes = []
    for cid, md in parsed_convos.items():
        title = f"Conversation {cid}"
        created_at = ""
        updated_at = ""
        
        parts = md.split("---", 2)
        body = md
        if len(parts) >= 3:
            body = parts[2].strip()
            for line in parts[1].strip().splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    if k == "title":
                        title = v
                    elif k == "created_at":
                        created_at = v
                    elif k == "updated_at":
                        updated_at = v
        
        import datetime
        if not created_at:
            created_at = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
        if not updated_at:
            updated_at = created_at
            
        notes.append(
            CanonicalNote(
                id=f"claude-{cid[:8]}",
                title=title,
                body=body,
                created_at=created_at,
                updated_at=updated_at,
                source_system="claude",
                tags=["claude"],
                properties={},
                attachments=attachments_by_cid.get(cid, [])
            )
        )
    return notes

def _resolve_chatgpt_attachments(convo: Dict[str, Any], cid: str, zip_namelist, zip_file) -> List[CanonicalAttachment]:
    """Resolve a ChatGPT conversation's referenced artifacts to real bytes
    from the already-open export zip. A reference with no matching bundled
    file is logged and skipped -- not fabricated."""
    import hashlib
    import mimetypes
    from pathlib import Path as _Path
    from marlinspike.parsers.chatgpt_conversation import extract_chatgpt_artifact_refs

    attachments: List[CanonicalAttachment] = []
    for ref in extract_chatgpt_artifact_refs(convo):
        match_name = next((n for n in zip_namelist if ref["id"] and ref["id"] in n), None)
        if not match_name:
            logger.warning(
                f"ChatGPT artifact reference '{ref['id']}' in conversation {cid} "
                f"was not found in the export bundle -- referenced but not resolvable."
            )
            continue
        try:
            data = zip_file.read(match_name)
        except Exception as e:
            logger.warning(f"Failed to read ChatGPT artifact '{match_name}' for conversation {cid}: {e}")
            continue
        filename = ref.get("name") or _Path(match_name).name
        mime_type = ref.get("mime_type") or mimetypes.guess_type(filename)[0] or "application/octet-stream"
        attachments.append(CanonicalAttachment(
            md5=hashlib.md5(data).hexdigest(),
            mime_type=mime_type,
            filename=filename,
            data=data,
        ))
    return attachments


# ChatGPT Importer Adapter wrapper
def chatgpt_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    path = source_config.get("path")
    if not path:
        raise ValueError("ChatGPT importer requires 'path' setting.")
    from pathlib import Path
    import json as _json
    from marlinspike.parsers.chatgpt_conversation import parse_chatgpt_conversations
    import zipfile

    p = Path(path)
    attachments_by_cid: Dict[str, List[CanonicalAttachment]] = {}
    if zipfile.is_zipfile(p):
        with zipfile.ZipFile(p, "r") as z:
            content = z.read("conversations.json").decode("utf-8", errors="ignore")
            zip_namelist = z.namelist()
            try:
                raw_data = _json.loads(content)
            except _json.JSONDecodeError:
                raw_data = None
            if isinstance(raw_data, dict):
                convo_list = raw_data.get("conversations") or raw_data.get("chats") or [raw_data]
            elif isinstance(raw_data, list):
                convo_list = raw_data
            else:
                convo_list = []
            for convo in convo_list:
                if not isinstance(convo, dict):
                    continue
                cid = str(convo.get("id") or convo.get("conversation_id") or "")
                if not cid:
                    continue
                attachments_by_cid[cid] = _resolve_chatgpt_attachments(convo, cid, zip_namelist, z)
    else:
        content = p.read_text(encoding="utf-8")

    parsed_convos = parse_chatgpt_conversations(content)

    notes = []
    for cid, md in parsed_convos.items():
        title = f"Conversation {cid}"
        created_at = ""
        updated_at = ""
        
        parts = md.split("---", 2)
        body = md
        if len(parts) >= 3:
            body = parts[2].strip()
            for line in parts[1].strip().splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    if k == "title":
                        title = v
                    elif k == "created_at":
                        created_at = v
                    elif k == "updated_at":
                        updated_at = v
        
        import datetime
        if not created_at:
            created_at = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
        if not updated_at:
            updated_at = created_at
            
        notes.append(
            CanonicalNote(
                id=f"chatgpt-{cid[:8]}",
                title=title,
                body=body,
                created_at=created_at,
                updated_at=updated_at,
                source_system="chatgpt",
                tags=["chatgpt"],
                properties={},
                attachments=attachments_by_cid.get(cid, [])
            )
        )
    return notes

# Cursor Importer Adapter wrapper
def cursor_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    path = source_config.get("path")
    if not path:
        raise ValueError("Cursor importer requires 'path' setting.")
    from pathlib import Path
    from marlinspike.parsers.cursor_conversation import parse_cursor_conversations
    
    content = Path(path).read_text(encoding="utf-8")
    parsed_convos = parse_cursor_conversations(content)
    
    notes = []
    for cid, md in parsed_convos.items():
        title = f"Conversation {cid}"
        created_at = ""
        updated_at = ""
        
        parts = md.split("---", 2)
        body = md
        if len(parts) >= 3:
            body = parts[2].strip()
            for line in parts[1].strip().splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    k = k.strip()
                    v = v.strip().strip('"').strip("'")
                    if k == "title":
                        title = v
                    elif k == "created_at":
                        created_at = v
                    elif k == "updated_at":
                        updated_at = v
        
        import datetime
        if not created_at:
            created_at = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
        if not updated_at:
            updated_at = created_at
            
        notes.append(
            CanonicalNote(
                id=f"cursor-{cid[:8]}",
                title=title,
                body=body,
                created_at=created_at,
                updated_at=updated_at,
                source_system="cursor",
                tags=["cursor"],
                properties={},
                attachments=[]
            )
        )
    return notes

def _canonical_note_from_markdown(md: str, note_id: str, source_system: str, tags: List[str]) -> CanonicalNote:
    """Shared frontmatter+body split for the wrapper adapters whose parser
    returns a single Markdown string (matches the pattern already used
    inline by claude/chatgpt/cursor_import_adapter, generalized for bear/keep
    which use 'created'/'updated' frontmatter keys instead of '_at')."""
    import datetime

    title = f"Untitled {source_system} note"
    created_at = ""
    updated_at = ""

    parts = md.split("---", 2)
    body = md
    if len(parts) >= 3:
        body = parts[2].strip()
        for line in parts[1].strip().splitlines():
            if ":" not in line:
                continue
            k, v = line.split(":", 1)
            k = k.strip()
            v = v.strip().strip('"').strip("'")
            if k == "title" and v:
                title = v
            elif k in ("created", "created_at") and v:
                created_at = v
            elif k in ("updated", "updated_at") and v:
                updated_at = v

    if not created_at:
        created_at = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    if not updated_at:
        updated_at = created_at

    return CanonicalNote(
        id=note_id,
        title=title,
        body=body,
        created_at=created_at,
        updated_at=updated_at,
        source_system=source_system,
        tags=tags,
        properties={},
        attachments=[]
    )


def _import_single_note_json_directory_or_array(
    source_config: Dict[str, Any], parse_fn: Callable[[Dict[str, Any]], str], source_system: str
) -> List[CanonicalNote]:
    """Shared loader for single-note-transform parsers (bear/keep) whose
    real-world export shape is either a directory of one-JSON-file-per-note,
    or a single JSON file containing an array of notes. A malformed file or
    entry is skipped and logged, not fatal to the rest of the batch."""
    path = source_config.get("path")
    if not path:
        raise ValueError(f"{source_system} importer requires 'path' setting.")
    from pathlib import Path
    import json as _json
    import hashlib

    p = Path(path)
    raw_items: List[Any] = []  # (label, raw content)

    if p.is_dir():
        for file_path in sorted(p.glob("*.json")):
            try:
                raw_items.append((file_path.name, _json.loads(file_path.read_text(encoding="utf-8"))))
            except Exception as e:
                logger.warning(f"Skipped malformed {source_system} note file {file_path.name}: {e}")
    else:
        try:
            data = _json.loads(p.read_text(encoding="utf-8"))
        except Exception as e:
            raise ValueError(f"Invalid JSON in {source_system} export ({p}): {e}")
        if isinstance(data, list):
            for index, item in enumerate(data):
                raw_items.append((f"index-{index}", item))
        else:
            raw_items.append((p.name, data))

    notes = []
    for label, item in raw_items:
        if not isinstance(item, dict):
            logger.warning(f"Skipped malformed {source_system} note entry '{label}': not a JSON object")
            continue
        try:
            md = parse_fn(item)
        except Exception as e:
            logger.warning(f"Skipped malformed {source_system} note entry '{label}': {e}")
            continue
        note_id = f"{source_system}-{hashlib.md5(label.encode('utf-8')).hexdigest()[:10]}"
        notes.append(_canonical_note_from_markdown(md, note_id, source_system, tags=[source_system]))

    return notes


# Obsidian Importer Adapter wrapper
def obsidian_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    vault_path = source_config.get("path")
    if not vault_path:
        raise ValueError("Obsidian importer requires 'path' setting.")
    from pathlib import Path
    from marlinspike.importers.obsidian import parse_obsidian_vault
    notes, _warnings = parse_obsidian_vault(Path(vault_path))
    return notes


# Standard Notes Importer Adapter wrapper
def standard_notes_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    path = source_config.get("path")
    if not path:
        raise ValueError("Standard Notes importer requires 'path' setting.")
    from pathlib import Path
    from marlinspike.importers.standard_notes import parse_standard_notes_export
    notes, _warnings = parse_standard_notes_export(Path(path))
    return notes


# Bear Importer Adapter wrapper
def bear_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    from marlinspike.parsers.bear import parse_bear_json
    return _import_single_note_json_directory_or_array(source_config, parse_bear_json, "bear")


# Google Keep Importer Adapter wrapper
def keep_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    from marlinspike.parsers.keep import parse_keep_json
    return _import_single_note_json_directory_or_array(source_config, parse_keep_json, "keep")


# Recipe Importer Adapter wrapper
def recipe_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    from marlinspike.parsers.recipe import parse_recipe_json
    return _import_single_note_json_directory_or_array(source_config, parse_recipe_json, "recipe")


# Menu HTML/Schema Importer Adapter wrapper
def menu_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    from marlinspike.parsers.menu import parse_menu_html
    html_content = source_config.get("content") or ""
    path = source_config.get("path")
    if not html_content and path:
        from pathlib import Path
        html_content = Path(path).read_text(encoding="utf-8", errors="replace")
    url = source_config.get("url", "")
    return parse_menu_html(html_content, source_url=url)


# OCR Visual Menu Importer Adapter wrapper
def ocr_menu_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    from marlinspike.parsers.ocr_menu import parse_menu_image_text
    text = source_config.get("text") or source_config.get("content") or ""
    filename = source_config.get("filename") or source_config.get("path", "")
    return parse_menu_image_text(text, filename=filename)


# Register new importers
registry.register_importer("joplin", joplin_import_adapter)
registry.register_importer("roam", roam_import_adapter)
registry.register_importer("logseq", logseq_import_adapter)
registry.register_importer("apple_notes", apple_notes_import_adapter)
registry.register_importer("dayone", dayone_import_adapter)
registry.register_importer("simplenote", simplenote_import_adapter)
registry.register_importer("claude", claude_import_adapter)
registry.register_importer("chatgpt", chatgpt_import_adapter)
registry.register_importer("cursor", cursor_import_adapter)
registry.register_importer("bear", bear_import_adapter)
registry.register_importer("keep", keep_import_adapter)
registry.register_importer("standard_notes", standard_notes_import_adapter)
registry.register_importer("obsidian", obsidian_import_adapter)
registry.register_importer("recipe", recipe_import_adapter)
registry.register_importer("menu", menu_import_adapter)
registry.register_importer("ocr_menu", ocr_menu_import_adapter)


