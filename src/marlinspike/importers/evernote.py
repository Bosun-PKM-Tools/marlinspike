import re
import base64
import hashlib
import html
import logging
import datetime
from pathlib import Path
from typing import List, Optional
from xml.etree import ElementTree as ET
from dateutil import parser as dateparser

from marlinspike.canonical.models import CanonicalNote, CanonicalAttachment, CanonicalProperty
from marlinspike.importers.enex_recovery import parse_enex_document, dedupe_notes

logger = logging.getLogger("marlinspike.importers.evernote")

def parse_enex_date(raw: Optional[str]) -> str:
    if not raw:
        return ""
    try:
        return dateparser.parse(raw).isoformat()
    except Exception:
        return raw

def extract_svgs(content_xml: str, note_id: str) -> tuple[str, List[CanonicalAttachment], List[str]]:
    """
    Finds inline <svg>...</svg> blocks, validates them, and converts them to attachments.
    Returns (updated_content_xml, list_of_svg_attachments, list_of_warning_messages)
    """
    attachments = []
    warnings = []
    
    # Simple regex to locate <svg>...</svg> tags
    svg_pattern = re.compile(r'(<svg\b[^>]*>.*?</svg>)', re.DOTALL | re.IGNORECASE)
    
    offset = 0
    updated_xml = []
    last_end = 0
    svg_index = 1
    
    for match in svg_pattern.finditer(content_xml):
        start, end = match.span()
        raw_svg = match.group(1)
        
        # Validate XML structure
        is_valid = False
        try:
            # We wrap the SVG or try to parse it
            ET.fromstring(raw_svg)
            is_valid = True
        except ET.ParseError as pe:
            warnings.append(f"Malformed SVG in note {note_id} at index {svg_index}: {pe}")
            logger.warning(f"Malformed SVG in note {note_id}: {pe}")
            
        updated_xml.append(content_xml[last_end:start])
        
        if is_valid:
            md5_hash = hashlib.md5(raw_svg.encode("utf-8")).hexdigest()
            filename = f"vector_extract_{svg_index}.svg"
            
            # Create attachment
            attachment = CanonicalAttachment(
                md5=md5_hash,
                mime_type="image/svg+xml",
                filename=filename,
                data=raw_svg.encode("utf-8")
            )
            attachments.append(attachment)
            
            # Replace inline SVG with <en-media>
            placeholder = f'<en-media type="image/svg+xml" hash="{md5_hash}" />'
            updated_xml.append(placeholder)
            svg_index += 1
        else:
            # Keep original inline content intact
            updated_xml.append(raw_svg)
            
        last_end = end
        
    updated_xml.append(content_xml[last_end:])
    return "".join(updated_xml), attachments, warnings

def _derive_note_id(note_el) -> str:
    guid_el = note_el.find("guid")
    if guid_el is not None and guid_el.text and guid_el.text.strip():
        return guid_el.text.strip()
    title_el = note_el.find("title")
    title = title_el.text if title_el is not None and title_el.text else "Untitled Note"
    created_el = note_el.find("created")
    created_raw = created_el.text if created_el is not None and created_el.text else ""
    return hashlib.md5(f"{title}{created_raw}".encode("utf-8")).hexdigest()


def _unwrap_en_note(raw_content: str) -> str:
    stripped = raw_content.strip()
    # Legacy export/migration tools sometimes double-escape the en-note
    # wrapper (e.g. "&lt;en-note&gt;...") instead of using a raw CDATA body.
    if not stripped.startswith("<en-note") and "&lt;en-note&gt;" in stripped:
        raw_content = html.unescape(raw_content)

    if raw_content.strip().startswith("<en-note>"):
        raw_content = raw_content.replace("<en-note>", "").replace("</en-note>", "")

    # EDGE CASE: Strip out empty span/div tags left by Evernote Web Clipper
    # E.g. <span style="font-weight: bold;"> </span>
    raw_content = re.sub(r'<(span|div)[^>]*>\s*</\1>', '', raw_content, flags=re.IGNORECASE)
    return raw_content


