import logging
from pathlib import Path

import pytest

from marlinspike.adapters.enex_adapter import parse_enex_bytes, parse_enex_file, validate_enex_note

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE_ENEX = FIXTURES / "sample.enex"
SAMPLE_SINGLE_ENEX = FIXTURES / "sample-single.enex"
MALFORMED_XML_ENEX = FIXTURES / "enex_malformed_xml.enex"
TRUNCATED_ENEX = FIXTURES / "enex_truncated.enex"
DUPLICATE_ENEX = FIXTURES / "enex_duplicate_notes.enex"
LEGACY_QUIRKS_ENEX = FIXTURES / "enex_legacy_quirks.enex"
BAD_ATTACHMENT_ENEX = FIXTURES / "enex_bad_attachment.enex"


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
        # Malformed Resource Note is kept -- only its bad attachment is dropped.
        assert titles == {
            "Weeknight Chili",
            "Bare Note",
            "Note With Large Attachment",
            "Malformed Resource Note",
        }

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

    def test_malformed_attachment_skipped_and_logged_note_kept(self, parsed):
        notes, errors = parsed
        note = _by_title(notes, "Malformed Resource Note")
        assert note["attachments"] == []
        assert any("note-guid-0004" in e or "Malformed" in e for e in errors)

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


class TestEnexAdapterMalformedXmlRecovery:
    def test_recovers_well_formed_notes_around_a_poisoned_one(self):
        notes, errors = parse_enex_file(MALFORMED_XML_ENEX)
        titles = {n["title"] for n in notes}
        assert "Recoverable Note One" in titles
        assert "Recoverable Note Three" in titles
        assert not any("Poisoned" in t for t in titles)
        assert len(errors) >= 1


class TestEnexAdapterTruncation:
    def test_keeps_complete_notes_before_truncation_point(self):
        notes, errors = parse_enex_file(TRUNCATED_ENEX)
        titles = {n["title"] for n in notes}
        assert titles == {"Complete Note Before Cutoff One", "Complete Note Before Cutoff Two"}


class TestEnexAdapterDeduplication:
    def test_duplicate_guid_keeps_first_occurrence_only(self):
        notes, errors = parse_enex_file(DUPLICATE_ENEX)
        dup_notes = [n for n in notes if n["id"] == "note-guid-dup-0001"]
        assert len(dup_notes) == 1
        assert "First copy" in dup_notes[0]["body_markdown"]
        assert any("uplicate" in e for e in errors)

    def test_unique_note_still_present(self):
        notes, _ = parse_enex_file(DUPLICATE_ENEX)
        assert any(n["id"] == "note-guid-dup-0002" for n in notes)


class TestEnexAdapterLegacyQuirks:
    def test_missing_title_guid_created_all_default_safely(self):
        notes, _ = parse_enex_file(LEGACY_QUIRKS_ENEX)
        bare = next(n for n in notes if "very old export quirk" in n["body_markdown"])
        assert bare["title"]
        assert bare["id"]

    def test_unexpected_nested_metadata_does_not_crash(self):
        notes, _ = parse_enex_file(LEGACY_QUIRKS_ENEX)
        assert len(notes) == 3

    def test_double_escaped_wrapper_is_unwrapped(self):
        notes, _ = parse_enex_file(LEGACY_QUIRKS_ENEX)
        note = _by_title(notes, "Double-Escaped Wrapper Note")
        assert "<en-note>" not in note["body_markdown"]
        assert "This body was double-escaped" in note["body_markdown"]

    def test_empty_resource_data_skipped_without_crash(self):
        notes, _ = parse_enex_file(LEGACY_QUIRKS_ENEX)
        note = _by_title(notes, "Empty Span Cruft Note")
        assert note["attachments"] == []


class TestEnexAdapterBadAttachment:
    def test_bad_attachment_dropped_good_attachment_and_note_kept(self):
        notes, errors = parse_enex_file(BAD_ATTACHMENT_ENEX)
        assert len(notes) == 1
        note = notes[0]
        assert len(note["attachments"]) == 1
        assert note["attachments"][0]["filename"] == "good-photo.png"
        assert any("corrupt" in e.lower() or "attachment" in e.lower() for e in errors)


class TestValidateEnexNote:
    def test_well_formed_note_has_no_errors(self):
        notes, _ = parse_enex_file(SAMPLE_SINGLE_ENEX)
        assert validate_enex_note(notes[0]) == []

    def test_missing_required_field_reported(self):
        note = {"title": "x", "body_markdown": "y"}
        errors = validate_enex_note(note)
        assert any("id" in e for e in errors)
        assert any("created_at" in e for e in errors)

    def test_wrong_type_attachments_reported(self):
        note = {
            "id": "n1", "title": "t", "body_markdown": "b", "created_at": "2023-01-01",
            "attachments": "not-a-list",
        }
        errors = validate_enex_note(note)
        assert any("attachments" in e for e in errors)

    def test_malformed_attachment_entry_reported(self):
        note = {
            "id": "n1", "title": "t", "body_markdown": "b", "created_at": "2023-01-01",
            "attachments": [{"filename": "x.png"}],  # missing mime/size_bytes
        }
        errors = validate_enex_note(note)
        assert any("attachments[0]" in e for e in errors)
