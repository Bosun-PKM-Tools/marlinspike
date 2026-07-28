import logging
from typing import Callable, Any, Dict, List
from marlinspike.canonical.models import CanonicalNote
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
    from marlinspike.parsers.claude_conversation import parse_claude_conversations
    
    content = Path(path).read_text(encoding="utf-8")
    parsed_convos = parse_claude_conversations(content)
    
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
                attachments=[]
            )
        )
    return notes

# ChatGPT Importer Adapter wrapper
def chatgpt_import_adapter(source_config: Dict[str, Any]) -> List[CanonicalNote]:
    path = source_config.get("path")
    if not path:
        raise ValueError("ChatGPT importer requires 'path' setting.")
    from pathlib import Path
    from marlinspike.parsers.chatgpt_conversation import parse_chatgpt_conversations
    import zipfile
    
    p = Path(path)
    if zipfile.is_zipfile(p):
        with zipfile.ZipFile(p, "r") as z:
            content = z.read("conversations.json").decode("utf-8", errors="ignore")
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
                attachments=[]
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

