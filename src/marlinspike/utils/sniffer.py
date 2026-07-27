import zipfile
import io
from pathlib import Path
from typing import Union

def sniff_format_from_bytes(data: bytes) -> str | None:
    """
    Identifies file format based on magic bytes / signatures.
    Returns: 'png', 'jpg', 'pdf', 'docx', 'html', 'zip', or None.
    """
    if len(data) >= 8 and data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if len(data) >= 3 and data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if len(data) >= 4 and data.startswith(b"%PDF"):
        return "pdf"
    if len(data) >= 4 and data.startswith(b"PK\x03\x04"):
        try:
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                namelist = z.namelist()
                if "[Content_Types].xml" in namelist or "word/document.xml" in namelist:
                    return "docx"
        except Exception:
            pass
        return "zip"
        
    # Check for HTML (text-based detection)
    try:
        sample = data[:4096].decode("utf-8", errors="ignore").strip().lower()
        if (sample.startswith("<!doctype html") or 
            "<html" in sample or 
            "<body" in sample or 
            "<head" in sample or 
            "<p>" in sample or 
            "<div>" in sample or 
            "href=" in sample):
            return "html"
    except Exception:
        pass
        
    return None

def sniff_file_format(file_path: Union[str, Path]) -> str | None:
    """
    Sniffs a file path and returns the detected file format string.
    """
    path = Path(file_path)
    if not path.exists():
        return None
    try:
        # Read first 4 bytes to check if it's a zip archive
        with open(path, "rb") as f:
            header = f.read(4)
        if header == b"PK\x03\x04":
            # Zipfile inspection requires loading the archive structure
            with open(path, "rb") as f:
                data = f.read()
        else:
            with open(path, "rb") as f:
                data = f.read(4096)
        return sniff_format_from_bytes(data)
    except Exception:
        return None
