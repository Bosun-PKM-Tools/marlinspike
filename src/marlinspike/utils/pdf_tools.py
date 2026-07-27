import os
import io
from pathlib import Path
from typing import List, Union
from PIL import Image
import fitz  # PyMuPDF

def parse_page_ranges(range_str: str, total_pages: int) -> List[int]:
    """
    Parses a single range string (e.g. '1-3', '2', '5-') and returns 0-indexed page indices.
    """
    pages = []
    range_str = range_str.strip()
    if '-' in range_str:
        start_str, end_str = range_str.split('-', 1)
        start_str = start_str.strip()
        end_str = end_str.strip()
        
        start = int(start_str) if start_str else 1
        end = int(end_str) if end_str else total_pages
        
        start = max(1, start)
        end = min(total_pages, end)
        
        for p in range(start, end + 1):
            pages.append(p - 1)
    else:
        p = int(range_str)
        if 1 <= p <= total_pages:
            pages.append(p - 1)
    return pages

def merge_pdfs(input_paths: List[Union[str, Path]], output_path: Union[str, Path]):
    """
    Merges multiple PDFs into one output PDF.
    """
    doc = fitz.open()
    for path in input_paths:
        if not os.path.exists(path):
            raise FileNotFoundError(f"Input file not found: {path}")
        with fitz.open(path) as sub_doc:
            doc.insert_pdf(sub_doc)
    doc.save(str(output_path))
    doc.close()

def split_pdf(input_path: Union[str, Path], ranges_str: str, output_prefix: str):
    """
    Splits a PDF by page ranges (e.g. '1-3, 5-7') into multiple PDFs.
    Creates {output_prefix}_1-3.pdf, {output_prefix}_5-7.pdf, etc.
    """
    if not os.path.exists(input_path):
        raise FileNotFoundError(f"Input file not found: {input_path}")
        
    doc = fitz.open(input_path)
    total_pages = len(doc)
    
    parts = [p.strip() for p in ranges_str.split(',') if p.strip()]
    for part in parts:
        pages = parse_page_ranges(part, total_pages)
        if not pages:
            continue
            
        new_doc = fitz.open()
        for p in pages:
            new_doc.insert_pdf(doc, from_page=p, to_page=p)
            
        out_filename = f"{output_prefix}_{part.replace(' ', '_')}.pdf"
        new_doc.save(out_filename)
        new_doc.close()
        
    doc.close()

def extract_pages(input_path: Union[str, Path], pages_str: str, output_path: Union[str, Path]):
    """
    Extracts specific pages (e.g. '2, 4, 8-10') and saves them to a single PDF.
    """
    if not os.path.exists(input_path):
        raise FileNotFoundError(f"Input file not found: {input_path}")
        
    doc = fitz.open(input_path)
    total_pages = len(doc)
    
    selected_pages = []
    parts = [p.strip() for p in pages_str.split(',') if p.strip()]
    for part in parts:
        selected_pages.extend(parse_page_ranges(part, total_pages))
        
    # Deduplicate and sort while preserving order
    seen = set()
    ordered_pages = []
    for p in selected_pages:
        if p not in seen:
            seen.add(p)
            ordered_pages.append(p)
            
    if not ordered_pages:
        doc.close()
        raise ValueError("No valid pages specified for extraction.")
        
    new_doc = fitz.open()
    for p in ordered_pages:
        new_doc.insert_pdf(doc, from_page=p, to_page=p)
        
    new_doc.save(str(output_path))
    new_doc.close()
    doc.close()

def compress_pdf(input_path: Union[str, Path], output_path: Union[str, Path], max_dim: int = 1500, quality: int = 75):
    """
    Compresses image resolutions in a PDF to shrink file size.
    """
    if not os.path.exists(input_path):
        raise FileNotFoundError(f"Input file not found: {input_path}")
        
    doc = fitz.open(input_path)
    
    for page in doc:
        image_list = page.get_images()
        for img in image_list:
            xref = img[0]
            try:
                base_image = doc.extract_image(xref)
                image_bytes = base_image["image"]
                image_ext = base_image["ext"]
                
                # Load with PIL
                img_pil = Image.open(io.BytesIO(image_bytes))
                width, height = img_pil.size
                
                # Check if image needs downscaling
                if width > max_dim or height > max_dim:
                    if width > height:
                        new_width = max_dim
                        new_height = int(height * (max_dim / width))
                    else:
                        new_height = max_dim
                        new_width = int(width * (max_dim / height))
                    img_pil = img_pil.resize((new_width, new_height), Image.Resampling.LANCZOS)
                    
                    # Compress and save
                    out_buf = io.BytesIO()
                    save_fmt = "JPEG" if image_ext.lower() in ["jpg", "jpeg", "png"] else img_pil.format or "JPEG"
                    img_pil.save(out_buf, format=save_fmt, quality=quality)
                    compressed_bytes = out_buf.getvalue()
                    
                    # Replace image on page
                    page.replace_image(xref, stream=compressed_bytes)
            except Exception as e:
                # Log or ignore errors for non-replaceable or corrupted images
                pass
                
    doc.save(str(output_path), garbage=4, deflate=True)
    doc.close()
