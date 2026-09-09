"""Source-format detection for Marlinspike's `sniff` and `parse` CLI commands.

Maps an arbitrary input path to the PKM importer already registered in
`marlinspike.adapters.registry`, falling back to the low-level byte sniffer
in `marlinspike.utils.sniffer` for non-PKM binary formats.
"""
import json
import sqlite3
import zipfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Optional, Union

from marlinspike.utils.sniffer import sniff_file_format

# Dotted path shown to humans for "likely parser" — kept separate from the
# registry key because "canonical" (already-migrated JSON) has no registry
# importer but is still handled by the CLI's own loader.
_PARSER_PATHS = {
    "evernote": "marlinspike.importers.evernote.parse_evernote_enex",
    "joplin": "marlinspike.importers.joplin.parse_joplin_jex",
    "roam": "marlinspike.importers.roam.parse_roam_json",
    "logseq": "marlinspike.importers.logseq.parse_logseq_vault",
    "apple_notes": "marlinspike.importers.apple_notes.parse_apple_notes_db",
    "dayone": "marlinspike.importers.dayone.parse_dayone_archive",
    "simplenote": "marlinspike.importers.simplenote.parse_simplenote_archive",
    "airtable_poc": "marlinspike.adapters.airtable_poc.parse_airtable_json",
    "claude": "marlinspike.parsers.claude_conversation.parse_claude_conversations",
    "chatgpt": "marlinspike.parsers.chatgpt_conversation.parse_chatgpt_conversations",
    "cursor": "marlinspike.parsers.cursor_conversation.parse_cursor_conversations",
    "bear": "marlinspike.parsers.bear.parse_bear_json",
    "keep": "marlinspike.parsers.keep.parse_keep_json",
    "docx": "marlinspike.parsers.office_psd.read_docx_text",
    "xlsx": "marlinspike.parsers.office_psd.read_xlsx_text",
    "psd": "marlinspike.parsers.office_psd.parse_psd_metadata",
    "tiff": "marlinspike.parsers.office_psd.parse_tiff_metadata",
    "heic": "marlinspike.parsers.heic.open_heic_image",
    "standard_notes": "marlinspike.importers.standard_notes.parse_standard_notes_export",
    "obsidian": "marlinspike.importers.obsidian.parse_obsidian_vault",
    "recipe": "marlinspike.parsers.recipe.parse_recipe_json",
    "menu": "marlinspike.parsers.menu.parse_menu_html",
    "ocr_menu": "marlinspike.parsers.ocr_menu.parse_menu_image_text",
    "canonical": "marlinspike.cli.load_notes_from_json",
}

# Attachment/utility formats: Marlinspike can process these (extract text,
# metadata, or convert them) but they aren't PKM *notes* -- there's no
# CanonicalNote-producing importer, so registry_key stays None, matching how
# generic 'pdf'/'png' magic-byte hits already behave.
_ATTACHMENT_EXTENSIONS = {
    ".docx": "docx",
    ".xlsx": "xlsx",
    ".psd": "psd",
    ".tiff": "tiff",
    ".tif": "tiff",
    ".heic": "heic",
    ".heif": "heic",
}

_CANONICAL_KEYS = ("id", "title", "body", "created_at", "source_system")


@dataclass
class DetectionResult:
    kind: str
    confidence: str  # "high", "medium", or "low"
    reason: str
    registry_key: Optional[str] = None

    @property
    def parser_path(self) -> Optional[str]:
        return _PARSER_PATHS.get(self.registry_key or self.kind)

    def to_dict(self) -> dict:
        return {
            "kind": self.kind,
            "confidence": self.confidence,
            "registry_key": self.registry_key,
            "parser": self.parser_path,
            "reason": self.reason,
        }


