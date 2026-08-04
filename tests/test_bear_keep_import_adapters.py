"""Tests for the new bear/keep CanonicalNote-producing wrapper adapters --
these were previously orphaned: parse_bear_json/parse_keep_json existed and
were unit-tested in isolation, but had no adapter wiring them into
CanonicalNote output, and no detect.py/registry entry, so `marlinspike
sniff`/`parse` could never reach them.
"""
import json
import tempfile
import unittest
from pathlib import Path

from marlinspike.adapters import bear_import_adapter, keep_import_adapter


class TestBearImportAdapter(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_directory_of_note_files(self):
        (self.dir_path / "note1.json").write_text(json.dumps({
            "title": "First Note",
            "text": "# First Note\n\nBody one.",
            "creationDate": "2023-05-07T12:00:00Z",
            "tags": ["work"],
        }), encoding="utf-8")
        (self.dir_path / "note2.json").write_text(json.dumps({
            "title": "Second Note",
            "text": "# Second Note\n\nBody two.",
            "creationDate": "2023-05-08T12:00:00Z",
        }), encoding="utf-8")

        notes = bear_import_adapter({"path": str(self.dir_path)})

        self.assertEqual(len(notes), 2)
        titles = {n.title for n in notes}
        self.assertEqual(titles, {"First Note", "Second Note"})
        self.assertTrue(all(n.source_system == "bear" for n in notes))

    def test_single_json_array_file(self):
        array_path = self.dir_path / "bear_export.json"
        array_path.write_text(json.dumps([
            {"title": "A", "text": "# A\n\nBody A.", "creationDate": "2023-05-07T12:00:00Z"},
            {"title": "B", "text": "# B\n\nBody B.", "creationDate": "2023-05-08T12:00:00Z"},
        ]), encoding="utf-8")

        notes = bear_import_adapter({"path": str(array_path)})

        self.assertEqual(len(notes), 2)

    def test_malformed_note_file_skipped_not_fatal(self):
        (self.dir_path / "good.json").write_text(json.dumps({
            "title": "Good Note", "text": "# Good Note\n\nFine.", "creationDate": "2023-05-07T12:00:00Z",
        }), encoding="utf-8")
        (self.dir_path / "bad.json").write_text("{not valid json", encoding="utf-8")

        notes = bear_import_adapter({"path": str(self.dir_path)})

        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].title, "Good Note")


class TestKeepImportAdapter(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_directory_of_takeout_note_files(self):
        (self.dir_path / "note1.json").write_text(json.dumps({
            "title": "Groceries",
            "listContent": [{"text": "Milk", "isChecked": False}, {"text": "Eggs", "isChecked": True}],
            "createdTimestampUsec": 1683460800000000,
            "labels": [{"name": "errands"}],
        }), encoding="utf-8")

        notes = keep_import_adapter({"path": str(self.dir_path)})

        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].title, "Groceries")
        self.assertEqual(notes[0].source_system, "keep")
        self.assertIn("Milk", notes[0].body)

    def test_malformed_note_file_skipped_not_fatal(self):
        (self.dir_path / "good.json").write_text(json.dumps({
            "title": "Fine Note", "textContent": "content", "createdTimestampUsec": 1683460800000000,
        }), encoding="utf-8")
        (self.dir_path / "bad.json").write_text("not json at all", encoding="utf-8")

        notes = keep_import_adapter({"path": str(self.dir_path)})

        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].title, "Fine Note")


if __name__ == "__main__":
    unittest.main()
