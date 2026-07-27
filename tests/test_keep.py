import unittest
import json
from marlinspike.parsers.keep import parse_keep_json

class TestKeepParser(unittest.TestCase):
    
    def test_text_note_parsing(self):
        note_json = {
            "title": "Project Ideas",
            "textContent": "Write a parsing library for Google Keep.\nMake sure it works offline.",
            "createdTimestampUsec": 1683460800000000, # 2023-05-07T12:00:00Z
            "userEditedTimestampUsec": 1683461589000000, # 2023-05-07T12:13:09Z
            "labels": [{"name": "MARLINSPIKE"}, {"name": "Ideas"}],
            "isArchived": False,
            "isPinned": True,
            "isTrashed": False,
            "color": "BLUE"
        }
        
        md = parse_keep_json(note_json)
        
        # Verify Frontmatter
        self.assertIn("title: Project Ideas", md)
        self.assertIn("created: 2023-05-07T12:00:00Z", md)
        self.assertIn("updated: 2023-05-07T12:13:09Z", md)
        self.assertIn("labels:", md)
        self.assertIn("  - MARLINSPIKE", md)
        self.assertIn("  - Ideas", md)
        self.assertIn("is_archived: false", md)
        self.assertIn("is_pinned: true", md)
        self.assertIn("color: BLUE", md)
        
        # Verify Body
        self.assertIn("# Project Ideas", md)
        self.assertIn("Write a parsing library for Google Keep.", md)
        self.assertIn("Make sure it works offline.", md)

    def test_checklist_note_parsing(self):
        note_json = {
            "title": "Shopping List",
            "textContent": "",
            "listContent": [
                {"text": "Apples", "isChecked": False},
                {"text": "Oranges", "isChecked": True},
                {"text": "Milk", "isChecked": False}
            ],
            "createdTimestampUsec": 1683460800000000,
            "isArchived": True,
            "isPinned": False,
            "color": "DEFAULT"
        }
        
        md = parse_keep_json(note_json)
        
        self.assertIn("title: Shopping List", md)
        self.assertIn("is_archived: true", md)
        self.assertIn("- [ ] Apples", md)
        self.assertIn("- [x] Oranges", md)
        self.assertIn("- [ ] Milk", md)

    def test_empty_title_and_minimal_content(self):
        note_json = {
            "textContent": "Just some random text."
        }
        md = parse_keep_json(note_json)
        self.assertIn("title: \"\"", md)
        self.assertIn("Just some random text.", md)
        self.assertNotIn("# ", md) # Shouldn't output empty header
