from pathlib import Path

import pytest

from marlinspike.importers.evernote import parse_evernote_enex

FIXTURES = Path(__file__).parent / "fixtures"
SAMPLE_ENEX = FIXTURES / "sample.enex"
SAMPLE_SINGLE_ENEX = FIXTURES / "sample-single.enex"
MALFORMED_XML_ENEX = FIXTURES / "enex_malformed_xml.enex"
TRUNCATED_ENEX = FIXTURES / "enex_truncated.enex"
DUPLICATE_ENEX = FIXTURES / "enex_duplicate_notes.enex"
LEGACY_QUIRKS_ENEX = FIXTURES / "enex_legacy_quirks.enex"
BAD_ATTACHMENT_ENEX = FIXTURES / "enex_bad_attachment.enex"


def _by_title(notes, title):
    return next(n for n in notes if n.title == title)


class TestEvernoteImporterHappyPath:
    def test_multi_note_file_parses_all_notes(self):
        notes, warnings = parse_evernote_enex(SAMPLE_ENEX)
        titles = {n.title for n in notes}
        assert titles == {
            "Weeknight Chili",
            "Bare Note",
            "Note With Large Attachment",
            "Malformed Resource Note",
        }

    def test_basic_fields_and_tags(self):
        notes, _ = parse_evernote_enex(SAMPLE_ENEX)
        note = _by_title(notes, "Weeknight Chili")
        assert note.id == "note-guid-0001"
        assert note.source_system == "evernote"
        assert note.tags == ["Recipes", "Dinner/Comfort-Food"]
        assert note.created_at.startswith("2023-01-15")

    def test_single_note_file_supported(self):
        notes, warnings = parse_evernote_enex(SAMPLE_SINGLE_ENEX)
        assert warnings == []
        assert len(notes) == 1
        assert notes[0].title == "Solo Note"

    def test_bad_attachment_note_is_kept_but_attachment_dropped(self):
        """A corrupt resource should no longer nuke the whole note -- only
        the bad attachment is skipped, with a warning, matching the
        'attachment issues' hardening requirement."""
        notes, warnings = parse_evernote_enex(SAMPLE_ENEX)
        note = _by_title(notes, "Malformed Resource Note")
        assert note.attachments == []
        assert any("note-guid-0004" in w or "Malformed" in w for w in warnings)


class TestEvernoteImporterMalformedXmlRecovery:
    def test_recovers_well_formed_notes_around_a_poisoned_one(self):
        notes, warnings = parse_evernote_enex(MALFORMED_XML_ENEX)
        titles = {n.title for n in notes}
        assert "Recoverable Note One" in titles
        assert "Recoverable Note Three" in titles
        assert not any("Poisoned" in t for t in titles)
        assert len(warnings) >= 1

    def test_completely_invalid_xml_returns_empty_with_error(self):
        import tempfile

        with tempfile.NamedTemporaryFile(suffix=".enex", delete=False, mode="wb") as f:
            f.write(b"<not><valid<<xml")
            path = Path(f.name)
        try:
            notes, warnings = parse_evernote_enex(path)
            assert notes == []
            assert len(warnings) >= 1
        finally:
            path.unlink()


class TestEvernoteImporterTruncation:
    def test_keeps_complete_notes_before_truncation_point(self):
        notes, warnings = parse_evernote_enex(TRUNCATED_ENEX)
        titles = {n.title for n in notes}
        assert titles == {"Complete Note Before Cutoff One", "Complete Note Before Cutoff Two"}


class TestEvernoteImporterDeduplication:
    def test_duplicate_guid_keeps_first_occurrence_only(self):
        notes, warnings = parse_evernote_enex(DUPLICATE_ENEX)
        dup_notes = [n for n in notes if n.id == "note-guid-dup-0001"]
        assert len(dup_notes) == 1
        assert "First copy" in dup_notes[0].body
        assert any("uplicate" in w for w in warnings)

    def test_unique_note_still_present(self):
        notes, _ = parse_evernote_enex(DUPLICATE_ENEX)
        assert any(n.id == "note-guid-dup-0002" for n in notes)


class TestEvernoteImporterLegacyQuirks:
    def test_missing_title_guid_created_all_default_safely(self):
        notes, _ = parse_evernote_enex(LEGACY_QUIRKS_ENEX)
        bare = next(n for n in notes if "very old export quirk" in n.body)
        assert bare.title  # falls back to a default, never empty/None
        assert bare.id  # falls back to a deterministic hash-derived id
        assert bare.created_at  # falls back to a timestamp, never empty

    def test_unexpected_nested_metadata_does_not_crash(self):
        notes, _ = parse_evernote_enex(LEGACY_QUIRKS_ENEX)
        assert len(notes) == 3

    def test_double_escaped_wrapper_is_unwrapped(self):
        notes, _ = parse_evernote_enex(LEGACY_QUIRKS_ENEX)
        note = _by_title(notes, "Double-Escaped Wrapper Note")
        assert "<en-note>" not in note.body
        assert "This body was double-escaped" in note.body

    def test_empty_resource_data_skipped_without_crash(self):
        notes, _ = parse_evernote_enex(LEGACY_QUIRKS_ENEX)
        note = _by_title(notes, "Empty Span Cruft Note")
        assert note.attachments == []
        assert "Real content survives" in note.body
