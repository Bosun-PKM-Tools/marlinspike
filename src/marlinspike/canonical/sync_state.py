import sqlite3
from pathlib import Path
from datetime import datetime
from typing import Optional

class SyncRegistry:
    """
    SQLite checkpoint for file ingestion progress inside ideas.db.

    Tracks file paths, checksum hashes, processing status, and the last processed
    item or chunk so a parse can resume after a crash. The table is not the note.
    After the note is Markdown, the row can be deleted and computed again.
    """
    def __init__(self, db_path: str):
        self.db_path = db_path
        self._init_table()

    def _init_table(self):
        """Create the sync_registry table if it doesn't exist."""
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS sync_registry (
                    file_path TEXT PRIMARY KEY,
                    file_sha256 TEXT NOT NULL,
                    last_processed_item TEXT,
                    status TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                )
            """)
            conn.commit()

    def is_processed(self, file_path: Path, file_sha256: str) -> bool:
        """
        Check if a file has been completely and successfully processed.
        Returns True if the path exists, has a matching SHA256, and status is 'completed'.
        """
        normalized_path = Path(file_path).as_posix()
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT status FROM sync_registry WHERE file_path = ? AND file_sha256 = ?",
                (normalized_path, file_sha256)
            )
            row = cursor.fetchone()
            return row is not None and row[0] == "completed"

    def get_last_processed(self, file_path: Path) -> Optional[str]:
        """
        Retrieve the last processed item/chunk identifier for a given file path.
        Useful for resuming a large import (e.g. at note index 500) after a crash.
        """
        normalized_path = Path(file_path).as_posix()
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()
            cursor.execute(
                "SELECT last_processed_item FROM sync_registry WHERE file_path = ?",
                (normalized_path,)
            )
            row = cursor.fetchone()
            return row[0] if row else None

    def update_state(self, file_path: Path, file_sha256: str, last_processed_item: Optional[str], status: str):
        """
        Update the sync/processing state of a file in the registry.
        """
        normalized_path = Path(file_path).as_posix()
        now = datetime.utcnow().isoformat()
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("""
                INSERT OR REPLACE INTO sync_registry (
                    file_path, file_sha256, last_processed_item, status, updated_at
                ) VALUES (?, ?, ?, ?, ?)
            """, (normalized_path, file_sha256, last_processed_item, status, now))
            conn.commit()

    def clear_state(self, file_path: Path):
        """Delete the sync registry entry for a file path."""
        normalized_path = Path(file_path).as_posix()
        with sqlite3.connect(self.db_path) as conn:
            conn.execute("DELETE FROM sync_registry WHERE file_path = ?", (normalized_path,))
            conn.commit()