def _parse_note_element(note_el) -> CanonicalNote:
    title_el = note_el.find("title")
    title = title_el.text if title_el is not None and title_el.text else "Untitled Note"

    content_el = note_el.find("content")
    raw_content = content_el.text if content_el is not None and content_el.text else ""
    raw_content = _unwrap_en_note(raw_content)

    guid = _derive_note_id(note_el)

    created_el = note_el.find("created")
    created_at = parse_enex_date(created_el.text if (created_el is not None and created_el.text) else "")
    if not created_at:
        created_at = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")

    updated_el = note_el.find("updated")
    updated_at = parse_enex_date(updated_el.text if (updated_el is not None and updated_el.text) else "")
    if not updated_at:
        updated_at = created_at

    # Parse tags safely, stripping whitespaces and filtering empty
    tags = [t.text.strip() for t in note_el.findall("tag") if t.text and t.text.strip()]

    # Check lane prefix in tags.
    # Supports both the legacy fid-note-parser [SwS] / see-what-sticks naming
    # and the current marlinspike lane identifiers.
    lane = None
    for tag in tags:
        tag_lower = tag.lower()
        if "[marlinspike]" in tag_lower or "marlinspike" in tag_lower:
            lane = "marlinspike"
        elif "[sws]" in tag_lower or "see-what-sticks" in tag_lower:
            # Legacy fid-note-parser lane alias — harvested from fid-note-parser
            lane = "see-what-sticks"
        elif "[ap]" in tag_lower or "access-paralegal" in tag_lower:
            lane = "access-paralegal"
        elif "[pod]" in tag_lower or "print-on-demand" in tag_lower:
            lane = "print-on-demand"
        elif "[software]" in tag_lower:
            lane = "software"

    # Handle dynamic properties
    properties = {}
    attrs_el = note_el.find("note-attributes")
    if attrs_el is not None:
        author_el = attrs_el.find("author")
        if author_el is not None and author_el.text:
            properties["author"] = CanonicalProperty("author", author_el.text, "text")

        source_url_el = attrs_el.find("source-url")
        if source_url_el is not None and source_url_el.text:
            properties["source_url"] = CanonicalProperty("source_url", source_url_el.text, "url")

    # Extract SVGs before normal attachment handling
    processed_content, svg_attachments, svg_warnings = extract_svgs(raw_content, guid)

    # Handle standard attachments -- a corrupt resource is skipped, not fatal to the note.
    attachments = []
    for res_el in note_el.findall("resource"):
        data_el = res_el.find("data")
        if data_el is None or not data_el.text:
            continue
        try:
            raw_data = base64.b64decode(data_el.text.strip(), validate=True)
        except Exception as e:
            svg_warnings.append(f"Failed to decode resource base64 in note {guid}: {e}")
            continue

        mime_el = res_el.find("mime")
        mime = mime_el.text if mime_el is not None and mime_el.text else "application/octet-stream"
        md5_hash = hashlib.md5(raw_data).hexdigest()

        filename = None
        res_attrs = res_el.find("resource-attributes")
        if res_attrs is not None:
            fn_el = res_attrs.find("file-name")
            if fn_el is not None:
                filename = fn_el.text

        if not filename:
            ext = mime.split("/")[-1] if "/" in mime else "bin"
            filename = f"attachment_{md5_hash[:8]}.{ext}"

        attachments.append(
            CanonicalAttachment(
                md5=md5_hash,
                mime_type=mime,
                filename=filename,
                data=raw_data
            )
        )

    # Combine SVG extracts and standard attachments
    attachments.extend(svg_attachments)

    note = CanonicalNote(
        id=guid,
        title=title,
        body=processed_content,
        created_at=created_at,
        updated_at=updated_at,
        source_system="evernote",
        lane=lane,
        tags=tags,
        properties=properties,
        attachments=attachments
    )
    return note, svg_warnings


def parse_evernote_enex(enex_path: Path) -> tuple[List[CanonicalNote], List[str]]:
    """
    Parses Evernote .enex file into a list of CanonicalNote objects.
    Returns (list_of_notes, list_of_warnings)

    Tolerant of malformed/truncated XML (recovers well-formed <note> blocks
    around a poisoned one), duplicate <note> guids (first occurrence wins),
    and per-note/per-attachment failures (skipped and logged, not fatal to
    the rest of the batch).
    """
    data = Path(enex_path).read_bytes()
    note_elements, doc_warnings = parse_enex_document(data)
    warnings = list(doc_warnings)

    note_elements, dedup_warnings = dedupe_notes(note_elements, _derive_note_id)
    warnings.extend(dedup_warnings)

    notes = []
    for note_el in note_elements:
        note_id = _derive_note_id(note_el)
        try:
            note, note_warnings = _parse_note_element(note_el)
        except Exception as exc:
            message = f"Skipped malformed note '{note_id}': {exc}"
            logger.error(message)
            warnings.append(message)
            continue
        warnings.extend(note_warnings)
        notes.append(note)

    return notes, warnings