def _detect_note_dict_kind(d: dict) -> Optional[str]:
    """Returns 'bear', 'keep', or None for a single-note-shaped dict, used by
    both the single-JSON-file path and the directory-of-one-note-per-file
    path (Bear/Keep bulk exports commonly write one JSON file per note)."""
    if not isinstance(d, dict):
        return None
    if "text" in d and any(k in d for k in ("creationDate", "modificationDate")):
        return "bear"
    if any(k in d for k in ("textContent", "listContent")) and any(
        k in d for k in ("createdTimestampUsec", "userEditedTimestampUsec", "isArchived", "isPinned", "isTrashed")
    ):
        return "keep"
    return None


def _looks_like_standard_notes_backup(data: Any) -> bool:
    if not isinstance(data, dict):
        return False
    items = data.get("items")
    if not isinstance(items, list) or not items:
        return False
    return isinstance(items[0], dict) and "content_type" in items[0]


def detect_source(path: Union[str, Path]) -> DetectionResult:
    p = Path(path)
    if not p.exists():
        return DetectionResult("missing", "low", f"Path does not exist: {p}")

    if p.is_dir():
        return _classify_directory(p)

    suffix = p.suffix.lower()

    if suffix == ".enex":
        return DetectionResult("evernote", "high", "File extension '.enex' is the Evernote export format.", "evernote")
    if suffix == ".jex":
        return DetectionResult("joplin", "high", "File extension '.jex' is the Joplin export archive format.", "joplin")

    if suffix in _ATTACHMENT_EXTENSIONS:
        kind = _ATTACHMENT_EXTENSIONS[suffix]
        return DetectionResult(
            kind, "high",
            f"File extension '{suffix}' matches the {kind} attachment format. "
            f"No PKM note importer is registered for this format -- it's processed as an attachment/utility file.",
        )

    if suffix in (".sqlite", ".db"):
        return _classify_sqlite(p)

    if zipfile.is_zipfile(p):
        return _classify_zip(p)

    if suffix in (".html", ".htm"):
        return DetectionResult("menu", "high", "HTML web page containing potential menu or Schema.org recipe content.", "menu")

    if suffix == ".json":
        return _classify_json(p)

    fmt = sniff_file_format(p)
    if fmt:
        return DetectionResult(fmt, "medium", f"Magic-byte signature matches '{fmt}'. No PKM note importer is registered for this raw format.")

    return DetectionResult("unknown", "low", "Could not identify file format from extension or content.")


def _classify_directory(p: Path) -> DetectionResult:
    if (p / ".obsidian").is_dir():
        md_files = list(p.glob("**/*.md"))
        return DetectionResult(
            "obsidian", "high",
            f"Directory contains an '.obsidian' config folder ({len(md_files)} markdown file(s)), "
            f"matching an Obsidian vault -- routed separately from Logseq to avoid outliner-bullet "
            f"stripping mangling prose notes.",
            "obsidian",
        )

    md_files = list(p.glob("**/*.md"))
    if md_files:
        confidence = "high" if len(md_files) > 1 else "medium"
        return DetectionResult(
            "logseq", confidence,
            f"Directory contains {len(md_files)} markdown file(s), matching a Logseq vault layout.",
            "logseq",
        )

    json_files = sorted(p.glob("*.json"))
    if json_files:
        try:
            sample = json.loads(json_files[0].read_text(encoding="utf-8"))
        except Exception:
            sample = None
        note_kind = _detect_note_dict_kind(sample) if isinstance(sample, dict) else None
        if note_kind:
            return DetectionResult(
                note_kind, "medium",
                f"Directory contains {len(json_files)} JSON file(s); sampled '{json_files[0].name}' "
                f"matches the {note_kind.title()} single-note export shape.",
                note_kind,
            )

    return DetectionResult("unknown-directory", "low", "Directory contains no recognizable PKM export files.")


def _classify_sqlite(p: Path) -> DetectionResult:
    try:
        conn = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        try:
            cursor = conn.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = {row[0] for row in cursor.fetchall()}
        finally:
            conn.close()
    except Exception as e:
        return DetectionResult("sqlite", "low", f"Could not inspect SQLite schema: {e}")

    if "ZICCLOUDSYNCINGOBJECT" in tables and "ZICNOTEBODY" in tables:
        return DetectionResult(
            "apple_notes", "high",
            "SQLite database contains Apple Notes CoreData tables (ZICCLOUDSYNCINGOBJECT, ZICNOTEBODY).",
            "apple_notes",
        )
    return DetectionResult("sqlite", "low", "SQLite database detected, but no known Apple Notes schema found.")


