import unittest
import tempfile
import zipfile
from pathlib import Path

from marlinspike.importers.logseq import parse_logseq_vault
from marlinspike.canonical.models import CanonicalNote

MOCK_JOURNAL_CONTENT = """title:: July 7th, 2026
tags:: journal, [[ap]], logic
author:: Senior Developer

- Worked on Logseq vault parser.
  id:: block-101
  collapsed:: true
  - # Heading 1
    - Deep bullet 1
      id:: block-202
      custom_prop:: val
"""

MOCK_PAGE_CONTENT = """- title:: Logseq Vault Parser
  tags:: dev, [Marlinspike] test

- Introduction
  - This note outlines the Logseq vault parser design.
"""

class TestLogseqVaultParser(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.temp_path = Path(self.temp_dir.name)
        
    def tearDown(self):
        self.temp_dir.cleanup()
        
    def test_logseq_single_file(self):
        file_path = self.temp_path / "Logseq Vault Parser.md"
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(MOCK_PAGE_CONTENT)
            
        notes, warnings = parse_logseq_vault(file_path)
        
        self.assertEqual(len(notes), 1)
        note = notes[0]
        
        self.assertEqual(note.title, "Logseq Vault Parser")
        self.assertEqual(note.source_system, "logseq")
        self.assertIn("dev", note.tags)
        self.assertIn("[Marlinspike] test", note.tags)
        self.assertEqual(note.lane, "marlinspike")
        
        # Verify body formatting (unbulleted top-level, shifted-left nested)
        body_lines = note.body.splitlines()
        self.assertEqual(body_lines[0], "Introduction")
        self.assertEqual(body_lines[1], "- This note outlines the Logseq vault parser design.")
        
    def test_logseq_vault_directory(self):
        # Create Logseq vault folder structure
        journals_dir = self.temp_path / "journals"
        journals_dir.mkdir(parents=True)
        pages_dir = self.temp_path / "pages"
        pages_dir.mkdir(parents=True)
        
        journal_file = journals_dir / "2026_07_07.md"
        with open(journal_file, "w", encoding="utf-8") as f:
            f.write(MOCK_JOURNAL_CONTENT)
            
        page_file = pages_dir / "Logseq Vault Parser.md"
        with open(page_file, "w", encoding="utf-8") as f:
            f.write(MOCK_PAGE_CONTENT)
            
        notes, warnings = parse_logseq_vault(self.temp_path)
        self.assertEqual(len(notes), 2)
        
        notes_dict = {n.title: n for n in notes}
        self.assertIn("July 7th, 2026", notes_dict)
        self.assertIn("Logseq Vault Parser", notes_dict)
        
        # Verify journal note
        j_note = notes_dict["July 7th, 2026"]
        self.assertEqual(j_note.properties["author"].value, "Senior Developer")
        self.assertEqual(j_note.lane, "access-paralegal")
        
        # Verify block properties removal and outline conversion
        body_lines = j_note.body.splitlines()
        # "Worked on Logseq vault parser." is unbulleted top-level
        self.assertEqual(body_lines[0], "Worked on Logseq vault parser.")
        # Heading 1 bullet point is converted to standard heading
        self.assertEqual(body_lines[1], "# Heading 1")
        # Deep bullet 1 is indented by - (2 spaces instead of 4)
        self.assertEqual(body_lines[2], "  - Deep bullet 1")
        # Internal block properties (id, collapsed, custom_prop) should be removed
        for line in body_lines:
            self.assertNotIn("id::", line)
            self.assertNotIn("collapsed::", line)
            self.assertNotIn("custom_prop::", line)
            
    def test_logseq_vault_zip(self):
        zip_path = self.temp_path / "vault.zip"
        with zipfile.ZipFile(zip_path, "w") as z:
            z.writestr("journals/2026_07_07.md", MOCK_JOURNAL_CONTENT)
            z.writestr("pages/Logseq Vault Parser.md", MOCK_PAGE_CONTENT)
            
        notes, warnings = parse_logseq_vault(zip_path)
        self.assertEqual(len(notes), 2)
        notes_dict = {n.title: n for n in notes}
        self.assertIn("July 7th, 2026", notes_dict)
        self.assertIn("Logseq Vault Parser", notes_dict)

    def test_empty_zip_member_does_not_abort_the_batch(self):
        """Regression: an empty .md member parses without crashing and
        doesn't take down the rest of the vault import."""
        zip_path = self.temp_path / "vault_with_empty.zip"
        with zipfile.ZipFile(zip_path, "w") as z:
            z.writestr("pages/Empty Page.md", "")
            z.writestr("pages/Logseq Vault Parser.md", MOCK_PAGE_CONTENT)

        notes, warnings = parse_logseq_vault(zip_path)

        titles = {n.title for n in notes}
        self.assertIn("Logseq Vault Parser", titles)
        self.assertIn("Empty Page", titles)


if __name__ == "__main__":
    unittest.main()
