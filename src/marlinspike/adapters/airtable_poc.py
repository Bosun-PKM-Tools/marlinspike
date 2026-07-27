import json
from pathlib import Path
from typing import List, Dict, Any
from marlinspike.canonical.models import CanonicalNote, CanonicalProperty

def parse_airtable_json(json_content: str) -> List[CanonicalNote]:
    """
    Parses mock Airtable rows into CanonicalNote objects.
    """
    data = json.loads(json_content)
    # Support both single dict array or JSON Lines style
    rows = data if isinstance(data, list) else [data]
    
    notes = []
    for row in rows:
        note_id = row.get("Design ID") or "DES-000000"
        title = row.get("Title") or "Untitled Design"
        body = row.get("Concept") or ""
        created_at = row.get("Created Date") or ""
        updated_at = row.get("Last Updated") or created_at
        lane = row.get("Niche Name")
        
        tags = row.get("Tags", [])
        
        properties = {}
        if "Quality Rating" in row:
            properties["rating"] = CanonicalProperty("rating", int(row["Quality Rating"]), "rating")
        if "Owner / Creator" in row:
            properties["author"] = CanonicalProperty("author", row["Owner / Creator"], "text")
            
        note = CanonicalNote(
            id=note_id,
            title=title,
            body=body,
            created_at=created_at,
            updated_at=updated_at,
            source_system="airtable",
            lane=lane,
            tags=tags,
            properties=properties,
            attachments=[]
        )
        notes.append(note)
        
    return notes