def _classify_zip(p: Path) -> DetectionResult:
    try:
        with zipfile.ZipFile(p, "r") as z:
            names = z.namelist()
    except Exception as e:
        return DetectionResult("zip", "low", f"Zip archive could not be read: {e}")

    if any(n.endswith("Journal.json") for n in names):
        return DetectionResult("dayone", "high", "Zip archive contains 'Journal.json', the Day One export manifest.", "dayone")

    if "conversations.json" in names:
        try:
            with zipfile.ZipFile(p, "r") as z:
                sample = json.loads(z.read("conversations.json").decode("utf-8", errors="ignore"))
            if isinstance(sample, list) and sample and isinstance(sample[0], dict) and "mapping" in sample[0]:
                return DetectionResult("chatgpt", "high", "Zip archive contains 'conversations.json' with ChatGPT mappings.", "chatgpt")
        except Exception:
            pass

    if any(n.endswith("notes.json") or n.endswith("source.json") for n in names):
        return DetectionResult("simplenote", "high", "Zip archive contains a SimpleNote 'notes.json'/'source.json' manifest.", "simplenote")

    backup_candidates = [n for n in names if n.lower().endswith((".txt", ".json"))]
    for name in backup_candidates:
        try:
            with zipfile.ZipFile(p, "r") as z:
                sample = json.loads(z.read(name).decode("utf-8", errors="ignore"))
        except Exception:
            continue
        if _looks_like_standard_notes_backup(sample):
            return DetectionResult(
                "standard_notes", "high",
                f"Zip member '{name}' matches the Standard Notes backup shape ({{'items': [{{'content_type': ...}}]}}).",
                "standard_notes",
            )

    md_names = [n for n in names if n.endswith(".md")]
    if md_names:
        confidence = "high" if len(md_names) > 1 else "medium"
        return DetectionResult(
            "logseq", confidence,
            f"Zip archive contains {len(md_names)} markdown file(s), matching a Logseq vault export.",
            "logseq",
        )

    json_names = [n for n in names if n.endswith(".json")]
    if json_names:
        try:
            with zipfile.ZipFile(p, "r") as z:
                sample = json.loads(z.read(json_names[0]).decode("utf-8", errors="ignore"))
            if isinstance(sample, list) and sample and all(isinstance(i, dict) for i in sample) \
                    and any(("children" in i or "title" in i) for i in sample):
                return DetectionResult(
                    "roam", "medium",
                    f"Zip member '{json_names[0]}' looks like a Roam Research page export.",
                    "roam",
                )
        except Exception:
            pass
        return DetectionResult("zip", "low", "Zip archive contains JSON, but its structure did not match a known PKM export.")

    txt_names = [n for n in names if n.endswith(".txt")]
    if txt_names:
        return DetectionResult(
            "simplenote", "medium",
            f"Zip archive contains {len(txt_names)} plain-text note file(s), matching a SimpleNote text export.",
            "simplenote",
        )

    return DetectionResult("zip", "low", "Generic zip archive; no recognizable PKM export contents found.")


