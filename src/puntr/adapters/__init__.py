import logging
from typing import Callable, Any, Dict, List
from puntr.canonical.models import CanonicalNote
from puntr.importers.evernote import parse_evernote_enex
from puntr.exporters.obsidian import export_note_to_obsidian
from puntr.adapters.airtable_poc import parse_airtable_json
from puntr.exporters.idea_system import push_notes_to_idea_system

logger = logging.getLogger("puntr.adapters")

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
    
    from puntr.exporters.obsidian import build_id_to_filename_map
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
