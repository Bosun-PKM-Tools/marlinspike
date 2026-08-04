import json
import zipfile
import logging
import datetime
import hashlib
from pathlib import Path
from typing import List, Dict, Any
from dateutil import parser as dateparser
from marlinspike.canonical.models import CanonicalNote

logger = logging.getLogger("marlinspike.importers.simplenote")

def parse_date(date_val) -> str:
    if not date_val:
        return datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(date_val, (int, float)):
        # If it's a timestamp in milliseconds (common in some exports), divide by 1000
        if date_val > 1e11:
            date_val /= 1000.0
        return datetime.datetime.fromtimestamp(date_val, datetime.timezone.utc).isoformat().replace("+00:00", "Z")
    if isinstance(date_val, str):
        try:
            return dateparser.parse(date_val).isoformat().replace("+00:00", "Z")
        except Exception:
            return date_val
    return str(date_val)

def parse_simplenote_dict(note_dict: Dict[str, Any], index: int) -> CanonicalNote:
    # SimpleNote exports notes as JSON dictionaries
    content = note_dict.get("content", "")
    lines = content.splitlines()
    title = ""
    for line in lines:
        stripped = line.strip()
        if stripped:
            title = stripped.lstrip('#').strip()
            break
            
    if not title:
        title = f"SimpleNote {index}"
        
    created_at = parse_date(note_dict.get("createdate") or note_dict.get("creationDate") or note_dict.get("created"))
    updated_at = parse_date(note_dict.get("modifydate") or note_dict.get("modificationDate") or note_dict.get("updated") or created_at)
    
    tags = note_dict.get("tags", [])
    
    # Hash content or key for ID
    key = note_dict.get("key") or note_dict.get("id") or hashlib.md5(content.encode("utf-8")).hexdigest()[:12]
    note_id = f"SN{key[:10]}"
    
    return CanonicalNote(
        id=note_id,
        title=title,
        body=content,
        created_at=created_at,
        updated_at=updated_at,
        source_system="simplenote",
        tags=tags,
        properties={},
        attachments=[]
    )

def _load_json(raw: str, source: str) -> Any:
    try:
        return json.loads(raw)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid JSON in SimpleNote export ({source}): {exc}") from exc


def _append_parsed_notes(active_notes: List[Any], notes: List[CanonicalNote]) -> None:
    for idx, note_dict in enumerate(active_notes):
        if not isinstance(note_dict, dict):
            logger.warning(f"Skipped malformed SimpleNote entry at index {idx}: not a JSON object")
            continue
        if note_dict.get("deleted", False):
            continue
        try:
            notes.append(parse_simplenote_dict(note_dict, idx))
        except Exception as e:
            logger.warning(f"Skipped malformed SimpleNote entry at index {idx}: {e}")


def parse_simplenote_archive(archive_path: Path) -> List[CanonicalNote]:
    if not archive_path.exists():
        raise FileNotFoundError(f"SimpleNote archive not found at {archive_path}")

    notes = []

    if zipfile.is_zipfile(archive_path):
        with zipfile.ZipFile(archive_path, "r") as z:
            # Check for JSON files first
            json_filename = None
            for name in z.namelist():
                if name.endswith("notes.json") or name.endswith("source.json"):
                    json_filename = name
                    break

            if json_filename:
                json_data = z.read(json_filename).decode("utf-8")
                data = _load_json(json_data, json_filename)
                # Notes can be top level list or under activeNotes / notes
                active_notes = []
                if isinstance(data, list):
                    active_notes = data
                elif isinstance(data, dict):
                    active_notes = data.get("activeNotes") or data.get("notes") or []

                _append_parsed_notes(active_notes, notes)
            else:
                # Iterate over txt files in the zip
                idx = 1
                for name in z.namelist():
                    if name.endswith(".txt") and not name.startswith("__MACOSX"):
                        content = z.read(name).decode("utf-8", errors="ignore")
                        # Info from zip info
                        info = z.getinfo(name)
                        try:
                            dt = datetime.datetime(*info.date_time, tzinfo=datetime.timezone.utc)
                            iso_time = dt.isoformat().replace("+00:00", "Z")
                        except (ValueError, TypeError):
                            iso_time = datetime.datetime.now(datetime.timezone.utc).isoformat().replace("+00:00", "Z")

                        lines = content.splitlines()
                        title = ""
                        for line in lines:
                            if line.strip():
                                title = line.strip().lstrip('#').strip()
                                break
                        if not title:
                            title = Path(name).stem

                        note_id = f"SN{hashlib.md5(name.encode('utf-8')).hexdigest()[:10]}"

                        notes.append(CanonicalNote(
                            id=note_id,
                            title=title,
                            body=content,
                            created_at=iso_time,
                            updated_at=iso_time,
                            source_system="simplenote",
                            tags=["simplenote"],
                            properties={},
                            attachments=[]
                        ))
                        idx += 1
    elif archive_path.is_dir():
        # Check if notes.json exists in directory
        json_file = archive_path / "notes.json"
        if not json_file.exists():
            json_file = archive_path / "source.json"
            
        if json_file.exists():
            data = _load_json(json_file.read_text(encoding="utf-8"), str(json_file))
            active_notes = []
            if isinstance(data, list):
                active_notes = data
            elif isinstance(data, dict):
                active_notes = data.get("activeNotes") or data.get("notes") or []
            _append_parsed_notes(active_notes, notes)
        else:
            # Parse all txt files in directory
            idx = 1
            for txt_file in archive_path.glob("**/*.txt"):
                with open(txt_file, "r", encoding="utf-8", errors="ignore") as f:
                    content = f.read()
                stat = txt_file.stat()
                created_dt = datetime.datetime.fromtimestamp(stat.st_ctime, datetime.timezone.utc)
                modified_dt = datetime.datetime.fromtimestamp(stat.st_mtime, datetime.timezone.utc)
                
                lines = content.splitlines()
                title = ""
                for line in lines:
                    if line.strip():
                        title = line.strip().lstrip('#').strip()
                        break
                if not title:
                    title = txt_file.stem
                    
                note_id = f"SN{hashlib.md5(str(txt_file).encode('utf-8')).hexdigest()[:10]}"
                
                notes.append(CanonicalNote(
                    id=note_id,
                    title=title,
                    body=content,
                    created_at=created_dt.isoformat().replace("+00:00", "Z"),
                    updated_at=modified_dt.isoformat().replace("+00:00", "Z"),
                    source_system="simplenote",
                    tags=["simplenote"],
                    properties={},
                    attachments=[]
                ))
                idx += 1
    elif archive_path.suffix.lower() == ".json":
        # Direct JSON file
        data = _load_json(archive_path.read_text(encoding="utf-8"), str(archive_path))
        active_notes = []
        if isinstance(data, list):
            active_notes = data
        elif isinstance(data, dict):
            active_notes = data.get("activeNotes") or data.get("notes") or []
        _append_parsed_notes(active_notes, notes)

    return notes