def _classify_json(p: Path) -> DetectionResult:
    try:
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception as e:
        return DetectionResult("json", "low", f"File has a .json extension but failed to parse: {e}")

    if isinstance(data, list) and data and all(isinstance(r, dict) for r in data):
        first = data[0]

        if "Design ID" in first or "Concept" in first:
            return DetectionResult(
                "airtable_poc", "high",
                "JSON rows contain Airtable POC fields ('Design ID'/'Concept').",
                "airtable_poc",
            )

        if all(k in first for k in _CANONICAL_KEYS):
            return DetectionResult(
                "canonical", "high",
                "JSON matches Marlinspike's canonical note schema (already migrated).",
            )

        if "conversation_id" in first and any(k in first for k in ("sender", "role", "text", "content")):
            return DetectionResult(
                "claude", "high",
                "JSON rows match Claude flat conversation export format.",
                "claude",
            )

        if "uuid" in first and any(k in first for k in ("chat_messages", "messages")):
            return DetectionResult(
                "claude", "high",
                "JSON rows match Claude nested conversation export format.",
                "claude",
            )

        if "id" in first and "mapping" in first:
            return DetectionResult(
                "chatgpt", "high",
                "JSON matches ChatGPT export schema (conversations with mappings).",
                "chatgpt",
            )

        note_kind = _detect_note_dict_kind(first)
        if note_kind:
            return DetectionResult(
                note_kind, "medium",
                f"JSON is a list whose entries match the {note_kind.title()} single-note export shape.",
                note_kind,
            )

        if all(("children" in r or "title" in r) for r in data):
            return DetectionResult("roam", "medium", "JSON is a list of page objects, matching a Roam Research export.", "roam")

        if "content" in first and any(k in first for k in ("creationDate", "modificationDate", "pinned", "deleted")):
            return DetectionResult(
                "simplenote", "medium",
                "JSON rows contain SimpleNote-style fields ('content' + note metadata).",
                "simplenote",
            )

        if "recipeIngredient" in first or "recipeInstructions" in first or "ingredientLines" in first:
            return DetectionResult(
                "recipe", "high",
                "JSON list contains recipe fields (recipeIngredient/recipeInstructions).",
                "recipe",
            )

    elif isinstance(data, dict):
        note_kind = _detect_note_dict_kind(data)
        if note_kind:
            return DetectionResult(
                note_kind, "high",
                f"JSON object matches the {note_kind.title()} single-note export shape.",
                note_kind,
            )

        if _looks_like_standard_notes_backup(data):
            return DetectionResult(
                "standard_notes", "high",
                "JSON matches the Standard Notes backup shape ({'items': [{'content_type': ...}]}).",
                "standard_notes",
            )

        if "entries" in data:
            return DetectionResult("dayone", "high", "JSON has a top-level 'entries' key, matching a Day One journal export.", "dayone")

        if "conversations" in data or "chats" in data:
            # Could be Claude Desktop export
            convs = data.get("conversations") or data.get("chats")
            if isinstance(convs, list) and convs and isinstance(convs[0], dict) and any(k in convs[0] for k in ("chat_messages", "messages", "uuid")):
                return DetectionResult(
                    "claude", "high",
                    "JSON object has 'conversations' key matching Claude export format.",
                    "claude",
                )

        if "tabs" in data:
            # Could be Cursor tab export
            tabs = data.get("tabs")
            if isinstance(tabs, list) and tabs and isinstance(tabs[0], dict) and any(k in tabs[0] for k in ("tabId", "bubbles", "messages")):
                return DetectionResult(
                    "cursor", "high",
                    "JSON object has 'tabs' key matching Cursor chat history export format.",
                    "cursor",
                )

        if "tabId" in data and any(k in data for k in ("bubbles", "messages")):
            return DetectionResult(
                "cursor", "high",
                "JSON matches Cursor single tab chat export format.",
                "cursor",
            )

        if "id" in data and "mapping" in data:
            return DetectionResult(
                "chatgpt", "high",
                "JSON matches ChatGPT single conversation schema.",
                "chatgpt",
            )

        if "Design ID" in data or "Concept" in data:
            return DetectionResult("airtable_poc", "high", "JSON object contains Airtable POC fields ('Design ID'/'Concept').", "airtable_poc")

        if "recipeIngredient" in data or "recipeInstructions" in data or "ingredientLines" in data:
            return DetectionResult(
                "recipe", "high",
                "JSON object contains recipe fields (recipeIngredient/recipeInstructions).",
                "recipe",
            )

        if all(k in data for k in _CANONICAL_KEYS):
            return DetectionResult("canonical", "high", "JSON matches Marlinspike's canonical note schema (already migrated).")

    return DetectionResult("json", "low", "Generic JSON file; structure did not match a known PKM export schema.")
