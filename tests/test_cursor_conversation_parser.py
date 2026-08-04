import unittest
from pathlib import Path

import pytest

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
        self.assertIn("source_application: Cursor", md)
        self.assertIn("conversation_id: cursor-convo-0001", md)
        self.assertIn("title: \"Cursor Chat\"", md)
        # 1785240000000 ms is 1785240000 seconds -> 2026-07-28T12:00:00Z
        self.assertIn("created_at: 2026-07-28T12:00:00Z", md)
        self.assertIn("updated_at: 2026-07-28T12:01:00Z", md)
        self.assertIn("normalized_role_strategy: preserve-native-role-plus-normalized-user-assistant-v1", md)
        self.assertIn("default_output_path: \"cursor/cursor-convo-0001.md\"", md)
        self.assertIn("topic_branch_split: none", md)
        self.assertIn("split_detected: false", md)
        
        # Verify body
        self.assertIn("# Cursor Chat", md)
        self.assertIn("_conversation_start: 2026-07-28T12:00:00Z_", md)
        self.assertIn("_conversation_end: 2026-07-28T12:01:00Z_", md)
        self.assertIn("## user (normalized: User)\n_timestamp: 2026-07-28T12:00:00Z_\nHello Cursor", md)
        self.assertIn("## ai (normalized: Assistant)\n_timestamp: 2026-07-28T12:01:00Z_\nHello! I am here to help you code.", md)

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
        self.assertIn("## user (normalized: User)\nJust query", md)

    def test_detectable_branch_split_and_metadata(self):
        data = {
            "tabId": "cur-convo-ship-2",
            "chatTitle": "Metadata ship",
            "bubbles": [
                {
                    "type": "user",
                    "rawText": (
                        "On feat/parser-metadata in Bosun-PKM-Tools/marlinspike, "
                        "created src/marlinspike/parsers/transcript.py for FreENEXt."
                    ),
                    "timestamp": 1785240000000
                }
            ]
        }
        md = parse_cursor_conversations(data)["cur-convo-ship-2"]
        self.assertIn("repositories_touched: [\"Bosun-PKM-Tools/marlinspike\"]", md)
        self.assertIn("product_names_mentioned: [\"Marlinspike\", \"FreENEXt\"]", md)
        self.assertIn("scripts_or_files_created: [\"src/marlinspike/parsers/transcript.py\"]", md)
        self.assertIn("default_output_path: \"cursor/feat-parser-metadata/cur-convo-ship-2.md\"", md)
        self.assertIn("topic_branch_split: branch", md)
        self.assertIn("split_detected: true", md)

    def test_malformed_top_level_json_raises_clear_value_error(self):
        with pytest.raises(ValueError, match="[Ii]nvalid JSON"):
            parse_cursor_conversations('{"tabs": [truncated')

    def test_one_malformed_tab_does_not_abort_the_batch(self):
        good = {"tabId": "good-convo", "bubbles": [{"type": "user", "rawText": "Hi"}]}
        bad = {"tabId": "bad-convo", "bubbles": 12345}  # not iterable as bubble dicts

        results = parse_cursor_conversations([bad, good])

        self.assertIn("good-convo", results)
        self.assertNotIn("bad-convo", results)

    def test_no_attachment_concept_in_current_cursor_export_schema(self):
        """Cursor's bubble/tab export schema (bubbles: [{type, rawText/text,
        timestamp, model}]) carries no file/attachment reference field --
        confirmed by inspecting parse_single_conversation, which only reads
        rawText/text/content/type/role/timestamp/model per bubble. This is
        documented here as a deliberate 'not applicable' finding, not a
        silently-missed feature: there is nothing to extract yet."""
        tab_with_every_known_bubble_field = {
            "tabId": "cursor-schema-check",
            "bubbles": [{
                "type": "user",
                "rawText": "some text",
                "timestamp": 1785240000000,
                "model": "gpt-test",
            }],
        }
        md = parse_cursor_conversations([tab_with_every_known_bubble_field])["cursor-schema-check"]
        self.assertNotIn("attachment", md.lower())
