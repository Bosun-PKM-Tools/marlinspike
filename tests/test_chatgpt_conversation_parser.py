import unittest
from pathlib import Path

import pytest

from marlinspike.parsers.chatgpt_conversation import (
    parse_chatgpt_conversations,
    extract_chatgpt_artifact_refs,
)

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
        self.assertIn("source_application: ChatGPT", md)
        self.assertIn("conversation_id: chatgpt-convo-0001", md)
        self.assertIn("title: \"ChatGPT Chat\"", md)
        self.assertIn("created_at: 2026-07-28T12:00:00Z", md) # epoch 1785240000.0 is 2026-07-28T12:00:00Z
        self.assertIn("updated_at: 2026-07-28T12:01:00Z", md) # epoch 1785240060.0 is 2026-07-28T12:01:00Z
        self.assertIn("normalized_role_strategy: preserve-native-role-plus-normalized-user-assistant-v1", md)
        self.assertIn("default_output_path: \"chatgpt/chatgpt-convo-0001.md\"", md)
        self.assertIn("topic_branch_split: none", md)
        self.assertIn("split_detected: false", md)
        
        # Verify body
        self.assertIn("# ChatGPT Chat", md)
        self.assertIn("_conversation_start: 2026-07-28T12:00:00Z_", md)
        self.assertIn("_conversation_end: 2026-07-28T12:01:00Z_", md)
        self.assertIn("## user (normalized: User)\n_timestamp: 2026-07-28T12:00:00Z_\nHello ChatGPT", md)
        self.assertIn("## assistant (normalized: Assistant)\n_timestamp: 2026-07-28T12:01:00Z_\nHello! How can I assist you?", md)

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
        self.assertIn("## user (normalized: User)\nOnly user content", md)

    def test_branch_split_and_detected_metadata(self):
        data = {
            "id": "chatgpt-convo-ship-1",
            "title": "Ship lane",
            "mapping": {
                "a": {
                    "message": {
                        "author": {"role": "user"},
                        "content": {"parts": [
                            "I updated feat/metadata-hardening in Bosun-PKM-Tools/marlinspike "
                            "and created docs/release-note.md for FreENEXt."
                        ]},
                        "create_time": 1785240000.0
                    }
                }
            }
        }
        md = parse_chatgpt_conversations([data])["chatgpt-convo-ship-1"]
        self.assertIn("repositories_touched: [\"Bosun-PKM-Tools/marlinspike\"]", md)
        self.assertIn("product_names_mentioned: [\"Marlinspike\", \"FreENEXt\"]", md)
        self.assertIn("scripts_or_files_created: [\"docs/release-note.md\"]", md)
        self.assertIn("default_output_path: \"chatgpt/feat-metadata-hardening/chatgpt-convo-ship-1.md\"", md)
        self.assertIn("topic_branch_split: branch", md)
        self.assertIn("split_detected: true", md)

    def test_malformed_top_level_json_raises_clear_value_error(self):
        with pytest.raises(ValueError, match="[Ii]nvalid JSON"):
            parse_chatgpt_conversations('{"conversations": [truncated')

    def test_one_malformed_conversation_does_not_abort_the_batch(self):
        good = {
            "id": "good-convo",
            "mapping": {
                "node-1": {
                    "message": {
                        "author": {"role": "user"},
                        "content": {"parts": ["Hello"]},
                    }
                }
            },
        }
        bad = {
            "id": "bad-convo",
            "mapping": {
                "node-1": {
                    "message": {
                        "author": {"role": "user"},
                        "content": {"parts": ["Hi"]},
                        # metadata is a string instead of a dict -- .get("model_slug") crashes
                        "metadata": "not-a-dict",
                    }
                }
            },
        }

        results = parse_chatgpt_conversations([bad, good])

        self.assertIn("good-convo", results)
        self.assertNotIn("bad-convo", results)


class TestChatGPTArtifactRefs(unittest.TestCase):
    def test_image_asset_pointer_extracted(self):
        convo = {
            "id": "convo-with-image",
            "mapping": {
                "n1": {
                    "message": {
                        "author": {"role": "user"},
                        "content": {
                            "content_type": "image_asset_pointer",
                            "asset_pointer": "file-service://file-ABC123",
                        },
                    }
                }
            },
        }
        refs = extract_chatgpt_artifact_refs(convo)
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0]["id"], "file-ABC123")
        self.assertEqual(refs[0]["kind"], "image")

    def test_metadata_attachments_extracted(self):
        convo = {
            "id": "convo-with-attachment",
            "mapping": {
                "n1": {
                    "message": {
                        "author": {"role": "user"},
                        "content": {"parts": ["see attached"]},
                        "metadata": {
                            "attachments": [
                                {"id": "file-XYZ789", "name": "notes.pdf", "mime_type": "application/pdf"}
                            ]
                        },
                    }
                }
            },
        }
        refs = extract_chatgpt_artifact_refs(convo)
        self.assertEqual(len(refs), 1)
        self.assertEqual(refs[0]["id"], "file-XYZ789")
        self.assertEqual(refs[0]["name"], "notes.pdf")
        self.assertEqual(refs[0]["mime_type"], "application/pdf")

    def test_no_artifacts_returns_empty_list(self):
        convo = {
            "id": "plain-convo",
            "mapping": {
                "n1": {"message": {"author": {"role": "user"}, "content": {"parts": ["hi"]}}}
            },
        }
        self.assertEqual(extract_chatgpt_artifact_refs(convo), [])

    def test_malformed_mapping_does_not_crash(self):
        self.assertEqual(extract_chatgpt_artifact_refs({"mapping": "not-a-dict"}), [])
        self.assertEqual(extract_chatgpt_artifact_refs({}), [])

    def test_duplicate_refs_deduplicated(self):
        convo = {
            "mapping": {
                "n1": {
                    "message": {
                        "content": {
                            "content_type": "image_asset_pointer",
                            "asset_pointer": "file-service://file-DUP",
                        }
                    }
                },
                "n2": {
                    "message": {
                        "content": {
                            "content_type": "image_asset_pointer",
                            "asset_pointer": "file-service://file-DUP",
                        }
                    }
                },
            }
        }
        refs = extract_chatgpt_artifact_refs(convo)
        self.assertEqual(len(refs), 1)
