import sys
from typing import List, Optional
from marlinspike.canonical.models import CanonicalNote

def print_triage_header():
    """Prints a beautiful dashboard header to the console."""
    print("\033[95m" + "="*70 + "\033[0m")
    print("\033[96m" + "          PKM MULTITOOL -- METADATA TRIAGE DASHBOARD v1.0" + "\033[0m")
    print("\033[95m" + "="*70 + "\033[0m")
    print("  Help enrich your raw ideas with score metrics. Ctrl+C to abort.")
    print("  Actions: [1-10] = Set | s = Skip (or ENTER) | e = Estimate (5) | u = Unknown | q = Save & Quit")
    print("-"*70)

def triage_single_note(note: CanonicalNote) -> bool:
    """
    Triages a single note for missing properties.
    Returns True if we should continue, False if we should quit.
    """
    missing_fields = []
    if note.personal_excitement is None: missing_fields.append("personal_excitement")
    if note.potential_profit is None: missing_fields.append("potential_profit")
    if note.readiness is None: missing_fields.append("readiness")
    if note.risk_level is None: missing_fields.append("risk_level")
    
    if not missing_fields:
        return True # Nothing to triage
        
    for field in missing_fields:
        print("\n\033[93m" + f"┌─── [ {note.id} ] ───────────────────────────────────────────" + "\033[0m")
        print(f"│ \033[1mTitle\033[0m: {note.title}")
        print(f"│ \033[1mLane\033[0m:  {note.lane}  |  \033[1mType\033[0m: {note.type}")
        print(f"│ \033[1mBlurb\033[0m: {note.blurb or 'No blurb available.'}")
        print("\033[93m" + "└" + "─"*68 + "\033[0m")
        
        prompt_label = {
            "personal_excitement": "Personal Excitement Score (1-10)",
            "potential_profit": "Potential Profit Score (1-10)",
            "readiness": "Execution Readiness Score (1-10, 10=easiest)",
            "risk_level": "Risk Level Score (1-10, 10=most risky)"
        }[field]
        
        while True:
            try:
                user_input = input(f"\033[92m👉 Enter {prompt_label} >> \033[0m").strip().lower()
            except (KeyboardInterrupt, EOFError):
                print("\n\033[91mTriage session interrupted.\033[0m")
                return False
                
            if user_input == 'q':
                print("\033[96mSaving progress and exiting...\033[0m")
                return False
                
            if user_input == 's' or user_input == '':
                print("Skipping field...")
                break
                
            if user_input == 'e':
                # Quick estimate default to 5
                setattr(note, field, 5)
                print(f"\033[92m[SAVED] Set {field} to Estimate: 5\033[0m")
                break
                
            if user_input == 'u':
                # Explicitly set as None / unknown
                setattr(note, field, None)
                print(f"\033[92m[SAVED] Set {field} to Unknown\033[0m")
                break
                
            # Check if integer between 1 and 10
            try:
                val = int(user_input)
                if 1 <= val <= 10:
                    setattr(note, field, val)
                    print(f"\033[92m[SAVED] {field} is now set to: {val}\033[0m")
                    break
                else:
                    print("\033[91mInvalid score. Please enter an integer from 1 to 10.\033[0m")
            except ValueError:
                print("\033[91mInvalid command. Actions: [1-10] | s (skip) | e (estimate) | u (unknown) | q (quit)\033[0m")
                
    # Update note review state if all filled
    metrics = [
        note.personal_excitement,
        note.potential_profit,
        note.readiness,
        note.risk_level
    ]
    if all(m is not None for m in metrics):
        note.workflow_state = "Enriched"
        if "needs-review" in note.tags:
            note.tags.remove("needs-review")
        print(f"\033[92m✨ [ENRICHED] Note {note.id} triaged successfully! Workflow state updated to Enriched.\033[0m")
            
    return True

def run_triage_loop(notes: List[CanonicalNote]) -> List[CanonicalNote]:
    """Loops through all notes, prompting the user for missing fields."""
    print_triage_header()
    
    triaged_count = 0
    for note in notes:
        # Check if note is missing any core properties
        missing = (
            note.personal_excitement is None or
            note.potential_profit is None or
            note.readiness is None or
            note.risk_level is None
        )
        if missing:
            should_continue = triage_single_note(note)
            if not should_continue:
                break
            triaged_count += 1
            
    print("-"*70)
    print(f"\033[92m🎉 Triage loop complete! Processed {triaged_count} notes during this session.\033[0m")
    return notes

def resolve_note_conflict(existing_note: CanonicalNote, incoming_note: CanonicalNote, archive_dir: Optional[str] = None) -> CanonicalNote:
    """
    Resolves conflict between two versions of the same note using Last-Write-Wins (LWW) CRDT logic.
    Compares the update timestamps. The newer note wins.
    If the older note has data (e.g. tags or properties) that the newer note lacks, we merge them.
    To prevent data loss, the older version's body is archived into a local backup if they differ.
    """
    import os
    import dateutil.parser
    from datetime import datetime, timezone
    
    # Parse timestamps safely
    try:
        exist_time = dateutil.parser.isoparse(existing_note.updated_at or existing_note.created_at)
    except Exception:
        from datetime import datetime as dt
        exist_time = dt.min
        
    try:
        incoming_time = dateutil.parser.isoparse(incoming_note.updated_at or incoming_note.created_at)
    except Exception:
        from datetime import datetime as dt
        incoming_time = dt.min

    # Determine winner
    if incoming_time >= exist_time:
        winner, loser = incoming_note, existing_note
    else:
        winner, loser = existing_note, incoming_note

    # Check if bodies differ to archive the loser's version (prevent data loss)
    if winner.body != loser.body and archive_dir:
        try:
            os.makedirs(archive_dir, exist_ok=True)
            archive_path = os.path.join(archive_dir, f"{loser.id}_conflict_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}.md")
            with open(archive_path, "w", encoding="utf-8") as f:
                f.write(f"---# original_modified_at: {loser.updated_at or loser.created_at}\n")
                f.write(f"title: {loser.title}\n")
                f.write(f"tags: {loser.tags}\n---\n\n")
                f.write(loser.body or "")
        except Exception:
            pass # Silent fail if archive path is read-only

    # Merge tags
    merged_tags = list(set(winner.tags or []) | set(loser.tags or []))
    winner.tags = merged_tags

    # Merge properties/metadata
    winner_props = winner.properties or {}
    loser_props = loser.properties or {}
    merged_props = {**loser_props, **winner_props}
    winner.properties = merged_props

    return winner

