"""Standard Notes ("Export Backup") importer.

Implemented against Standard Notes' documented, publicly-known export
format: a zip archive (or raw .txt/.json file) containing a JSON document
shaped:

    {"items": [
        {"uuid", "content_type", "content": {...}, "created_at",
         "updated_at", "deleted"},
        ...
    ]}

Note items have content_type == "Note" with content.title/content.text.
Tag items have content_type == "Tag" with content.title and
content.references: [{"uuid", "content_type"}] pointing at note uuids.

CAVEAT: this has not been validated against a real production Standard
Notes export (no sample was available); it targets the publicly documented
schema shape. Treat as partially verified until confirmed against a real
export.
"""

from __future__ import annotations

import json
import logging
import zipfile
from pathlib import Path
from typing import Any, List, Tuple

from marlinspike.canonical.models import CanonicalNote

logger = logging.getLogger("marlinspike.importers.standard_notes")


def _load_backup_json(text: str, source: str) -> Tuple[Any, List[str]]:
    try:
        return json.loads(text), []
    except json.JSONDecodeError as exc:
        message = f"Failed to parse Standard Notes backup ({source}): invalid JSON: {exc}"
        logger.error(message)
        return None, [message]


def _read_backup_text(path: Path) -> Tuple[str, str]:
    """Returns (text, source_label). Handles zip-wrapped or raw text/json."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path, "r") as z:
            candidates = [n for n in z.namelist() if n.lower().endswith((".txt", ".json"))]
            if not candidates:
                raise ValueError("No backup .txt/.json file found inside the Standard Notes zip archive.")
            name = candidates[0]
            return z.read(name).decode("utf-8", errors="ignore"), name
    return path.read_text(encoding="utf-8"), path.name


def parse_standard_notes_export(path: Path | str) -> Tuple[List[CanonicalNote], List[str]]:
    """Parse a Standard Notes backup export into (notes, warnings).

    Malformed top-level JSON returns an empty result plus one error message.
    A malformed individual item is skipped and logged, not fatal to the rest
    of the batch.
    """
    path = Path(path)
    warnings: List[str] = []

    try:
        text, source_label = _read_backup_text(path)
    except (ValueError, OSError) as exc:
        message = f"Failed to read Standard Notes export ({path}): {exc}"
        logger.error(message)
        return [], [message]

    data, load_warnings = _load_backup_json(text, source_label)
    warnings.extend(load_warnings)
    if data is None:
        return [], warnings

    if not isinstance(data, dict) or not isinstance(data.get("items"), list):
        warnings.append(f"Standard Notes export ({source_label}) has no 'items' list -- nothing to import.")
        return [], warnings

    items = data["items"]

    # Build note_uuid -> [tag names] from Tag items' references.
    tags_by_note_uuid: dict[str, List[str]] = {}
    for item in items:
        if not isinstance(item, dict) or item.get("content_type") != "Tag":
            continue
        content = item.get("content") or {}
        if not isinstance(content, dict):
            continue
        tag_title = content.get("title")
        references = content.get("references")
        if not tag_title or not isinstance(references, list):
            continue
        for ref in references:
            if isinstance(ref, dict) and ref.get("content_type") == "Note" and ref.get("uuid"):
                tags_by_note_uuid.setdefault(ref["uuid"], []).append(tag_title)

    notes: List[CanonicalNote] = []
    for index, item in enumerate(items):
        if not isinstance(item, dict):
            warnings.append(f"Skipped malformed Standard Notes item at index {index}: not a JSON object")
            continue
        if item.get("content_type") != "Note":
            continue
        if item.get("deleted"):
            continue

        try:
            note_uuid = item.get("uuid") or f"standard-notes-{index}"
            content = item.get("content") or {}
            title = (content.get("title") or "Untitled Note") if isinstance(content, dict) else "Untitled Note"
            body = (content.get("text") or "") if isinstance(content, dict) else ""
            created_at = item.get("created_at") or ""
            updated_at = item.get("updated_at") or created_at

            notes.append(CanonicalNote(
                id=note_uuid,
                title=title,
                body=body,
                created_at=created_at,
                updated_at=updated_at,
                source_system="standard_notes",
                tags=tags_by_note_uuid.get(note_uuid, []),
                properties={},
                attachments=[],
            ))
        except Exception as exc:
            message = f"Skipped malformed Standard Notes item at index {index}: {exc}"
            logger.error(message)
            warnings.append(message)

    return notes, warnings
