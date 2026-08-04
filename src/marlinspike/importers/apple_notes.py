import sqlite3
import datetime
import gzip
import logging
from pathlib import Path
from typing import List
from marlinspike.canonical.models import CanonicalNote

logger = logging.getLogger("marlinspike.importers.apple_notes")

def core_data_to_iso(timestamp: float) -> str:
    try:
        # Core Data epoch is Jan 1, 2001
        epoch = datetime.datetime(2001, 1, 1, tzinfo=datetime.timezone.utc)
        dt = epoch + datetime.timedelta(seconds=timestamp)
        return dt.isoformat().replace("+00:00", "Z")
    except Exception:
        return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")

def decompress_zdata(zdata: bytes) -> str:
    if not zdata:
        return ""
    try:
        if zdata.startswith(b'\x1f\x8b'):
            data = gzip.decompress(zdata)
        else:
            data = zdata
        decoded = data.decode("utf-8", errors="ignore")
        # Strip control/non-printable bytes to extract readable text
        cleaned = "".join(c for c in decoded if c.isprintable() or c in ("\n", "\r", "\t"))
        return cleaned.strip()
    except Exception as e:
        logger.warning(f"Failed to decompress Apple Notes ZDATA: {e}")
        return ""

def parse_apple_notes_db(db_path: Path) -> List[CanonicalNote]:
    if not db_path.exists():
        raise FileNotFoundError(f"Apple Notes database not found at {db_path}")
        
    conn = sqlite3.connect(db_path)
    conn.row_factory = sqlite3.Row
    cursor = conn.cursor()

    try:
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
        tables = [row["name"] for row in cursor.fetchall()]
    except sqlite3.Error as e:
        logger.error(f"Apple Notes database at {db_path} is not a readable SQLite database: {e}")
        conn.close()
        return []

    notes = []

    # 1. Main Core Data schema: ZICCLOUDSYNCINGOBJECT & ZICNOTEBODY
    if "ZICCLOUDSYNCINGOBJECT" in tables and "ZICNOTEBODY" in tables:
        try:
            query = """
                SELECT 
                    n.Z_PK as id,
                    n.ZTITLE as title,
                    n.ZCREATIONDATE as created,
                    n.ZMODIFICATIONDATE as modified,
                    b.ZHTMLSTRING as html_str,
                    b.ZDATA as zdata
                FROM ZICCLOUDSYNCINGOBJECT n
                LEFT JOIN ZICNOTEBODY b ON n.ZNOTEBODY = b.Z_PK
                WHERE n.ZTITLE IS NOT NULL OR b.ZHTMLSTRING IS NOT NULL OR b.ZDATA IS NOT NULL
            """
            cursor.execute(query)
            for row in cursor.fetchall():
                note_id = f"AN{row['id']:07d}"
                title = row["title"] or "Untitled Apple Note"
                
                body_html = row["html_str"]
                body_zdata = row["zdata"]
                body = ""
                
                if body_html:
                    from markdownify import markdownify
                    body = markdownify(body_html)
                elif body_zdata:
                    body = decompress_zdata(body_zdata)
                    
                created_at = core_data_to_iso(row["created"])
                updated_at = core_data_to_iso(row["modified"])
                
                notes.append(CanonicalNote(
                    id=note_id,
                    title=title,
                    body=body.strip(),
                    created_at=created_at,
                    updated_at=updated_at,
                    source_system="apple_notes",
                    tags=["apple_notes"],
                    properties={},
                    attachments=[]
                ))
        except Exception as e:
            logger.error(f"Error querying Apple Notes Core Data schema: {e}")
            
    # 2. Older / alternate Apple Notes schema: ZNOTE & ZNOTEBODY
    elif "ZNOTE" in tables and "ZNOTEBODY" in tables:
        try:
            query = """
                SELECT 
                    n.Z_PK as id,
                    n.ZTITLE as title,
                    n.ZCREATIONDATE as created,
                    n.ZMODIFICATIONDATE as modified,
                    b.ZHTMLSTRING as html_str,
                    b.ZDATA as zdata
                FROM ZNOTE n
                LEFT JOIN ZNOTEBODY b ON n.ZBODY = b.Z_PK
                WHERE n.ZTITLE IS NOT NULL OR b.ZHTMLSTRING IS NOT NULL OR b.ZDATA IS NOT NULL
            """
            cursor.execute(query)
            for row in cursor.fetchall():
                note_id = f"AN{row['id']:07d}"
                title = row["title"] or "Untitled Apple Note"
                
                body_html = row["html_str"]
                body_zdata = row["zdata"]
                body = ""
                
                if body_html:
                    from markdownify import markdownify
                    body = markdownify(body_html)
                elif body_zdata:
                    body = decompress_zdata(body_zdata)
                    
                created_at = core_data_to_iso(row["created"])
                updated_at = core_data_to_iso(row["modified"])
                
                notes.append(CanonicalNote(
                    id=note_id,
                    title=title,
                    body=body.strip(),
                    created_at=created_at,
                    updated_at=updated_at,
                    source_system="apple_notes",
                    tags=["apple_notes"],
                    properties={},
                    attachments=[]
                ))
        except Exception as e:
            logger.error(f"Error querying ZNOTE schema: {e}")
            
    # 3. Simple Mock schema for testing or custom dumps: 'notes' table
    elif "notes" in tables:
        try:
            query = """
                SELECT 
                    id, title, body, created_at, updated_at
                FROM notes
            """
            cursor.execute(query)
            for row in cursor.fetchall():
                note_id = str(row["id"])
                if not note_id.startswith("ID") and not note_id.startswith("AN"):
                    try:
                        note_id = f"AN{int(note_id):07d}"
                    except ValueError:
                        pass
                
                notes.append(CanonicalNote(
                    id=note_id,
                    title=row["title"],
                    body=row["body"],
                    created_at=row["created_at"],
                    updated_at=row["updated_at"],
                    source_system="apple_notes",
                    tags=["apple_notes"],
                    properties={},
                    attachments=[]
                ))
        except Exception as e:
            logger.error(f"Error querying simple notes table: {e}")
            
    conn.close()
    return notes
