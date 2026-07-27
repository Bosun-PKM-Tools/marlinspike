import io
import json
import sys
import unittest
import tempfile
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from marlinspike.cli import main

FIXTURES = Path(__file__).parent / "fixtures"


def run_cli(*args):
    buf = io.StringIO()
    with patch.object(sys, "argv", ["marlinspike", *args]), redirect_stdout(buf):
        try:
            main()
            code = 0
        except SystemExit as e:
            code = e.code or 0
    return code, buf.getvalue()


class TestSniffCommand(unittest.TestCase):
    def test_sniff_human_output(self):
        code, out = run_cli("sniff", str(FIXTURES / "sample_evernote.enex"))
        self.assertEqual(code, 0)
        self.assertIn("Detected type:  evernote", out)
        self.assertIn("Confidence:     high", out)
        self.assertIn("parse_evernote_enex", out)

    def test_sniff_json_output(self):
        code, out = run_cli("sniff", str(FIXTURES / "sample_evernote.enex"), "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["kind"], "evernote")
        self.assertEqual(data["registry_key"], "evernote")
        self.assertEqual(data["confidence"], "high")

    def test_sniff_airtable_json(self):
        code, out = run_cli("sniff", str(FIXTURES / "sample_airtable.json"), "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["kind"], "airtable_poc")

    def test_sniff_unknown_path_is_deterministic_not_error(self):
        code, out = run_cli("sniff", "does/not/exist.foo")
        self.assertEqual(code, 0)
        self.assertIn("Detected type:  missing", out)


class TestParseCommand(unittest.TestCase):
    def test_parse_evernote_summary(self):
        code, out = run_cli("parse", str(FIXTURES / "sample_evernote.enex"))
        self.assertEqual(code, 0)
        self.assertIn("Parsed", out)
        self.assertIn("1 note(s) extracted", out)
        self.assertIn("SVG Graphics Note [Marlinspike]", out)

    def test_parse_evernote_json(self):
        code, out = run_cli("parse", str(FIXTURES / "sample_evernote.enex"), "--json")
        self.assertEqual(code, 0)
        notes = json.loads(out)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0]["source_system"], "evernote")

    def test_parse_airtable_json(self):
        code, out = run_cli("parse", str(FIXTURES / "sample_airtable.json"), "--json")
        self.assertEqual(code, 0)
        notes = json.loads(out)
        self.assertEqual(notes[0]["source_system"], "airtable")

    def test_parse_unrecognized_format_exits_nonzero(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "notes.json"
            p.write_text(json.dumps({"foo": "bar"}), encoding="utf-8")
            code, out = run_cli("parse", str(p))
            self.assertEqual(code, 1)

    def test_parse_canonical_json_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "db.json"
            p.write_text(json.dumps([{
                "id": "ID0000001", "title": "Roundtrip", "body": "body text",
                "created_at": "2026-01-01T00:00:00Z", "updated_at": "2026-01-01T00:00:00Z",
                "source_system": "evernote"
            }]), encoding="utf-8")
            code, out = run_cli("parse", str(p))
            self.assertEqual(code, 0)
            self.assertIn("Roundtrip", out)


if __name__ == "__main__":
    unittest.main()
