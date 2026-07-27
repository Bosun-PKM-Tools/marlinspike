import unittest
from unittest.mock import MagicMock, patch
import io
from marlinspike.parsers import heic

class MockExif(dict):
    def get_ifd(self, ifd_id):
        if ifd_id == 0x8769:  # EXIF IFD
            return {
                36867: b"2023:05:07 12:00:00",  # DateTimeOriginal
                36868: b"2023:05:07 12:01:00"   # DateTimeDigitized
            }
        elif ifd_id == 0x8825:  # GPS IFD
            return {
                1: b"N",  # GPSLatitudeRef
                2: (37.0, 46.0, 30.0),  # GPSLatitude components
                3: b"W",  # GPSLongitudeRef
                4: (122.0, 25.0, 10.0)  # GPSLongitude components
            }
        return {}

class TestHeicParser(unittest.TestCase):
    
    def test_importerror_when_pillow_heif_missing(self):
        # Temporarily force PILLOW_HEIF_AVAILABLE to False
        with patch("marlinspike.parsers.heic.PILLOW_HEIF_AVAILABLE", False):
            with self.assertRaises(ImportError) as ctx:
                heic.open_heic_image(b"fake heic bytes")
            self.assertIn("pillow-heif", str(ctx.exception))

    @patch("marlinspike.parsers.heic.PILLOW_HEIF_AVAILABLE", True)
    @patch("PIL.Image.open")
    def test_exif_extraction(self, mock_image_open):
        # Setup mock image
        mock_img = MagicMock()
        mock_img.__enter__.return_value = mock_img
        mock_exif = MockExif({
            271: b"Apple",
            272: b"iPhone 12"
        })
        mock_img.getexif.return_value = mock_exif
        mock_image_open.return_value = mock_img
        
        metadata = heic.extract_heic_exif(b"fake heic data")
        
        self.assertEqual(metadata["camera_make"], "Apple")
        self.assertEqual(metadata["camera_model"], "iPhone 12")
        self.assertEqual(metadata["creation_date"], "2023-05-07T12:00:00")
        
        # Verify GPS components conversion
        # 37 + 46/60 + 30/3600 = 37.775
        # - (122 + 25/60 + 10/3600) = -122.4194444...
        self.assertIsNotNone(metadata["gps"])
        self.assertAlmostEqual(metadata["gps"]["latitude"], 37.775, places=5)
        self.assertAlmostEqual(metadata["gps"]["longitude"], -122.41944, places=5)

    @patch("marlinspike.parsers.heic.PILLOW_HEIF_AVAILABLE", True)
    @patch("PIL.Image.open")
    def test_conversion_jpeg(self, mock_image_open):
        mock_img = MagicMock()
        mock_img.__enter__.return_value = mock_img
        mock_img.mode = "RGBA"
        # Since it is RGBA, it should trigger conversion to RGB
        mock_converted_img = MagicMock()
        mock_img.convert.return_value = mock_converted_img
        mock_image_open.return_value = mock_img
        
        buf = io.BytesIO()
        heic.convert_heic_to_jpeg(b"fake heic", buf)
        
        mock_img.convert.assert_called_with("RGB")
        mock_converted_img.save.assert_called_once()
        self.assertIn("JPEG", mock_converted_img.save.call_args[1].values())

    @patch("marlinspike.parsers.heic.PILLOW_HEIF_AVAILABLE", True)
    @patch("PIL.Image.open")
    def test_conversion_png(self, mock_image_open):
        mock_img = MagicMock()
        mock_img.__enter__.return_value = mock_img
        mock_img.mode = "RGB"
        mock_image_open.return_value = mock_img
        
        buf = io.BytesIO()
        heic.convert_heic_to_png(b"fake heic", buf)
        
        mock_img.save.assert_called_once()
        self.assertIn("PNG", mock_img.save.call_args[1].values())
