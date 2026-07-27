import json
from pathlib import Path
from typing import List
from marlinspike.canonical.models import CanonicalNote

def export_canonical_to_airtable_jsonl(notes: List[CanonicalNote], output_path: Path):
    """
    Translates CanonicalNotes into the specific Airtable JSON schema and exports as JSONL.
    """
    with open(output_path, "w", encoding="utf-8") as f:
        for note in notes:
            # Map canonical back to Airtable rows
            rating = note.properties.get("rating")
            rating_val = rating.value if rating else 5
            
            author = note.properties.get("author")
            author_val = author.value if author else "Unknown"
            
            row = {
                "Design ID": note.id,
                "Title": note.title,
                "Concept": note.body,
                "Created Date": note.created_at,
                "Last Updated": note.updated_at,
                "Niche Name": note.lane or "software",
                "Tags": note.tags,
                "Quality Rating": rating_val,
                "Owner / Creator": author_val
            }
            f.write(json.dumps(row) + "\n")
