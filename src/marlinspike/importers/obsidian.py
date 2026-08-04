"""Obsidian vault importer.

Obsidian vaults are, structurally, just directories of Markdown files with
optional YAML frontmatter -- prose documents, not Logseq's block-outliner
format. Routing an Obsidian vault through logseq.py would run every note
through Logseq's `key:: value` bullet-property parsing and outliner
bullet/indent-stripping logic, which assumes a fundamentally different
document shape and would mangle ordinary prose paragraphs/indentation.

This importer treats each .md file as plain Markdown + YAML frontmatter,
with no outliner-specific transformation of the body.
"""

from __future__ import annotations

import hashlib
import logging
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

from dateutil import parser as dateparser

from marlinspike.canonical.models import CanonicalNote, CanonicalProperty

logger = logging.getLogger("marlinspike.importers.obsidian")

_FRONTMATTER_RE = re.compile(r"^---\s*\n(.*?\n)---\s*\n?", re.DOTALL)
_FIELD_RE = re.compile(r"^([a-zA-Z0-9_\-]+):\s*(.*)$")
_LIST_ITEM_RE = re.compile(r"^\s*-\s+(.*)$")
_METADATA_KEYS = {
    "title", "tags", "tag", "created", "created_at", "date", "updated", "updated_at", "modified",
}


def _parse_frontmatter(content: str) -> Tuple[Dict[str, Any], str]:
    """Minimal YAML-frontmatter parser: supports scalar `key: value`,
    inline lists `key: [a, b]`, and block lists `key:\\n  - item`. Not a
    full YAML parser -- Obsidian frontmatter in practice is almost always
    one of these simple shapes, and this avoids adding a new dependency."""
    match = _FRONTMATTER_RE.match(content)
    if not match:
        return {}, content

    fm_text = match.group(1)
    body = content[match.end():]

    fields: Dict[str, Any] = {}
    current_list_key = None
    for line in fm_text.splitlines():
        if not line.strip():
            continue

        list_item = _LIST_ITEM_RE.match(line)
        if list_item and current_list_key is not None:
            fields.setdefault(current_list_key, [])
            fields[current_list_key].append(list_item.group(1).strip())
            continue

        field = _FIELD_RE.match(line)
        if not field:
            continue
        key, val = field.groups()
        val = val.strip()
        if not val:
            current_list_key = key
            fields[key] = []
        else:
            current_list_key = None
            if val.startswith("[") and val.endswith("]"):
                fields[key] = [v.strip().strip('"').strip("'") for v in val[1:-1].split(",") if v.strip()]
            else:
                fields[key] = val.strip('"').strip("'")

    return fields, body


def _parse_date(raw: Any) -> str:
    if not raw:
        return ""
    try:
        return dateparser.parse(str(raw)).isoformat()
    except Exception:
        return str(raw)


def parse_obsidian_note(content: str, default_title: str, file_ref: str) -> CanonicalNote:
    frontmatter, body = _parse_frontmatter(content)

    title = frontmatter.get("title") or default_title
    if not frontmatter.get("title"):
        heading = re.search(r"^\s*#\s+(.+)$", body, re.MULTILINE)
        if heading:
            title = heading.group(1).strip()

    tags_raw = frontmatter.get("tags") or frontmatter.get("tag") or []
    if isinstance(tags_raw, str):
        tags_raw = [t for t in re.split(r"[,\s]+", tags_raw) if t]
    tags = [str(t).lstrip("#").strip() for t in tags_raw if str(t).strip()]

    created_at = _parse_date(frontmatter.get("created") or frontmatter.get("created_at") or frontmatter.get("date"))
    if not created_at:
        import datetime
        created_at = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")

    updated_at = _parse_date(frontmatter.get("updated") or frontmatter.get("updated_at") or frontmatter.get("modified"))
    if not updated_at:
        updated_at = created_at

    properties = {
        k: CanonicalProperty(k, v, "text")
        for k, v in frontmatter.items()
        if k not in _METADATA_KEYS
    }

    note_id = hashlib.md5(file_ref.encode("utf-8")).hexdigest()[:12]

    return CanonicalNote(
        id=note_id,
        title=title,
        body=body.strip(),
        created_at=created_at,
        updated_at=updated_at,
        source_system="obsidian",
        tags=tags,
        properties=properties,
        attachments=[],
    )


def parse_obsidian_vault(vault_path: Path) -> Tuple[List[CanonicalNote], List[str]]:
    """Parses an Obsidian vault directory into (notes, warnings). A single
    unreadable/malformed file is skipped and logged, not fatal to the rest
    of the vault import."""
    vault_path = Path(vault_path)
    notes: List[CanonicalNote] = []
    warnings: List[str] = []

    if not vault_path.is_dir():
        message = f"Obsidian importer expects a vault directory, got: {vault_path}"
        logger.error(message)
        return notes, [message]

    for file_path in sorted(vault_path.glob("**/*.md")):
        try:
            content = file_path.read_text(encoding="utf-8")
            notes.append(parse_obsidian_note(content, file_path.stem, str(file_path)))
        except Exception as e:
            message = f"Failed to parse file {file_path}: {e}"
            logger.warning(message)
            warnings.append(message)

    return notes, warnings
