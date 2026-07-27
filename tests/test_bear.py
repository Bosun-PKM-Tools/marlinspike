import unittest
from marlinspike.parsers.bear import parse_bear_json

class TestBearParser(unittest.TestCase):
    
    def test_standard_bear_note_parsing(self):
        note_json = {
            "title": "Meeting Notes",
            "text": "# Meeting Notes\n\nAttendees: Alice, Bob.\nDiscussed project timelines. #work/meetings",
            "creationDate": "2023-05-07T12:00:00Z",
            "modificationDate": "2023-05-07T12:15:00Z",
            "tags": ["work", "meeting-notes"]
        }
        
        md = parse_bear_json(note_json)
        
        # Verify Frontmatter
        self.assertIn("title: Meeting Notes", md)
        self.assertIn("created: 2023-05-07T12:00:00Z", md)
        self.assertIn("updated: 2023-05-07T12:15:00Z", md)
        self.assertIn("tags:", md)
        self.assertIn("  - work", md)
        self.assertIn("  - meeting-notes", md)
        # Verify tag extracted from text is also in frontmatter
        self.assertIn("  - work/meetings", md)
        
        # Verify duplicate header was stripped and replaced with clean one
        # The body has '# Meeting Notes\n\n...'
        # We strip the duplicate, write frontmatter, and output '# Meeting Notes' once
        self.assertEqual(md.count("Meeting Notes"), 2) # Once in title: Meeting Notes, once in # Meeting Notes

    def test_embedded_tags_extraction(self):
        note_json = {
            "title": "Recipe idea",
            "text": "Try making a chocolate cake this weekend. #cooking/desserts #chocolate cake# is the goal.",
            "creationDate": "2023-05-07T12:00:00Z"
        }
        
        md = parse_bear_json(note_json)
        
        self.assertIn("  - cooking/desserts", md)
        self.assertIn("  - chocolate cake", md)
        self.assertIn("source_system: bear", md)
