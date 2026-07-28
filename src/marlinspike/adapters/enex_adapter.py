"""
ENEX (Evernote export) ingest adapter.

Parses .enex files into plain JSON-serializable dicts, one per note:

    {
        "id", "title", "created_at", "updated_at", "tags", "notebook",
        "source_url", "author", "geo", "body_markdown",
        "attachments": [{"filename", "mime", "size_bytes", "blob_warning"}],
        "raw_html",
    }

This is intentionally independent of marlinspike.canonical.models.CanonicalNote
(used by marlinspike.importers.evernote / AdapterRegistry for the broader PKM
pipeline) — the output shape here matches the Harbor ingest contract, not the
canonical note schema.

A note whose resources or structure can't be parsed is skipped (its error is
logged and returned) so one bad note doesn't abort the whole batch.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import logging
from pathlib import Path
from typing import Optional
from xml.etree import ElementTree as ET

from dateutil import parser as dateparser
from markdownify import MarkdownConverter

logger = logging.getLogger("marlinspike.adapters.enex_adapter")

BLOB_WARNING_THRESHOLD_BYTES = 1_000_000

MIME_EXT = {
    "image/png": "png", "image/jpeg": "jpg", "image/gif": "gif",
    "image/webp": "webp", "image/svg+xml": "svg",
    "application/pdf": "pdf", "application/octet-stream": "bin",
}


class _ENMLConverter(MarkdownConverter):
    """markdownify subclass that understands Evernote's ENML extensions."""

    def __init__(self, attachment_names: dict[str, str], **opts):
        super().__init__(**opts)
        self.attachment_names = attachment_names  # md5 -> filename

    def convert_en_todo(self, el, text, parent_tags):
        checked = el.get("checked", "false").lower() == "true"
        return "- [x] " if checked else "- [ ] "

    def convert_en_media(self, el, text, parent_tags):
        md5 = el.get("hash")
        filename = self.attachment_names.get(md5, md5 or "attachment")
        return f"\n\n[attachment: {filename}]\n\n"

    def convert_en_codeblock(self, el, text, parent_tags):
        return f"\n```\n{text.strip()}\n```\n"

    def convert_en_crypt(self, el, text, parent_tags):
        return "\n> [!warning] Encrypted Evernote text — could not decrypt\n\n"

    def convert_div(self, el, text, parent_tags):
        text = text.strip()
        return f"{text}\n\n" if text else "\n"


def _text(el, tag: str) -> Optional[str]:
    child = el.find(tag)
    return child.text if child is not None and child.text else None


def _normalize_date(raw: Optional[str]) -> Optional[str]:
    if not raw:
        return None
    try:
        return dateparser.parse(raw).isoformat()
    except (ValueError, TypeError, OverflowError):
        return raw


def _parse_geo(attrs_el) -> Optional[dict]:
    lat = _text(attrs_el, "latitude")
    lon = _text(attrs_el, "longitude")
    if lat is None or lon is None:
        return None
    geo = {"latitude": float(lat), "longitude": float(lon)}
    alt = _text(attrs_el, "altitude")
    geo["altitude"] = float(alt) if alt is not None else None
    return geo


def _parse_attachments(note_el) -> tuple[list[dict], dict[str, str]]:
    """Returns (attachment metadata list, md5 -> filename map for body rendering)."""
    attachments = []
    names_by_md5 = {}
    for res_el in note_el.findall("resource"):
        data_el = res_el.find("data")
        if data_el is None or not data_el.text:
            continue
        raw = "".join(data_el.text.split())
        data = base64.b64decode(raw, validate=True)  # raises binascii.Error on corrupt input

        mime = _text(res_el, "mime") or "application/octet-stream"
        md5 = hashlib.md5(data).hexdigest()

        filename = None
        res_attrs = res_el.find("resource-attributes")
        if res_attrs is not None:
            filename = _text(res_attrs, "file-name")
        if not filename:
            filename = f"{md5}.{MIME_EXT.get(mime, 'bin')}"

        size_bytes = len(data)
        attachments.append({
            "filename": filename,
            "mime": mime,
            "size_bytes": size_bytes,
            "blob_warning": size_bytes > BLOB_WARNING_THRESHOLD_BYTES,
        })
        names_by_md5[md5] = filename

    return attachments, names_by_md5


def _render_markdown(content_xml: str, attachment_names: dict[str, str]) -> str:
    import re

    content = content_xml or ""
    content = re.sub(r"<\?xml[^?]*\?>", "", content)
    content = re.sub(r"<!DOCTYPE[^>]*>", "", content)
    content = re.sub(r"</?en-note[^>]*>", "", content)

    converter = _ENMLConverter(attachment_names, heading_style="ATX", bullets="-")
    body_md = converter.convert(content)
    body_md = re.sub(r"\n{3,}", "\n\n", body_md).strip()
    return body_md


def _parse_note(note_el, notebook: str) -> dict:
    title_el = note_el.find("title")
    title = title_el.text if title_el is not None and title_el.text else "Untitled Note"

    content_el = note_el.find("content")
    content_xml = content_el.text if content_el is not None and content_el.text else ""

    guid = _text(note_el, "guid")
    created_raw = _text(note_el, "created")
    created_at = _normalize_date(created_raw)
    updated_at = _normalize_date(_text(note_el, "updated")) or created_at

    note_id = guid or hashlib.md5(f"{title}{created_raw or ''}".encode("utf-8")).hexdigest()

    tags = [t.text.strip() for t in note_el.findall("tag") if t.text and t.text.strip()]

    source_url = None
    author = None
    geo = None
    attrs_el = note_el.find("note-attributes")
    if attrs_el is not None:
        source_url = _text(attrs_el, "source-url")
        author = _text(attrs_el, "author")
        geo = _parse_geo(attrs_el)

    attachments, attachment_names = _parse_attachments(note_el)
    body_markdown = _render_markdown(content_xml, attachment_names)

    return {
        "id": note_id,
        "title": title,
        "created_at": created_at,
        "updated_at": updated_at,
        "tags": tags,
        "notebook": notebook,
        "source_url": source_url,
        "author": author,
        "geo": geo,
        "body_markdown": body_markdown,
        "attachments": attachments,
        "raw_html": content_xml,
    }


def parse_enex_bytes(data: bytes, notebook: str) -> tuple[list[dict], list[str]]:
    """Parse raw .enex bytes into (notes, error_messages). Bad notes are skipped."""
    notes: list[dict] = []
    errors: list[str] = []

    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        message = f"Failed to parse ENEX document for notebook '{notebook}': {exc}"
        logger.error(message)
        errors.append(message)
        return notes, errors

    for note_el in root.findall("note"):
        guid = _text(note_el, "guid") or "<no-guid>"
        title = _text(note_el, "title") or "<untitled>"
        try:
            notes.append(_parse_note(note_el, notebook))
        except (binascii.Error, ValueError, AttributeError) as exc:
            message = f"Skipped malformed note '{title}' ({guid}) in notebook '{notebook}': {exc}"
            logger.error(message)
            errors.append(message)

    return notes, errors


def parse_enex_file(path: Path | str) -> tuple[list[dict], list[str]]:
    """Parse a .enex file (single- or multi-note) into (notes, error_messages)."""
    path = Path(path)
    notebook = path.stem
    return parse_enex_bytes(path.read_bytes(), notebook)
