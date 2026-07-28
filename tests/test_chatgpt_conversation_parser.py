import unittest
from pathlib import Path
from marlinspike.parsers.chatgpt_conversation import parse_chatgpt_conversations

FIXTURES = Path(__file__).parent / "fixtures"

class TestChatGPTConversationParser(unittest.TestCase):
    def test_parse_minimal_chatgpt_convo(self):
        fixture_path = FIXTURES / "chatgpt_conversation_minimal.json"
        content = fixture_path.read_text(encoding="utf-8")
        results = parse_chatgpt_conversations(content)
        
        self.assertEqual(len(results), 1)
        self.assertIn("chatgpt-convo-0001", results)
        
        md = results["chatgpt-convo-0001"]
        
        # Verify frontmatter
        self.assertIn("source_system: chatgpt", md)
        self.assertIn("conversation_id: chatgpt-convo-0001", md)
        self.assertIn("title: \"ChatGPT Chat\"", md)
        self.assertIn("created_at: 2026-07-28T12:00:00Z", md) # epoch 1785240000.0 is 2026-07-28T12:00:00Z
        self.assertIn("updated_at: 2026-07-28T12:01:00Z", md) # epoch 1785240060.0 is 2026-07-28T12:01:00Z
        
        # Verify body
        self.assertIn("# ChatGPT Chat", md)
        self.assertIn("## User\nHello ChatGPT", md)
        self.assertIn("## Assistant\nHello! How can I assist you?", md)

    def test_missing_optional_fields_graceful(self):
        minimal_data = {
            "id": "gpt-convo-2",
            "mapping": {
                "node-1": {
                    "message": {
                        "author": {"role": "user"},
                        "content": {"parts": ["Only user content"]}
                    }
                }
            }
        }
        
        results = parse_chatgpt_conversations(minimal_data)
        self.assertIn("gpt-convo-2", results)
        md = results["gpt-convo-2"]
        
        self.assertIn("conversation_id: gpt-convo-2", md)
        self.assertNotIn("title:", md)
        self.assertNotIn("created_at:", md)
        
        self.assertIn("# Conversation gpt-convo-2", md)
        self.assertIn("## User\nOnly user content", md)
