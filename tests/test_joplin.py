import io
import unittest
import tempfile
import zipfile
from pathlib import Path

from marlinspike.importers.joplin import parse_joplin_jex
from marlinspike.canonical.models import CanonicalNote

MOCK_NOTE = """My Awesome Joplin Note

Here is the body of the note.
It has a link to an image: ![My Image](:/3a2b1c0d4e5f6g7h8i9j0k1l2m3n4o5p)
And a link to a document: [Doc Link](:/9z8y7x6w5v4u3t2s1r0q9p8o7n6m5l4k)

id: note_id_123
parent_id: folder_id_456
created_time: 2026-07-07T12:00:00.000Z
updated_time: 2026-07-07T12:30:00.000Z
type_: 1
"""

MOCK_FOLDER = """My Folder

id: folder_id_456
created_time: 2026-07-07T11:00:00.000Z
updated_time: 2026-07-07T11:00:00.000Z
title: Projects/AP
type_: 2
"""

MOCK_TAG = """access-paralegal tag

id: tag_id_789
created_time: 2026-07-07T11:00:00.000Z
updated_time: 2026-07-07T11:00:00.000Z
title: [ap] legal-doc
type_: 5
"""

MOCK_NOTE_TAG = """
id: notetag_id_abc
note_id: note_id_123
tag_id: tag_id_789
type_: 6
"""

MOCK_IMAGE_RESOURCE = """My Image Title

id: 3a2b1c0d4e5f6g7h8i9j0k1l2m3n4o5p
file_extension: png
mime: image/png
title: logo
type_: 4
"""

MOCK_DOC_RESOURCE = """My Document Title

id: 9z8y7x6w5v4u3t2s1r0q9p8o7n6m5l4k
file_extension: pdf
mime: application/pdf
title: manual
type_: 4
"""

class TestJoplinJexImporter(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        
    def tearDown(self):
        self.temp_dir.cleanup()
        
    def test_jex_zip_import(self):
        # Create a mock .jex ZIP archive
        zip_path = self.temp_path / "backup.jex"
        
        with zipfile.ZipFile(zip_path, "w") as z:
            z.writestr("note_id_123.md", MOCK_NOTE)
            z.writestr("folder_id_456.md", MOCK_FOLDER)
            z.writestr("tag_id_789.md", MOCK_TAG)
            z.writestr("notetag_id_abc.md", MOCK_NOTE_TAG)
            z.writestr("3a2b1c0d4e5f6g7h8i9j0k1l2m3n4o5p.md", MOCK_IMAGE_RESOURCE)
            z.writestr("9z8y7x6w5v4u3t2s1r0q9p8o7n6m5l4k.md", MOCK_DOC_RESOURCE)
            
            # Write binary contents of resources
            z.writestr("resources/3a2b1c0d4e5f6g7h8i9j0k1l2m3n4o5p.png", b"fake_png_data")
            z.writestr("resources/9z8y7x6w5v4u3t2s1r0q9p8o7n6m5l4k.pdf", b"fake_pdf_data")
            
        notes, warnings = parse_joplin_jex(zip_path)
        
        self.assertEqual(len(notes), 1)
        note = notes[0]
        
        # Verify basic mappings
        self.assertEqual(note.id, "note_id_123")
        self.assertEqual(note.title, "My Awesome Joplin Note")
        self.assertEqual(note.source_system, "joplin")
        self.assertEqual(note.created_at, "2026-07-07T12:00:00Z")
        self.assertEqual(note.updated_at, "2026-07-07T12:30:00Z")
        
        # Verify parent notebook property mapping
        self.assertIn("notebook", note.properties)
        self.assertEqual(note.properties["notebook"].value, "Projects/AP")
        
        # Verify tag association & lane mapping
        self.assertIn("[ap] legal-doc", note.tags)
        self.assertEqual(note.lane, "access-paralegal")
        
        # Verify attachment properties
        self.assertEqual(len(note.attachments), 2)
        attachments_dict = {a.filename: a for a in note.attachments}
        
        self.assertIn("logo.png", attachments_dict)
        self.assertEqual(attachments_dict["logo.png"].mime_type, "image/png")
        self.assertEqual(attachments_dict["logo.png"].data, b"fake_png_data")
        
        self.assertIn("manual.pdf", attachments_dict)
        self.assertEqual(attachments_dict["manual.pdf"].mime_type, "application/pdf")
        self.assertEqual(attachments_dict["manual.pdf"].data, b"fake_pdf_data")
        
        # Verify link translation in note body
        self.assertIn("![[logo.png]]", note.body)
        self.assertIn("[[manual.pdf|Doc Link]]", note.body)
        self.assertNotIn(":/3a2b1c0d4e5f6g7h8i9j0k1l2m3n4o5p", note.body)

    def test_corrupt_archive_returns_error_not_crash(self):
        bogus_path = self.temp_path / "not-a-real.jex"
        bogus_path.write_bytes(b"this is not a zip or tar archive at all")

        notes, warnings = parse_joplin_jex(bogus_path)

        self.assertEqual(notes, [])
        self.assertEqual(len(warnings), 1)

    def test_duplicate_note_id_keeps_first_occurrence(self):
        zip_path = self.temp_path / "dup.jex"
        duplicate_note = MOCK_NOTE.replace(
            "Here is the body of the note.", "This is a duplicate copy of the note."
        ).replace("![My Image]", "").replace("[Doc Link]", "")

        with zipfile.ZipFile(zip_path, "w") as z:
            z.writestr("note_id_123.md", MOCK_NOTE)
            z.writestr("note_id_123_dup.md", duplicate_note)

        notes, warnings = parse_joplin_jex(zip_path)

        matching = [n for n in notes if n.id == "note_id_123"]
        self.assertEqual(len(matching), 1)
        self.assertIn("Here is the body of the note.", matching[0].body)
        self.assertTrue(any("uplicate" in w for w in warnings))


if __name__ == "__main__":
    unittest.main()
