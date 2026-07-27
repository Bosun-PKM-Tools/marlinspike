import unittest
import tempfile
import zipfile
from pathlib import Path
from marlinspike.utils.sniffer import sniff_format_from_bytes, sniff_file_format

class TestSniffer(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_sniff_png(self):
        png_data = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR..."
        self.assertEqual(sniff_format_from_bytes(png_data), "png")
        
        file_path = self.dir_path / "test.png"
        file_path.write_bytes(png_data)
        self.assertEqual(sniff_file_format(file_path), "png")

    def test_sniff_jpg(self):
        jpg_data = b"\xff\xd8\xff\xe0\x00\x10JFIF..."
        self.assertEqual(sniff_format_from_bytes(jpg_data), "jpg")
        
        file_path = self.dir_path / "test.jpg"
        file_path.write_bytes(jpg_data)
        self.assertEqual(sniff_file_format(file_path), "jpg")

    def test_sniff_pdf(self):
        pdf_data = b"%PDF-1.5\n%..."
        self.assertEqual(sniff_format_from_bytes(pdf_data), "pdf")
        
        file_path = self.dir_path / "test.pdf"
        file_path.write_bytes(pdf_data)
        self.assertEqual(sniff_file_format(file_path), "pdf")

    def test_sniff_docx(self):
        # Create a valid minimal ZIP archive that looks like a DOCX
        docx_path = self.dir_path / "test.docx"
        with zipfile.ZipFile(docx_path, "w") as z:
            z.writestr("[Content_Types].xml", "<xml></xml>")
            z.writestr("word/document.xml", "<xml><body>test</body></xml>")
            
        docx_bytes = docx_path.read_bytes()
        self.assertEqual(sniff_format_from_bytes(docx_bytes), "docx")
        self.assertEqual(sniff_file_format(docx_path), "docx")

    def test_sniff_zip_generic(self):
        zip_path = self.dir_path / "test.zip"
        with zipfile.ZipFile(zip_path, "w") as z:
            z.writestr("some_random_file.txt", "hello world")
            
        zip_bytes = zip_path.read_bytes()
        self.assertEqual(sniff_format_from_bytes(zip_bytes), "zip")
        self.assertEqual(sniff_file_format(zip_path), "zip")

    def test_sniff_html(self):
        html_data = b"<!DOCTYPE html>\n<html>\n<head><title>Test</title></head>\n<body>Hello</body>\n</html>"
        self.assertEqual(sniff_format_from_bytes(html_data), "html")
        
        file_path = self.dir_path / "test.html"
        file_path.write_bytes(html_data)
        self.assertEqual(sniff_file_format(file_path), "html")

    def test_mismatched_extensions(self):
        # A JPEG file saved with a .png extension
        mismatched_path = self.dir_path / "photo.png"
        jpg_data = b"\xff\xd8\xff\xe0\x00\x10JFIF..."
        mismatched_path.write_bytes(jpg_data)
        
        # Sniffer should identify it as jpeg/jpg based on magic bytes, bypass the extension
        self.assertEqual(sniff_file_format(mismatched_path), "jpg")
        
        # A PDF saved with .txt extension
        mismatched_pdf = self.dir_path / "doc.txt"
        pdf_data = b"%PDF-1.4\n%..."
        mismatched_pdf.write_bytes(pdf_data)
        self.assertEqual(sniff_file_format(mismatched_pdf), "pdf")

if __name__ == "__main__":
    unittest.main()
