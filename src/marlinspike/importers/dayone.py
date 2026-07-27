import json
import zipfile
import logging
import datetime
from pathlib import Path
from typing import List, Tuple, Dict, Any
from marlinspike.canonical.models import CanonicalNote, CanonicalAttachment

logger = logging.getLogger("marlinspike.importers.dayone")

def parse_dayone_entry(entry: Dict[str, Any]) -> CanonicalNote:
    uuid = entry.get("uuid", "")
    note_id = f"DO{uuid[:10]}" if uuid else datetime.datetime.now().strftime("DO%f%S")
    
    text = entry.get("text", "")
    # Extract title from the first line of the text
    lines = text.splitlines()
    title = ""
    for line in lines:
        stripped = line.strip()
        if stripped:
            title = stripped.lstrip('#').strip()
            break
            
    if not title:
        title = "Untitled Journal Entry"
        
    created_raw = entry.get("creationDate")
    if not created_raw:
        created_raw = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
        
    modified_raw = entry.get("modifiedDate") or created_raw
    
    tags = entry.get("tags", [])
    
    # Extract photos as attachments
    attachments = []
    photos = entry.get("photos", [])
    for photo in photos:
        md5 = photo.get("md5", "")
        photo_type = photo.get("type", "jpg")
        filename = f"{md5}.{photo_type}"
        attachments.append(
            CanonicalAttachment(
                md5=md5,
                mime_type=f"image/{photo_type}",
                filename=filename,
                data=b"" # normally loaded from zip photos/ folder if needed, defaults to empty for metadata import
            )
        )
        
    return CanonicalNote(
        id=note_id,
        title=title,
        body=text,
        created_at=created_raw,
        updated_at=modified_raw,
        source_system="dayone",
        tags=tags,
        properties={},
        attachments=attachments
    )

def parse_dayone_archive(archive_path: Path) -> List[CanonicalNote]:
    if not archive_path.exists():
        raise FileNotFoundError(f"Day One archive not found at {archive_path}")
        
    notes = []
    
    # Check if ZIP or JSON
    if zipfile.is_zipfile(archive_path):
        with zipfile.ZipFile(archive_path, "r") as z:
            # Look for Journal.json
            journal_filename = None
            for name in z.namelist():
                if name.endswith("Journal.json"):
                    journal_filename = name
                    break
                    
            if not journal_filename:
                raise ValueError("Could not find Journal.json inside the Day One zip archive.")
                
            journal_data = z.read(journal_filename).decode("utf-8")
            data = json.loads(journal_data)
            
            # Read attachments/photos data from zip if available
            # Map photos from the photos/ folder inside zip
            entries = data.get("entries", [])
            for entry in entries:
                note = parse_dayone_entry(entry)
                # If there are photos in the zip, populate their data
                for attachment in note.attachments:
                    photo_path = f"photos/{attachment.md5}.{attachment.mime_type.split('/')[-1]}"
                    # Check both with and without prefix
                    possible_names = [photo_path, f"Journal/photos/{attachment.md5}.{attachment.mime_type.split('/')[-1]}"]
                    for p_name in possible_names:
                        if p_name in z.namelist():
                            try:
                                attachment.data = z.read(p_name)
                                break
                            except Exception:
                                pass
                notes.append(note)
    else:
        # Try loading directly as JSON file
        with open(archive_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        entries = data.get("entries", [])
        for entry in entries:
            notes.append(parse_dayone_entry(entry))
            
    return notes
