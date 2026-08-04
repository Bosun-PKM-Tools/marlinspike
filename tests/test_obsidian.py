import unittest
import tempfile
from pathlib import Path

from marlinspike.importers.obsidian import parse_obsidian_vault
from marlinspike.canonical.models import CanonicalNote

PROSE_NOTE = """---
title: Project Roadmap
tags: [planning, marlinspike]
created: 2023-05-07T12:00:00Z
---

# Project Roadmap

This is a normal prose paragraph, not a bulleted outline.

It has a second paragraph that should survive untouched, including
  indentation that would be mangled by Logseq's outliner-unbullet logic.
"""

NO_FRONTMATTER_NOTE = """# Plain Note

Just a plain markdown file with no YAML frontmatter at all.
"""


class TestObsidianVaultParser(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_frontmatter_fields_extracted(self):
        (self.temp_path / "roadmap.md").write_text(PROSE_NOTE, encoding="utf-8")

        notes, warnings = parse_obsidian_vault(self.temp_path)

        self.assertEqual(len(notes), 1)
        note = notes[0]
        self.assertEqual(note.title, "Project Roadmap")
        self.assertIn("planning", note.tags)
        self.assertIn("marlinspike", note.tags)
        self.assertTrue(note.created_at.startswith("2023-05-07"))
        self.assertEqual(note.source_system, "obsidian")

    def test_prose_body_not_mangled_by_outliner_logic(self):
        """The key regression this importer exists to prevent: Obsidian
        prose paragraphs must NOT be run through Logseq's bullet/indent
        stripping, which assumes an outliner document structure."""
        (self.temp_path / "roadmap.md").write_text(PROSE_NOTE, encoding="utf-8")

        notes, _ = parse_obsidian_vault(self.temp_path)
        body = notes[0].body

        self.assertIn("This is a normal prose paragraph, not a bulleted outline.", body)
        self.assertIn("indentation that would be mangled", body)

    def test_note_without_frontmatter_falls_back_to_heading_and_filename(self):
        (self.temp_path / "plain-note.md").write_text(NO_FRONTMATTER_NOTE, encoding="utf-8")

        notes, warnings = parse_obsidian_vault(self.temp_path)

        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].title, "Plain Note")

    def test_missing_vault_directory_returns_error_not_crash(self):
        notes, warnings = parse_obsidian_vault(self.temp_path / "does-not-exist")
        self.assertEqual(notes, [])
        self.assertEqual(len(warnings), 1)

    def test_multiple_notes_in_vault(self):
        (self.temp_path / "a.md").write_text("---\ntitle: A\n---\n\nBody A", encoding="utf-8")
        (self.temp_path / "sub").mkdir()
        (self.temp_path / "sub" / "b.md").write_text("---\ntitle: B\n---\n\nBody B", encoding="utf-8")

        notes, _ = parse_obsidian_vault(self.temp_path)

        titles = {n.title for n in notes}
        self.assertEqual(titles, {"A", "B"})


if __name__ == "__main__":
    unittest.main()
