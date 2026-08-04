import unittest
import sqlite3
import gzip
import tempfile
from pathlib import Path
from marlinspike.importers.apple_notes import parse_apple_notes_db

class TestAppleNotesImporter(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)
        self.db_path = self.dir_path / "NoteStore.sqlite"

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_parse_simple_schema(self):
        # Create a SQLite DB with the 'notes' table
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE notes (
                id INTEGER PRIMARY KEY,
                title TEXT,
                body TEXT,
                created_at TEXT,
                updated_at TEXT
            )
        """)
        cursor.execute("""
            INSERT INTO notes (id, title, body, created_at, updated_at)
            VALUES (1, 'Simple Note', 'This is a simple note body', '2023-01-10T10:00:00Z', '2023-01-10T12:00:00Z')
        """)
        conn.commit()
        conn.close()

        notes = parse_apple_notes_db(self.db_path)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].title, "Simple Note")
        self.assertEqual(notes[0].body, "This is a simple note body")
        self.assertEqual(notes[0].id, "AN0000001")
        self.assertEqual(notes[0].source_system, "apple_notes")
        self.assertEqual(notes[0].created_at, "2023-01-10T10:00:00Z")
        self.assertEqual(notes[0].updated_at, "2023-01-10T12:00:00Z")

    def test_parse_core_data_schema_html(self):
        # Create a SQLite DB with ZICCLOUDSYNCINGOBJECT and ZICNOTEBODY
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE ZICCLOUDSYNCINGOBJECT (
                Z_PK INTEGER PRIMARY KEY,
                ZTITLE TEXT,
                ZCREATIONDATE REAL,
                ZMODIFICATIONDATE REAL,
                ZNOTEBODY INTEGER
            )
        """)
        cursor.execute("""
            CREATE TABLE ZICNOTEBODY (
                Z_PK INTEGER PRIMARY KEY,
                ZHTMLSTRING TEXT,
                ZDATA BLOB
            )
        """)
        
        # 10.0 seconds since Core Data epoch is Jan 1, 2001, 00:00:10 UTC
        # 20.0 seconds is Jan 1, 2001, 00:00:20 UTC
        cursor.execute("""
            INSERT INTO ZICCLOUDSYNCINGOBJECT (Z_PK, ZTITLE, ZCREATIONDATE, ZMODIFICATIONDATE, ZNOTEBODY)
            VALUES (10, 'HTML Note', 10.0, 20.0, 100)
        """)
        cursor.execute("""
            INSERT INTO ZICNOTEBODY (Z_PK, ZHTMLSTRING, ZDATA)
            VALUES (100, '<p>Hello from <strong>Apple Notes</strong>!</p>', NULL)
        """)
        conn.commit()
        conn.close()

        notes = parse_apple_notes_db(self.db_path)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].title, "HTML Note")
        # html converted to markdown: '<p>Hello from <strong>Apple Notes</strong>!</p>' -> 'Hello from **Apple Notes**!'
        self.assertIn("Hello from **Apple Notes**!", notes[0].body)
        self.assertEqual(notes[0].id, "AN0000010")
        self.assertEqual(notes[0].created_at, "2001-01-01T00:00:10Z")
        self.assertEqual(notes[0].updated_at, "2001-01-01T00:00:20Z")

    def test_parse_core_data_schema_zdata(self):
        # Create a SQLite DB with gzipped ZDATA
        conn = sqlite3.connect(self.db_path)
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE ZICCLOUDSYNCINGOBJECT (
                Z_PK INTEGER PRIMARY KEY,
                ZTITLE TEXT,
                ZCREATIONDATE REAL,
                ZMODIFICATIONDATE REAL,
                ZNOTEBODY INTEGER
            )
        """)
        cursor.execute("""
            CREATE TABLE ZICNOTEBODY (
                Z_PK INTEGER PRIMARY KEY,
                ZHTMLSTRING TEXT,
                ZDATA BLOB
            )
        """)
        
        zdata_content = b"\x00\x10protobuf_junk_text_here_Note_Body_Content\x00"
        gzipped_zdata = gzip.compress(zdata_content)
        
        cursor.execute("""
            INSERT INTO ZICCLOUDSYNCINGOBJECT (Z_PK, ZTITLE, ZCREATIONDATE, ZMODIFICATIONDATE, ZNOTEBODY)
            VALUES (42, 'ZDATA Note', 0.0, 0.0, 200)
        """)
        cursor.execute("""
            INSERT INTO ZICNOTEBODY (Z_PK, ZHTMLSTRING, ZDATA)
            VALUES (200, NULL, ?)
        """, (gzipped_zdata,))
        conn.commit()
        conn.close()

        notes = parse_apple_notes_db(self.db_path)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].title, "ZDATA Note")
        self.assertEqual(notes[0].body, "protobuf_junk_text_here_Note_Body_Content")
        self.assertEqual(notes[0].id, "AN0000042")

    def test_corrupt_non_sqlite_file_returns_empty_not_crash(self):
        self.db_path.write_bytes(b"this is not a sqlite database file at all, just junk bytes")

        notes = parse_apple_notes_db(self.db_path)

        self.assertEqual(notes, [])


if __name__ == "__main__":
    unittest.main()
