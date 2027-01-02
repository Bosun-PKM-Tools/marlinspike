import unittest
import io
import tempfile
from pathlib import Path
from unittest.mock import patch
from PIL import Image
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from marlinspike.utils.ocr import crop_image_and_ocr, crop_pdf_and_ocr


def _add_text_page(writer: PdfWriter, text: str, width: int = 300, height: int = 300, x: int = 50, y: int = 250):
    page = writer.add_blank_page(width=width, height=height)
    font = DictionaryObject(
        {
            NameObject("/Type"): NameObject("/Font"),
            NameObject("/Subtype"): NameObject("/Type1"),
            NameObject("/BaseFont"): NameObject("/Helvetica"),
        }
    )
    font_ref = writer._add_object(font)
    page[NameObject("/Resources")] = DictionaryObject(
        {NameObject("/Font"): DictionaryObject({NameObject("/F1"): font_ref})}
    )
    stream = DecodedStreamObject()
    stream.set_data(f"BT /F1 12 Tf {x} {y} Td ({text}) Tj ET".encode("latin-1"))
    page[NameObject("/Contents")] = writer._add_object(stream)

class TestOCRCrop(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)

        # Create a simple dummy image
        self.img = Image.new("RGB", (300, 300), color="white")
        self.img_path = self.dir_path / "test_image.png"
        self.img.save(self.img_path)

        # Create a dummy PDF with one page having text and one page scanned
        self.pdf_path = self.dir_path / "test_doc.pdf"
        writer = PdfWriter()

        # Page 1: Vector text page
        _add_text_page(writer, "Hello Crop Text", width=300, height=300, x=50, y=250)

        # Page 2: Blank page (triggers scanned fallback)
        writer.add_blank_page(width=300, height=300)

        with open(self.pdf_path, "wb") as f:
            writer.write(f)

    def tearDown(self):
        self.temp_dir.cleanup()

    @patch("pytesseract.image_to_string")
    def test_crop_image_and_ocr(self, mock_ocr):
        mock_ocr.return_value = "CROPPED TEXT"
        # Crop box: (10, 10, 100, 100)
        text = crop_image_and_ocr(self.img_path, (10, 10, 100, 100))
        self.assertEqual(text, "CROPPED TEXT")
        mock_ocr.assert_called_once()

    @patch("pytesseract.image_to_string")
    def test_crop_pdf_vector_text(self, mock_ocr):
        # Direct text extraction doesn't trigger mock_ocr since it uses get_text("text", clip=...)
        # We target (40, 40, 150, 50) which bounds "Hello Crop Text"
        text = crop_pdf_and_ocr(self.pdf_path, 0, (40, 40, 150, 50))
        self.assertEqual(text, "Hello Crop Text")
        mock_ocr.assert_not_called()

    @patch("pytesseract.image_to_string")
    def test_crop_pdf_scanned_fallback(self, mock_ocr):
        mock_ocr.return_value = "FALLBACK TEXT"
        # Target Page 1 (index 1 which is blank, triggering fallback)
        text = crop_pdf_and_ocr(self.pdf_path, 1, (10, 10, 100, 100))
        self.assertEqual(text, "FALLBACK TEXT")
        mock_ocr.assert_called_once()

if __name__ == "__main__":
    unittest.main()
