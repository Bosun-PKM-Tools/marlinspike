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
from typing import Optional, Union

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
    "canonical": "marlinspike.cli.load_notes_from_json",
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

    if suffix in (".sqlite", ".db"):
        return _classify_sqlite(p)

    if zipfile.is_zipfile(p):
        return _classify_zip(p)

    if suffix == ".json":
        return _classify_json(p)

    fmt = sniff_file_format(p)
    if fmt:
        return DetectionResult(fmt, "medium", f"Magic-byte signature matches '{fmt}'. No PKM note importer is registered for this raw format.")

    return DetectionResult("unknown", "low", "Could not identify file format from extension or content.")


def _classify_directory(p: Path) -> DetectionResult:
    md_files = list(p.glob("**/*.md"))
    if md_files:
        confidence = "high" if len(md_files) > 1 else "medium"
        return DetectionResult(
            "logseq", confidence,
            f"Directory contains {len(md_files)} markdown file(s), matching a Logseq vault layout.",
            "logseq",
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

        if all(("children" in r or "title" in r) for r in data):
            return DetectionResult("roam", "medium", "JSON is a list of page objects, matching a Roam Research export.", "roam")

        if "content" in first and any(k in first for k in ("creationDate", "modificationDate", "pinned", "deleted")):
            return DetectionResult(
                "simplenote", "medium",
                "JSON rows contain SimpleNote-style fields ('content' + note metadata).",
                "simplenote",
            )

    elif isinstance(data, dict):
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

        if all(k in data for k in _CANONICAL_KEYS):
            return DetectionResult("canonical", "high", "JSON matches Marlinspike's canonical note schema (already migrated).")

    return DetectionResult("json", "low", "Generic JSON file; structure did not match a known PKM export schema.")
