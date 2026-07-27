import unittest
import tempfile
import io
from pathlib import Path
from PIL import Image
import fitz  # PyMuPDF
from marlinspike.utils.pdf_tools import merge_pdfs, split_pdf, extract_pages, compress_pdf, parse_page_ranges

class TestPdfTools(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)

        # Create dummy PDF 1 (3 pages)
        self.pdf1_path = self.dir_path / "doc1.pdf"
        doc1 = fitz.open()
        for i in range(3):
            page = doc1.new_page(width=100, height=100)
            page.insert_text((10, 50), f"Doc 1 Page {i + 1}")
        doc1.save(str(self.pdf1_path))
        doc1.close()

        # Create dummy PDF 2 (2 pages)
        self.pdf2_path = self.dir_path / "doc2.pdf"
        doc2 = fitz.open()
        for i in range(2):
            page = doc2.new_page(width=100, height=100)
            page.insert_text((10, 50), f"Doc 2 Page {i + 1}")
        doc2.save(str(self.pdf2_path))
        doc2.close()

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
        doc = fitz.open(out_path)
        self.assertEqual(len(doc), 5)
        self.assertIn("Doc 1 Page 1", doc[0].get_text())
        self.assertIn("Doc 2 Page 2", doc[4].get_text())
        doc.close()

    def test_split_pdf(self):
        # We will split doc1.pdf (3 pages) by range '1-2, 3'
        prefix = str(self.dir_path / "split")
        split_pdf(self.pdf1_path, "1-2, 3", prefix)

        part1 = Path(f"{prefix}_1-2.pdf")
        part2 = Path(f"{prefix}_3.pdf")

        self.assertTrue(part1.exists())
        self.assertTrue(part2.exists())

        doc1 = fitz.open(part1)
        self.assertEqual(len(doc1), 2)
        doc1.close()

        doc2 = fitz.open(part2)
        self.assertEqual(len(doc2), 1)
        doc2.close()

    def test_extract_pages(self):
        out_path = self.dir_path / "extracted.pdf"
        # Extract pages 1 and 3 from doc1.pdf
        extract_pages(self.pdf1_path, "1, 3", out_path)

        self.assertTrue(out_path.exists())
        doc = fitz.open(out_path)
        self.assertEqual(len(doc), 2)
        self.assertIn("Doc 1 Page 1", doc[0].get_text())
        self.assertIn("Doc 1 Page 3", doc[1].get_text())
        doc.close()

    def test_compress_pdf(self):
        # Create a PDF with a large image
        large_img_path = self.dir_path / "large_image.pdf"
        
        # Create a 2000x2000 image
        img = Image.new("RGB", (2000, 2000), color="blue")
        img_buf = io.BytesIO()
        img.save(img_buf, format="JPEG")
        img_bytes = img_buf.getvalue()

        doc = fitz.open()
        page = doc.new_page(width=600, height=800)
        page.insert_image(page.rect, stream=img_bytes)
        doc.save(str(large_img_path))
        doc.close()

        # Let's verify the image in large_img_path is indeed 2000x2000
        with fitz.open(large_img_path) as doc:
            images = doc[0].get_images()
            self.assertGreaterEqual(len(images), 1)
            xref = images[0][0]
            base_image = doc.extract_image(xref)
            with Image.open(io.BytesIO(base_image["image"])) as img_pil_before:
                self.assertEqual(img_pil_before.size, (2000, 2000))
        
        # Compress PDF
        compressed_path = self.dir_path / "compressed.pdf"
        compress_pdf(large_img_path, compressed_path, max_dim=1000, quality=50)

        self.assertTrue(compressed_path.exists())
        
        # Verify the new image size is downscaled to 1000x1000
        with fitz.open(compressed_path) as doc_comp:
            images_comp = doc_comp[0].get_images()
            self.assertGreaterEqual(len(images_comp), 1)
            # Find the xref for the image
            xrefs = set(img[0] for img in images_comp)
            self.assertEqual(len(xrefs), 1)
            xref_comp = list(xrefs)[0]
            base_image_comp = doc_comp.extract_image(xref_comp)
            with Image.open(io.BytesIO(base_image_comp["image"])) as img_pil_after:
                self.assertEqual(img_pil_after.size, (1000, 1000))

        # Check file sizes
        size_before = large_img_path.stat().st_size
        size_after = compressed_path.stat().st_size
        self.assertLess(size_after, size_before)

if __name__ == "__main__":
    unittest.main()
