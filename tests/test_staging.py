import unittest
import os
import tempfile
import sqlite3
from marlinspike.staging import StagingQueue

class TestStagingQueue(unittest.TestCase):
    def setUp(self):
        self.temp_db = tempfile.mktemp(suffix=".db")
        # Initialize target ideas table structure
        with sqlite3.connect(self.temp_db) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS ideas (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    blurb TEXT,
                    body TEXT,
                    tags TEXT,
                    properties TEXT,
                    attachments TEXT,
                    source_system TEXT,
                    source_notebook TEXT,
                    original_filename TEXT,
                    original_created_at TEXT,
                    original_modified_at TEXT,
                    workflow_state TEXT,
                    tree_stage TEXT,
                    star_stage TEXT,
                    ingested_at TEXT,
                    field_version INTEGER,
                    needs_review_active INTEGER,
                    needs_review INTEGER
                )
            """)
            conn.commit()
        self.queue = StagingQueue(db_path=self.temp_db)

    def tearDown(self):
        try:
            if os.path.exists(self.temp_db):
                os.remove(self.temp_db)
        except PermissionError:
            pass

    def test_stage_and_get_note(self):
        note = {
            "title": "Staged Idea",
            "body": "Staged body content",
            "tags": ["staged", "test"],
            "source_system": "evernote"
        }
        nid = self.queue.stage_note(note)
        self.assertIsNotNone(nid)
        
        staged = self.queue.get_staged(nid)
        self.assertIsNotNone(staged)
        self.assertEqual(staged["title"], "Staged Idea")
        self.assertEqual(staged["source_system"], "evernote")
        self.assertEqual(staged["status"], "pending")

    def test_list_pending(self):
        self.queue.stage_note({"title": "N1"})
        self.queue.stage_note({"title": "N2"})
        pending = self.queue.list_pending()
        self.assertEqual(len(pending), 2)

    def test_update_staged(self):
        nid = self.queue.stage_note({"title": "Old Title", "body": "Old body"})
        self.queue.update_staged(nid, title="New Title", body="New body")
        staged = self.queue.get_staged(nid)
        self.assertEqual(staged["title"], "New Title")
        self.assertEqual(staged["body"], "New body")

    def test_approve_note(self):
        nid = self.queue.stage_note({"title": "Approve Me", "body": "Verify approve"})
        success = self.queue.approve_note(nid, destination_table="ideas")
        self.assertTrue(success)
        
        # Verify status in staging is approved
        staged = self.queue.get_staged(nid)
        self.assertEqual(staged["status"], "approved")
        
        # Verify copied to master ideas table
        with sqlite3.connect(self.temp_db) as conn:
            row = conn.execute("SELECT title, workflow_state FROM ideas WHERE id = ?", (nid,)).fetchone()
            self.assertIsNotNone(row)
            self.assertEqual(row[0], "Approve Me")
            self.assertEqual(row[1], "seedling")

    def test_reject_note(self):
        nid = self.queue.stage_note({"title": "Reject Me"})
        self.queue.reject_note(nid)
        staged = self.queue.get_staged(nid)
        self.assertEqual(staged["status"], "rejected")
