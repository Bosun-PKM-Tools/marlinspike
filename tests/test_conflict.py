import unittest
import os
import tempfile
import shutil
from marlinspike.canonical.models import CanonicalNote, CanonicalProperty
from marlinspike.triage import resolve_note_conflict

class TestConflictResolution(unittest.TestCase):
    def setUp(self):
        self.archive_dir = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.archive_dir)

    def test_lww_incoming_wins(self):
        note_existing = CanonicalNote(
            id="N_CONFLICT",
            title="Old Title",
            body="Old Body",
            created_at="2026-07-08T12:00:00Z",
            updated_at="2026-07-08T12:00:00Z",
            source_system="evernote",
            tags=["tag1"],
            properties={"p1": CanonicalProperty("p1", "v1", "text")}
        )
        
        note_incoming = CanonicalNote(
            id="N_CONFLICT",
            title="New Title",
            body="New Body",
            created_at="2026-07-08T12:00:00Z",
            updated_at="2026-07-08T13:00:00Z", # Newer
            source_system="evernote",
            tags=["tag2"],
            properties={"p2": CanonicalProperty("p2", "v2", "text")}
        )

        resolved = resolve_note_conflict(note_existing, note_incoming, archive_dir=self.archive_dir)
        
        # Newer note wins
        self.assertEqual(resolved.title, "New Title")
        self.assertEqual(resolved.body, "New Body")
        
        # Tags are merged
        self.assertIn("tag1", resolved.tags)
        self.assertIn("tag2", resolved.tags)
        
        # Properties are merged
        self.assertEqual(resolved.properties.get("p1").value, "v1")
        self.assertEqual(resolved.properties.get("p2").value, "v2")
        
        # Verify old body was archived to prevent data loss
        archived_files = os.listdir(self.archive_dir)
        self.assertEqual(len(archived_files), 1)
        self.assertTrue(archived_files[0].startswith("N_CONFLICT_conflict_"))

    def test_lww_existing_wins(self):
        note_existing = CanonicalNote(
            id="N_CONFLICT",
            title="Existing Title",
            body="Existing Body",
            created_at="2026-07-08T12:00:00Z",
            updated_at="2026-07-08T14:00:00Z", # Newer
            source_system="evernote",
            tags=["tag1"],
            properties={"p1": CanonicalProperty("p1", "v1", "text")}
        )
        
        note_incoming = CanonicalNote(
            id="N_CONFLICT",
            title="Incoming Title",
            body="Incoming Body",
            created_at="2026-07-08T12:00:00Z",
            updated_at="2026-07-08T13:00:00Z",
            source_system="evernote",
            tags=["tag2"],
            properties={"p2": CanonicalProperty("p2", "v2", "text")}
        )

        resolved = resolve_note_conflict(note_existing, note_incoming, archive_dir=self.archive_dir)
        
        # Existing wins
        self.assertEqual(resolved.title, "Existing Title")
        self.assertEqual(resolved.body, "Existing Body")
        self.assertIn("tag1", resolved.tags)
        self.assertIn("tag2", resolved.tags)
