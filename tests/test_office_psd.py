import unittest
import tempfile
import os
import struct
from pathlib import Path
from PIL import Image

import docx
import openpyxl

from marlinspike.parsers.office_psd import (
    read_docx_text,
    read_xlsx_text,
    parse_psd_metadata,
    parse_tiff_metadata,
    extract_psd_thumbnail,
    extract_tiff_thumbnail,
)

class TestOfficePsdParsers(unittest.TestCase):
    
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()
        
    def test_docx_parsing(self):
        docx_path = self.dir_path / "test.docx"
        
        # Create a simple DOCX file
        doc = docx.Document()
        doc.add_paragraph("Introduction to parsing.")
        table = doc.add_table(rows=2, cols=2)
        table.cell(0, 0).text = "Name"
        table.cell(0, 1).text = "Value"
        table.cell(1, 0).text = "A"
        table.cell(1, 1).text = "10"
        doc.save(docx_path)
        
        # Read and check content
        text = read_docx_text(str(docx_path))
        self.assertIn("Introduction to parsing.", text)
        self.assertIn("Name | Value", text)
        self.assertIn("A | 10", text)

    def test_xlsx_parsing(self):
        xlsx_path = self.dir_path / "test.xlsx"
        
        # Create a simple XLSX file
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Tasks"
        ws.append(["ID", "TaskName", "Done"])
        ws.append([1, "Implement Keep Parser", True])
        ws.append([2, "Implement Bear Parser", False])
        wb.save(xlsx_path)
        
        # Read and check content
        text = read_xlsx_text(str(xlsx_path))
        self.assertIn("--- Sheet: Tasks ---", text)
        self.assertIn("ID | TaskName | Done", text)
        self.assertIn("1 | Implement Keep Parser | True", text)
        self.assertIn("2 | Implement Bear Parser | False", text)

    def test_psd_metadata_and_thumbnail(self):
        from unittest.mock import MagicMock, patch
        
        psd_path = self.dir_path / "test.psd"
        thumb_path = self.dir_path / "psd_thumb.png"
        
        # 1. Generate a mock PSD header file
        header_data = struct.pack(">4sH6sHIIHH", b"8BPS", 1, b"\x00"*6, 3, 100, 200, 8, 3)
        with open(psd_path, "wb") as f:
            f.write(header_data)
            
        # 2. Mock Image.open to return a mock PIL Image object
        with patch("PIL.Image.open") as mock_open:
            mock_img = MagicMock()
            mock_img.__enter__.return_value = mock_img
            mock_img.width = 200
            mock_img.height = 100
            mock_img.mode = "RGB"
            mock_img.info = {"dpi": (72, 72)}
            mock_open.return_value = mock_img
            
            # Parse metadata
            meta = parse_psd_metadata(str(psd_path))
            self.assertEqual(meta["format"], "PSD")
            self.assertEqual(meta["width"], 200)
            self.assertEqual(meta["height"], 100)
            self.assertEqual(meta["color_mode"], "RGB")
            self.assertEqual(meta["depth"], 8)
            
            # Extract thumbnail
            extract_psd_thumbnail(str(psd_path), str(thumb_path), max_size=(50, 50))
            
            # Verify thumbnail calls
            mock_img.thumbnail.assert_called_with((50, 50))
            mock_img.save.assert_called_with(str(thumb_path))

    def test_psd_fallback_header_parsing(self):
        # Create a file that is only the 26-byte PSD header
        # signature: 8BPS (4 bytes)
        # version: 1 (2 bytes)
        # reserved: 6 zero bytes
        # channels: 4 (2 bytes)
        # height: 400 (4 bytes)
        # width: 600 (4 bytes)
        # depth: 16 (2 bytes)
        # color_mode: 4 (CMYK, 2 bytes)
        header_data = struct.pack(">4sH6sHIIHH", b"8BPS", 1, b"\x00"*6, 4, 400, 600, 16, 4)
        
        psd_header_path = self.dir_path / "only_header.psd"
        with open(psd_header_path, "wb") as f:
            f.write(header_data)
            
        # This will fail in PIL (too short) but fallback parser should read header successfully
        meta = parse_psd_metadata(str(psd_header_path))
        self.assertEqual(meta["format"], "PSD")
        self.assertEqual(meta["width"], 600)
        self.assertEqual(meta["height"], 400)
        self.assertEqual(meta["channels"], 4)
        self.assertEqual(meta["depth"], 16)
        self.assertEqual(meta["color_mode"], "CMYK")
        self.assertIn("error", meta)

    def test_tiff_metadata_and_thumbnail(self):
        tiff_path = self.dir_path / "test.tiff"
        thumb_path = self.dir_path / "tiff_thumb.png"
        
        # Generate a small image and save as TIFF
        img = Image.new("RGB", (300, 150), color="green")
        # Save with some basic tags if possible
        img.save(tiff_path, format="TIFF")
        
        # Parse metadata
        meta = parse_tiff_metadata(str(tiff_path))
        self.assertEqual(meta["format"], "TIFF")
        self.assertEqual(meta["width"], 300)
        self.assertEqual(meta["height"], 150)
        
        # Extract thumbnail
        extract_tiff_thumbnail(str(tiff_path), str(thumb_path), max_size=(100, 100))
        self.assertTrue(thumb_path.exists())
        with Image.open(thumb_path) as thumb:
            self.assertEqual(thumb.format, "PNG")
            self.assertEqual(thumb.width, 100)
            self.assertEqual(thumb.height, 50)
