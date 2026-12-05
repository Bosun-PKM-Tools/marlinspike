import sqlite3
import json
import uuid
from datetime import datetime

class StagingQueue:
    """SQLite review queue for notes that are not yet exported to Markdown.

    Export the note to UTF-8 CommonMark before treating this database as disposable.
    """

    def __init__(self, db_path):
        self.db_path = db_path
        self._init_table()

    def _init_table(self):
        """Create the staging_notes table if it does not exist."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS staging_notes (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    blurb TEXT,
                    body TEXT,
                    tags TEXT,
                    properties TEXT,
                    attachments TEXT,
                    source_system TEXT,
                    source_notebook TEXT,
                    original_filename TEXT,
                    original_created_at TEXT,
                    original_modified_at TEXT,
                    staged_at TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending'
                )
            """)
            conn.commit()

    def stage_note(self, note):
        """Stage a canonical note dict/object in the review queue."""
        # Handle dict or object formats
        nid = note.get("id") or str(uuid.uuid4())
        title = note.get("title", "Untitled Note")
        body = note.get("body", "")
        blurb = note.get("blurb") or (body[:100] + "..." if len(body) > 100 else body)
        tags = json.dumps(note.get("tags", []))
        properties = json.dumps(note.get("properties", {}))
        attachments = json.dumps(note.get("attachments", []))
        source_system = note.get("source_system", "unknown")
        source_notebook = note.get("source_notebook", "")
        original_filename = note.get("original_filename", "")
        original_created_at = note.get("original_created_at", "")
        original_modified_at = note.get("original_modified_at", "")
        staged_at = datetime.utcnow().isoformat()

        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO staging_notes (
                    id, title, blurb, body, tags, properties, attachments,
                    source_system, source_notebook, original_filename,
                    original_created_at, original_modified_at, staged_at, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'pending')
            """, (
                nid, title, blurb, body, tags, properties, attachments,
                source_system, source_notebook, original_filename,
                original_created_at, original_modified_at, staged_at
            ))
            conn.commit()
        return nid

    def get_staged(self, note_id):
        """Retrieve a specific staged note by ID."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM staging_notes WHERE id = ?", (note_id,))
            row = cursor.fetchone()
            return dict(row) if row else None

    def list_pending(self):
        """List all pending staged notes."""
        with sqlite3.connect(self.db_path) as conn:
            conn.row_factory = sqlite3.Row
            cursor = conn.cursor()
            cursor.execute("SELECT * FROM staging_notes WHERE status = 'pending' ORDER BY staged_at DESC")
            return [dict(row) for row in cursor.fetchall()]

    def update_staged(self, note_id, title=None, body=None, tags=None):
        """Update fields of a staged note in the queue."""
        updates = []
        params = []
        if title is not None:
            updates.append("title = ?")
            params.append(title)
            # Auto-update blurb
            blurb = body[:100] + "..." if body and len(body) > 100 else (body or "")
            updates.append("blurb = ?")
            params.append(blurb)
        if body is not None:
            updates.append("body = ?")
            params.append(body)
        if tags is not None:
            updates.append("tags = ?")
            params.append(json.dumps(tags))

        if not updates:
            return False

        params.append(note_id)
        query = f"UPDATE staging_notes SET {', '.join(updates)} WHERE id = ?"
        
        with sqlite3.connect(self.db_path) as conn:
            conn.execute(query, tuple(params))
            conn.commit()
        return True

    def approve_note(self, note_id, destination_table="ideas"):
        """Move a note from staging to the approved master table."""
        note = self.get_staged(note_id)
        if not note:
            return False

        now = datetime.utcnow().isoformat()
        
        # Load schema matching target table columns
        with sqlite3.connect(self.db_path) as conn:
            # We construct a standard insert query for the active table
            conn.execute(f"""
                INSERT OR REPLACE INTO {destination_table} (
                    id, title, blurb, body, tags, properties, attachments,
                    source_system, source_notebook, original_filename,
                    original_created_at, original_modified_at,
                    workflow_state, tree_stage, star_stage, ingested_at, field_version,
                    needs_review_active, needs_review
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'seedling', 'Seedling', 'Nebula', ?, 1, 0, 0)
            """, (
                note["id"], note["title"], note["blurb"], note["body"],
                note["tags"], note["properties"], note["attachments"],
                note["source_system"], note["source_notebook"], note["original_filename"],
                note["original_created_at"], note["original_modified_at"], now
            ))
            
            # Update status in staging
            conn.execute("UPDATE staging_notes SET status = 'approved' WHERE id = ?", (note_id,))
            conn.commit()
        return True

    def reject_note(self, note_id):
        """Reject and delete a staged note from the review queue."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("UPDATE staging_notes SET status = 'rejected' WHERE id = ?", (note_id,))
            conn.commit()
        return True
