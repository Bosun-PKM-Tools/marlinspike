import io
import os
import json
import unittest
import tempfile
from pathlib import Path
from PIL import Image

from marlinspike.canonical.models import CanonicalNote, CanonicalAttachment, CanonicalProperty
from marlinspike.importers.evernote import parse_evernote_enex, extract_svgs
from marlinspike.exporters.obsidian import export_note_to_obsidian, sanitize_filename
from marlinspike.attachments import downscale_image, get_attachment_category, process_attachment
from marlinspike.adapters.airtable_poc import parse_airtable_json
from marlinspike.reports import generate_integrity_report
from marlinspike.adapters import registry
from marlinspike.cli import validate_note
from marlinspike.canonical.id_generator import IdGenerator
from marlinspike.canonical.migration import migrate_notes
from marlinspike.sync_daemon import PlaneSyncDaemon

MOCK_ENEX = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-export SYSTEM "http://xml.evernote.com/pub/evernote-export4.dtd">
<en-export export-date="20260517T201929Z" application="Evernote" version="10.0">
  <note>
    <title>SVG Graphics Note [Marlinspike]</title>
    <content>
      <![CDATA[<?xml version="1.0" encoding="UTF-8"?>
      <!DOCTYPE en-note SYSTEM "http://xml.evernote.com/pub/enml2.dtd">
      <en-note>
        <div>Here is a valid inline vector logo:</div>
        <svg xmlns="http://www.w3.org/2000/svg" width="100" height="100">
          <circle cx="50" cy="50" r="40" fill="green" />
        </svg>
        <div>Here is a malformed inline vector:</div>
        <svg><circle cx="50" cy="50" fill="red"</svg>
        <div>Some checklist items:</div>
        <en-todo checked="true">Done task</en-todo>
        <en-todo checked="false">Unfinished task</en-todo>
      </en-note>]]>
    </content>
    <created>20260517T201929Z</created>
    <updated>20260517T210755Z</updated>
    <guid>guid-123456</guid>
    <tag>marlinspike</tag>
    <tag>[marlinspike] tag</tag>
    <note-attributes>
      <author>Alan Turing</author>
      <source-url>https://github.com/Bosun-PKM-Tools/marlinspike</source-url>
    </note-attributes>
  </note>
