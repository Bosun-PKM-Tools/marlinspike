import unittest
from pathlib import Path
from marlinspike.parsers.cursor_conversation import parse_cursor_conversations

FIXTURES = Path(__file__).parent / "fixtures"

class TestCursorConversationParser(unittest.TestCase):
    def test_parse_minimal_cursor_convo(self):
        fixture_path = FIXTURES / "cursor_conversation_minimal.json"
        content = fixture_path.read_text(encoding="utf-8")
        results = parse_cursor_conversations(content)
        
        self.assertEqual(len(results), 1)
        self.assertIn("cursor-convo-0001", results)
        
        md = results["cursor-convo-0001"]
        
        # Verify frontmatter
        self.assertIn("source_system: cursor", md)
        self.assertIn("conversation_id: cursor-convo-0001", md)
        self.assertIn("title: \"Cursor Chat\"", md)
        # 1785240000000 ms is 1785240000 seconds -> 2026-07-28T12:00:00Z
        self.assertIn("created_at: 2026-07-28T12:00:00Z", md)
        self.assertIn("updated_at: 2026-07-28T12:01:00Z", md)
        
        # Verify body
        self.assertIn("# Cursor Chat", md)
        self.assertIn("## User\nHello Cursor", md)
        self.assertIn("## Assistant\nHello! I am here to help you code.", md)

    def test_missing_optional_fields_graceful(self):
        minimal_data = {
            "tabId": "cur-convo-2",
            "bubbles": [
                {
                    "type": "user",
                    "rawText": "Just query"
                }
            ]
        }
        
        results = parse_cursor_conversations(minimal_data)
        self.assertIn("cur-convo-2", results)
        md = results["cur-convo-2"]
        
        self.assertIn("conversation_id: cur-convo-2", md)
        self.assertNotIn("title:", md)
        self.assertNotIn("created_at:", md)
        
        self.assertIn("# Conversation cur-convo-2", md)
        self.assertIn("## User\nJust query", md)
