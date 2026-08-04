import json
import sqlite3
import unittest
import tempfile
import zipfile
from pathlib import Path

from marlinspike.detect import detect_source


class TestDetectSource(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_missing_path(self):
        result = detect_source(self.dir_path / "does_not_exist.enex")
        self.assertEqual(result.kind, "missing")
        self.assertIsNone(result.registry_key)

    def test_enex_extension(self):
        p = self.dir_path / "backup.enex"
        p.write_text("<en-export></en-export>", encoding="utf-8")
        result = detect_source(p)
        self.assertEqual(result.kind, "evernote")
        self.assertEqual(result.confidence, "high")
        self.assertEqual(result.registry_key, "evernote")
        self.assertIn("evernote", result.parser_path)

    def test_jex_extension(self):
        p = self.dir_path / "notes.jex"
        p.write_bytes(b"PK\x03\x04fake-jex-zip-bytes")
        result = detect_source(p)
        self.assertEqual(result.kind, "joplin")
        self.assertEqual(result.confidence, "high")
        self.assertEqual(result.registry_key, "joplin")

    def test_apple_notes_sqlite(self):
        p = self.dir_path / "NoteStore.sqlite"
        conn = sqlite3.connect(p)
        conn.execute("CREATE TABLE ZICCLOUDSYNCINGOBJECT (Z_PK INTEGER)")
        conn.execute("CREATE TABLE ZICNOTEBODY (Z_PK INTEGER)")
        conn.commit()
        conn.close()
        result = detect_source(p)
        self.assertEqual(result.kind, "apple_notes")
        self.assertEqual(result.confidence, "high")
        self.assertEqual(result.registry_key, "apple_notes")

    def test_generic_sqlite_without_apple_schema(self):
        p = self.dir_path / "generic.db"
        conn = sqlite3.connect(p)
        conn.execute("CREATE TABLE widgets (id INTEGER)")
        conn.commit()
        conn.close()
        result = detect_source(p)
        self.assertEqual(result.kind, "sqlite")
        self.assertEqual(result.confidence, "low")
        self.assertIsNone(result.registry_key)

    def test_dayone_zip(self):
        p = self.dir_path / "export.zip"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("Journal.json", json.dumps({"entries": []}))
        result = detect_source(p)
        self.assertEqual(result.kind, "dayone")
        self.assertEqual(result.confidence, "high")
        self.assertEqual(result.registry_key, "dayone")

    def test_simplenote_zip_with_manifest(self):
        p = self.dir_path / "export.zip"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("notes.json", json.dumps([]))
        result = detect_source(p)
        self.assertEqual(result.kind, "simplenote")
        self.assertEqual(result.confidence, "high")
        self.assertEqual(result.registry_key, "simplenote")

    def test_logseq_zip(self):
        p = self.dir_path / "vault.zip"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("pages/foo.md", "# Foo")
            z.writestr("journals/2026_01_01.md", "content")
        result = detect_source(p)
        self.assertEqual(result.kind, "logseq")
        self.assertEqual(result.registry_key, "logseq")

    def test_dayone_json(self):
        p = self.dir_path / "journal.json"
        p.write_text(json.dumps({"entries": []}), encoding="utf-8")
        result = detect_source(p)
        self.assertEqual(result.kind, "dayone")
        self.assertEqual(result.confidence, "high")
        self.assertEqual(result.registry_key, "dayone")

    def test_airtable_json(self):
        p = self.dir_path / "rows.json"
        p.write_text(json.dumps([{"Design ID": "x", "Title": "t", "Concept": "c"}]), encoding="utf-8")
        result = detect_source(p)
        self.assertEqual(result.kind, "airtable_poc")
        self.assertEqual(result.registry_key, "airtable_poc")

    def test_canonical_json(self):
        p = self.dir_path / "db.json"
        p.write_text(json.dumps([{
            "id": "ID0000001", "title": "T", "body": "B",
            "created_at": "2026-01-01T00:00:00Z", "source_system": "evernote"
        }]), encoding="utf-8")
        result = detect_source(p)
        self.assertEqual(result.kind, "canonical")
        self.assertEqual(result.confidence, "high")
        self.assertIsNone(result.registry_key)
        self.assertIn("load_notes_from_json", result.parser_path)

    def test_roam_json(self):
        p = self.dir_path / "roam.json"
        p.write_text(json.dumps([{"title": "Page One", "children": []}]), encoding="utf-8")
        result = detect_source(p)
        self.assertEqual(result.kind, "roam")
        self.assertEqual(result.registry_key, "roam")

    def test_unknown_json(self):
        p = self.dir_path / "misc.json"
        p.write_text(json.dumps({"foo": "bar"}), encoding="utf-8")
        result = detect_source(p)
        self.assertEqual(result.kind, "json")
        self.assertEqual(result.confidence, "low")
        self.assertIsNone(result.registry_key)

    def test_logseq_directory(self):
        pages = self.dir_path / "pages"
        pages.mkdir()
        (pages / "note.md").write_text("# Note", encoding="utf-8")
        result = detect_source(self.dir_path)
        self.assertEqual(result.kind, "logseq")
        self.assertEqual(result.registry_key, "logseq")

    def test_claude_json(self):
        p = self.dir_path / "claude.json"
        p.write_text(json.dumps({
            "conversations": [
                {
                    "uuid": "uuid-1",
                    "chat_messages": [{"sender": "human", "text": "hello"}]
                }
            ]
        }), encoding="utf-8")
        result = detect_source(p)
        self.assertEqual(result.kind, "claude")
        self.assertEqual(result.registry_key, "claude")
        self.assertEqual(result.confidence, "high")

    def test_chatgpt_json(self):
        p = self.dir_path / "chatgpt.json"
        p.write_text(json.dumps([
            {
                "id": "convo-1",
                "mapping": {
                    "node-1": {
                        "message": {"author": {"role": "user"}, "content": {"parts": ["hello"]}}
                    }
                }
            }
        ]), encoding="utf-8")
        result = detect_source(p)
        self.assertEqual(result.kind, "chatgpt")
        self.assertEqual(result.registry_key, "chatgpt")
        self.assertEqual(result.confidence, "high")

    def test_cursor_json(self):
        p = self.dir_path / "cursor.json"
        p.write_text(json.dumps({
            "tabs": [
                {
                    "tabId": "tab-1",
                    "bubbles": [{"type": "user", "rawText": "hello"}]
                }
            ]
        }), encoding="utf-8")
        result = detect_source(p)
        self.assertEqual(result.kind, "cursor")
        self.assertEqual(result.registry_key, "cursor")
        self.assertEqual(result.confidence, "high")

    def test_chatgpt_zip(self):
        p = self.dir_path / "chatgpt_export.zip"
        with zipfile.ZipFile(p, "w") as z:
            z.writestr("conversations.json", json.dumps([
                {
                    "id": "convo-1",
                    "mapping": {"n": {"message": {"author": {"role": "user"}, "content": {"parts": ["x"]}}}}
                }
            ]))
        result = detect_source(p)
        self.assertEqual(result.kind, "chatgpt")
        self.assertEqual(result.registry_key, "chatgpt")

    def test_empty_directory(self):
        empty = self.dir_path / "empty"
        empty.mkdir()
        result = detect_source(empty)
        self.assertEqual(result.kind, "unknown-directory")
        self.assertEqual(result.confidence, "low")
        self.assertIsNone(result.registry_key)

    def test_fallback_binary_sniff(self):
        p = self.dir_path / "scanned.dat"
        p.write_bytes(b"%PDF-1.4\n%mock pdf bytes")
        result = detect_source(p)
        self.assertEqual(result.kind, "pdf")
        self.assertEqual(result.confidence, "medium")
        self.assertIsNone(result.registry_key)

    def test_truly_unknown_file(self):
        p = self.dir_path / "mystery.xyz"
        p.write_bytes(b"\x01\x02\x03\x04not a known format at all")
        result = detect_source(p)
        self.assertEqual(result.kind, "unknown")
        self.assertEqual(result.confidence, "low")

    def test_bear_single_note_json(self):
        p = self.dir_path / "note.json"
        p.write_text(json.dumps({
            "title": "My Note", "text": "# My Note\n\nbody", "creationDate": "2023-05-07T12:00:00Z",
        }), encoding="utf-8")
        result = detect_source(p)
        self.assertEqual(result.kind, "bear")
        self.assertEqual(result.registry_key, "bear")

    def test_bear_note_array_json(self):
        p = self.dir_path / "bear_export.json"
        p.write_text(json.dumps([
            {"title": "A", "text": "# A\n\nbody", "creationDate": "2023-05-07T12:00:00Z"},
        ]), encoding="utf-8")
        result = detect_source(p)
        self.assertEqual(result.kind, "bear")
        self.assertEqual(result.registry_key, "bear")

    def test_bear_directory_of_note_files(self):
        (self.dir_path / "note1.json").write_text(json.dumps({
            "title": "A", "text": "# A\n\nbody", "creationDate": "2023-05-07T12:00:00Z",
        }), encoding="utf-8")
        result = detect_source(self.dir_path)
        self.assertEqual(result.kind, "bear")
        self.assertEqual(result.registry_key, "bear")

    def test_keep_single_note_json(self):
        p = self.dir_path / "note.json"
        p.write_text(json.dumps({
            "title": "Groceries", "textContent": "milk, eggs", "createdTimestampUsec": 1683460800000000,
        }), encoding="utf-8")
        result = detect_source(p)
        self.assertEqual(result.kind, "keep")
        self.assertEqual(result.registry_key, "keep")

    def test_keep_directory_of_note_files(self):
        (self.dir_path / "note1.json").write_text(json.dumps({
            "title": "Groceries", "listContent": [{"text": "milk"}], "createdTimestampUsec": 1683460800000000,
        }), encoding="utf-8")
        result = detect_source(self.dir_path)
        self.assertEqual(result.kind, "keep")
        self.assertEqual(result.registry_key, "keep")

    def test_docx_extension_recognized_as_attachment_format(self):
        p = self.dir_path / "doc.docx"
        p.write_bytes(b"PK\x03\x04fake docx bytes, not a real zip")
        result = detect_source(p)
        self.assertEqual(result.kind, "docx")
        self.assertIsNone(result.registry_key)
        self.assertIn("office_psd", result.parser_path)

    def test_xlsx_extension_recognized_as_attachment_format(self):
        p = self.dir_path / "sheet.xlsx"
        p.write_bytes(b"PK\x03\x04fake xlsx bytes, not a real zip")
        result = detect_source(p)
        self.assertEqual(result.kind, "xlsx")
        self.assertIsNone(result.registry_key)

    def test_psd_extension_recognized_as_attachment_format(self):
        p = self.dir_path / "art.psd"
        p.write_bytes(b"8BPSfakepsdbytes")
        result = detect_source(p)
        self.assertEqual(result.kind, "psd")
        self.assertIsNone(result.registry_key)

    def test_tiff_extension_recognized_as_attachment_format(self):
        p = self.dir_path / "scan.tiff"
        p.write_bytes(b"II*\x00faketiffbytes")
        result = detect_source(p)
        self.assertEqual(result.kind, "tiff")
        self.assertIsNone(result.registry_key)

    def test_heic_extension_recognized_as_attachment_format(self):
        p = self.dir_path / "photo.heic"
        p.write_bytes(b"faketheicbytes")
        result = detect_source(p)
        self.assertEqual(result.kind, "heic")
        self.assertIsNone(result.registry_key)
        self.assertIn("heic", result.parser_path)

    def test_standard_notes_json(self):
        p = self.dir_path / "backup.json"
        p.write_text(json.dumps({
            "items": [
                {"uuid": "n1", "content_type": "Note", "content": {"title": "A", "text": "b"}},
            ]
        }), encoding="utf-8")
        result = detect_source(p)
        self.assertEqual(result.kind, "standard_notes")
        self.assertEqual(result.registry_key, "standard_notes")

    def test_obsidian_vault_directory_detected_separately_from_logseq(self):
        (self.dir_path / ".obsidian").mkdir()
        (self.dir_path / "note.md").write_text("---\ntitle: A\n---\n\nProse body.", encoding="utf-8")
        result = detect_source(self.dir_path)
        self.assertEqual(result.kind, "obsidian")
        self.assertEqual(result.registry_key, "obsidian")

    def test_plain_markdown_directory_without_obsidian_folder_still_logseq(self):
        (self.dir_path / "note.md").write_text("- bullet content", encoding="utf-8")
        result = detect_source(self.dir_path)
        self.assertEqual(result.kind, "logseq")

    def test_standard_notes_zip(self):
        zip_path = self.dir_path / "Standard Notes Backup.zip"
        with zipfile.ZipFile(zip_path, "w") as z:
            z.writestr("Standard Notes Backup and Import File.txt", json.dumps({
                "items": [
                    {"uuid": "n1", "content_type": "Note", "content": {"title": "A", "text": "b"}},
                ]
            }))
        result = detect_source(zip_path)
        self.assertEqual(result.kind, "standard_notes")
        self.assertEqual(result.registry_key, "standard_notes")


if __name__ == "__main__":
    unittest.main()
