import unittest
import os
import tempfile
import sqlite3
from marlinspike.utils.config_store import ConfigStore

class TestConfigStore(unittest.TestCase):
    def setUp(self):
        self.temp_db = tempfile.mktemp(suffix=".db")
        self.temp_key = tempfile.mktemp(suffix=".key")
        self.store = ConfigStore(db_path=self.temp_db, key_path=self.temp_key)

    def tearDown(self):
        try:
            if os.path.exists(self.temp_db):
                os.remove(self.temp_db)
        except PermissionError:
            pass
        try:
            if os.path.exists(self.temp_key):
                os.remove(self.temp_key)
        except PermissionError:
            pass

    def test_set_and_get_plaintext(self):
        self.store.set("test_key", "plain_value", encrypt=False)
        val = self.store.get("test_key")
        self.assertEqual(val, "plain_value")

    def test_set_and_get_encrypted(self):
        self.store.set("secret_key", "super_secret_123", encrypt=True)
        
        # Verify it is encrypted in DB
        with sqlite3.connect(self.temp_db) as conn:
            row = conn.execute("SELECT value, is_encrypted FROM settings WHERE key = 'secret_key'").fetchone()
            self.assertEqual(row[1], 1)
            self.assertNotEqual(row[0], "super_secret_123")
            
        # Verify it auto-decrypts on get
        val = self.store.get("secret_key")
        self.assertEqual(val, "super_secret_123")

    def test_delete_key(self):
        self.store.set("key_to_del", "value")
        self.store.delete("key_to_del")
        self.assertIsNone(self.store.get("key_to_del"))

    def test_list_keys(self):
        self.store.set("k1", "v1")
        self.store.set("k2", "v2")
        keys = self.store.list_keys()
        self.assertIn("k1", keys)
        self.assertIn("k2", keys)
