import re
from typing import List
from marlinspike.canonical.models import CanonicalNote
from marlinspike.canonical.id_generator import IdGenerator

def extract_fallback_blurb(body: str) -> str:
    """Extracts a clean fallback blurb from the markdown body."""
    if not body:
        return "No description available."
    
    # Strip markdown headings and HTML tags
    clean = re.sub(r'<[^>]*>', '', body)
    clean = re.sub(r'#+\s+.*?\n', '', clean)
    clean = re.sub(r'[\*\_`\[\]\(\)]', '', clean)
    
    # Split into lines and filter empty ones
    lines = [line.strip() for line in clean.split('\n') if line.strip()]
    if not lines:
        return "No description available."
        
    text = " ".join(lines)
    # Take first 120 chars
    if len(text) <= 120:
        return text
    
    # Try to cut at space/punctuation near 120
    cut = text[:120]
    last_space = cut.rfind(' ')
    if last_space > 80:
        return cut[:last_space] + "..."
    return cut + "..."

def detect_lane_from_tags(tags: List[str]) -> str:
    """Attempts to match a product lane based on common note tags.

    Supports both current marlinspike lane identifiers and legacy
    fid-note-parser [SwS] / see-what-sticks tags (harvested from
    fid-note-parser for backwards compatibility with migrated notes).
    """
    lane_map = {
        "marlinspike": ["[marlinspike] tag", "marlinspike", "pkm", "obsidian"],
        # Legacy fid-note-parser lane alias — harvested from fid-note-parser
        "see-what-sticks": ["sws", "[sws] tag", "see-what-sticks"],
        "access-paralegal": ["ap", "access-paralegal", "legal", "pdf", "merger"],
        "podcasting": ["pod", "podcast", "assayer", "telemetry", "v4v"],
        "branding": ["brand", "marketing", "copywriting", "seo"]
    }
    
    for lane, tags_list in lane_map.items():
        for tag in tags:
            tag_lower = tag.lower()
            if any(t in tag_lower for t in tags_list):
                return lane
                
    return "software"

def migrate_notes(notes: List[CanonicalNote], id_gen: IdGenerator) -> List[CanonicalNote]:
    """
    Migrates list of notes to conform with the canonical Marlinspike schema.
    Applies safety defaults and maps legacy IDs.
    """
    migrated_notes = []
    
    for note in notes:
        # 1. ID Generation
        legacy_id = note.id
        # Check if already sequential (e.g. ID0000001)
        if not (legacy_id and re.match(r"^ID\d{7}$", legacy_id)):
            new_id = id_gen.get_or_map_id(legacy_id)
            note.id = new_id
            
        # 2. Extract Fallback Blurb
        if not note.blurb:
            note.blurb = extract_fallback_blurb(note.body)
            
        # 3. Detect / Default Lane
        if not note.lane:
            note.lane = detect_lane_from_tags(note.tags)
            
        # 4. Default Stages
        if not note.workflow_state or note.workflow_state == "Inbox":
            note.workflow_state = "Inbox"
            
        if not note.tree_stage:
            note.tree_stage = "Seedling"
            
        if not note.star_stage:
            note.star_stage = "Nebula"
            
        if not note.plane_sync_status:
            note.plane_sync_status = "NOT_ELIGIBLE"
            
        # 5. Check missing quantitative metrics and apply review tags
        metrics = [
            note.personal_excitement,
            note.potential_profit,
            note.readiness,
            note.risk_level
        ]
        if any(m is None for m in metrics):
            if "needs-review" not in note.tags:
                note.tags.append("needs-review")
                
        migrated_notes.append(note)
        
    return migrated_notes
