import logging
from pathlib import Path

import pytest

from marlinspike.adapters.enex_adapter import parse_enex_bytes, parse_enex_file

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE_ENEX = FIXTURES / "sample.enex"
SAMPLE_SINGLE_ENEX = FIXTURES / "sample-single.enex"


def _by_title(notes, title):
    return next(n for n in notes if n["title"] == title)


class TestEnexAdapterMultiNote:
    @pytest.fixture(scope="class")
    def parsed(self):
        notes, errors = parse_enex_file(SAMPLE_ENEX)
        return notes, errors

    def test_multi_note_file_parses_expected_notes(self, parsed):
        notes, _errors = parsed
        titles = {n["title"] for n in notes}
        # Malformed Resource Note should be skipped, not appear here.
        assert titles == {"Weeknight Chili", "Bare Note", "Note With Large Attachment"}

    def test_basic_fields_parsed(self, parsed):
        notes, _ = parsed
        note = _by_title(notes, "Weeknight Chili")
        assert note["id"] == "note-guid-0001"
        assert note["title"] == "Weeknight Chili"
        assert note["created_at"].startswith("2023-01-15")
        assert note["updated_at"].startswith("2023-01-16")

    def test_tags_preserved_as_list(self, parsed):
        notes, _ = parsed
        note = _by_title(notes, "Weeknight Chili")
        assert note["tags"] == ["Recipes", "Dinner/Comfort-Food"]

    def test_notebook_derived_from_filename(self, parsed):
        notes, _ = parsed
        for note in notes:
            assert note["notebook"] == "sample"

    def test_source_url_author_and_geo(self, parsed):
        notes, _ = parsed
        note = _by_title(notes, "Weeknight Chili")
        assert note["source_url"] == "https://example.com/recipes/chili"
        assert note["author"] == "Alex Cook"
        assert note["geo"] == {
            "latitude": 37.7749,
            "longitude": -122.4194,
            "altitude": 15.0,
        }

    def test_missing_optional_fields_default_to_none_or_empty(self, parsed):
        notes, _ = parsed
        note = _by_title(notes, "Bare Note")
        assert note["source_url"] is None
        assert note["author"] is None
        assert note["geo"] is None
        assert note["tags"] == []
        assert note["attachments"] == []

    def test_small_attachment_metadata_no_blob_warning(self, parsed):
        notes, _ = parsed
        note = _by_title(notes, "Weeknight Chili")
        assert len(note["attachments"]) == 1
        att = note["attachments"][0]
        assert att["filename"] == "chili-photo.png"
        assert att["mime"] == "image/png"
        assert att["size_bytes"] > 0
        assert att["blob_warning"] is False

    def test_large_attachment_triggers_blob_warning(self, parsed):
        notes, _ = parsed
        note = _by_title(notes, "Note With Large Attachment")
        assert len(note["attachments"]) == 1
        att = note["attachments"][0]
        assert att["filename"] == "big-scan.bin"
        assert att["size_bytes"] > 1_000_000
        assert att["blob_warning"] is True

    def test_body_markdown_preserves_structure(self, parsed):
        notes, _ = parsed
        note = _by_title(notes, "Weeknight Chili")
        md = note["body_markdown"]
        assert "# Weeknight Chili" in md
        assert "## Ingredients" in md
        assert "- 1 lb ground beef" in md
        assert "```" in md
        assert "simmer(30" in md

    def test_raw_html_preserved(self, parsed):
        notes, _ = parsed
        note = _by_title(notes, "Weeknight Chili")
        assert "<en-note>" in note["raw_html"]
        assert "<h1>Weeknight Chili</h1>" in note["raw_html"]

    def test_malformed_note_skipped_and_logged(self, parsed, caplog):
        notes, errors = parsed
        titles = {n["title"] for n in notes}
        assert "Malformed Resource Note" not in titles
        assert len(errors) == 1
        assert "note-guid-0004" in errors[0] or "Malformed" in errors[0]

    def test_batch_continues_after_malformed_note(self, parsed):
        notes, _errors = parsed
        # Notes after the malformed one in file order still parsed.
        assert any(n["title"] == "Note With Large Attachment" for n in notes)


class TestEnexAdapterSingleNote:
    def test_single_note_file_supported(self):
        notes, errors = parse_enex_file(SAMPLE_SINGLE_ENEX)
        assert errors == []
        assert len(notes) == 1
        assert notes[0]["title"] == "Solo Note"
        assert notes[0]["notebook"] == "sample-single"
        assert notes[0]["tags"] == ["Standalone"]


class TestEnexAdapterBytesEntrypoint:
    def test_parse_enex_bytes_matches_file_parsing(self):
        data = SAMPLE_SINGLE_ENEX.read_bytes()
        notes, errors = parse_enex_bytes(data, notebook="custom-notebook")
        assert errors == []
        assert notes[0]["notebook"] == "custom-notebook"

    def test_completely_invalid_xml_returns_error_not_crash(self):
        notes, errors = parse_enex_bytes(b"<not><valid<<xml", notebook="broken")
        assert notes == []
        assert len(errors) == 1