</en-export>
"""

MOCK_AIRTABLE_ROW = {
    "Design ID": "guid-123456",
    "Title": "SVG Graphics Note [Marlinspike]",
    "Concept": "Here is a valid inline vector logo:\n\n![[vector_extract_1.svg]]\n\nHere is a malformed inline vector:\n<svg><circle cx=\"50\" cy=\"50\" fill=\"red\"</svg>\n\nSome checklist items:\n- [x] Done task\n- [ ] Unfinished task",
    "Created Date": "2026-05-17T20:19:29+00:00",
    "Last Updated": "2026-05-17T21:07:55+00:00",
    "Niche Name": "marlinspike",
    "Tags": ["marlinspike", "[marlinspike] tag"],
    "Quality Rating": 5,
    "Owner / Creator": "Alan Turing"
}

class TestPKMMultitool(unittest.TestCase):
    
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.vault_path = Path(self.temp_dir.name) / "vault"
        
    def tearDown(self):
        self.temp_dir.cleanup()
        
    def test_enex_parsing_and_svg_extraction(self):
        # Write mock ENEX file
        enex_file = Path(self.temp_dir.name) / "test_notes.enex"
        with open(enex_file, "w", encoding="utf-8") as f:
            f.write(MOCK_ENEX)
            
        notes, warnings = parse_evernote_enex(enex_file)
        
        self.assertEqual(len(notes), 1)
        note = notes[0]
        
        # Verify lane prefix mapping
        self.assertEqual(note.lane, "marlinspike")
        self.assertEqual(note.title, "SVG Graphics Note [Marlinspike]")
        self.assertEqual(note.source_system, "evernote")
        
        # Verify properties
        self.assertIn("author", note.properties)
        self.assertEqual(note.properties["author"].value, "Alan Turing")
        
        # Verify SVG inline extraction
        # Valid SVG should be extracted, malformed SVG should trigger warning
        self.assertEqual(len(note.attachments), 1)
        self.assertEqual(note.attachments[0].filename, "vector_extract_1.svg")
        self.assertEqual(note.attachments[0].mime_type, "image/svg+xml")
        
        # Check warnings for malformed SVG
        self.assertTrue(any("Malformed SVG" in w for w in warnings))
        
    def test_obsidian_export_and_frontmatter(self):
        # Create canonical note manually
        attachment = CanonicalAttachment(
            md5="hash-abc",
            mime_type="image/svg+xml",
            filename="logo.svg",
            data=b'<svg></svg>'
        )
        note = CanonicalNote(
            id="test-id",
            title="Design Dashboard Spec",
            body="<en-note><div>Checkboxes:</div><en-todo checked=\"true\" />Complete<en-media type=\"image/svg+xml\" hash=\"hash-abc\" /></en-note>",
            created_at="2026-05-17T20:19:29",
            updated_at="2026-05-17T21:07:55",
            source_system="evernote",
            lane="marlinspike",
            tags=["dashboard", "solopreneur"],
            attachments=[attachment]
        )
        
        note_path = export_note_to_obsidian(str(self.vault_path), note, compress_images=False)
        self.assertTrue(note_path.exists())
        
        with open(note_path, "r", encoding="utf-8") as f:
            content = f.read()
            
        # Verify frontmatter elements
        self.assertIn("id: test-id", content)
        self.assertIn("title: Design Dashboard Spec", content)
        self.assertIn("tags: ['dashboard', 'solopreneur']", content)
        self.assertIn("lane: marlinspike", content)
        self.assertIn("source_system: evernote", content)
        
        # Verify body elements conversion
        self.assertIn("- [x] Complete", content)
        self.assertIn("![[logo.svg]]", content)
        
        # Verify attachment normalization path
        att_path = self.vault_path / "attachments" / "notes" / "test-id" / "logo.svg"
        self.assertTrue(att_path.exists())

    def test_note_title_collision_mitigation(self):
        note1 = CanonicalNote(
            id="ID0000001",
            title="Duplicate Title",
            body="First note body.",
            created_at="2026-05-17T20:19:29",
            updated_at="2026-05-17T21:07:55",
            source_system="evernote"
        )
        note2 = CanonicalNote(
            id="ID0000002",
            title="Duplicate Title",
            body="Second note body.",
            created_at="2026-05-17T20:19:29",
            updated_at="2026-05-17T21:07:55",
            source_system="evernote"
        )
        
        # Export first note
        path1 = export_note_to_obsidian(str(self.vault_path), note1)
        self.assertTrue(path1.exists())
        self.assertEqual(path1.name, "Duplicate Title.md")
        
        # Export second note (different ID, same title)
        path2 = export_note_to_obsidian(str(self.vault_path), note2)
        self.assertTrue(path2.exists())
        self.assertEqual(path2.name, "Duplicate Title_ID0000002.md")
        
        # Re-exporting first note (idempotent) should not create duplicate
        path1_re = export_note_to_obsidian(str(self.vault_path), note1)
        self.assertEqual(path1_re, path1)
        
    def test_image_downscaling(self):
        # Create a large mock image (2000 x 1000 px)
        img = Image.new("RGB", (2000, 1000), color="blue")
        buf = io.BytesIO()
        img.save(buf, format="JPEG")
        raw_bytes = buf.getvalue()
        
        # 1. Test downscale logic directly
        scaled_bytes = downscale_image(raw_bytes, max_long_side=1500)
        scaled_img = Image.open(io.BytesIO(scaled_bytes))
        self.assertEqual(scaled_img.size[0], 1500)
        self.assertEqual(scaled_img.size[1], 750)
        
        # 2. Verify attachment pipeline respects compress_images flag
        attachment = CanonicalAttachment(
            md5="img-hash",
            mime_type="image/jpeg",
            filename="large_photo.jpg",
            data=raw_bytes
        )
        
        # Toggled False: Keep original
        path_orig = process_attachment(str(self.vault_path), "note-456", attachment, compress_images=False)
        abs_orig = self.vault_path / path_orig
        self.assertEqual(os.path.getsize(abs_orig), len(raw_bytes))
        
        # Toggled True: Downscaled size
        path_comp = process_attachment(str(self.vault_path), "note-456", attachment, compress_images=True)
        abs_comp = self.vault_path / path_comp
        comp_img = Image.open(abs_comp)
        self.assertEqual(comp_img.size[0], 1500)
        
    def test_gif_downscaling_immunity(self):
        # Create a large mock GIF image (2000 x 1000 px)
        img = Image.new("RGB", (2000, 1000), color="red")
        buf = io.BytesIO()
        img.save(buf, format="GIF")
        raw_bytes = buf.getvalue()
        
        # Test downscale logic directly - should return unmodified bytes
        scaled_bytes = downscale_image(raw_bytes, max_long_side=1500)
        self.assertEqual(scaled_bytes, raw_bytes)
        
        # Verify attachment pipeline respects this
        attachment = CanonicalAttachment(
            md5="gif-hash",
            mime_type="image/gif",
            filename="large_animation.gif",
            data=raw_bytes
        )
        
        # Toggled True: Compression enabled, but GIF should still remain original size
        path = process_attachment(str(self.vault_path), "note-gif", attachment, compress_images=True)
        abs_path = self.vault_path / path
        self.assertEqual(os.path.getsize(abs_path), len(raw_bytes))

    def test_non_image_binary_attachment(self):
        # Create a mock note with a PDF resource
        import base64
        import hashlib
        pdf_data = b"%PDF-1.4 mock pdf data"
        pdf_base64 = base64.b64encode(pdf_data).decode("utf-8")
        pdf_hash = hashlib.md5(pdf_data).hexdigest()
        
        pdf_enex = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-export SYSTEM "http://xml.evernote.com/pub/evernote-export4.dtd">
<en-export>
  <note>
    <title>PDF Document Note</title>
    <content>
      <![CDATA[<en-note>
        <div>Here is an attached PDF document:</div>
        <en-media type="application/pdf" hash="{pdf_hash}" />
      </en-note>]]>
    </content>
    <created>20260517T201929Z</created>
    <guid>guid-pdf-123</guid>
    <resource>
      <data encoding="base64">{pdf_base64}</data>
      <mime>application/pdf</mime>
      <resource-attributes>
        <file-name>test_doc.pdf</file-name>
      </resource-attributes>
    </resource>
  </note>
</en-export>
"""
        enex_file = Path(self.temp_dir.name) / "pdf_test.enex"
        with open(enex_file, "w", encoding="utf-8") as f:
            f.write(pdf_enex)
            
        notes, _ = parse_evernote_enex(enex_file)
        self.assertEqual(len(notes), 1)
        note = notes[0]
        
        # Verify the attachment is registered
        self.assertEqual(len(note.attachments), 1)
        self.assertEqual(note.attachments[0].filename, "test_doc.pdf")
        self.assertEqual(note.attachments[0].mime_type, "application/pdf")
        
        # Export to Obsidian and verify that it links instead of embedding
        note_path = export_note_to_obsidian(str(self.vault_path), note, compress_images=False)
        self.assertTrue(note_path.exists())
        
        with open(note_path, "r", encoding="utf-8") as f:
            content = f.read()
            
        # PDF should be linked as [[test_doc.pdf]], NOT embedded as ![[test_doc.pdf]]
        self.assertIn("[[test_doc.pdf]]", content)
        self.assertNotIn("![[test_doc.pdf]]", content)
        
        # Verify physical file existence
        pdf_file_path = self.vault_path / "attachments" / "notes" / "guid-pdf-123" / "test_doc.pdf"
        self.assertTrue(pdf_file_path.exists())
        with open(pdf_file_path, "rb") as f:
            self.assertEqual(f.read(), pdf_data)

    def test_airtable_poc_adapter_and_registry(self):
        # 1. Parse Airtable mock row
        airtable_json = json.dumps([MOCK_AIRTABLE_ROW])
        notes = parse_airtable_json(airtable_json)
        
        self.assertEqual(len(notes), 1)
        note = notes[0]
        self.assertEqual(note.id, "guid-123456")
        self.assertEqual(note.source_system, "airtable")
        self.assertEqual(note.properties["rating"].value, 5)
        
        # 2. Test global registry wrappers
        evernote_importer = registry.get_importer("evernote")
        airtable_importer = registry.get_importer("airtable_poc")
        obsidian_exporter = registry.get_exporter("obsidian")
        
        self.assertIsNotNone(evernote_importer)
        self.assertIsNotNone(airtable_importer)
        self.assertIsNotNone(obsidian_exporter)
        
    def test_cross_adapter_integrity_report(self):
        # Build list representing Evernote notes
        ev_note = CanonicalNote(
            id="guid-123456",
            title="SVG Graphics Note [Marlinspike]",
            body="some content",
            created_at="2026-05-17T20:19:29",
            updated_at="2026-05-17T21:07:55",
            source_system="evernote",
            lane="marlinspike",
            tags=["marlinspike", "[marlinspike] tag"]
        )
        
        # Build list representing Airtable POC notes
        at_note = CanonicalNote(
            id="guid-123456",
            title="SVG Graphics Note [Marlinspike]",
            body="some content",
            created_at="2026-05-17T20:19:29",
            updated_at="2026-05-17T21:07:55",
            source_system="airtable",
            lane="marlinspike",
            tags=["marlinspike", "[marlinspike] tag"]
        )
        
        report = generate_integrity_report([ev_note], [at_note])
        self.assertIn("SVG Graphics Note [Marlinspike]", report)
        self.assertIn("✅ Yes", report) # matches tag and titles

    def test_canonical_validation(self):
        note = CanonicalNote(
            id="guid-123",
            title="", # Invalid empty title
            body="content",
            created_at="2026-05-17T20:19:29",
            updated_at="2026-05-17T21:07:55",
            source_system="evernote"
        )
        errors = validate_note(note)
        # Should flag invalid sequential ID format and empty title
        self.assertEqual(len(errors), 2)
        self.assertTrue(any("ID0000001" in err for err in errors))
        self.assertTrue(any("title" in err for err in errors))

    def test_id_generator(self):
        # Create temp folder for generator
        gen_dir = Path(self.temp_dir.name) / "id_gen_test"
        gen = IdGenerator(data_dir=gen_dir)
        
        # Test basic increments
        id1 = gen.get_next_id()
        id2 = gen.get_next_id()
        self.assertEqual(id1, "ID0000001")
        self.assertEqual(id2, "ID0000002")
        
        # Test legacy ID mapping
        mapped1 = gen.get_or_map_id("legacy-guid-xyz")
        mapped2 = gen.get_or_map_id("legacy-guid-xyz")
        self.assertEqual(mapped1, "ID0000003")
        self.assertEqual(mapped2, "ID0000003") # returns same
        
        # Test mapped files existence
        self.assertTrue((gen_dir / "id_counter.json").exists())
        self.assertTrue((gen_dir / "legacy_id_map.json").exists())

    def test_migration_pipeline(self):
        # Setup generator
        gen_dir = Path(self.temp_dir.name) / "migration_test"
        id_gen = IdGenerator(data_dir=gen_dir)
        
        note = CanonicalNote(
            id="uuid-legacy-abc",
            title="Bates Stamper",
            body="### Bates Stamper Tool\nThis is a standard bates stamper utility for solopreneurs.",
            created_at="2026-05-18T05:00:00Z",
            updated_at="2026-05-18T05:00:00Z",
            source_system="obsidian",
            tags=["ap", "legal-vault"]
        )
        
        migrated = migrate_notes([note], id_gen)[0]
        
        # Verify sequential ID
        self.assertEqual(migrated.id, "ID0000001")
        # Verify lane detected from tags (ap -> access-paralegal)
        self.assertEqual(migrated.lane, "access-paralegal")
        # Verify blurb fallback extraction
        self.assertEqual(migrated.blurb, "This is a standard bates stamper utility for solopreneurs.")
        # Verify stages defaults
        self.assertEqual(migrated.workflow_state, "Inbox")
        self.assertEqual(migrated.tree_stage, "Seedling")
        self.assertEqual(migrated.star_stage, "Nebula")
        # Verify needs-review tag is appended because ratings metrics are None
        self.assertIn("needs-review", migrated.tags)

    def test_sync_daemon_payload_mapping(self):
        # Setup daemon in dry run mode
        daemon = PlaneSyncDaemon(dry_run=True)
        
        note = CanonicalNote(
            id="ID0000021",
            title="Automated Legal Stamper",
            body="Local stamp automation.",
            created_at="2026-05-18T05:00:00Z",
            updated_at="2026-05-18T05:00:00Z",
            source_system="evernote",
            lane="access-paralegal",
            type="micro-utility",
            personal_excitement=9,
            potential_profit=8,
            tags=["court", "pdf"]
        )
        
        payload = daemon.map_to_plane_payload(note)
        
        # Verify field translation matching contract
        self.assertEqual(payload["name"], "[ID0000021] Automated Legal Stamper")
        self.assertEqual(payload["priority"], "urgent") # excitement >= 8 -> urgent
        self.assertEqual(payload["project_key"], "AP") # access-paralegal -> AP
        self.assertIn("micro-utility", payload["labels"])
        self.assertIn("court", payload["labels"])

    def test_sync_daemon_dry_run_gating(self):
        # 1. Defaults to dry-run=True
        daemon = PlaneSyncDaemon()
        self.assertTrue(daemon.dry_run)
        
        # 2. Refuses to validate credentials in live mode if env is empty
        live_daemon = PlaneSyncDaemon(dry_run=False)
        self.assertFalse(live_daemon.validate_credentials())
        
        # 3. Validates if env is populated
        os.environ["PLANE_API_TOKEN"] = "test-token"
        os.environ["PLANE_WORKSPACE_SLUG"] = "test-slug"
        try:
            self.assertTrue(live_daemon.validate_credentials())
        finally:
            del os.environ["PLANE_API_TOKEN"]
            del os.environ["PLANE_WORKSPACE_SLUG"]

    def test_sync_daemon_priority_normalization(self):
        daemon = PlaneSyncDaemon(dry_run=True)
        note = CanonicalNote(
            id="ID0000022",
            title="Medium Priority Note",
            body="Content",
            created_at="2026-05-18T05:00:00Z",
            updated_at="2026-05-18T05:00:00Z",
            source_system="evernote",
            lane="marlinspike",
            personal_excitement=4, # Normal
            potential_profit=4
        )
        payload = daemon.map_to_plane_payload(note)
        self.assertEqual(payload["priority"], "normal")
        
        # Test mapping in process_graduation_event / API mapping
        # For live API, "normal" should translate to "medium"
        live_daemon = PlaneSyncDaemon(dry_run=False)
        live_daemon.workspace_slug = "test-slug"
        live_daemon.api_token = "test-token"
        live_daemon.api_host = "https://api.plane.so"
        live_daemon.validate_credentials = lambda: True
        live_daemon.fetch_projects = lambda: {"MARLINSPIKE": "marlinspike-project-uuid"}
        live_daemon.find_existing_issue = lambda project_id, note_id: None
        
        requested_payloads = []
        def mock_send(method, path, payload=None):
            if method == "POST":
                requested_payloads.append(payload)
                return {"id": "mock-created-issue-uuid"}
            return {}
        live_daemon._send_request = mock_send
        
        note_dict = note.to_dict()
        note_dict["plane_sync_status"] = "QUEUED"
        
        issue_id = live_daemon.process_graduation_event(note_dict)
        self.assertEqual(issue_id, "mock-created-issue-uuid")
        self.assertEqual(len(requested_payloads), 1)
        self.assertEqual(requested_payloads[0]["priority"], "medium") # normal -> medium

    def test_sync_daemon_duplicate_prevention(self):
        live_daemon = PlaneSyncDaemon(dry_run=False)
        live_daemon.workspace_slug = "test-slug"
        live_daemon.api_token = "test-token"
        live_daemon.api_host = "https://api.plane.so"
        live_daemon.validate_credentials = lambda: True
        live_daemon.fetch_projects = lambda: {"MARLINSPIKE": "marlinspike-project-uuid"}
        
        # Scenario 1: Issue already exists -> performs PATCH
        live_daemon.find_existing_issue = lambda project_id, note_id: "existing-issue-uuid"
        
        called_methods = []
        def mock_send(method, path, payload=None):
            called_methods.append((method, path, payload))
            return {"id": "existing-issue-uuid"}
        live_daemon._send_request = mock_send
        
        note = CanonicalNote(
            id="ID0000023",
            title="Existing Note",
            body="Content",
            created_at="2026-05-18T05:00:00Z",
            updated_at="2026-05-18T05:00:00Z",
            source_system="evernote",
            lane="marlinspike",
            personal_excitement=8,
            potential_profit=8
        )
        
        res = live_daemon.process_graduation_event(note.to_dict())
        self.assertEqual(res, "existing-issue-uuid")
        self.assertTrue(any(item[0] == "PATCH" for item in called_methods))

    def test_enex_edge_cases(self):
        # Edge case: empty created/updated elements and tags with empty whitespaces
        edge_case_xml = """<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-export SYSTEM "http://xml.evernote.com/pub/evernote-export4.dtd">
<en-export>
  <note>
    <title>Edge Case Note</title>
    <content><![CDATA[<en-note>Standard note body<span style="font-weight: bold;">  </span><div class="test"></div></en-note>]]></content>
    <guid>guid-edge-case</guid>
    <created></created>
    <updated/>
    <tag>   </tag>
    <tag>legitimate-tag</tag>
  </note>
</en-export>"""
        
        temp_enex = Path(self.temp_dir.name) / "edge_case.enex"
        with open(temp_enex, "w", encoding="utf-8") as f:
            f.write(edge_case_xml)
            
        notes, warnings = parse_evernote_enex(temp_enex)
        self.assertEqual(len(notes), 1)
        note = notes[0]
        
        # Verify tag with spaces was completely ignored
        self.assertEqual(len(note.tags), 1)
        self.assertEqual(note.tags[0], "legitimate-tag")
        
        # Verify date fell back to dynamic default date format
        self.assertTrue(len(note.created_at) > 0)
        self.assertEqual(note.updated_at, note.created_at)
        
        # Verify ENML wrappers were clean stripped
        self.assertEqual(note.body, "Standard note body")

    def test_wikilink_resolution_and_collisions(self):
        from marlinspike.exporters.obsidian import build_id_to_filename_map, export_note_to_obsidian
        
        # 1. Create notes with title collision
        note1 = CanonicalNote(
            id="ID0000001",
            title="Design Document",
            body="First note.",
            created_at="2026-05-18T05:00:00Z",
            updated_at="2026-05-18T05:00:00Z",
            source_system="evernote"
        )
        note2 = CanonicalNote(
            id="ID0000002",
            title="Design Document",
            body="Second note with colliding title.",
            created_at="2026-05-18T05:00:00Z",
            updated_at="2026-05-18T05:00:00Z",
            source_system="evernote"
        )
        
        # 3. Third note linking to both + an unresolved link
        body_xml = (
            'Links:<br/>'
            '<a href="evernote:///view/123/s1/ID0000001/ID0000001/">Link to Note 1</a><br/>'
            '<a href="https://www.evernote.com/shard/s2/nl/456/ID0000002/">Link to Note 2</a><br/>'
            '<a href="evernote:///view/123/s1/ID0000004/ID0000004/">Link to Note 4</a>'
        )
        note3 = CanonicalNote(
            id="ID0000003",
            title="Index Note",
            body=body_xml,
            created_at="2026-05-18T05:00:00Z",
            updated_at="2026-05-18T05:00:00Z",
            source_system="evernote"
        )
        
        notes = [note1, note2, note3]
        
        # Build id map
        id_map = build_id_to_filename_map(str(self.vault_path), notes)
        
        # Verify map values
        self.assertEqual(id_map["ID0000001"], "Design Document")
        self.assertEqual(id_map["ID0000002"], "Design Document_ID0000002")
        self.assertEqual(id_map["ID0000003"], "Index Note")
        
        # Export notes
        path1 = export_note_to_obsidian(str(self.vault_path), note1, id_map=id_map)
        path2 = export_note_to_obsidian(str(self.vault_path), note2, id_map=id_map)
        path3 = export_note_to_obsidian(str(self.vault_path), note3, id_map=id_map)
        
        # Check files exist
        self.assertTrue(path1.exists())
        self.assertTrue(path2.exists())
        self.assertTrue(path3.exists())
        self.assertEqual(path1.name, "Design Document.md")
        self.assertEqual(path2.name, "Design Document_ID0000002.md")
        
        # Verify exported content of note3 contains resolved WikiLinks
        with open(path3, "r", encoding="utf-8") as f:
            content = f.read()
            
        # Resolved links should be WikiLinks
        self.assertIn("[[Design Document|Link to Note 1]]", content)
        self.assertIn("[[Design Document_ID0000002|Link to Note 2]]", content)
        
        # Unresolved link should remain a normal non-destructive markdown link
        self.assertIn("[Link to Note 4](evernote:///view/123/s1/ID0000004/ID0000004/)", content)


