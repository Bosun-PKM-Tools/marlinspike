import unittest
import tempfile
import sqlite3
import shutil
from pathlib import Path
from marlinspike.canonical.sync_state import SyncRegistry

# We will also mock or test command line executions of enex2obsidian
import subprocess

class TestSyncState(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)
        self.db_path = self.dir_path / "ideas.db"

        # Initialize registry
        self.registry = SyncRegistry(str(self.db_path))

    def tearDown(self):
        try:
            self.temp_dir.cleanup()
        except PermissionError:
            pass

    def test_registry_lifecycle(self):
        file_path = self.dir_path / "test.enex"
        file_sha = "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"

        # Verify not processed initially
        self.assertFalse(self.registry.is_processed(file_path, file_sha))
        self.assertIsNone(self.registry.get_last_processed(file_path))

        # Update to pending
        self.registry.update_state(file_path, file_sha, "guid-123", "pending")
        self.assertFalse(self.registry.is_processed(file_path, file_sha))
        self.assertEqual(self.registry.get_last_processed(file_path), "guid-123")

        # Update to completed
        self.registry.update_state(file_path, file_sha, "guid-456", "completed")
        self.assertTrue(self.registry.is_processed(file_path, file_sha))
        self.assertEqual(self.registry.get_last_processed(file_path), "guid-456")

        # Clear state
        self.registry.clear_state(file_path)
        self.assertFalse(self.registry.is_processed(file_path, file_sha))
        self.assertIsNone(self.registry.get_last_processed(file_path))

if __name__ == "__main__":
    unittest.main()
