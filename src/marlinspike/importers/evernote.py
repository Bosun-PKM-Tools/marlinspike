import re
import base64
import hashlib
import logging
from pathlib import Path
from typing import List, Optional
from xml.etree import ElementTree as ET
from dateutil import parser as dateparser

from marlinspike.canonical.models import CanonicalNote, CanonicalAttachment, CanonicalProperty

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

def parse_evernote_enex(enex_path: Path) -> tuple[List[CanonicalNote], List[str]]:
    """
    Parses Evernote .enex file into a list of CanonicalNote objects.
    Returns (list_of_notes, list_of_warnings)
    """
    tree = ET.parse(enex_path)
    root = tree.getroot()
    
    notes = []
    warnings = []
    
    for note_el in root.findall("note"):
        title_el = note_el.find("title")
        title = title_el.text if title_el is not None and title_el.text else "Untitled Note"
        
        import datetime
        content_el = note_el.find("content")
        raw_content = content_el.text if content_el is not None and content_el.text else ""
        
        # Clean ENML wrappers from content if present
        if raw_content.strip().startswith("<en-note>"):
            raw_content = raw_content.replace("<en-note>", "").replace("</en-note>", "")
            
        # EDGE CASE: Strip out empty span/div tags left by Evernote Web Clipper
        # E.g. <span style="font-weight: bold;"> </span>
        raw_content = re.sub(r'<(span|div)[^>]*>\s*</\1>', '', raw_content, flags=re.IGNORECASE)
            
        guid_el = note_el.find("guid")
        guid = guid_el.text if guid_el is not None and guid_el.text else hashlib.md5(title.encode()).hexdigest()
        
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
        
        # Check lane prefix in tags
        lane = None
        for tag in tags:
            tag_lower = tag.lower()
            if "[marlinspike]" in tag_lower or "marlinspike" in tag_lower:
                lane = "marlinspike"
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
        warnings.extend(svg_warnings)
        
        # Handle standard attachments
        attachments = []
        for res_el in note_el.findall("resource"):
            data_el = res_el.find("data")
            if data_el is None or not data_el.text:
                continue
            try:
                raw_data = base64.b64decode(data_el.text.strip())
            except Exception as e:
                warnings.append(f"Failed to decode resource base64 in note {guid}: {e}")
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
        notes.append(note)
        
    return notes, warnings
