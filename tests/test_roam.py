import json
import unittest
import tempfile
import zipfile
from pathlib import Path

from marlinspike.importers.roam import parse_roam_json
from marlinspike.canonical.models import CanonicalNote

MOCK_ROAM_DATA = [
    {
        "title": "July 7th, 2026",
        "uid": "07-07-2026",
        "create-time": 1783425600000,
        "edit-time": 1783425600000,
        "children": [
            {
                "string": "Worked on #software project to import PKM graphs.",
                "uid": "block_101",
                "create-time": 1783425600000,
                "edit-time": 1783425600000
            },
            {
                "string": "Need to check block reference in ((block_303))",
                "uid": "block_202",
                "create-time": 1783425600000,
                "edit-time": 1783425600000,
                "children": [
                    {
                        "string": "Sub-block item with #marlinspike tag",
                        "uid": "block_203",
                        "create-time": 1783425600000,
                        "edit-time": 1783425600000
                    }
                ]
            }
        ]
    },
    {
        "title": "Software Development",
        "uid": "soft-dev1",
        "create-time": 1783425600000,
        "edit-time": 1783425600000,
        "children": [
            {
                "string": "This is the source block",
                "uid": "block_303",
                "create-time": 1783425600000,
                "edit-time": 1783425600000
            }
        ]
    }
]

class TestRoamJsonImporter(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        
    def tearDown(self):
        self.temp_dir.cleanup()
        
    def test_roam_raw_json_import(self):
        json_path = self.temp_path / "roam_export.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(MOCK_ROAM_DATA, f)
            
        notes, warnings = parse_roam_json(json_path)
        
        self.assertEqual(len(notes), 2)
        notes_dict = {n.id: n for n in notes}
        
        # Test Page 1 (Journal page)
        journal_note = notes_dict["07-07-2026"]
        self.assertEqual(journal_note.title, "July 7th, 2026")
        self.assertEqual(journal_note.source_system, "roam")
        
        # Check date conversion from ms epoch
        self.assertTrue(journal_note.created_at.startswith("2026-07-"))
        
        # Check tag extraction & lane mapping
        self.assertIn("software", journal_note.tags)
        self.assertIn("marlinspike", journal_note.tags)
        self.assertEqual(journal_note.lane, "marlinspike") # Last/matching lane tag mapping
        
        # Check block outline rendering
        # Expecting sub-block to have indent spaces
        body_lines = journal_note.body.splitlines()
        self.assertEqual(body_lines[0], "- Worked on #software project to import PKM graphs.")
        self.assertTrue(body_lines[1].startswith("- Need to check block reference"))
        self.assertTrue(body_lines[2].startswith("    - Sub-block item")) # Indented sub-block
        
        # Check block reference translation
        self.assertIn("[[Software Development#^block_303]]", journal_note.body)
        self.assertNotIn("((block_303))", journal_note.body)
        
        # Test Page 2 (Software Development block anchor)
        target_note = notes_dict["soft-dev1"]
        # Check block anchor added to target block because it was referenced in journal page
        self.assertIn("This is the source block ^block_303", target_note.body)
        
    def test_roam_zip_json_import(self):
        # Test loading from zip containing JSON
        zip_path = self.temp_path / "roam_export.zip"
        with zipfile.ZipFile(zip_path, "w") as z:
            z.writestr("graph.json", json.dumps(MOCK_ROAM_DATA))

        notes, warnings = parse_roam_json(zip_path)
        self.assertEqual(len(notes), 2)
        self.assertEqual(notes[0].source_system, "roam")

    def test_page_missing_uid_does_not_crash_whole_batch(self):
        data = [
            {"title": "No UID Page", "children": []},
            {"title": "Fine Page", "uid": "fine-1", "children": []},
        ]
        json_path = self.temp_path / "roam_export.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f)

        notes, warnings = parse_roam_json(json_path)

        titles = {n.title for n in notes}
        self.assertIn("No UID Page", titles)
        self.assertIn("Fine Page", titles)

    def test_malformed_page_entry_is_skipped_not_fatal(self):
        data = [
            "this is not a page object",
            {"title": "Fine Page", "uid": "fine-1", "children": []},
        ]
        json_path = self.temp_path / "roam_export.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f)

        notes, warnings = parse_roam_json(json_path)

        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].title, "Fine Page")
        self.assertTrue(len(warnings) >= 1)

    def test_duplicate_page_uid_keeps_first_occurrence(self):
        data = [
            {"title": "First Copy", "uid": "dup-uid", "children": []},
            {"title": "Second Copy", "uid": "dup-uid", "children": []},
        ]
        json_path = self.temp_path / "roam_export.json"
        with open(json_path, "w", encoding="utf-8") as f:
            json.dump(data, f)

        notes, warnings = parse_roam_json(json_path)

        matching = [n for n in notes if n.id == "dup-uid"]
        self.assertEqual(len(matching), 1)
        self.assertEqual(matching[0].title, "First Copy")
        self.assertTrue(any("uplicate" in w for w in warnings))


if __name__ == "__main__":
    unittest.main()
