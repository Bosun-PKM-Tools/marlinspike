import io
import os
from typing import Dict, Any, Union
from PIL import Image
from PIL.ExifTags import TAGS, GPSTAGS

# Try to import pillow-heif and register HEIF opener
PILLOW_HEIF_AVAILABLE = False
try:
    import pillow_heif
    pillow_heif.register_heif_opener()
    PILLOW_HEIF_AVAILABLE = True
except ImportError:
    pass

def open_heic_image(heic_path_or_bytes: Union[str, bytes]) -> Image.Image:
    """
    Opens a HEIC image using PIL. Raises ImportError if pillow-heif is not installed.
    """
    if not PILLOW_HEIF_AVAILABLE:
        raise ImportError(
            "The 'pillow-heif' package is required to open HEIC files. "
            "Please install it using 'pip install pillow-heif'."
        )
    if isinstance(heic_path_or_bytes, bytes):
        return Image.open(io.BytesIO(heic_path_or_bytes))
    return Image.open(heic_path_or_bytes)

def convert_heic_to_jpeg(heic_path_or_bytes: Union[str, bytes], output_path_or_buffer: Union[str, io.BytesIO], quality: int = 90) -> None:
    """
    Converts a HEIC image file to JPEG and saves/writes it.
    """
    with open_heic_image(heic_path_or_bytes) as img:
        # If image is RGBA (has alpha channel), convert to RGB before saving as JPEG
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGB")
        if isinstance(output_path_or_buffer, str):
            # Ensure folder exists
            parent = os.path.dirname(output_path_or_buffer)
            if parent:
                os.makedirs(parent, exist_ok=True)
            img.save(output_path_or_buffer, format="JPEG", quality=quality)
        else:
            img.save(output_path_or_buffer, format="JPEG", quality=quality)

def convert_heic_to_png(heic_path_or_bytes: Union[str, bytes], output_path_or_buffer: Union[str, io.BytesIO]) -> None:
    """
    Converts a HEIC image file to PNG and saves/writes it.
    """
    with open_heic_image(heic_path_or_bytes) as img:
        if isinstance(output_path_or_buffer, str):
            parent = os.path.dirname(output_path_or_buffer)
            if parent:
                os.makedirs(parent, exist_ok=True)
            img.save(output_path_or_buffer, format="PNG")
        else:
            img.save(output_path_or_buffer, format="PNG")

def extract_heic_exif(heic_path_or_bytes: Union[str, bytes]) -> Dict[str, Any]:
    """
    Extracts and normalizes EXIF tags from a HEIC image (camera make, model, creation date, GPS).
    """
    with open_heic_image(heic_path_or_bytes) as img:
        exif = img.getexif()
        if not exif:
            return {
                "camera_make": None,
                "camera_model": None,
                "creation_date": None,
                "gps": None,
                "raw_exif": {}
            }
        
        # 1. Resolve raw tags
        raw_exif = {}
        for tag_id, val in exif.items():
            tag_name = TAGS.get(tag_id, f"Tag_{tag_id}")
            if isinstance(val, bytes):
                try:
                    val = val.decode('utf-8', errors='replace')
                except Exception:
                    val = repr(val)
            raw_exif[tag_name] = val
            
        # 2. Extract standard camera info (Make is 271, Model is 272)
        make = exif.get(271) or raw_exif.get("Make")
        model = exif.get(272) or raw_exif.get("Model")
        
        if isinstance(make, bytes):
            try:
                make = make.decode('utf-8', errors='replace')
            except Exception:
                pass
        if isinstance(model, bytes):
            try:
                model = model.decode('utf-8', errors='replace')
            except Exception:
                pass
        
        # 3. Extract creation date
        creation_date = None
        
        # EXIF IFD is tag 34665 (0x8769)
        exif_ifd = exif.get_ifd(0x8769)
        if exif_ifd:
            # DateTimeOriginal is tag 36867, DateTimeDigitized is tag 36868
            creation_date = exif_ifd.get(36867) or exif_ifd.get(36868)
            
        if not creation_date:
            creation_date = exif.get(306) # DateTime
            
        if isinstance(creation_date, bytes):
            creation_date = creation_date.decode('utf-8', errors='replace')
            
        if creation_date:
            creation_date = str(creation_date).strip()
            # Normalize to ISO 8601 "YYYY-MM-DDTHH:MM:SS"
            try:
                if len(creation_date) >= 19 and creation_date[4] == ':' and creation_date[7] == ':':
                    creation_date = creation_date[:10].replace(":", "-") + "T" + creation_date[11:19]
            except Exception:
                pass

        # 4. Extract GPS info
        gps_info = exif.get_ifd(0x8825)
        gps_data = {}
        gps_coords = None
        if gps_info:
            for tag_id, val in gps_info.items():
                tag_name = GPSTAGS.get(tag_id, f"GPS_{tag_id}")
                gps_data[tag_name] = val
                
            lat_val = gps_info.get(2) # GPSLatitude
            lat_ref = gps_info.get(1) # GPSLatitudeRef
            lon_val = gps_info.get(4) # GPSLongitude
            lon_ref = gps_info.get(3) # GPSLongitudeRef
            
            if lat_val and lat_ref and lon_val and lon_ref:
                def component_to_degrees(comp):
                    try:
                        d = float(comp[0])
                        m = float(comp[1])
                        s = float(comp[2])
                        return d + (m / 60.0) + (s / 3600.0)
                    except Exception:
                        return None
                        
                lat = component_to_degrees(lat_val)
                lon = component_to_degrees(lon_val)
                if lat is not None and lon is not None:
                    lat_ref_str = str(lat_ref).strip().upper()
                    lon_ref_str = str(lon_ref).strip().upper()
                    if 'S' in lat_ref_str:
                        lat = -lat
                    if 'W' in lon_ref_str:
                        lon = -lon
                    gps_coords = {
                        "latitude": lat,
                        "longitude": lon
                    }
                    
        return {
            "camera_make": str(make).strip() if make else None,
            "camera_model": str(model).strip() if model else None,
            "creation_date": creation_date,
            "gps": gps_coords,
            "raw_exif": raw_exif
        }
