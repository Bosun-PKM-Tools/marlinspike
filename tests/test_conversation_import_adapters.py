"""Tests for the CanonicalNote-producing wrapper adapters in
marlinspike.adapters.__init__ -- specifically artifact/attachment
resolution for ChatGPT and Claude exports, which the pure markdown
parsers in marlinspike.parsers.* have no channel for.
"""
import json
import zipfile
import tempfile
import unittest
from pathlib import Path

from marlinspike.adapters import chatgpt_import_adapter, claude_import_adapter


class TestChatGPTImportAdapterArtifacts(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def _make_export_zip(self, conversations, files=None):
        zip_path = self.dir_path / "chatgpt_export.zip"
        with zipfile.ZipFile(zip_path, "w") as z:
            z.writestr("conversations.json", json.dumps(conversations))
            for name, data in (files or {}).items():
                z.writestr(name, data)
        return zip_path

    def test_image_artifact_resolved_from_bundle(self):
        conversations = [{
            "id": "convo-img-1",
            "mapping": {
                "n1": {
                    "message": {
                        "author": {"role": "user"},
                        "content": {
                            "content_type": "image_asset_pointer",
                            "asset_pointer": "file-service://file-IMG001",
                        },
                    }
                }
            },
        }]
        zip_path = self._make_export_zip(
            conversations, files={"file-IMG001-photo.png": b"fake_png_bytes"}
        )

        notes = chatgpt_import_adapter({"path": str(zip_path)})

        self.assertEqual(len(notes), 1)
        note = notes[0]
        self.assertEqual(len(note.attachments), 1)
        att = note.attachments[0]
        self.assertEqual(att.data, b"fake_png_bytes")
        self.assertIn("file-IMG001", att.filename)

    def test_metadata_attachment_resolved_with_given_name(self):
        conversations = [{
            "id": "convo-doc-1",
            "mapping": {
                "n1": {
                    "message": {
                        "author": {"role": "user"},
                        "content": {"parts": ["see attached"]},
                        "metadata": {
                            "attachments": [
                                {"id": "file-DOC001", "name": "report.pdf", "mime_type": "application/pdf"}
                            ]
                        },
                    }
                }
            },
        }]
        zip_path = self._make_export_zip(
            conversations, files={"file-DOC001-report.pdf": b"%PDF-fake"}
        )

        notes = chatgpt_import_adapter({"path": str(zip_path)})

        self.assertEqual(len(notes), 1)
        att = notes[0].attachments[0]
        self.assertEqual(att.filename, "report.pdf")
        self.assertEqual(att.mime_type, "application/pdf")
        self.assertEqual(att.data, b"%PDF-fake")

    def test_referenced_artifact_missing_from_bundle_does_not_crash(self):
        conversations = [{
            "id": "convo-missing-1",
            "mapping": {
                "n1": {
                    "message": {
                        "author": {"role": "user"},
                        "content": {
                            "content_type": "image_asset_pointer",
                            "asset_pointer": "file-service://file-GHOST",
                        },
                    }
                }
            },
        }]
        zip_path = self._make_export_zip(conversations)  # no matching file bundled

        notes = chatgpt_import_adapter({"path": str(zip_path)})

        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].attachments, [])

    def test_plain_json_import_without_zip_has_no_attachments(self):
        json_path = self.dir_path / "conversations.json"
        json_path.write_text(json.dumps([{
            "id": "convo-plain-1",
            "mapping": {
                "n1": {"message": {"author": {"role": "user"}, "content": {"parts": ["hi"]}}}
            },
        }]), encoding="utf-8")

        notes = chatgpt_import_adapter({"path": str(json_path)})

        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].attachments, [])


class TestClaudeImportAdapterArtifacts(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_extracted_content_attachment_resolved(self):
        data = [{
            "uuid": "claude-convo-1",
            "chat_messages": [
                {
                    "role": "user",
                    "content": "Here's my doc",
                    "attachments": [
                        {"file_name": "notes.txt", "extracted_content": "line one\nline two"}
                    ],
                }
            ],
        }]
        json_path = self.dir_path / "conversations.json"
        json_path.write_text(json.dumps(data), encoding="utf-8")

        notes = claude_import_adapter({"path": str(json_path)})

        self.assertEqual(len(notes), 1)
        att = notes[0].attachments[0]
        self.assertEqual(att.filename, "notes.txt")
        self.assertEqual(att.data, b"line one\nline two")
        self.assertEqual(att.mime_type, "text/plain")

    def test_no_attachments_key_yields_empty_list(self):
        data = [{"uuid": "claude-convo-2", "chat_messages": [{"role": "user", "content": "hi"}]}]
        json_path = self.dir_path / "conversations.json"
        json_path.write_text(json.dumps(data), encoding="utf-8")

        notes = claude_import_adapter({"path": str(json_path)})

        self.assertEqual(notes[0].attachments, [])


if __name__ == "__main__":
    unittest.main()
