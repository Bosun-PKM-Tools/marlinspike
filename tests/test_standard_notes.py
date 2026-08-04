"""Tests for marlinspike.importers.standard_notes.

Implemented against Standard Notes' documented, publicly-known "Export
Backup" format: a zip (or raw .txt/.json file) containing a JSON document
shaped {"items": [{"uuid", "content_type", "content": {...}, "created_at",
"updated_at", "deleted"}]}. Note items have content_type == "Note" with
content.title/content.text; Tag items have content_type == "Tag" with
content.title and content.references pointing at note uuids.

NOTE: this has not been validated against a real production Standard Notes
export (no sample available) -- see the Batch 5 report for that caveat.
"""
import json
import zipfile
import tempfile
import unittest
from pathlib import Path

import pytest

from marlinspike.importers.standard_notes import parse_standard_notes_export

NOTE_UUID_1 = "11111111-1111-1111-1111-111111111111"
NOTE_UUID_2 = "22222222-2222-2222-2222-222222222222"
TAG_UUID = "33333333-3333-3333-3333-333333333333"


def _backup_payload():
    return {
        "items": [
            {
                "uuid": NOTE_UUID_1,
                "content_type": "Note",
                "content": {"title": "Grocery List", "text": "Milk\nEggs\nBread"},
                "created_at": "2023-05-07T12:00:00.000Z",
                "updated_at": "2023-05-08T09:00:00.000Z",
            },
            {
                "uuid": NOTE_UUID_2,
                "content_type": "Note",
                "content": {"title": "Meeting Notes", "text": "Discussed roadmap."},
                "created_at": "2023-05-09T12:00:00.000Z",
            },
            {
                "uuid": TAG_UUID,
                "content_type": "Tag",
                "content": {
                    "title": "work",
                    "references": [{"uuid": NOTE_UUID_2, "content_type": "Note"}],
                },
            },
            {
                "uuid": "deleted-note",
                "content_type": "Note",
                "content": {"title": "Should Not Appear", "text": "..."},
                "deleted": True,
            },
        ]
    }


class TestStandardNotesImporter(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_parse_zip_backup(self):
        zip_path = self.dir_path / "Standard Notes Backup.zip"
        with zipfile.ZipFile(zip_path, "w") as z:
            z.writestr("Standard Notes Backup and Import File.txt", json.dumps(_backup_payload()))

        notes, warnings = parse_standard_notes_export(zip_path)

        titles = {n.title for n in notes}
        self.assertEqual(titles, {"Grocery List", "Meeting Notes"})

    def test_parse_direct_json_file(self):
        json_path = self.dir_path / "backup.json"
        json_path.write_text(json.dumps(_backup_payload()), encoding="utf-8")

        notes, warnings = parse_standard_notes_export(json_path)

        self.assertEqual(len(notes), 2)

    def test_deleted_note_excluded(self):
        json_path = self.dir_path / "backup.json"
        json_path.write_text(json.dumps(_backup_payload()), encoding="utf-8")

        notes, _ = parse_standard_notes_export(json_path)

        titles = {n.title for n in notes}
        self.assertNotIn("Should Not Appear", titles)

    def test_basic_fields(self):
        json_path = self.dir_path / "backup.json"
        json_path.write_text(json.dumps(_backup_payload()), encoding="utf-8")

        notes, _ = parse_standard_notes_export(json_path)
        note = next(n for n in notes if n.title == "Grocery List")

        self.assertEqual(note.id, NOTE_UUID_1)
        self.assertEqual(note.body, "Milk\nEggs\nBread")
        self.assertEqual(note.source_system, "standard_notes")
        self.assertTrue(note.created_at.startswith("2023-05-07"))

    def test_tag_reference_resolved_onto_note(self):
        json_path = self.dir_path / "backup.json"
        json_path.write_text(json.dumps(_backup_payload()), encoding="utf-8")

        notes, _ = parse_standard_notes_export(json_path)
        note = next(n for n in notes if n.title == "Meeting Notes")

        self.assertIn("work", note.tags)

    def test_malformed_top_level_json_returns_error_not_crash(self):
        json_path = self.dir_path / "backup.json"
        json_path.write_text("{not valid json", encoding="utf-8")

        notes, warnings = parse_standard_notes_export(json_path)

        self.assertEqual(notes, [])
        self.assertEqual(len(warnings), 1)

    def test_missing_items_key_returns_empty(self):
        json_path = self.dir_path / "backup.json"
        json_path.write_text(json.dumps({"unrelated": "shape"}), encoding="utf-8")

        notes, warnings = parse_standard_notes_export(json_path)

        self.assertEqual(notes, [])

    def test_malformed_item_skipped_not_fatal(self):
        payload = _backup_payload()
        payload["items"].append("not an item object")
        json_path = self.dir_path / "backup.json"
        json_path.write_text(json.dumps(payload), encoding="utf-8")

        notes, warnings = parse_standard_notes_export(json_path)

        self.assertEqual(len(notes), 2)  # the 2 valid notes still parsed
        self.assertTrue(len(warnings) >= 1)


if __name__ == "__main__":
    unittest.main()
