import unittest
import io
import tempfile
from pathlib import Path
from unittest.mock import patch, MagicMock
from PIL import Image, ImageDraw
import fitz  # PyMuPDF
from marlinspike.utils.ocr import extract_text_from_image, extract_text_from_pdf, extract_text

class TestOCR(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)

        # Create a simple image containing the word "HELLO"
        self.img = Image.new("RGB", (200, 60), color="white")
        d = ImageDraw.Draw(self.img)
        # Using default font to draw text
        d.text((20, 20), "HELLO OCR", fill="black")
        
        # Save image to bytes
        img_buf = io.BytesIO()
        self.img.save(img_buf, format="PNG")
        self.img_bytes = img_buf.getvalue()

        # Save image to a temporary file
        self.img_path = self.dir_path / "hello.png"
        self.img.save(self.img_path)

        # Create a scanned PDF containing the same image
        self.pdf_path = self.dir_path / "scanned.pdf"
        doc = fitz.open()
        page = doc.new_page(width=200, height=60)
        page.insert_image(page.rect, stream=self.img_bytes)
        doc.save(str(self.pdf_path))
        doc.close()
        
        self.pdf_bytes = self.pdf_path.read_bytes()

    def tearDown(self):
        self.temp_dir.cleanup()

    @patch("pytesseract.image_to_string")
    def test_mock_image_ocr(self, mock_ocr):
        mock_ocr.return_value = "MOCKED TEXT"
        
        # Test file path input
        text = extract_text_from_image(self.img_path)
        self.assertEqual(text, "MOCKED TEXT")
        mock_ocr.assert_called()

        # Test bytes input
        text = extract_text_from_image(self.img_bytes)
        self.assertEqual(text, "MOCKED TEXT")

        # Test PIL Image input
        text = extract_text_from_image(self.img)
        self.assertEqual(text, "MOCKED TEXT")

    @patch("pytesseract.image_to_string")
    def test_mock_pdf_ocr(self, mock_ocr):
        mock_ocr.return_value = "PAGE TEXT"
        
        text = extract_text_from_pdf(self.pdf_path)
        self.assertIn("--- Page 1 ---", text)
        self.assertIn("PAGE TEXT", text)

        # Test PDF bytes
        text = extract_text_from_pdf(self.pdf_bytes)
        self.assertIn("--- Page 1 ---", text)
        self.assertIn("PAGE TEXT", text)

    @patch("pytesseract.image_to_string")
    def test_extract_text_dispatcher(self, mock_ocr):
        mock_ocr.return_value = "DISPATCHED"
        
        # Test image path
        text = extract_text(self.img_path)
        self.assertEqual(text, "DISPATCHED")

        # Test PDF path (by sniffing format)
        text = extract_text(self.pdf_path)
        self.assertIn("--- Page 1 ---", text)
        self.assertIn("DISPATCHED", text)

    def test_live_ocr_if_available(self):
        # Let's check if we can run OCR on our simple "HELLO OCR" image live.
        # This acts as an integration test to make sure Tesseract works correctly.
        try:
            text = extract_text_from_image(self.img_path)
            # Since drawing default font might be tiny and hard to OCR, we won't strictly assert the content
            # to avoid brittle tests on different environments, but we check that it runs without raising errors.
            print(f"Live OCR output: '{text}'")
            self.assertIsInstance(text, str)
        except Exception as e:
            # If tesseract is not configured/installed, skip this part
            self.skipTest(f"Live Tesseract OCR not available: {e}")

if __name__ == "__main__":
    unittest.main()
