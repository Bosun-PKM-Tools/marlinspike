import unittest
import json
import zipfile
import tempfile
from pathlib import Path
from marlinspike.importers.simplenote import parse_simplenote_archive

class TestSimpleNoteImporter(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)

        # Mock SimpleNote JSON database content
        self.json_data = {
            "activeNotes": [
                {
                    "key": "note1key",
                    "content": "# Ideas for Project\n1. Design sniffer\n2. Design OCR",
                    "createdate": "2023-05-10T12:00:00.000Z",
                    "modifydate": "2023-05-11T14:30:00.000Z",
                    "tags": ["work", "marlinspike"],
                    "deleted": False
                },
                {
                    "key": "deletedkey",
                    "content": "Deleted note content",
                    "deleted": True
                }
            ]
        }

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_parse_json_file(self):
        json_path = self.dir_path / "notes.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(self.json_data, f)

        notes = parse_simplenote_archive(json_path)
        self.assertEqual(len(notes), 1)
        
        note = notes[0]
        self.assertEqual(note.title, "Ideas for Project")
        self.assertEqual(note.body, "# Ideas for Project\n1. Design sniffer\n2. Design OCR")
        self.assertEqual(note.id, "SNnote1key")
        self.assertEqual(note.created_at, "2023-05-10T12:00:00Z")
        self.assertEqual(note.updated_at, "2023-05-11T14:30:00Z")
        self.assertEqual(note.tags, ["work", "marlinspike"])
        self.assertEqual(note.source_system, "simplenote")

    def test_parse_zip_json(self):
        zip_path = self.dir_path / "simplenote.zip"
        with zipfile.ZipFile(zip_path, "w") as z:
            z.writestr("notes.json", json.dumps(self.json_data))

        notes = parse_simplenote_archive(zip_path)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].title, "Ideas for Project")

    def test_parse_zip_txt_files(self):
        zip_path = self.dir_path / "simplenote_txt.zip"
        with zipfile.ZipFile(zip_path, "w") as z:
            z.writestr("Note 1.txt", "Title of Text Note\nContent of note 1 here.")
            z.writestr("Note 2.txt", "# Header Title\nContent of note 2 here.")

        notes = parse_simplenote_archive(zip_path)
        self.assertEqual(len(notes), 2)
        
        # Verify titles are extracted from contents or file names
        titles = {n.title for n in notes}
        self.assertIn("Title of Text Note", titles)
        self.assertIn("Header Title", titles)

    def test_parse_dir_txt_files(self):
        # Create directory with txt files
        note_dir = self.dir_path / "notes_dir"
        note_dir.mkdir()
        
        (note_dir / "note1.txt").write_text("# Note One\nContent here.", encoding="utf-8")
        (note_dir / "note2.txt").write_text("Note Two Title\nContent here.", encoding="utf-8")

        notes = parse_simplenote_archive(note_dir)
        self.assertEqual(len(notes), 2)
        
        titles = {n.title for n in notes}
        self.assertIn("Note One", titles)
        self.assertIn("Note Two Title", titles)

if __name__ == "__main__":
    unittest.main()
