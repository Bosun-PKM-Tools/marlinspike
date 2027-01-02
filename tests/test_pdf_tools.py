import unittest
import tempfile
import io
from pathlib import Path
from PIL import Image
from pypdf import PdfReader, PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject
from marlinspike.utils.pdf_tools import merge_pdfs, split_pdf, extract_pages, compress_pdf, parse_page_ranges


def _add_text_page(writer: PdfWriter, text: str, width: int = 100, height: int = 100, x: int = 10, y: int = 50):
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

class TestPdfTools(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)

        # Create dummy PDF 1 (3 pages)
        self.pdf1_path = self.dir_path / "doc1.pdf"
        writer1 = PdfWriter()
        for i in range(3):
            _add_text_page(writer1, f"Doc 1 Page {i + 1}")
        with open(self.pdf1_path, "wb") as f:
            writer1.write(f)

        # Create dummy PDF 2 (2 pages)
        self.pdf2_path = self.dir_path / "doc2.pdf"
        writer2 = PdfWriter()
        for i in range(2):
            _add_text_page(writer2, f"Doc 2 Page {i + 1}")
        with open(self.pdf2_path, "wb") as f:
            writer2.write(f)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_parse_page_ranges(self):
        self.assertEqual(parse_page_ranges("1-3", 5), [0, 1, 2])
        self.assertEqual(parse_page_ranges("2", 5), [1])
        self.assertEqual(parse_page_ranges("3-", 5), [2, 3, 4])
        self.assertEqual(parse_page_ranges("-3", 5), [0, 1, 2])

    def test_merge_pdfs(self):
        out_path = self.dir_path / "merged.pdf"
        merge_pdfs([self.pdf1_path, self.pdf2_path], out_path)

        self.assertTrue(out_path.exists())
        reader = PdfReader(str(out_path))
        self.assertEqual(len(reader.pages), 5)
        self.assertIn("Doc 1 Page 1", reader.pages[0].extract_text())
        self.assertIn("Doc 2 Page 2", reader.pages[4].extract_text())

    def test_split_pdf(self):
        # We will split doc1.pdf (3 pages) by range '1-2, 3'
        prefix = str(self.dir_path / "split")
        split_pdf(self.pdf1_path, "1-2, 3", prefix)

        part1 = Path(f"{prefix}_1-2.pdf")
        part2 = Path(f"{prefix}_3.pdf")

        self.assertTrue(part1.exists())
        self.assertTrue(part2.exists())

        reader1 = PdfReader(str(part1))
        self.assertEqual(len(reader1.pages), 2)

        reader2 = PdfReader(str(part2))
        self.assertEqual(len(reader2.pages), 1)

    def test_extract_pages(self):
        out_path = self.dir_path / "extracted.pdf"
        # Extract pages 1 and 3 from doc1.pdf
        extract_pages(self.pdf1_path, "1, 3", out_path)

        self.assertTrue(out_path.exists())
        reader = PdfReader(str(out_path))
        self.assertEqual(len(reader.pages), 2)
        self.assertIn("Doc 1 Page 1", reader.pages[0].extract_text())
        self.assertIn("Doc 1 Page 3", reader.pages[1].extract_text())

    def test_compress_pdf(self):
        # Create a PDF with a large image
        large_img_path = self.dir_path / "large_image.pdf"
        
        # Create a 2000x2000 image and save as PDF
        img = Image.new("RGB", (2000, 2000), color="blue")
        img.save(str(large_img_path), "PDF", resolution=72.0)

        # Let's verify the image in large_img_path is indeed 2000x2000
        reader_before = PdfReader(str(large_img_path))
        images = reader_before.pages[0].images
        self.assertGreaterEqual(len(images), 1)
        with Image.open(io.BytesIO(images[0].data)) as img_pil_before:
            self.assertEqual(img_pil_before.size, (2000, 2000))
        
        # Compress PDF
        compressed_path = self.dir_path / "compressed.pdf"
        compress_pdf(large_img_path, compressed_path, max_dim=1000, quality=50)

        self.assertTrue(compressed_path.exists())
        
        # Verify the new image size is downscaled to 1000x1000
        reader_comp = PdfReader(str(compressed_path))
        images_comp = reader_comp.pages[0].images
        self.assertGreaterEqual(len(images_comp), 1)
        with Image.open(io.BytesIO(images_comp[0].data)) as img_pil_after:
            self.assertEqual(img_pil_after.size, (1000, 1000))

        # Check file sizes
        size_before = large_img_path.stat().st_size
        size_after = compressed_path.stat().st_size
        self.assertLess(size_after, size_before)

if __name__ == "__main__":
    unittest.main()
