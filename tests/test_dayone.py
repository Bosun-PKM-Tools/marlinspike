import unittest
import json
import zipfile
import tempfile
from pathlib import Path

import pytest

from marlinspike.importers.dayone import parse_dayone_archive

class TestDayOneImporter(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)

        # Mock journal entry data
        self.entry_data = {
            "entries": [
                {
                    "uuid": "8E5FB7AD645244D4B1F8301DC62939B2",
                    "text": "# Morning Thoughts\nToday was a beautiful day. Spent time coding.",
                    "creationDate": "2023-04-12T08:30:00Z",
                    "modifiedDate": "2023-04-12T09:00:00Z",
                    "tags": ["personal", "coding"],
                    "photos": [
                        {
                            "md5": "abc123md5",
                            "type": "png"
                        }
                    ]
                }
            ]
        }

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_parse_dayone_json_file(self):
        json_path = self.dir_path / "Journal.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(self.entry_data, f)

        notes = parse_dayone_archive(json_path)
        self.assertEqual(len(notes), 1)
        
        note = notes[0]
        self.assertEqual(note.title, "Morning Thoughts")
        self.assertEqual(note.body, "# Morning Thoughts\nToday was a beautiful day. Spent time coding.")
        self.assertEqual(note.id, "DO8E5FB7AD64") # First 10 chars of UUID prefixed with DO
        self.assertEqual(note.created_at, "2023-04-12T08:30:00Z")
        self.assertEqual(note.updated_at, "2023-04-12T09:00:00Z")
        self.assertEqual(note.source_system, "dayone")
        self.assertEqual(note.tags, ["personal", "coding"])
        
        # Verify photo attachment metadata
        self.assertEqual(len(note.attachments), 1)
        self.assertEqual(note.attachments[0].md5, "abc123md5")
        self.assertEqual(note.attachments[0].mime_type, "image/png")
        self.assertEqual(note.attachments[0].filename, "abc123md5.png")

    def test_parse_dayone_zip_archive(self):
        zip_path = self.dir_path / "Journal.zip"
        
        # Write zip containing Journal.json and a mock photo
        with zipfile.ZipFile(zip_path, "w") as z:
            z.writestr("Journal.json", json.dumps(self.entry_data))
            z.writestr("photos/abc123md5.png", b"fake_png_data_here")

        notes = parse_dayone_archive(zip_path)
        self.assertEqual(len(notes), 1)
        
        note = notes[0]
        self.assertEqual(note.title, "Morning Thoughts")
        self.assertEqual(len(note.attachments), 1)
        self.assertEqual(note.attachments[0].data, b"fake_png_data_here")

    def test_malformed_top_level_json_raises_clear_value_error(self):
        json_path = self.dir_path / "Journal.json"
        json_path.write_text('{"entries": [truncated', encoding="utf-8")

        with pytest.raises(ValueError, match="[Ii]nvalid JSON"):
            parse_dayone_archive(json_path)

    def test_non_dict_entry_skipped_not_fatal(self):
        json_path = self.dir_path / "Journal.json"
        json_path.write_text(json.dumps({
            "entries": ["not an entry object", self.entry_data["entries"][0]]
        }), encoding="utf-8")

        notes = parse_dayone_archive(json_path)

        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].title, "Morning Thoughts")

    def test_entry_with_non_string_text_skipped_not_fatal(self):
        bad_entry = {"uuid": "bad-entry-uuid", "text": 12345}
        json_path = self.dir_path / "Journal.json"
        json_path.write_text(json.dumps({
            "entries": [bad_entry, self.entry_data["entries"][0]]
        }), encoding="utf-8")

        notes = parse_dayone_archive(json_path)

        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].title, "Morning Thoughts")


if __name__ == "__main__":
    unittest.main()
