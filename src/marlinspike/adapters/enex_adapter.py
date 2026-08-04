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
import html
import logging
from pathlib import Path
from typing import Optional

from dateutil import parser as dateparser
from markdownify import MarkdownConverter

from marlinspike.importers.enex_recovery import parse_enex_document, dedupe_notes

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


def _parse_attachments(note_el, note_label: str) -> tuple[list[dict], dict[str, str], list[str]]:
    """Returns (attachment metadata list, md5 -> filename map, warnings).

    A single corrupt resource is skipped and logged -- it no longer aborts
    the whole note.
    """
    attachments = []
    names_by_md5 = {}
    warnings = []
    for res_el in note_el.findall("resource"):
        data_el = res_el.find("data")
        if data_el is None or not data_el.text:
            continue
        raw = "".join(data_el.text.split())
        try:
            data = base64.b64decode(raw, validate=True)
        except (binascii.Error, ValueError) as exc:
            warnings.append(f"Skipped corrupt attachment in note '{note_label}': {exc}")
            continue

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

    return attachments, names_by_md5, warnings


def _render_markdown(content_xml: str, attachment_names: dict[str, str]) -> str:
    import re

    content = content_xml or ""
    stripped = content.strip()
    # Legacy export/migration tools sometimes double-escape the en-note
    # wrapper (e.g. "&lt;en-note&gt;...") instead of using a raw CDATA body.
    if not stripped.startswith("<en-note") and "&lt;en-note&gt;" in stripped:
        content = html.unescape(content)
    content = re.sub(r"<\?xml[^?]*\?>", "", content)
    content = re.sub(r"<!DOCTYPE[^>]*>", "", content)
    content = re.sub(r"</?en-note[^>]*>", "", content)

    converter = _ENMLConverter(attachment_names, heading_style="ATX", bullets="-")
    body_md = converter.convert(content)
    body_md = re.sub(r"\n{3,}", "\n\n", body_md).strip()
    return body_md


def _derive_note_id(note_el) -> str:
    guid = _text(note_el, "guid")
    if guid:
        return guid
    title_el = note_el.find("title")
    title = title_el.text if title_el is not None and title_el.text else "Untitled Note"
    created_raw = _text(note_el, "created") or ""
    return hashlib.md5(f"{title}{created_raw}".encode("utf-8")).hexdigest()


def _parse_note(note_el, notebook: str) -> tuple[dict, list[str]]:
    title_el = note_el.find("title")
    title = title_el.text if title_el is not None and title_el.text else "Untitled Note"

    content_el = note_el.find("content")
    content_xml = content_el.text if content_el is not None and content_el.text else ""

    note_id = _derive_note_id(note_el)
    created_raw = _text(note_el, "created")
    created_at = _normalize_date(created_raw)
    updated_at = _normalize_date(_text(note_el, "updated")) or created_at

    tags = [t.text.strip() for t in note_el.findall("tag") if t.text and t.text.strip()]

    source_url = None
    author = None
    geo = None
    attrs_el = note_el.find("note-attributes")
    if attrs_el is not None:
        source_url = _text(attrs_el, "source-url")
        author = _text(attrs_el, "author")
        geo = _parse_geo(attrs_el)

    attachments, attachment_names, attachment_warnings = _parse_attachments(note_el, note_id)
    body_markdown = _render_markdown(content_xml, attachment_names)

    note = {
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
    return note, attachment_warnings


def parse_enex_bytes(data: bytes, notebook: str) -> tuple[list[dict], list[str]]:
    """Parse raw .enex bytes into (notes, error_messages). Bad notes are skipped.

    Tolerant of malformed/truncated XML (recovers well-formed <note> blocks
    around a poisoned one), duplicate <note> guids (first occurrence wins),
    and per-note/per-attachment failures.
    """
    notes: list[dict] = []
    errors: list[str] = []

    note_elements, doc_warnings = parse_enex_document(data)
    for w in doc_warnings:
        errors.append(f"[{notebook}] {w}" if notebook else w)

    note_elements, dedup_warnings = dedupe_notes(note_elements, _derive_note_id)
    for w in dedup_warnings:
        errors.append(f"[{notebook}] {w}" if notebook else w)

    for note_el in note_elements:
        guid = _text(note_el, "guid") or "<no-guid>"
        title = _text(note_el, "title") or "<untitled>"
        try:
            note, attachment_warnings = _parse_note(note_el, notebook)
        except (binascii.Error, ValueError, AttributeError) as exc:
            message = f"Skipped malformed note '{title}' ({guid}) in notebook '{notebook}': {exc}"
            logger.error(message)
            errors.append(message)
            continue
        errors.extend(attachment_warnings)
        notes.append(note)

    return notes, errors


_REQUIRED_NOTE_FIELDS = ("id", "title", "body_markdown", "created_at")
_REQUIRED_ATTACHMENT_FIELDS = ("filename", "mime", "size_bytes", "blob_warning")


def validate_enex_note(note: dict) -> list[str]:
    """Hand-rolled schema check for the dict shape produced by this adapter.

    Returns a list of human-readable error strings; an empty list means the
    note matches the documented Harbor ingest contract shape.
    """
    errors = []
    for field in _REQUIRED_NOTE_FIELDS:
        if not note.get(field):
            errors.append(f"Missing required field: '{field}'")

    attachments = note.get("attachments", [])
    if not isinstance(attachments, list):
        errors.append(f"Field 'attachments' must be a list, got {type(attachments).__name__}")
    else:
        for index, attachment in enumerate(attachments):
            if not isinstance(attachment, dict):
                errors.append(f"attachments[{index}] must be a dict, got {type(attachment).__name__}")
                continue
            for field in _REQUIRED_ATTACHMENT_FIELDS:
                if field not in attachment:
                    errors.append(f"attachments[{index}] missing required field: '{field}'")

    return errors


def parse_enex_file(path: Path | str) -> tuple[list[dict], list[str]]:
    """Parse a .enex file (single- or multi-note) into (notes, error_messages)."""
    path = Path(path)
    notebook = path.stem
    return parse_enex_bytes(path.read_bytes(), notebook)
