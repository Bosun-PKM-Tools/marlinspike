import os
import struct
from typing import Dict, Any
from PIL import Image
from PIL.TiffTags import TAGS as TIFF_TAGS

# Try to import docx and openpyxl
try:
    import docx
except ImportError:
    docx = None

try:
    import openpyxl
except ImportError:
    openpyxl = None

def read_docx_text(file_path: str) -> str:
    """
    Reads all text paragraphs and tables from a Word (.docx) file.
    """
    if docx is None:
        raise ImportError("The 'python-docx' package is required to parse .docx files.")
    try:
        doc = docx.Document(file_path)
        content = []
        
        # Extract paragraphs
        for p in doc.paragraphs:
            text = p.text.strip()
            if text:
                content.append(text)
                
        # Extract tables
        for table in doc.tables:
            for row in table.rows:
                cells = [cell.text.strip() for cell in row.cells]
                if any(cells):
                    content.append(" | ".join(cells))
                    
        return "\n".join(content)
    except Exception as e:
        raise ValueError(f"Could not read DOCX file: {e}")

def read_xlsx_text(file_path: str) -> str:
    """
    Reads all text data from an Excel (.xlsx) file, including multiple sheets.
    """
    if openpyxl is None:
        raise ImportError("The 'openpyxl' package is required to parse .xlsx files.")
    wb = None
    try:
        content = []
        wb = openpyxl.load_workbook(file_path, read_only=True, data_only=True)
        for sheet in wb.worksheets:
            sheet_title = sheet.title
            content.append(f"--- Sheet: {sheet_title} ---")
            for row in sheet.iter_rows(values_only=True):
                if row and any(val is not None for val in row):
                    row_str = " | ".join(str(val) if val is not None else "" for val in row)
                    content.append(row_str)
        return "\n".join(content)
    except Exception as e:
        raise ValueError(f"Could not read XLSX file: {e}")
    finally:
        if wb is not None:
            wb.close()

def parse_psd_metadata(file_path: str) -> Dict[str, Any]:
    """
    Parses PSD file metadata using manual header parsing and PIL.
    """
    header_info = {}
    width, height = 0, 0
    try:
        with open(file_path, "rb") as f:
            header = f.read(26)
            if len(header) >= 26:
                signature, version, reserved, channels, h, w, depth, color_mode = struct.unpack(">4sH6sHIIHH", header)
                if signature == b"8BPS":
                    width, height = w, h
                    color_modes = {
                        0: "Bitmap",
                        1: "Grayscale",
                        2: "Indexed",
                        3: "RGB",
                        4: "CMYK",
                        7: "Multichannel",
                        8: "Duotone",
                        9: "Lab"
                    }
                    header_info = {
                        "version": version,
                        "channels": channels,
                        "depth": depth,
                        "color_mode": color_modes.get(color_mode, f"Unknown ({color_mode})")
                    }
    except Exception:
        pass
        
    try:
        with Image.open(file_path) as img:
            pil_info = {
                "format": "PSD",
                "width": img.width,
                "height": img.height,
                "mode": img.mode,
                "info": img.info
            }
            for k, v in header_info.items():
                pil_info[k] = v
            return pil_info
    except Exception as e:
        if header_info:
            return {
                "format": "PSD",
                "width": width,
                "height": height,
                **header_info,
                "error": f"PIL could not load: {str(e)}"
            }
        raise ValueError(f"Could not parse PSD file: {e}")

def parse_tiff_metadata(file_path: str) -> Dict[str, Any]:
    """
    Parses TIFF file metadata and extracts standard TIFF tags.
    """
    try:
        with Image.open(file_path) as img:
            if img.format != "TIFF":
                raise ValueError("Not a TIFF image")
                
            raw_tags = {}
            if hasattr(img, "tag_v2"):
                for tag_id, value in img.tag_v2.items():
                    tag_name = TIFF_TAGS.get(tag_id, f"Tag_{tag_id}")
                    if isinstance(value, bytes):
                        try:
                            value = value.decode('utf-8', errors='replace')
                        except Exception:
                            value = repr(value)
                    raw_tags[tag_name] = value
            elif hasattr(img, "tag"):
                for tag_id, value in img.tag.items():
                    tag_name = TIFF_TAGS.get(tag_id, f"Tag_{tag_id}")
                    if isinstance(value, bytes):
                        try:
                            value = value.decode('utf-8', errors='replace')
                        except Exception:
                            value = repr(value)
                    raw_tags[tag_name] = value

            return {
                "format": "TIFF",
                "width": img.width,
                "height": img.height,
                "mode": img.mode,
                "info": img.info,
                "tags": raw_tags
            }
    except Exception as e:
        raise ValueError(f"Could not parse TIFF file: {e}")

def extract_psd_thumbnail(file_path: str, output_path: str, max_size=(256, 256)) -> None:
    """
    Extracts the composite image from a PSD file and saves it as a thumbnail.
    """
    try:
        with Image.open(file_path) as img:
            if img.mode in ("CMYK", "RGBA", "LA", "P"):
                img = img.convert("RGB")
            img.thumbnail(max_size)
            
            parent = os.path.dirname(output_path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            img.save(output_path)
    except Exception as e:
        raise ValueError(f"Could not extract PSD thumbnail: {e}")

def extract_tiff_thumbnail(file_path: str, output_path: str, max_size=(256, 256)) -> None:
    """
    Extracts a thumbnail from a TIFF file and saves it.
    """
    try:
        with Image.open(file_path) as img:
            if img.mode in ("CMYK", "RGBA", "LA", "P"):
                img = img.convert("RGB")
            img.thumbnail(max_size)
            
            parent = os.path.dirname(output_path)
            if parent:
                os.makedirs(parent, exist_ok=True)
            img.save(output_path)
    except Exception as e:
        raise ValueError(f"Could not extract TIFF thumbnail: {e}")
