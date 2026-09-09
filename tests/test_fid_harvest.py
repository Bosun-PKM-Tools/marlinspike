"""test_fid_harvest.py — Regression tests for logic harvested from fid-note-parser.

This module validates that parsing/migration behaviour originally implemented in
fid-note-parser (https://github.com/Bosun-PKM-Tools/fid-note-parser) is correctly
reproduced inside marlinspike after the Batch H-1 code harvest.

Key areas exercised:
  - Legacy [SwS] / see-what-sticks lane detection in the Evernote importer
  - see-what-sticks lane alias in detect_lane_from_tags (canonical/migration)
  - SVG inline-extraction from fid-era ENEX fixtures
  - Airtable POC adapter integrity (harvested from fid adapters/__init__.py)
  - IdGenerator sequential ID assignment (canonical/id_generator)
  - Migration pipeline with see-what-sticks lane inference
"""
import json
import unittest
import tempfile
from pathlib import Path

from marlinspike.canonical.models import CanonicalNote, CanonicalAttachment
from marlinspike.importers.evernote import parse_evernote_enex
from marlinspike.canonical.migration import migrate_notes, detect_lane_from_tags
from marlinspike.canonical.id_generator import IdGenerator
from marlinspike.adapters.airtable_poc import parse_airtable_json

# ── Fixture helpers ────────────────────────────────────────────────────────────

_FIXTURES_DIR = Path(__file__).parent / "fixtures"

# The fid-era ENEX fixture: uses [SwS] / see-what-sticks tags (legacy lane)
_FID_ENEX = _FIXTURES_DIR / "sample_evernote_fid.enex"

# Inline fid-era Airtable mock matching fid-note-parser test data
_FID_AIRTABLE_ROW = {
    "Design ID": "guid-123456",
    "Title": "SVG Graphics Note [SwS]",
    "Concept": (
        "Here is a valid inline vector logo:\n\n![[vector_extract_1.svg]]\n\n"
        "Here is a malformed inline vector:\n<svg><circle cx=\"50\" cy=\"50\" fill=\"red\"</svg>\n\n"
        "Some checklist items:\n- [x] Done task\n- [ ] Unfinished task"
    ),
    "Created Date": "2026-05-17T20:19:29+00:00",
    "Last Updated": "2026-05-17T21:07:55+00:00",
    "Niche Name": "see-what-sticks",
    "Tags": ["see-what-sticks", "[SwS] tag"],
    "Quality Rating": 5,
    "Owner / Creator": "Alan Turing",
}


class TestFidHarvestLaneDetection(unittest.TestCase):
    """Validate that [SwS] / see-what-sticks lane tags are recognised
    after the fid-note-parser harvest."""

    def test_sws_bracket_tag_maps_to_see_what_sticks(self):
        lane = detect_lane_from_tags(["[SwS] tag", "some-other"])
        self.assertEqual(lane, "see-what-sticks")

    def test_see_what_sticks_bare_tag(self):
        lane = detect_lane_from_tags(["see-what-sticks"])
        self.assertEqual(lane, "see-what-sticks")

    def test_sws_abbreviation_matches(self):
        lane = detect_lane_from_tags(["sws"])
        self.assertEqual(lane, "see-what-sticks")

    def test_marlinspike_lane_still_works(self):
        lane = detect_lane_from_tags(["marlinspike", "pkm"])
        self.assertEqual(lane, "marlinspike")

    def test_ap_lane_still_works(self):
        lane = detect_lane_from_tags(["ap", "legal"])
        self.assertEqual(lane, "access-paralegal")

    def test_unknown_tags_fall_back_to_software(self):
        lane = detect_lane_from_tags(["random-tag", "something-else"])
        self.assertEqual(lane, "software")


