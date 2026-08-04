"""Shared malformed-XML recovery helpers for ENEX (Evernote export) parsing.

Both the CanonicalNote-producing importer (marlinspike.importers.evernote)
and the dict-producing Harbor adapter (marlinspike.adapters.enex_adapter)
need the same document-level resilience: a single malformed root element,
a truncated file, or a duplicate note shouldn't destroy notes that ARE
well-formed.
"""

from __future__ import annotations

import logging
import re
from xml.etree import ElementTree as ET

logger = logging.getLogger("marlinspike.importers.enex_recovery")

_NOTE_BLOCK_RE = re.compile(r"<note\b[^>]*>.*?</note\s*>", re.DOTALL | re.IGNORECASE)
_UTF8_BOM = b"\xef\xbb\xbf"


def decode_enex_bytes(data: bytes) -> str:
    """Decode raw .enex bytes to text, tolerating BOMs and legacy encodings."""
    if data.startswith(_UTF8_BOM):
        data = data[len(_UTF8_BOM):]
    try:
        return data.decode("utf-8")
    except UnicodeDecodeError:
        # Legacy exports occasionally declare UTF-8 but are actually Latin-1/cp1252.
        return data.decode("latin-1")


def _recover_note_elements(text: str) -> tuple[list[ET.Element], list[str]]:
    """Best-effort salvage of individual <note> blocks from a document that
    failed to parse as a whole (broken/missing root, trailing garbage,
    truncation, or one note whose invalid XML poisons the rest)."""
    elements: list[ET.Element] = []
    warnings: list[str] = []
    matches = list(_NOTE_BLOCK_RE.finditer(text))
    if not matches:
        return elements, warnings

    for index, match in enumerate(matches, start=1):
        block = match.group(0)
        try:
            elements.append(ET.fromstring(block))
        except ET.ParseError as exc:
            warnings.append(f"Recovery parse: dropped unrecoverable note block #{index}: {exc}")

    trailing = text[matches[-1].end():]
    if "<note" in trailing.lower():
        warnings.append(
            "Recovery parse: trailing content after the last recovered note looks like an "
            "incomplete/truncated note block -- dropped."
        )
    return elements, warnings


def parse_enex_document(data: bytes) -> tuple[list[ET.Element], list[str]]:
    """Parse raw .enex bytes into a list of <note> elements plus warnings.

    Tries a normal whole-document parse first (unchanged behavior for
    well-formed files). If that fails -- malformed XML, truncated file,
    broken root -- falls back to regex-isolating each <note> block and
    parsing them independently, so well-formed notes survive even when the
    document as a whole doesn't parse.
    """
    text = decode_enex_bytes(data)
    try:
        root = ET.fromstring(text)
    except ET.ParseError as exc:
        elements, recovery_warnings = _recover_note_elements(text)
        if not elements:
            message = f"Failed to parse ENEX document and no recoverable <note> blocks found: {exc}"
            logger.error(message)
            return [], [message]
        warnings = [
            f"Whole-document XML parse failed ({exc}); recovered {len(elements)} "
            f"note block(s) via fallback extraction."
        ]
        warnings.extend(recovery_warnings)
        for w in recovery_warnings:
            logger.warning(w)
        return elements, warnings

    return root.findall("note"), []


def dedupe_notes(elements: list[ET.Element], id_fn) -> tuple[list[ET.Element], list[str]]:
    """Drop <note> elements whose id_fn-derived id repeats an earlier one.

    First occurrence wins. Keeps re-imports of the same export idempotent
    and handles legacy exports containing literal duplicate <note> nodes.
    """
    seen: set[str] = set()
    unique: list[ET.Element] = []
    warnings: list[str] = []
    for el in elements:
        note_id = id_fn(el)
        if note_id in seen:
            message = f"Duplicate note id '{note_id}' -- keeping first occurrence, dropping duplicate."
            warnings.append(message)
            logger.warning(message)
            continue
        seen.add(note_id)
        unique.append(el)
    return unique, warnings
