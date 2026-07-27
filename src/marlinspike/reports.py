from typing import List
from marlinspike.canonical.models import CanonicalNote

def generate_integrity_report(evernote_notes: List[CanonicalNote], airtable_notes: List[CanonicalNote]) -> str:
    """
    Compares Evernote-imported notes against Airtable POC imported notes.
    Generates a Markdown cross-adapter integrity report.
    """
    report = [
        "# Marlinspike Cross-Adapter Data Integrity Report",
        "",
        "This report matches imported notes across platforms to audit field preservation.",
        "",
        "## Summary Metrics",
        f"- **Evernote Note Count**: {len(evernote_notes)}",
        f"- **Airtable Note Count**: {len(airtable_notes)}",
        "",
        "## Field Comparison Matrix",
        "| ID / Title | Matching Source | Title Match? | Tag Match? | Ratings Match? | Attachment Count Match? |",
        "|---|---|---|---|---|---|",
    ]
    
    # Index Airtable by title or ID
    airtable_by_title = {n.title.lower().strip(): n for n in airtable_notes}
    airtable_by_id = {n.id.lower().strip(): n for n in airtable_notes}
    
    for ev in evernote_notes:
        # Match by ID or Title
        match_note = airtable_by_id.get(ev.id.lower().strip())
        if not match_note:
            match_note = airtable_by_title.get(ev.title.lower().strip())
            
        if not match_note:
            report.append(f"| {ev.title} | *No Match Found* | N/A | N/A | N/A | N/A |")
            continue
            
        title_ok = "✅ Yes" if ev.title == match_note.title else "❌ No"
        tags_ok = "✅ Yes" if set(ev.tags) == set(match_note.tags) else f"⚠️ Diff ({len(ev.tags)} vs {len(match_note.tags)})"
        
        # Ratings comparison
        ev_rating = ev.properties.get("rating")
        at_rating = match_note.properties.get("rating")
        ev_val = ev_rating.value if ev_rating else None
        at_val = at_rating.value if at_rating else None
        rating_ok = "✅ Yes" if ev_val == at_val else f"⚠️ Diff ({ev_val} vs {at_val})"
        
        att_ok = "✅ Yes" if len(ev.attachments) == len(match_note.attachments) else f"⚠️ Diff ({len(ev.attachments)} vs {len(match_note.attachments)})"
        
        report.append(f"| {ev.title} | `{match_note.id}` | {title_ok} | {tags_ok} | {rating_ok} | {att_ok} |")
        
    return "\n".join(report)