class TestFidHarvestEnexImporter(unittest.TestCase):
    """Validate Evernote ENEX parsing against the fid-era fixture
    that uses [SwS] / see-what-sticks lane tags."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_fid_fixture_lane_detection(self):
        """Evernote importer correctly maps [SwS] tags to see-what-sticks lane."""
        notes, warnings = parse_evernote_enex(_FID_ENEX)
        self.assertEqual(len(notes), 1)
        note = notes[0]
        self.assertEqual(note.lane, "see-what-sticks")
        self.assertEqual(note.title, "SVG Graphics Note [SwS]")
        self.assertEqual(note.source_system, "evernote")

    def test_fid_fixture_tags_parsed(self):
        """Tags from the fid-era ENEX fixture are preserved as-is."""
        notes, _ = parse_evernote_enex(_FID_ENEX)
        note = notes[0]
        self.assertIn("see-what-sticks", note.tags)
        self.assertIn("[SwS] tag", note.tags)

    def test_fid_fixture_author_property(self):
        """note-attributes/author from the fid-era ENEX fixture is captured."""
        notes, _ = parse_evernote_enex(_FID_ENEX)
        note = notes[0]
        self.assertIn("author", note.properties)
        self.assertEqual(note.properties["author"].value, "Alan Turing")

    def test_fid_fixture_svg_extraction(self):
        """Inline SVG extraction still works for fid-era ENEX: valid SVG becomes
        an attachment and malformed SVG raises a warning."""
        notes, warnings = parse_evernote_enex(_FID_ENEX)
        note = notes[0]
        self.assertEqual(len(note.attachments), 1)
        self.assertEqual(note.attachments[0].filename, "vector_extract_1.svg")
        self.assertEqual(note.attachments[0].mime_type, "image/svg+xml")
        self.assertTrue(any("Malformed SVG" in w for w in warnings))

    def test_inline_sws_enex(self):
        """Inline [SwS]-tagged ENEX string (no fixture file needed)."""
        inline_xml = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-export SYSTEM "http://xml.evernote.com/pub/evernote-export4.dtd">
<en-export>
  <note>
    <title>Quick Note</title>
    <content><![CDATA[<en-note>Body text</en-note>]]></content>
    <guid>test-sws-inline</guid>
    <created>20260517T201929Z</created>
    <tag>[SwS] tag</tag>
    <tag>see-what-sticks</tag>
  </note>
</en-export>"""
        enex_path = Path(self.temp_dir.name) / "inline_sws.enex"
        enex_path.write_text(inline_xml, encoding="utf-8")
        notes, _ = parse_evernote_enex(enex_path)
        self.assertEqual(len(notes), 1)
        self.assertEqual(notes[0].lane, "see-what-sticks")


class TestFidHarvestAirtableAdapter(unittest.TestCase):
    """Validate the Airtable POC adapter with fid-era row data."""

    def test_parse_fid_era_row(self):
        json_str = json.dumps([_FID_AIRTABLE_ROW])
        notes = parse_airtable_json(json_str)
        self.assertEqual(len(notes), 1)
        note = notes[0]
        self.assertEqual(note.id, "guid-123456")
        self.assertEqual(note.source_system, "airtable")
        self.assertEqual(note.properties["rating"].value, 5)

    def test_niche_name_becomes_lane(self):
        """Niche Name field from the fid Airtable mock maps to the lane attribute."""
        json_str = json.dumps([_FID_AIRTABLE_ROW])
        notes = parse_airtable_json(json_str)
        note = notes[0]
        self.assertEqual(note.lane, "see-what-sticks")


class TestFidHarvestMigrationPipeline(unittest.TestCase):
    """Validate migration of notes using fid-era see-what-sticks lane inference."""

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_sws_tag_infers_see_what_sticks_lane(self):
        gen = IdGenerator(data_dir=Path(self.temp_dir.name) / "idgen")
        note = CanonicalNote(
            id="uuid-fid-legacy-001",
            title="My SWS Note",
            body="### Idea\nThis is a see-what-sticks note.",
            created_at="2026-05-17T20:19:29Z",
            updated_at="2026-05-17T21:07:55Z",
            source_system="evernote",
            tags=["sws", "legal"],
        )
        migrated = migrate_notes([note], gen)[0]
        self.assertEqual(migrated.id, "ID0000001")
        self.assertEqual(migrated.lane, "see-what-sticks")
        self.assertEqual(migrated.workflow_state, "Inbox")
        self.assertEqual(migrated.tree_stage, "Seedling")
        self.assertIn("needs-review", migrated.tags)

    def test_sws_bracket_tag_infers_see_what_sticks_lane(self):
        gen = IdGenerator(data_dir=Path(self.temp_dir.name) / "idgen2")
        note = CanonicalNote(
            id="uuid-fid-legacy-002",
            title="Another SWS Note",
            body="Content.",
            created_at="2026-05-17T20:19:29Z",
            updated_at="2026-05-17T21:07:55Z",
            source_system="evernote",
            tags=["[SwS] tag"],
        )
        migrated = migrate_notes([note], gen)[0]
        self.assertEqual(migrated.lane, "see-what-sticks")

    def test_sequential_id_assignment(self):
        gen = IdGenerator(data_dir=Path(self.temp_dir.name) / "idgen3")
        notes = [
            CanonicalNote(
                id=f"legacy-{i}",
                title=f"Note {i}",
                body="Body.",
                created_at="2026-05-17T20:19:29Z",
                updated_at="2026-05-17T21:07:55Z",
                source_system="evernote",
                tags=["sws"],
            )
            for i in range(3)
        ]
        migrated = migrate_notes(notes, gen)
        ids = [n.id for n in migrated]
        self.assertEqual(ids, ["ID0000001", "ID0000002", "ID0000003"])


if __name__ == "__main__":
    unittest.main()
