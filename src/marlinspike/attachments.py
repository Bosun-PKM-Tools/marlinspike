import os
import io
import logging
from pathlib import Path
from typing import Tuple
from PIL import Image
from marlinspike.canonical.models import CanonicalAttachment

logger = logging.getLogger("marlinspike.attachments")

MIME_CATEGORIES = {
    "image/png": "raster",
    "image/jpeg": "raster",
    "image/jpg": "raster",
    "image/gif": "raster",
    "image/webp": "raster",
    "image/svg+xml": "svg",
    "application/pdf": "pdf"
}

def get_attachment_category(mime_type: str) -> str:
    return MIME_CATEGORIES.get(mime_type.lower(), "binary")

def normalize_vault_path(vault_root: str, note_id: str, filename: str) -> Tuple[Path, str]:
    """
    Returns (absolute_file_path, vault_relative_path)
    Path format: attachments/notes/<note-id>/<filename>
    """
    safe_note_id = "".join([c for c in note_id if c.isalnum() or c in ("-", "_")]).strip()
    rel_dir = os.path.join("attachments", "notes", safe_note_id)
    abs_dir = Path(vault_root) / rel_dir
    os.makedirs(abs_dir, exist_ok=True)
    
    # Sanitize filename
    safe_filename = "".join([c for c in filename if c.isalnum() or c in (".", "-", "_")]).strip()
    if not safe_filename:
        safe_filename = "attachment.bin"
        
    # Truncate filename if it is too long to prevent Windows path limits (MAX_PATH = 260)
    name_parts = safe_filename.rsplit(".", 1)
    if len(name_parts) == 2:
        name_body, ext = name_parts[0], name_parts[1]
        # If extension is longer than 5 characters, it's likely a query string or fake extension
        if len(ext) > 5:
            name_body = safe_filename
            ext = "bin"
        if len(name_body) > 50:
            name_body = name_body[:50]
        safe_filename = f"{name_body}.{ext}"
    else:
        if len(safe_filename) > 50:
            safe_filename = safe_filename[:50]
        
    abs_path = abs_dir / safe_filename
    rel_path = os.path.join(rel_dir, safe_filename).replace("\\", "/")
    return abs_path, rel_path

def downscale_image(image_bytes: bytes, max_long_side: int = 1500) -> bytes:
    """Downscales a raster image targeting max_long_side on its longest dimension."""
    try:
        img = Image.open(io.BytesIO(image_bytes))
        
        # Do not compress/downscale GIF format (including animated GIFs)
        if img.format and img.format.upper() == "GIF":
            return image_bytes
            
        width, height = img.size
        
        if width <= max_long_side and height <= max_long_side:
            return image_bytes # No compression/downscaling needed
            
        if width > height:
            new_width = max_long_side
            new_height = int(height * (max_long_side / width))
        else:
            new_height = max_long_side
            new_width = int(width * (max_long_side / height))
            
        img = img.resize((new_width, new_height), Image.Resampling.LANCZOS)
        
        # Save output bytes
        out_buf = io.BytesIO()
        # Keep original format if possible, default to JPEG
        fmt = img.format if img.format else "JPEG"
        
        save_kwargs = {}
        if fmt.upper() in ("JPEG", "JPG"):
            save_kwargs["quality"] = 85
            # JPEG does not support transparency (RGBA/P modes) - convert to RGB with white background
            if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
                background = Image.new("RGB", img.size, (255, 255, 255))
                if img.mode == "P":
                    img = img.convert("RGBA")
                background.paste(img, mask=img.split()[3])
                img = background
            elif img.mode != "RGB":
                img = img.convert("RGB")
        elif fmt.upper() == "WEBP":
            save_kwargs["quality"] = 85
        elif fmt.upper() == "PNG":
            save_kwargs["optimize"] = True

        img.save(out_buf, format=fmt, **save_kwargs)
        return out_buf.getvalue()
    except Exception as e:
        logger.warning(f"Failed to downscale image: {e}")
        return image_bytes

def process_attachment(vault_root: str, note_id: str, attachment: CanonicalAttachment, compress_images: bool = False) -> str:
    """
    Normalizes, optionally downscales, and writes the attachment to the vault path.
    Returns the vault relative path string.
    """
    abs_path, rel_path = normalize_vault_path(vault_root, note_id, attachment.filename)
    
    category = get_attachment_category(attachment.mime_type)
    data = attachment.data
    
    if compress_images and category == "raster" and len(data) > 0:
        data = downscale_image(data)
        
    with open(abs_path, "wb") as f:
        f.write(data)
        
    return rel_path
