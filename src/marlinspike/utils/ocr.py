import io
import os
from pathlib import Path
from typing import Union
from PIL import Image
import pytesseract
from marlinspike.utils.sniffer import sniff_format_from_bytes, sniff_file_format

# Set default tesseract command on Windows if found
DEFAULT_TESSERACT_PATH = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
if os.path.exists(DEFAULT_TESSERACT_PATH):
    pytesseract.pytesseract.tesseract_cmd = DEFAULT_TESSERACT_PATH


def extract_text_from_image(
    image_input: Union[str, Path, bytes, Image.Image],
    lang: str = "eng",
    config: str = "",
    tesseract_cmd: str = None
) -> str:
    """
    Extracts text from an image (file path, bytes, or PIL Image) using pytesseract.
    """
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    img = None
    should_close = False
    if isinstance(image_input, (str, Path)):
        img = Image.open(image_input)
        should_close = True
    elif isinstance(image_input, bytes):
        img = Image.open(io.BytesIO(image_input))
        should_close = True
    elif isinstance(image_input, Image.Image):
        img = image_input
    else:
        raise TypeError("image_input must be a file path, bytes, or PIL Image object.")

    try:
        text = pytesseract.image_to_string(img, lang=lang, config=config)
        return text.strip()
    finally:
        if should_close and img is not None:
            img.close()


def extract_text_from_pdf(
    pdf_input: Union[str, Path, bytes],
    lang: str = "eng",
    config: str = "",
    dpi: int = 150,
    tesseract_cmd: str = None
) -> str:
    """
    Performs OCR on a scanned PDF by rasterizing each page to an image and running OCR.
    """
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    import pypdfium2 as pdfium

    source = str(pdf_input) if isinstance(pdf_input, Path) else pdf_input
    doc = pdfium.PdfDocument(source)
    pages_text = []
    try:
        scale = dpi / 72.0
        for i in range(len(doc)):
            page = doc[i]
            bitmap = page.render(scale=scale)
            img = bitmap.to_pil()
            try:
                page_text = pytesseract.image_to_string(img, lang=lang, config=config)
            finally:
                img.close()
                bitmap.close()
                page.close()
            pages_text.append(f"--- Page {i + 1} ---\n{page_text.strip()}")
    finally:
        doc.close()

    return "\n\n".join(pages_text).strip()


def extract_text(
    file_input: Union[str, Path, bytes],
    lang: str = "eng",
    config: str = "",
    dpi: int = 150,
    tesseract_cmd: str = None
) -> str:
    """
    Sniffs the input file type and extracts text from it using OCR.
    Handles both images and scanned PDFs.
    """
    fmt = None
    if isinstance(file_input, bytes):
        fmt = sniff_format_from_bytes(file_input)
    elif isinstance(file_input, (str, Path)):
        fmt = sniff_file_format(file_input)

    if fmt == "pdf":
        return extract_text_from_pdf(file_input, lang=lang, config=config, dpi=dpi, tesseract_cmd=tesseract_cmd)
    else:
        return extract_text_from_image(file_input, lang=lang, config=config, tesseract_cmd=tesseract_cmd)


def crop_image_and_ocr(
    image_input: Union[str, Path, bytes, Image.Image],
    box: tuple[int, int, int, int],
    lang: str = "eng",
    config: str = "",
    tesseract_cmd: str = None
) -> str:
    """
    Crops a PIL Image or image file/bytes to a bounding box (x, y, w, h)
    and extracts text from the cropped area using pytesseract.
    """
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    img = None
    should_close = False
    if isinstance(image_input, (str, Path)):
        img = Image.open(image_input)
        should_close = True
    elif isinstance(image_input, bytes):
        img = Image.open(io.BytesIO(image_input))
        should_close = True
    elif isinstance(image_input, Image.Image):
        img = image_input
    else:
        raise TypeError("image_input must be a file path, bytes, or PIL Image object.")

    try:
        x, y, w, h = box
        # Pillow crop requires (left, upper, right, lower)
        cropped_img = img.crop((x, y, x + w, y + h))
        text = pytesseract.image_to_string(cropped_img, lang=lang, config=config)
        return text.strip()
    finally:
        if should_close and img is not None:
            img.close()


def crop_pdf_and_ocr(
    pdf_input: Union[str, Path, bytes],
    page_num: int,
    box: tuple[int, int, int, int],
    lang: str = "eng",
    config: str = "",
    dpi: int = 150,
    tesseract_cmd: str = None
) -> str:
    """
    Extracts text from a specific PDF page within a bounding box (x, y, w, h).
    First tries direct vector text extraction within the box.
    Falls back to rendering the page to an image, cropping, and running Tesseract OCR.
    """
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    import pdfplumber
    import pypdfium2 as pdfium

    x, y, w, h = box
    plumber_source = io.BytesIO(pdf_input) if isinstance(pdf_input, bytes) else str(pdf_input)
    with pdfplumber.open(plumber_source) as pdf:
        if page_num < 0 or page_num >= len(pdf.pages):
            raise IndexError(f"Page number {page_num} is out of range (0-{len(pdf.pages) - 1}).")

        page = pdf.pages[page_num]
        cropped_page = page.crop((x, y, x + w, y + h), strict=False)
        text = (cropped_page.extract_text() or "").strip()
        if text:
            return text

    # Fallback: Render page to image, crop, and run Tesseract OCR
    # Scale coordinates from 72 DPI (PDF points) to target rendering DPI
    pdfium_source = str(pdf_input) if isinstance(pdf_input, Path) else pdf_input
    doc = pdfium.PdfDocument(pdfium_source)
    try:
        page = doc[page_num]
        scale = dpi / 72.0
        bitmap = page.render(scale=scale)
        img = bitmap.to_pil()
        try:
            cropped_img = img.crop((
                int(x * scale),
                int(y * scale),
                int((x + w) * scale),
                int((y + h) * scale)
            ))
            return pytesseract.image_to_string(cropped_img, lang=lang, config=config).strip()
        finally:
            img.close()
            bitmap.close()
            page.close()
    finally:
        doc.close()
