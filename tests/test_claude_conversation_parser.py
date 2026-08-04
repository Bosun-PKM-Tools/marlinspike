import unittest
from pathlib import Path
from marlinspike.parsers.claude_conversation import parse_claude_conversations

FIXTURES = Path(__file__).parent / "fixtures"

class TestClaudeConversationParser(unittest.TestCase):
    def test_parse_minimal_nested_convo(self):
        fixture_path = FIXTURES / "claude_conversation_minimal.json"
        content = fixture_path.read_text(encoding="utf-8")
        results = parse_claude_conversations(content)
        
        self.assertEqual(len(results), 1)
        self.assertIn("claude-convo-0001", results)
        
        md = results["claude-convo-0001"]
        
        # Verify frontmatter
        self.assertIn("source_system: claude", md)
        self.assertIn("source_application: Claude", md)
        self.assertIn("conversation_id: claude-convo-0001", md)
        self.assertIn("title: \"Claude Chat\"", md)
        self.assertIn("created_at: 2026-07-28T12:00:00Z", md)
        self.assertIn("updated_at: 2026-07-28T12:01:00Z", md)
        self.assertIn("normalized_role_strategy: preserve-native-role-plus-normalized-user-assistant-v1", md)
        self.assertIn("default_output_path: \"claude/claude-convo-0001.md\"", md)
        self.assertIn("topic_branch_split: none", md)
        self.assertIn("split_detected: false", md)
        self.assertIn("repositories_touched: []", md)
        self.assertIn("scripts_or_files_created: []", md)
        
        # Verify body content
        self.assertIn("# Claude Chat", md)
        self.assertIn("_conversation_start: 2026-07-28T12:00:00Z_", md)
        self.assertIn("_conversation_end: 2026-07-28T12:01:00Z_", md)
        self.assertIn("## human (normalized: User)", md)
        self.assertIn("Hello Claude", md)
        self.assertIn("_timestamp: 2026-07-28T12:00:00Z_", md)
        self.assertIn("## assistant (normalized: Assistant)", md)
        self.assertIn("Hello! How can I help you today?", md)
        self.assertIn("_timestamp: 2026-07-28T12:01:00Z_", md)

    def test_parse_flat_message_list(self):
        flat_data = [
            {
                "conversation_id": "c-convo-1",
                "sender": "human",
                "text": "Hello flat list",
                "created_at": "2026-07-28T10:00:00Z",
                "model": "claude-3-5"
            },
            {
                "conversation_id": "c-convo-1",
                "sender": "assistant",
                "text": "Yes, this is flat message list",
                "created_at": "2026-07-28T10:01:00Z",
                "model": "claude-3-5"
            }
        ]
        
        results = parse_claude_conversations(flat_data)
        self.assertEqual(len(results), 1)
        self.assertIn("c-convo-1", results)
        
        md = results["c-convo-1"]
        self.assertIn("source_system: claude", md)
        self.assertIn("conversation_id: c-convo-1", md)
        self.assertIn("model: \"claude-3-5\"", md)
        self.assertIn("created_at: 2026-07-28T10:00:00Z", md)
        self.assertIn("updated_at: 2026-07-28T10:01:00Z", md)
        
        self.assertIn("## human (normalized: User)\n_timestamp: 2026-07-28T10:00:00Z_\nHello flat list", md)
        self.assertIn("## assistant (normalized: Assistant)\n_timestamp: 2026-07-28T10:01:00Z_\nYes, this is flat message list", md)

    def test_missing_optional_fields_graceful(self):
        minimal = [
            {
                "uuid": "c-convo-2",
                "chat_messages": [
                    {
                        "sender": "human",
                        "text": "Just text"
                    }
                ]
            }
        ]
        
        results = parse_claude_conversations(minimal)
        self.assertIn("c-convo-2", results)
        md = results["c-convo-2"]
        
        self.assertIn("conversation_id: c-convo-2", md)
        self.assertNotIn("title:", md)
        self.assertNotIn("model:", md)
        self.assertNotIn("created_at:", md)
        
        self.assertIn("# Conversation c-convo-2", md)
        self.assertIn("## human (normalized: User)\nJust text", md)

    def test_invalid_input_type_raises_value_error(self):
        with self.assertRaises(ValueError):
            parse_claude_conversations({"not": "a list"})

    def test_malformed_top_level_json_raises_clear_value_error(self):
        with self.assertRaisesRegex(ValueError, "[Ii]nvalid JSON"):
            parse_claude_conversations('[{"uuid": "truncated')

    def test_one_malformed_conversation_does_not_abort_the_batch(self):
        good = {
            "uuid": "good-convo",
            "chat_messages": [{"role": "user", "content": "Hello"}],
        }
        bad = {
            "uuid": "bad-convo",
            # a non-dict message entry crashes msg.get(...) inside parse_single_conversation
            "chat_messages": ["not a message object"],
        }

        results = parse_claude_conversations([bad, good])

        self.assertIn("good-convo", results)
        self.assertNotIn("bad-convo", results)

    def test_stable_sorting_with_mixed_or_missing_timestamps(self):
        # Create records where some timestamps are missing
        records = [
            {"conversation_id": "conv-4", "role": "user", "content": "First message (no ts)"},
            {"conversation_id": "conv-4", "role": "assistant", "content": "Second message (with ts)", "timestamp": "2026-07-28T12:00:00Z"},
            {"conversation_id": "conv-4", "role": "user", "content": "Third message (no ts)"}
        ]
        
        # Stably sorts: messages with no timestamp are treated as datetime.min, keeping original order.
        res = parse_claude_conversations(records)
        md = res["conv-4"]

        # First message (no ts) should appear first, then Third message (no ts), then Second message (with ts)
        first_idx = md.index("First message")
        third_idx = md.index("Third message")
        second_idx = md.index("Second message")

        self.assertTrue(first_idx < third_idx < second_idx)

    def test_metadata_detection_and_branch_split_when_detectable(self):
        records = [
            {
                "conversation_id": "conv-ship-1",
                "sender": "human",
                "text": (
                    "Working in Bosun-PKM-Tools/marlinspike on feat/transcript-hardening. "
                    "Created src/marlinspike/parsers/new_parser.py for FreENEXt."
                ),
                "created_at": "2026-07-28T09:00:00Z",
            }
        ]

        md = parse_claude_conversations(records)["conv-ship-1"]
        self.assertIn("repositories_touched: [\"Bosun-PKM-Tools/marlinspike\"]", md)
        self.assertIn("product_names_mentioned: [\"Marlinspike\", \"FreENEXt\"]", md)
        self.assertIn("scripts_or_files_created: [\"src/marlinspike/parsers/new_parser.py\"]", md)
        self.assertIn("default_output_path: \"claude/feat-transcript-hardening/conv-ship-1.md\"", md)
        self.assertIn("topic_branch_split: branch", md)
        self.assertIn("split_detected: true", md)
